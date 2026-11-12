"""Dump the children and combo items of an open dialog, optionally cancel it."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--title", required=True)
    parser.add_argument("--cancel", action="store_true")
    parser.add_argument("--out", default="docs/ui-dialog.json")
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    dialogs = [w for w in app.windows() if args.title.lower() in w.window_text().lower() and w.is_visible()]
    dialogs.sort(key=lambda w: (w.window_text().lower() != args.title.lower(), w.class_name() != "#32770"))
    if not dialogs:
        raise SystemExit(f"dialog not found: {args.title}")
    dialog = dialogs[0]
    report = {"dialog": dialog.window_text(), "controls": []}
    for child in dialog.descendants():
        try:
            entry = {
                "class": child.class_name(),
                "id": child.control_id(),
                "text": child.window_text(),
                "visible": child.is_visible(),
                "enabled": child.is_enabled(),
            }
            if child.class_name() == "ComboBox":
                try:
                    entry["items"] = list(child.item_texts())
                except Exception as error:
                    entry["items_error"] = str(error)
            report["controls"].append(entry)
        except Exception:
            continue
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for control in report["controls"]:
        if control.get("items"):
            print("combo", control["id"], control.get("text"), control["items"])
    if args.cancel:
        for child in dialog.children():
            if child.control_id() == 2:
                child.click()
                break
    print("wrote", out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())