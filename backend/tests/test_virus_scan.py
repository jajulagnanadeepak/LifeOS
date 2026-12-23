"""Optional ClamAV integration, tested against a minimal clamd INSTREAM server."""

import io
import socket
import struct
import threading
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from tests.conftest import auth_header, register

# A harmless marker the fake scanner flags. (The real EICAR string gets quarantined by host
# antivirus such as Windows Defender before the test can read it back.)
EICAR = b"LIFEOS-TEST-MALWARE-MARKER-EICAR"


class FakeClamd:
    """Speaks just enough of clamd's zINSTREAM protocol; flags the EICAR test string."""

    def __init__(self) -> None:
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen()
        self.port = self.sock.getsockname()[1]
        self.scanned = 0
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                cmd = b""
                while not cmd.endswith(b"\0"):
                    cmd += conn.recv(1)
                assert cmd == b"zINSTREAM\0"
                data = b""
                while True:
                    size = struct.unpack("!L", self._recv(conn, 4))[0]
                    if size == 0:
                        break
                    data += self._recv(conn, size)
                self.scanned += 1
                conn.sendall(b"stream: Win.Test.EICAR_HDB-1 FOUND\0" if EICAR in data else b"stream: OK\0")

    @staticmethod
    def _recv(conn: socket.socket, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            buf += conn.recv(n - len(buf))
        return buf


@pytest.fixture
def clamd() -> Iterator[FakeClamd]:
    fake = FakeClamd()
    s = get_settings()
    s.clamav_host, s.clamav_port = "127.0.0.1", fake.port
    yield fake
    s.clamav_host = None
    fake.sock.close()


def test_clean_files_pass_and_infected_files_are_rejected(client: TestClient, clamd: FakeClamd) -> None:
    h = auth_header(register(client)["access_token"])
    ok = client.post("/api/v1/documents", headers=h, files={"file": ("notes.txt", io.BytesIO(b"hello world"))})
    assert ok.status_code == 201
    bad = client.post("/api/v1/documents", headers=h, files={"file": ("eicar.txt", io.BytesIO(EICAR))})
    assert (
        bad.status_code == 400
        and bad.json()["error"]["code"] == "virus_detected"
        and "EICAR" in bad.json()["error"]["message"]
    )
    assert clamd.scanned == 2
    assert client.get("/api/v1/documents", headers=h).json()["total"] == 1  # infected file not stored
    assert client.get("/api/v1/system/capabilities", headers=h).json()["virus_scanning"] is True


def test_unreachable_scanner_fails_closed_unless_configured(client: TestClient) -> None:
    s = get_settings()
    with socket.socket() as tmp:
        tmp.bind(("127.0.0.1", 0))
        port = tmp.getsockname()[1]
    s.clamav_host, s.clamav_port, s.clamav_timeout_seconds = "127.0.0.1", port, 1.0
    try:
        h = auth_header(register(client)["access_token"])
        r = client.post("/api/v1/documents", headers=h, files={"file": ("a.txt", io.BytesIO(b"hello"))})
        assert r.status_code == 503 and r.json()["error"]["code"] == "virus_scanner_unavailable"
        s.clamav_fail_open = True
        assert (
            client.post("/api/v1/documents", headers=h, files={"file": ("a.txt", io.BytesIO(b"hello"))}).status_code
            == 201
        )
    finally:
        s.clamav_host, s.clamav_fail_open, s.clamav_timeout_seconds = None, False, 30.0
