"""Experimental clipboard bridge for CX-Designer custom formats (nsdclip::*).

The exact byte header of the nsdclip formats is not documented and is captured
by scripts/clipboard_dump.py. This module can at least publish raw bytes under a
registered format name so the shape can be tested.
"""
from __future__ import annotations

from pathlib import Path

import win32clipboard
import win32con


def set_nsdclip(data: bytes, format_name: str = "nsdclip::nsdtemplate") -> None:
    handle = win32clipboard.RegisterClipboardFormat(format_name)
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(handle, data)
    finally:
        win32clipboard.CloseClipboard()


def set_nsdclip_file(path: str | Path, format_name: str = "nsdclip::nsdtemplate") -> None:
    set_nsdclip(Path(path).read_bytes(), format_name)
