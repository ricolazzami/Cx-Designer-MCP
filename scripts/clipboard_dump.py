"""Dump every clipboard format, including CX-Designer nsdclip::* formats.

Copy a screen or a part in CX-Designer, then run:

    python scripts/clipboard_dump.py

Raw bytes are written under docs/clipboard/<timestamp>/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from typing import Any

import win32clipboard
import win32con


def format_name(fmt: int) -> str:
    try:
        return win32clipboard.GetClipboardFormatName(fmt) or f"fmt_{fmt}"
    except Exception:
        return f"fmt_{fmt}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="docs/clipboard")
    parser.add_argument("--prefix", type=int, default=4096)
    args = parser.parse_args()

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out) / stamp
    out_dir.mkdir(parents=True, exist_ok=True)

    report: dict[str, Any] = {"timestamp": stamp, "formats": []}
    win32clipboard.OpenClipboard()
    try:
        fmt = 0
        while True:
            fmt = win32clipboard.EnumClipboardFormats(fmt)
            if not fmt:
                break
            name = format_name(fmt)
            entry: dict[str, Any] = {"format": fmt, "name": name}
            try:
                data = win32clipboard.GetClipboardData(fmt)
                if isinstance(data, str):
                    entry["kind"] = "text"
                    entry["text"] = data[:2000]
                    raw = data.encode("utf-16le", "surrogatepass")
                elif isinstance(data, bytes):
                    entry["kind"] = "bytes"
                    raw = data
                else:
                    entry["kind"] = type(data).__name__
                    raw = str(data).encode("utf-8", "replace")
                entry["size"] = len(raw)
                entry["hex_prefix"] = raw[:args.prefix].hex(" ")
                safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in name)
                raw_path = out_dir / f"format_{fmt:04d}_{safe}.bin"
                raw_path.write_bytes(raw)
                entry["raw"] = str(raw_path)
            except Exception as error:
                entry["error"] = str(error)
            report["formats"].append(entry)
    finally:
        win32clipboard.CloseClipboard()

    report_path = out_dir / "formats.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for entry in report["formats"]:
        print(f"{entry['format']:>5}  {entry['name']:<40} {entry.get('size', entry.get('error', ''))}")
    print("wrote", report_path.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
