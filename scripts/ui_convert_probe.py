"""Probe Tool > Convert > Version/Model dialogs. Cancels without changing anything."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def dump_children(dialog) -> list[dict]:
    rows = []
    for child in dialog.children():
        try:
            rows.append({
                "class": child.class_name(),
                "id": child.control_id(),
                "text": child.window_text(),
                "visible": child.is_visible(),
                "enabled": child.is_enabled(),
            })
        except Exception as error:
            rows.append({"error": str(error)})
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--choice", choices=["version", "model"], default="version")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    window = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    window.set_focus()
    time.sleep(0.3)
    window.type_keys("%t")
    time.sleep(0.8)
    popup = [w for w in app.windows() if w.class_name() == "#32768"][-1]
    items = list(popup.menu().items())
    convert = [i for i in items if "Convert" in i.text()][0]
    convert.click_input()
    time.sleep(0.8)
    sub_items = convert.sub_menu().items()
    target = [i for i in sub_items if args.choice in i.text().lower()][0]
    print("clicking", target.text())
    target.click_input()
    time.sleep(1.5)

    dialogs = [w for w in app.windows() if w.class_name() == "#32770" and w.is_visible()]
    report = {"choice": args.choice, "dialogs": []}
    for dialog in dialogs:
        report["dialogs"].append({"title": dialog.window_text(), "controls": dump_children(dialog)})

    out = Path(args.out or f"docs/ui-convert-{args.choice}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    for dialog in dialogs:
        print("dialog", dialog.window_text())
        for child in dialog.children():
            if child.class_name() == "ComboBox":
                try:
                    print("  combo", child.control_id(), child.item_texts())
                except Exception:
                    pass
        for child in dialog.children():
            if child.control_id() == 2:
                child.click()
                break
    print("wrote", out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
