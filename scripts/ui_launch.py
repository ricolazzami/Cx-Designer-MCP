"""Launch CX-Designer on a project and wait until it is open.

    python scripts/ui_launch.py --project C:\\path\\Project.IPP
"""
from __future__ import annotations

import argparse
import subprocess
import time
from pathlib import Path

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--project", required=True)
    parser.add_argument("--timeout", type=float, default=90)
    args = parser.parse_args()

    project = Path(args.project)
    if not project.exists():
        raise SystemExit(f"project not found: {project}")

    proc = subprocess.Popen([args.nsd, str(project)], cwd=str(project.parent))
    app = Application(backend="win32").connect(path=args.nsd, timeout=args.timeout)
    deadline = time.time() + args.timeout
    title = None
    while time.time() < deadline:
        for window in app.windows():
            if window.window_text().startswith("CX-Designer -"):
                title = window.window_text()
                break
        if title:
            break
        time.sleep(1.0)
    if not title:
        proc.kill()
        raise SystemExit("project window did not appear")
    print(f"pid={proc.pid} title={title!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
