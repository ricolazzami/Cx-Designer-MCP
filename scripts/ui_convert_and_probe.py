"""Convert the open project to a newer system version and re-check Save As types.

Operates on whatever project is currently open in CX-Designer, so always run it
on a disposable copy.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def dialogs(app, cls="#32770"):
    return [w for w in app.windows() if w.class_name() == cls and w.is_visible()]


def click_id(dialog, control_id):
    for child in dialog.children():
        if child.control_id() == control_id:
            child.click()
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--version", default="System Ver8.9")
    parser.add_argument("--out", default="docs/ui-convert-and-saveas.json")
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    window = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    report: dict = {"window": window.window_text(), "steps": []}

    # Tool > Convert > Version
    window.set_focus()
    time.sleep(0.3)
    window.type_keys("%t")
    time.sleep(0.8)
    popup = [w for w in app.windows() if w.class_name() == "#32768"][-1]
    convert = [i for i in list(popup.menu().items()) if "Convert" in i.text()][0]
    convert.click_input()
    time.sleep(0.8)
    version_item = [i for i in convert.sub_menu().items() if "version" in i.text().lower()][0]
    version_item.click_input()
    time.sleep(1.2)

    cv = [w for w in dialogs(app) if w.window_text() == "Convert Version"][0]
    combo = [c for c in cv.children() if c.class_name() == "ComboBox"][0]
    combo.select(args.version)
    report["steps"].append({"select": args.version, "now": combo.window_text()})
    click_id(cv, 1)
    time.sleep(1.0)

    # close confirmation/warning dialogs until Convert Version is gone
    deadline = time.time() + 90
    while time.time() < deadline:
        remaining = [w for w in dialogs(app) if w.window_text() == "Convert Version"]
        if not remaining:
            break
        for dlg in dialogs(app):
            if dlg.window_text() == "Convert Version":
                continue
            report["steps"].append({"dismiss": dlg.window_text()})
            tid = 6 if click_id(dlg, 6) else click_id(dlg, 1)
            if not tid:
                click_id(dlg, 2)
        time.sleep(1.0)
    report["steps"].append({"convert_done": not [w for w in dialogs(app) if w.window_text() == "Convert Version"]})
    time.sleep(2.0)

    # re-check Save As types
    try:
        window = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
        window.set_focus()
        window.type_keys("%f")
        time.sleep(0.8)
        popup = [w for w in app.windows() if w.class_name() == "#32768"][-1]
        saveas = [i for i in list(popup.menu().items()) if "Save Project" in i.text()][0]
        saveas.click_input()
        time.sleep(1.5)
        sa = [w for w in dialogs(app) if w.window_text() == "Save As"][0]
        type_combo = [c for c in sa.children() if c.class_name() == "ComboBox" and c.control_id() == 1136]
        report["saveas_types"] = list(type_combo[0].item_texts()) if type_combo else []
        click_id(sa, 2)
    except Exception as error:
        report["saveas_error"] = str(error)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2)[:4000])
    print("wrote", out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
