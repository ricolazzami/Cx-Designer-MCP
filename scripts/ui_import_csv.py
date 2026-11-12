"""Import all CSV files into the open CX-Designer project via the GUI."""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import win32con
import win32gui
from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def click_id(dialog, control_id: int) -> bool:
    for child in dialog.children():
        if child.control_id() == control_id:
            child.click()
            return True
    return False


def send_click(dialog, control_id: int) -> bool:
    for child in dialog.children():
        if child.control_id() == control_id:
            win32gui.SendMessage(child.handle, win32con.BM_CLICK, 0, 0)
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--folder", required=True)
    args = parser.parse_args()

    folder = Path(args.folder).resolve()
    if not folder.is_dir():
        raise SystemExit(f"folder not found: {folder}")

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    main_window = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    main_window.set_focus()
    time.sleep(0.3)
    main_window.type_keys("%f")
    time.sleep(0.8)
    popup = [w for w in app.windows() if w.class_name() == "#32768"][-1]
    item = [i for i in popup.menu().items() if "Import CSV" in i.text()][0]
    item.click_input()
    time.sleep(1.2)

    target = [w for w in app.windows() if w.window_text() == "Import target selection"][0]
    click_id(target, 1767)  # Import all csv files
    time.sleep(0.3)
    click_id(target, 1)     # OK
    time.sleep(1.5)

    browse = [w for w in app.windows() if w.window_text() == "Browse For Folder"]
    if browse:
        dialog = browse[0]
        edits = [c for c in dialog.children() if c.class_name() == "Edit"]
        if edits:
            win32gui.SendMessage(edits[0].handle, win32con.WM_SETTEXT, 0, str(folder))
        time.sleep(0.4)
        send_click(dialog, 1)
        time.sleep(5.0)

    print("visible:", [(w.window_text(), w.class_name()) for w in app.windows() if w.is_visible()])
    for window in app.windows():
        if window.window_text() == "CX-Designer" and window.class_name() == "#32770":
            for child in window.children():
                if child.control_id() in (1, 2):
                    win32gui.SendMessage(child.handle, win32con.BM_CLICK, 0, 0)
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())