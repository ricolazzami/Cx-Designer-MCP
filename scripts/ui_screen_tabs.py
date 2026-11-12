"""Dump every tab and field of the Screen/Sheet Properties dialog."""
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
    parser.add_argument("--out", default="docs/ui-screen-tabs.json")
    parser.add_argument("--cancel", action="store_true")
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    dialogs = [w for w in app.windows() if w.window_text().startswith("Screen/Sheet Properties")]
    if not dialogs:
        raise SystemExit("Screen/Sheet Properties dialog not open")
    dialog = dialogs[0]
    tab = [c for c in dialog.descendants() if c.class_name() == "SysTabControl32"][0]
    texts = list(tab.texts())
    report = {"tabs": texts, "fields": {}}
    for index, title in enumerate(texts):
        tab.select(index)
        time.sleep(0.5)
        fields = []
        for child in dialog.descendants():
            try:
                row = {"class": child.class_name(), "id": child.control_id(), "text": child.window_text()}
                if child.class_name() == "ComboBox":
                    try:
                        row["items"] = list(child.item_texts())
                    except Exception:
                        pass
                fields.append(row)
            except Exception:
                continue
        report["fields"][title] = fields
        print("=" * 60)
        print("tab", index, title)
        for row in fields:
            if row["text"] or row["class"] in ("Edit", "ComboBox", "Button", "SysTabControl32"):
                print("  ", row["class"], row["id"], repr(row["text"]), row.get("items", ""))

    if args.cancel:
        for child in dialog.children():
            if child.control_id() == 2:
                child.click()
                break
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())