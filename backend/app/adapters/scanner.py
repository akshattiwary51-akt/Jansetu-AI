"""Malware scanning of uploads.

SCANNER=clamav sends each upload to a clamd daemon and FAILS CLOSED: if the daemon cannot give a
clear answer the upload is refused. SCANNER=none is a placeholder that DOES NOT SCAN.
"""
import socket
import struct
from typing import Protocol

from flask import current_app


class ScannerUnavailable(Exception):
    pass


class Scanner(Protocol):
    def scan(self, data: bytes) -> bool: ...


class NoScanner:
    def scan(self, data: bytes) -> bool:
        return True


class ClamAvScanner:
    """clamd INSTREAM protocol over TCP."""

    CHUNK = 64 * 1024

    def __init__(self, host: str, port: int = 3310, timeout: float = 30):
        self.address, self.timeout = (host, port), timeout

    def _command(self, parts) -> str:
        try:
            with socket.create_connection(self.address, timeout=self.timeout) as conn:
                for part in parts:
                    conn.sendall(part)
                reply = b""
                while not reply.endswith(b"\0") and (more := conn.recv(4096)):
                    reply += more
        except OSError as exc:
            raise ScannerUnavailable("clamd is not reachable") from exc
        return reply.rstrip(b"\0").decode("utf-8", "replace")

    def ping(self) -> bool:
        return self._command([b"zPING\0"]) == "PONG"

    def scan(self, data: bytes) -> bool:
        def stream():
            yield b"zINSTREAM\0"
            for start in range(0, len(data), self.CHUNK):
                chunk = data[start:start + self.CHUNK]
                yield struct.pack("!I", len(chunk)) + chunk
            yield struct.pack("!I", 0)

        reply = self._command(stream())
        if reply == "stream: OK":
            return True
        if reply.startswith("stream: ") and reply.endswith(" FOUND"):
            return False
        raise ScannerUnavailable(f"unexpected clamd reply: {reply[:100]}")


def build_scanner(config) -> Scanner:
    if config["SCANNER"] == "clamav":
        return ClamAvScanner(config["CLAMD_HOST"], config["CLAMD_PORT"])
    if config["SCANNER"] == "none":
        return NoScanner()
    raise RuntimeError("SCANNER must be 'none' or 'clamav'")


def get_scanner() -> Scanner:
    return current_app.extensions["scanner"]
