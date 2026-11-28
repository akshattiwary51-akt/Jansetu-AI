"""Malware scanning integration point.

`NoScanner` is a placeholder that DOES NOT SCAN. A real adapter (for example ClamAV) implements
`scan` and returns False for a file that must be rejected.
"""
from typing import Protocol

from flask import current_app


class Scanner(Protocol):
    def scan(self, data: bytes) -> bool: ...


class NoScanner:
    def scan(self, data: bytes) -> bool:
        return True


def get_scanner() -> Scanner:
    return current_app.extensions.get("scanner") or NoScanner()
