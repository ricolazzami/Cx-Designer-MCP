"""Finish the Excel-style "Browse For Folder" dialog for CSV export."""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import win32con
import win32gui
from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--folder", required=True)
    args = parser.parse_args()

    folder = Path(args.folder).resolve()
    folder.mkdir(parents=True, exist_ok=True)

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    dialogs = [w for w in app.windows() if w.window_text() == "Browse For Folder"]
    if not dialogs:
        raise SystemExit("Browse For Folder dialog not open")
    dialog = dialogs[0]
    edits = [c for c in dialog.children() if c.class_name() == "Edit"]
    if not edits:
        raise SystemExit("folder edit not found")
    edit_handle = edits[0].handle
    win32gui.SendMessage(edit_handle, win32con.WM_SETTEXT, 0, str(folder))
    time.sleep(0.5)
    for child in dialog.children():
        if child.control_id() == 1:
            win32gui.SendMessage(child.handle, win32con.BM_CLICK, 0, 0)
            break
    time.sleep(5.0)

    print("visible windows:", [(w.window_text(), w.class_name()) for w in app.windows() if w.is_visible()])
    print("export dir:", folder)
    if folder.exists():
        for item in sorted(folder.iterdir()):
            print(" ", item.name, item.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())