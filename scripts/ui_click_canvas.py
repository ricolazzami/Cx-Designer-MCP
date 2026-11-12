"""Click the screen canvas and report whether the Property List became visible."""
from __future__ import annotations

import argparse
import time

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    main = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    main.set_focus()
    time.sleep(0.3)
    clients = [c for c in main.children() if c.class_name() == "MDIClient"]
    clicked = False
    if clients:
        for child in clients[0].children():
            if child.class_name() == "AfxFrameOrView42u" and child.is_visible():
                child.click_input()
                clicked = True
                break
        if not clicked:
            clients[0].click_input()
        time.sleep(0.8)
    for window in main.descendants():
        try:
            if "Property List" in window.window_text() and window.is_visible():
                print("property list visible:", window.class_name(), window.control_id())
        except Exception:
            continue
    return 0


if __name__ == "__main__":
    raise SystemExit(main())