"""Drive File > Export CSV File and report the dialogs.

This is a discovery helper; it stops after the folder-selection dialog appears so
the caller can decide where to export.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def click_id(dialog, control_id: int) -> bool:
    for child in dialog.children():
        if child.control_id() == control_id:
            child.click()
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--out", default="docs/ui-export-step.json")
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    dialogs = [w for w in app.windows() if w.window_text() == "Export target selection"]
    if dialogs:
        target = dialogs[0]
    else:
        main = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
        main.set_focus()
        main.type_keys("%f")
        time.sleep(0.8)
        popup = [w for w in app.windows() if w.class_name() == "#32768"][-1]
        item = [i for i in popup.menu().items() if "Export CSV" in i.text()][0]
        item.click_input()
        time.sleep(1.2)
        target = [w for w in app.windows() if w.window_text() == "Export target selection"][0]

    click_id(target, 1767)  # Export all csv files
    time.sleep(0.3)
    click_id(target, 1)     # OK
    time.sleep(1.5)

    report = {"windows": []}
    for window in app.windows():
        if not window.is_visible():
            continue
        entry = {"title": window.window_text(), "class": window.class_name(), "controls": []}
        for child in window.children():
            try:
                entry["controls"].append({
                    "class": child.class_name(),
                    "id": child.control_id(),
                    "text": child.window_text(),
                })
            except Exception:
                continue
        report["windows"].append(entry)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for window in report["windows"]:
        print(window["title"], window["class"])
        for control in window["controls"]:
            if control["text"] or control["class"] in ("Edit", "ComboBox"):
                print("  ", control["class"], control["id"], repr(control["text"]))
    print("wrote", out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())