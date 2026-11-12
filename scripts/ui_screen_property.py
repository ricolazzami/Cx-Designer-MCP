"""Open Screen/Sheet Property from the canvas context menu and dump the dialog."""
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
    parser.add_argument("--out", default="docs/ui-screen-property.json")
    parser.add_argument("--cancel", action="store_true")
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    main = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    main.set_focus()
    time.sleep(0.3)
    client = [c for c in main.children() if c.class_name() == "MDIClient"][0]
    canvas = None
    for child in client.children():
        if child.class_name() == "AfxFrameOrView42u" and child.is_visible():
            canvas = child
            break
    if canvas is None:
        raise SystemExit("no visible canvas")
    canvas.click_input(button="right")
    time.sleep(0.8)
    popup = [w for w in app.windows() if w.class_name() == "#32768"][-1]
    item = [i for i in popup.menu().items() if "Screen/Sheet Property" in i.text()][0]
    item.click_input()
    time.sleep(1.5)

    dialogs = [w for w in app.windows() if w.class_name() == "#32770" and w.is_visible()]
    report = {"dialogs": []}
    for dialog in dialogs:
        entry = {"title": dialog.window_text(), "controls": []}
        for child in dialog.descendants():
            try:
                row = {"class": child.class_name(), "id": child.control_id(), "text": child.window_text()}
                if child.class_name() == "ComboBox":
                    try:
                        row["items"] = list(child.item_texts())
                    except Exception:
                        pass
                entry["controls"].append(row)
            except Exception:
                continue
        report["dialogs"].append(entry)
        if args.cancel:
            for child in dialog.children():
                if child.control_id() == 2:
                    child.click()
                    break
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for dialog in report["dialogs"]:
        print("dialog", dialog["title"])
        for control in dialog["controls"]:
            if control["text"] or control["class"] in ("Edit", "ComboBox", "Button"):
                print("  ", control["class"], control["id"], repr(control["text"]), control.get("items", ""))
    print("wrote", out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())