"""Focus the CX-Designer screen editor and copy the current selection (Ctrl+A, Ctrl+C)."""
from __future__ import annotations

import argparse
import time

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--select-all", action="store_true", default=True)
    parser.add_argument("--no-select-all", dest="select_all", action="store_false")
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    main = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    main.set_focus()
    time.sleep(0.4)
    clients = [c for c in main.children() if c.class_name() == "MDIClient"]
    clicked = False
    if clients:
        for child in clients[0].children():
            try:
                if child.is_visible() and child.window_text()[:1].isdigit():
                    for view in child.children():
                        if view.class_name() == "AfxFrameOrView42u" and view.is_visible():
                            view.click_input()
                            clicked = True
                            break
            except Exception:
                continue
            if clicked:
                break
        if not clicked:
            clients[0].click_input()
        time.sleep(0.4)
    if args.select_all:
        main.type_keys("^a")
        time.sleep(0.4)
    main.type_keys("^c")
    time.sleep(0.8)
    print("copied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())