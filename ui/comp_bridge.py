"""nsdclip::comp clipboard bridge.

Copying objects in CX-Designer puts an XML `<elementclip>` payload (padded with
nulls) on the clipboard under the `nsdclip::comp` format. Pasting the same
format inserts those objects into the active screen. This module reads, pads and
publishes that payload.
"""
from __future__ import annotations

import time
from pathlib import Path

import win32clipboard

from .designer import DEFAULT_NSD, Designer, DesignerError

FORMAT = "nsdclip::comp"
DEFAULT_SIZE = 12288


class CompBridge:
    def __init__(self, nsd: str | Path | None = DEFAULT_NSD, timeout: float = 30.0):
        self.designer = Designer(nsd or DEFAULT_NSD, timeout=timeout)
        self.app = self.designer.connect()

    def _active_view(self):
        main = self.designer.main()
        client = [child for child in main.children() if child.class_name() == "MDIClient"][0]
        for child in client.children():
            try:
                if child.is_visible() and child.window_text()[:1].isdigit():
                    for sub in child.children():
                        if sub.class_name() == "AfxFrameOrView42u" and sub.is_visible():
                            return sub
            except Exception:
                continue
        raise DesignerError("no active screen view")

    # -- clipboard -------------------------------------------------------
    @staticmethod
    def format_id() -> int:
        return win32clipboard.RegisterClipboardFormat(FORMAT)

    def read(self) -> bytes:
        fmt = self.format_id()
        win32clipboard.OpenClipboard()
        try:
            if not win32clipboard.IsClipboardFormatAvailable(fmt):
                raise DesignerError("clipboard has no nsdclip::comp")
            data = win32clipboard.GetClipboardData(fmt)
        finally:
            win32clipboard.CloseClipboard()
        if not isinstance(data, bytes):
            data = bytes(data)
        return data

    def write(self, data: bytes) -> None:
        fmt = self.format_id()
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(fmt, data)
        finally:
            win32clipboard.CloseClipboard()

    # -- payload ---------------------------------------------------------
    @staticmethod
    def extract_xml(data: bytes) -> bytes:
        start = data.find(b"<?xml")
        end = data.rfind(b"</elementclip>")
        if start < 0 or end < 0:
            raise DesignerError("nsdclip::comp payload is not elementclip XML")
        return data[start:end + len(b"</elementclip>")]

    @staticmethod
    def pad(xml: bytes, size: int | None = DEFAULT_SIZE) -> bytes:
        if size is None:
            blocks = max(3, (len(xml) + 4096) // 4096)
            size = blocks * 4096
        if len(xml) > size:
            raise DesignerError(f"XML is {len(xml)} bytes, larger than pad size {size}")
        return xml + b"\x00" * (size - len(xml))

    # -- actions ---------------------------------------------------------
    def copy_active(self) -> bytes:
        view = self._active_view()
        view.set_focus()
        time.sleep(0.4)
        view.type_keys("^a")
        time.sleep(0.4)
        view.type_keys("^c")
        time.sleep(1.0)
        return self.extract_xml(self.read())

    def paste_xml(self, xml: str | bytes, size: int | None = None, replace: bool = False) -> int:
        if isinstance(xml, str):
            xml = xml.encode("utf-8")
        data = self.pad(xml, size)
        self.write(data)
        view = self._active_view()
        view.set_focus()
        time.sleep(0.4)
        if replace:
            view.type_keys("^a")
            time.sleep(0.3)
            view.type_keys("{DELETE}")
            time.sleep(0.5)
        view.type_keys("^v")
        time.sleep(2.0)
        return len(xml)