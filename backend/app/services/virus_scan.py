"""Optional antivirus scanning of uploaded documents via ClamAV (clamd INSTREAM protocol).

Disabled unless CLAMAV_HOST is set. When enabled it fails closed by default: if the scanner
can't be reached the upload is rejected (set CLAMAV_FAIL_OPEN=true to accept instead).
"""

import socket
import struct
from typing import BinaryIO

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import get_logger

log = get_logger(__name__)
CHUNK = 64 * 1024


class VirusDetectedError(AppError):
    code = "virus_detected"


class ScannerUnavailableError(AppError):
    status_code = 503
    code = "virus_scanner_unavailable"


def enabled() -> bool:
    return bool(get_settings().clamav_host)


def scan(stream: BinaryIO) -> str | None:
    """Returns the signature name if infected, None if clean. Raises OSError on scanner errors."""
    s = get_settings()
    assert s.clamav_host
    with socket.create_connection((s.clamav_host, s.clamav_port), timeout=s.clamav_timeout_seconds) as sock:
        sock.sendall(b"zINSTREAM\0")
        while chunk := stream.read(CHUNK):
            sock.sendall(struct.pack("!L", len(chunk)) + chunk)
        sock.sendall(struct.pack("!L", 0))
        reply = b""
        while not reply.endswith(b"\0"):
            part = sock.recv(4096)
            if not part:
                break
            reply += part
    text = reply.rstrip(b"\0").decode(errors="replace").strip()
    if text.endswith("OK"):
        return None
    if text.endswith("FOUND"):
        return text.removeprefix("stream:").removesuffix("FOUND").strip() or "unknown"
    raise OSError(f"Unexpected scanner reply: {text[:100]}")


def check(stream: BinaryIO) -> None:
    """Raises VirusDetectedError / ScannerUnavailableError; returns when the file may be kept."""
    if not enabled():
        return
    try:
        signature = scan(stream)
    except OSError as exc:
        log.warning("virus_scan_failed", error=type(exc).__name__)
        if get_settings().clamav_fail_open:
            return
        raise ScannerUnavailableError(
            "The virus scanner is unavailable, so the upload was rejected. Try again later."
        ) from None
    if signature:
        log.warning("virus_detected", signature=signature)
        raise VirusDetectedError(f"This file was rejected by the virus scanner ({signature}).")
