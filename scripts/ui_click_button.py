"""Click a visible child control of the CX-Designer main window by its text."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--text", required=True)
    parser.add_argument("--index", type=int, default=0)
    parser.add_argument("--wait", type=float, default=1.5)
    parser.add_argument("--out", default="docs/ui-click.json")
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    main = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    main.set_focus()
    time.sleep(0.3)
    matches = []
    for child in main.descendants():
        try:
            if child.is_visible() and args.text.lower() in child.window_text().lower():
                matches.append(child)
        except Exception:
            continue
    report = {"text": args.text, "matches": [{"class": c.class_name(), "id": c.control_id(), "title": c.window_text()} for c in matches]}
    if not matches:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        raise SystemExit("no visible match")
    matches[min(args.index, len(matches) - 1)].click_input()
    time.sleep(args.wait)
    report["windows"] = [
        {"title": w.window_text(), "class": w.class_name(), "id": w.control_id()}
        for w in app.windows() if w.is_visible()
    ]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())