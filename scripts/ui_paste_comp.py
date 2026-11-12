"""Publish nsdclip::comp and paste it into the active CX-Designer screen."""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import win32clipboard
from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"
FORMAT = "nsdclip::comp"


def set_clipboard(data: bytes) -> None:
    fmt = win32clipboard.RegisterClipboardFormat(FORMAT)
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardData(fmt, data)
    finally:
        win32clipboard.CloseClipboard()


def active_view(app):
    main = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    client = [c for c in main.children() if c.class_name() == "MDIClient"][0]
    for child in client.children():
        try:
            if child.is_visible() and child.window_text()[:1].isdigit():
                for sub in child.children():
                    if sub.class_name() == "AfxFrameOrView42u" and sub.is_visible():
                        return sub
        except Exception:
            continue
    raise SystemExit("no active screen view")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bin", default=None, help="raw nsdclip::comp dump")
    parser.add_argument("--xml", default=None, help="XML to pad and publish")
    parser.add_argument("--size", type=int, default=12288)
    args = parser.parse_args()

    if args.xml:
        xml = Path(args.xml).read_bytes()
        if len(xml) > args.size:
            raise SystemExit(f"XML too large: {len(xml)} > {args.size}")
        data = xml + b"\x00" * (args.size - len(xml))
    elif args.bin:
        data = Path(args.bin).read_bytes()
    else:
        raise SystemExit("provide --bin or --xml")

    set_clipboard(data)
    print("clipboard set:", FORMAT, len(data))
    app = Application(backend="win32").connect(path=DEFAULT_NSD, timeout=15)
    view = active_view(app)
    view.set_focus()
    time.sleep(0.4)
    view.type_keys("^v")
    time.sleep(2.0)
    print("pasted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())