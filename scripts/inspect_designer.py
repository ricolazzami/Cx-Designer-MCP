"""Launch CX-Designer on a copy of a sample project and dump its windows.

This is a P0 discovery helper. It does not save anything into the project.
Run with --keep to leave the application open for manual inspection.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from pywinauto import Application

DEFAULT_NSD = Path(r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe")
DEFAULT_SAMPLE = Path(r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\Manual\SampleProjectData\Tutorial_A.IPP")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=str(DEFAULT_NSD))
    parser.add_argument("--sample", default=str(DEFAULT_SAMPLE))
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--wait", type=int, default=20)
    args = parser.parse_args()

    nsd = Path(args.nsd)
    sample = Path(args.sample)
    if not nsd.exists() or not sample.exists():
        raise SystemExit("nsd.exe or sample project not found")

    tmp = Path(tempfile.mkdtemp(prefix="cxhmi-ui-"))
    work = tmp / sample.parent.name
    shutil.copytree(sample.parent, work)
    ipp = work / sample.name

    print("launching", nsd, ipp)
    proc = subprocess.Popen([str(nsd), str(ipp)], cwd=str(work))
    try:
        app = Application(backend="win32").connect(path=str(nsd), timeout=args.wait)
        deadline = time.time() + args.wait
        while time.time() < deadline:
            windows = app.windows()
            if windows:
                break
            time.sleep(1)
        print("process", proc.pid, "windows", len(windows))
        for index, window in enumerate(windows):
            try:
                print(f"[{index}] title={window.window_text()!r} class={window.class_name()!r} "
                      f"id={window.control_id()} visible={window.is_visible()}")
            except Exception as error:
                print(f"[{index}] error {error}")
        if proc.poll() is not None:
            print("process exited", proc.returncode)
        if args.keep:
            print("kept open; close CX-Designer manually")
            return 0
    finally:
        if not args.keep:
            try:
                proc.terminate()
                proc.wait(timeout=10)
            except Exception:
                proc.kill()
            shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
