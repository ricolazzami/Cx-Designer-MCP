"""Open a CX-Designer menu, click one item, and print the visible windows.

    python scripts/ui_action.py --menu file --item "Open Screen"
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"
MNEMONIC = {"file": "%f", "edit": "%e", "find": "%n", "tool": "%t", "help": "%h"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--menu", default="file")
    parser.add_argument("--item", required=True)
    parser.add_argument("--wait", type=float, default=1.5)
    parser.add_argument("--out", default="docs/ui-action.json")
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    window = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    window.set_focus()
    time.sleep(0.3)
    window.type_keys(MNEMONIC.get(args.menu, args.menu))
    time.sleep(0.8)
    popup = [w for w in app.windows() if w.class_name() == "#32768"][-1]
    items = list(popup.menu().items())
    report = {"items": [{"text": i.text(), "enabled": i.is_enabled()} for i in items]}
    wanted = args.item.replace("&", "").replace("...", "").strip().lower()
    match = None
    for item in items:
        if item.text().replace("&", "").replace("...", "").strip().lower() == wanted:
            match = item
            break
    if match is None:
        for item in items:
            if wanted in item.text().replace("&", "").lower():
                match = item
                break
    if match is None:
        print(json.dumps(report, indent=2))
        raise SystemExit(f"item not found: {args.item}")
    report["clicked"] = match.text()
    match.click_input()
    time.sleep(args.wait)
    report["windows"] = [
        {"title": w.window_text(), "class": w.class_name(), "id": w.control_id()}
        for w in app.windows()
        if w.is_visible()
    ]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())