"""Try keyboard navigation in the Project Workspace to open a screen."""
from __future__ import annotations

import argparse
import time

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    main = [w for w in app.windows() if w.window_text().startswith("CX-Designer -")][0]
    workspace = None
    for child in main.descendants():
        try:
            if child.is_visible() and child.window_text() == "Project Workspace":
                workspace = child
                break
        except Exception:
            continue
    if workspace is None:
        raise SystemExit("Project Workspace not found")
    print("workspace rect", workspace.rectangle())
    workspace.click_input()
    time.sleep(0.6)
    print("after click", main.window_text())
    for key in ("{HOME}", "{DOWN}", "{DOWN}", "{RIGHT}", "{DOWN}", "{ENTER}"):
        workspace.type_keys(key)
        time.sleep(0.6)
        print(key, main.window_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())