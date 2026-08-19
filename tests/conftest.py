"""Shared helpers: the recorded samba-tool output every parser test reads."""

from __future__ import annotations

from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"


# Reads one recorded command output out of the fixtures directory.
def fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")
