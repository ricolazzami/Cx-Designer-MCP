"""Probe nsd.exe /convert and /set on a temporary project copy.

Default is a dry run. Pass --run to actually start the executable. Every
attempt runs on a fresh copy and every new or changed file is reported.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

DEFAULT_NSD = Path(r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe")
DEFAULT_SAMPLE = Path(r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\Manual\SampleProjectData\Tutorial_A.IPP")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def snapshot(root: Path) -> dict[str, dict[str, Any]]:
    return {
        str(path.relative_to(root)): {"size": path.stat().st_size, "sha256": digest(path)}
        for path in root.rglob("*")
        if path.is_file()
    }


def run_attempt(label: str, argv: list[str], workdir: Path, timeout: int) -> dict[str, Any]:
    before = snapshot(workdir)
    started = time.time()
    try:
        proc = subprocess.run(
            argv,
            cwd=workdir,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
        code: int | None = proc.returncode
        stdout, stderr = proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as error:
        code = None
        stdout = (error.stdout or b"").decode("utf-8", "replace") if isinstance(error.stdout, bytes) else (error.stdout or "")
        stderr = (error.stderr or b"").decode("utf-8", "replace") if isinstance(error.stderr, bytes) else (error.stderr or "")
    after = snapshot(workdir)
    created = sorted(set(after) - set(before))
    changed = sorted(k for k in set(after) & set(before) if after[k]["sha256"] != before[k]["sha256"])
    return {
        "label": label,
        "argv": argv,
        "returncode": code,
        "seconds": round(time.time() - started, 2),
        "stdout": stdout[-4000:],
        "stderr": stderr[-4000:],
        "created": created,
        "changed": changed,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=str(DEFAULT_NSD))
    parser.add_argument("--sample", default=str(DEFAULT_SAMPLE))
    parser.add_argument("--out", default="docs/convert-report.json")
    parser.add_argument("--timeout", type=int, default=60)
    parser.add_argument("--run", action="store_true", help="actually execute nsd.exe")
    args = parser.parse_args()

    nsd = Path(args.nsd)
    sample = Path(args.sample)
    if not nsd.exists():
        raise SystemExit(f"nsd.exe not found: {nsd}")
    if not sample.exists():
        raise SystemExit(f"sample project not found: {sample}")

    attempts: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="cxhmi-convert-") as tmp:
        work = Path(tmp) / "project"
        work.mkdir()
        for item in sample.parent.iterdir():
            if item.name == sample.name or item.is_file():
                target = work / item.name
                if item.is_dir():
                    shutil.copytree(item, target)
                else:
                    shutil.copy2(item, target)
        ipp = work / sample.name
        plans = [
            ("convert-one-arg", [str(nsd), "/convert", str(ipp)]),
            ("convert-two-arg", [str(nsd), "/convert", str(ipp), str(work / "converted.xnp")]),
            ("convert-out-flag", [str(nsd), "/convert", str(ipp), "/out", str(work / "converted.xnp")]),
            ("set-then-convert", [str(nsd), "/set", "ProjName=Probe", "/convert", str(ipp)]),
        ]
        for label, argv in plans:
            if args.run:
                attempts.append(run_attempt(label, argv, work, args.timeout))
            else:
                attempts.append({"label": label, "argv": argv, "dry_run": True})

    report = {"nsd": str(nsd), "sample": str(sample), "run": args.run, "attempts": attempts}
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for attempt in attempts:
        print(attempt["label"], attempt.get("returncode", "dry-run"), attempt.get("created", ""))
    print("wrote", out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
