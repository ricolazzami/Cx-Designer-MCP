"""Dump items of one or more CX-Designer top-level menus."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"
KEYS = {"file": "%f", "edit": "%e", "find": "%n", "tool": "%t", "help": "%h"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--menu", default="edit")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    window = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    window.set_focus()
    time.sleep(0.3)
    window.type_keys(KEYS.get(args.menu, args.menu))
    time.sleep(0.8)
    popup = [w for w in app.windows() if w.class_name() == "#32768"][-1]
    items = [{"text": i.text(), "enabled": i.is_enabled()} for i in popup.menu().items()]
    window.type_keys("{ESC}")
    report = {"menu": args.menu, "items": items}
    out = Path(args.out or f"docs/ui-menu-{args.menu}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for item in items:
        print(("  " if not item["enabled"] else "* ") + item["text"])
    print("wrote", out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())