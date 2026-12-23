"""Server-side document utilities. Files are processed in memory/temporary storage and
returned directly; nothing is saved to the user's vault. No file is ever executed."""

import csv
import io
import re
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.api.deps import CurrentUser
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.rate_limit import rate_limit
from app.services import documents_service
from app.utils.text import safe_filename

router = APIRouter(prefix="/tools", tags=["tools"], dependencies=[Depends(rate_limit("tools", 30, 60))])


class TextResult(BaseModel):
    text: str
    pages: int | None = None
    characters: int
    truncated: bool = False


def _read(upload: UploadFile, allowed: set[str]) -> tuple[bytes, str]:
    limit = get_settings().max_upload_mb * 1024 * 1024
    name = safe_filename(upload.filename or "file")
    ext = documents_service.extension_of(name)
    if ext not in allowed:
        raise AppError(f"Upload one of: {', '.join(sorted(allowed))}")
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise documents_service.UploadTooLargeError(f"Files can be at most {limit // (1024 * 1024)} MB")
    if not documents_service.sniff_ok(ext, data[:8192]):
        raise AppError(f"The file content doesn't match a valid .{ext} file")
    return data, name


def _file(data: bytes, filename: str, media: str) -> StreamingResponse:
    return StreamingResponse(
        iter([data]),
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename(filename)}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/extract-text", response_model=TextResult)
def extract_text(file: Annotated[UploadFile, File()], _: CurrentUser) -> TextResult:
    """Text from PDF, DOCX, XLSX, TXT/CSV/MD, or an image (OCR, when available)."""
    data, name = _read(file, set(documents_service.TYPES))
    ext = documents_service.extension_of(name)
    try:
        result = documents_service.extract(ext, io.BytesIO(data))
    except AppError:
        raise
    except RuntimeError as exc:
        raise AppError(str(exc)) from None
    except Exception:
        raise AppError("The file couldn't be read. It may be damaged or password-protected.") from None
    text = "\n\n".join(t for _, t in result.pages)
    return TextResult(text=text[:500_000], pages=result.page_count, characters=len(text), truncated=len(text) > 500_000)


@router.post("/pdf/merge")
def merge_pdfs(files: Annotated[list[UploadFile], File()], _: CurrentUser) -> StreamingResponse:
    from pypdf import PdfReader, PdfWriter

    if not 2 <= len(files) <= 20:
        raise AppError("Choose between 2 and 20 PDF files")
    writer = PdfWriter()
    for f in files:
        data, _name = _read(f, {"pdf"})
        try:
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise AppError(f"{_name} is password-protected")
            for page in reader.pages:
                writer.add_page(page)
        except AppError:
            raise
        except Exception:
            raise AppError(f"{_name} couldn't be read as a PDF") from None
    out = io.BytesIO()
    writer.write(out)
    return _file(out.getvalue(), "merged.pdf", "application/pdf")


def _parse_ranges(spec: str, n: int) -> list[list[int]]:
    """'1-3, 5, 7-9' -> [[0,1,2],[4],[6,7,8]] (each range becomes one output PDF)."""
    groups: list[list[int]] = []
    for part in [p.strip() for p in spec.split(",") if p.strip()]:
        m = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", part)
        if not m:
            raise AppError(f"Invalid page range '{part}'. Use a format like 1-3, 5")
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        if a < 1 or b > n or a > b:
            raise AppError(f"Page range '{part}' is outside 1-{n}")
        groups.append(list(range(a - 1, b)))
    if not groups:
        raise AppError("Enter at least one page range")
    return groups


@router.post("/pdf/split")
def split_pdf(
    file: Annotated[UploadFile, File()], ranges: Annotated[str, Form(max_length=200)], _: CurrentUser
) -> StreamingResponse:
    """Splits by page ranges. One range returns a PDF; several return a ZIP of PDFs."""
    import zipfile

    from pypdf import PdfReader, PdfWriter

    data, name = _read(file, {"pdf"})
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception:
        raise AppError("The file couldn't be read as a PDF") from None
    if reader.is_encrypted:
        raise AppError("The PDF is password-protected")
    groups = _parse_ranges(ranges, len(reader.pages))
    stem = name.rsplit(".", 1)[0]
    outputs = []
    for g in groups:
        w = PdfWriter()
        for i in g:
            w.add_page(reader.pages[i])
        buf = io.BytesIO()
        w.write(buf)
        outputs.append((f"{stem}-p{g[0] + 1}-{g[-1] + 1}.pdf", buf.getvalue()))
    if len(outputs) == 1:
        return _file(outputs[0][1], outputs[0][0], "application/pdf")
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as z:
        for fname, content in outputs:
            z.writestr(fname, content)
    return _file(zbuf.getvalue(), f"{stem}-split.zip", "application/zip")


@router.post("/convert")
def convert(
    file: Annotated[UploadFile, File()], target: Annotated[str, Form(pattern=r"^(csv|txt)$")], _: CurrentUser
) -> StreamingResponse:
    """XLSX -> CSV (first sheet), CSV -> XLSX is not offered; DOCX/PDF -> TXT."""
    data, name = _read(file, {"xlsx", "docx", "pdf"})
    ext = documents_service.extension_of(name)
    stem = name.rsplit(".", 1)[0]
    if target == "csv":
        if ext != "xlsx":
            raise AppError("CSV conversion needs an .xlsx file")
        from openpyxl import load_workbook

        if not documents_service.office_structure_ok("xlsx", io.BytesIO(data)):
            raise AppError("The file isn't a valid .xlsx workbook")
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        buf = io.StringIO()
        w = csv.writer(buf)
        for i, row in enumerate(wb.worksheets[0].iter_rows(values_only=True)):
            if i >= documents_service.MAX_SHEET_ROWS:
                break
            w.writerow(["" if c is None else c for c in row])
        wb.close()
        return _file(buf.getvalue().encode("utf-8-sig"), f"{stem}.csv", "text/csv")
    try:
        result = documents_service.extract(ext, io.BytesIO(data))
    except AppError:
        raise
    except Exception:
        raise AppError("The file couldn't be read") from None
    text = "\n\n".join(t for _, t in result.pages)
    return _file(text.encode("utf-8"), f"{stem}.txt", "text/plain; charset=utf-8")


@router.get("/capabilities")
def capabilities(_: CurrentUser) -> dict[str, object]:
    return {"ocr": documents_service.ocr_available(), "max_upload_mb": get_settings().max_upload_mb}
