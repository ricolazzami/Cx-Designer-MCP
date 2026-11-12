"""Click a button (by control id) on a visible dialog."""
from __future__ import annotations

import argparse
import time

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--title", required=True)
    parser.add_argument("--id", type=int, required=True)
    parser.add_argument("--wait", type=float, default=1.5)
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    dialogs = [w for w in app.windows() if args.title.lower() in w.window_text().lower() and w.is_visible()]
    if not dialogs:
        raise SystemExit(f"dialog not found: {args.title}")
    dialog = dialogs[0]
    for child in dialog.children():
        if child.control_id() == args.id:
            child.click_input()
            break
    time.sleep(args.wait)
    print("visible:", [(w.window_text(), w.class_name()) for w in app.windows() if w.is_visible()])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())