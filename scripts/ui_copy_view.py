"""Focus the active screen view directly and send Ctrl+A / Ctrl+C."""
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
    client = [c for c in main.children() if c.class_name() == "MDIClient"][0]
    view = None
    for child in client.children():
        try:
            if child.is_visible() and child.window_text()[:1].isdigit():
                for sub in child.children():
                    if sub.class_name() == "AfxFrameOrView42u" and sub.is_visible():
                        view = sub
                        break
        except Exception:
            continue
        if view:
            break
    if view is None:
        raise SystemExit("no active screen view")
    print("view", view.class_name(), view.control_id(), view.window_text())
    view.set_focus()
    time.sleep(0.5)
    if args.select_all:
        view.type_keys("^a")
        time.sleep(0.4)
    view.type_keys("^c")
    time.sleep(1.0)
    print("copied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())