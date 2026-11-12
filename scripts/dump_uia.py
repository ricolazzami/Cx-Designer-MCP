"""Dump UIA elements of CX-Designer, looking for screen/tree items."""
from __future__ import annotations

import argparse

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--limit", type=int, default=300)
    args = parser.parse_args()

    app = Application(backend="uia").connect(path=args.nsd, timeout=20)
    window = app.window(title_re="CX-Designer.*")
    print("window:", window.window_text())
    count = 0
    for element in window.descendants():
        try:
            name = element.window_text()
            control_type = element.element_info.control_type
            class_name = element.element_info.class_name
        except Exception:
            continue
        if name or control_type in ("Tree", "TreeItem", "List", "ListItem", "Tab", "TabItem"):
            print(f"{control_type:<12} {class_name:<20} {name!r}")
            count += 1
            if count >= args.limit:
                break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())