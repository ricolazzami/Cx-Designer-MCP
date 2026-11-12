"""Right-click the active screen canvas and dump the context menu."""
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
    parser.add_argument("--out", default="docs/ui-context-menu.json")
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    main = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    main.set_focus()
    time.sleep(0.3)
    client = [c for c in main.children() if c.class_name() == "MDIClient"][0]
    target = None
    for child in client.children():
        if child.class_name() == "AfxFrameOrView42u" and child.is_visible():
            target = child
            break
    if target is None:
        raise SystemExit("no visible canvas")
    target.click_input(button="right")
    time.sleep(1.0)

    report = {"items": [], "windows": []}
    for window in app.windows():
        if not window.is_visible():
            continue
        report["windows"].append({"title": window.window_text(), "class": window.class_name()})
        if window.class_name() == "#32768":
            try:
                report["items"] = [{"text": i.text(), "enabled": i.is_enabled()} for i in window.menu().items()]
            except Exception as error:
                report["menu_error"] = str(error)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for item in report["items"]:
        print(("  " if not item["enabled"] else "* ") + item["text"])
    print("windows:", report["windows"])
    print("wrote", out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())