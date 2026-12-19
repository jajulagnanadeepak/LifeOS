import re
import unicodedata


def escape_like(q: str) -> str:
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def snippet(text: str | None, q: str, width: int = 160) -> str | None:
    if not text:
        return None
    idx = text.lower().find(q.lower()) if q else -1
    start = max(0, idx - 50) if idx >= 0 else 0
    s = text[start : start + width].replace("\n", " ").strip()
    return ("…" if start > 0 else "") + s + ("…" if start + width < len(text) else "")


def safe_filename(name: str, default: str = "file") -> str:
    """A display-safe file name: no path parts, control characters or quotes."""
    name = unicodedata.normalize("NFKC", name).replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r"[\x00-\x1f\x7f\"<>|:*?]", "", name).strip(" .")
    return name[:200] or default


def chunk_text(text: str, size: int = 1200, overlap: int = 150) -> list[str]:
    """Splits text into overlapping chunks, preferring paragraph and sentence boundaries."""
    text = re.sub(r"[ \t]+", " ", text).strip()
    if not text:
        return []
    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(n, start + size)
        if end < n:
            window = text[start:end]
            cut = max(window.rfind("\n\n"), window.rfind(". "), window.rfind("\n"))
            if cut > size // 2:
                end = start + cut + 1
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks
