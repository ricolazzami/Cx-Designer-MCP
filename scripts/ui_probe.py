"""Probe the CX-Designer Save As / Open dialogs.

Requires CX-Designer to be running with a project already open.

    python scripts/ui_probe.py --mode saveas
    python scripts/ui_probe.py --mode open
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def combo_items(combo) -> dict:
    info = {"text": combo.window_text()}
    for name in ("item_texts", "texts"):
        try:
            info[name] = list(getattr(combo, name)())
        except Exception as error:
            info[name] = f"error: {error}"
    try:
        info["item_count"] = combo.item_count()
    except Exception as error:
        info["item_count"] = f"error: {error}"
    return info


def dump_dialog(dialog) -> list[dict]:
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
    parser.add_argument("--mode", choices=["saveas", "open", "screen"], default="saveas")
    parser.add_argument("--out", default=None)
    parser.add_argument("--menu-item", default=None)
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    main_window = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    main_window.set_focus()
    time.sleep(0.3)
    main_window.type_keys("%f")
    time.sleep(0.8)
    popup = [w for w in app.windows() if w.class_name() == "#32768"][-1]
    items = list(popup.menu().items())
    if args.mode == "saveas":
        default_item = "Save Project &As..."
    elif args.mode == "screen":
        default_item = "&Open Screen"
    else:
        default_item = "Open Pro&ject..."
    wanted = args.menu_item or default_item
    item = None
    for candidate in items:
        if wanted.replace("&", "").replace("...", "") in candidate.text().replace("&", "").replace("...", ""):
            item = candidate
            break
    if item is None:
        raise SystemExit(f"menu item not found: {wanted}; have {[i.text() for i in items]}")
    item.click_input()
    time.sleep(1.5)
    dialog_title = {"saveas": "Save As", "screen": "Open Screen", "open": "Open"}[args.mode]
    dialogs = [w for w in app.windows() if w.window_text() == dialog_title]
    if not dialogs:
        dialogs = [w for w in app.windows() if dialog_title.lower() in w.window_text().lower()]
    dialog = dialogs[0]
    report = {
        "mode": args.mode,
        "dialog": dialog.window_text(),
        "controls": dump_dialog(dialog),
    }
    for child in dialog.children():
        if child.class_name() == "ComboBox":
            report.setdefault("combos", {})[str(child.control_id())] = combo_items(child)

    # cancel
    for child in dialog.children():
        if child.control_id() == 2:
            child.click()
            break
    time.sleep(0.4)

    out = Path(args.out or f"docs/ui-{args.mode}-dialog.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("dialog",)}, indent=2))
    for cid, info in report.get("combos", {}).items():
        print("combo", cid, info.get("item_count"), info.get("item_texts"))
    print("wrote", out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
