"""Click OK on the CSV export folder dialog and report new CSV files."""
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
    parser.add_argument("--scan", default=str(Path.home()))
    args = parser.parse_args()

    started = time.time()
    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    dialogs = [w for w in app.windows() if w.window_text() == "Browse For Folder"]
    if not dialogs:
        raise SystemExit("dialog not open")
    dialog = dialogs[0]
    for child in dialog.children():
        if child.control_id() == 1:
            win32gui.SendMessage(child.handle, win32con.BM_CLICK, 0, 0)
            break
    time.sleep(6.0)

    print("visible:", [(w.window_text(), w.class_name()) for w in app.windows() if w.is_visible()])
    scan = Path(args.scan)
    recent = []
    for path in scan.glob("*.csv"):
        if path.stat().st_mtime >= started - 5:
            recent.append((path.name, path.stat().st_size, path))
    print("recent csv:", recent)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())