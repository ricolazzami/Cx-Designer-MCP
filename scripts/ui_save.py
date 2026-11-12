"""Save the open CX-Designer project with Ctrl+S and report visible dialogs."""
from __future__ import annotations

import argparse
import time

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--wait", type=float, default=4.0)
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    main = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    main.set_focus()
    time.sleep(0.4)
    main.type_keys("^s")
    time.sleep(args.wait)
    print("visible:", [(w.window_text(), w.class_name()) for w in app.windows() if w.is_visible()])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())