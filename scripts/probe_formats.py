"""Read-only format probe for CX-Designer projects.

Usage:
    python scripts/probe_formats.py [--root PATH ...] [--out docs/probe-report.json]

The probe never writes into a project folder. It only reads files and writes
the JSON report plus a short console summary.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import re
import struct
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

IPW_MAGIC = bytes.fromhex("44092708")
IPP_MAGIC = bytes.fromhex("43092708")


def entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = collections.Counter(data)
    size = len(data)
    return -sum((n / size) * math.log2(n / size) for n in counts.values())


def utf16_strings(data: bytes, min_chars: int = 3) -> list[dict[str, Any]]:
    pattern = rb"(?:[\x20-\x7e]\x00){%d,}" % max(1, min_chars)
    out = []
    for match in re.finditer(pattern, data):
        try:
            text = match.group().decode("utf-16le")
        except UnicodeDecodeError:
            continue
        out.append({"offset": match.start(), "text": text})
    return out


def ascii_strings(data: bytes, min_chars: int = 5) -> list[dict[str, Any]]:
    pattern = rb"[\x20-\x7e]{%d,}" % max(1, min_chars)
    return [{"offset": m.start(), "text": m.group().decode("latin-1")} for m in re.finditer(pattern, data)]


def u16(data: bytes, offset: int) -> int | None:
    if offset + 2 > len(data):
        return None
    return struct.unpack_from("<H", data, offset)[0]


def u32(data: bytes, offset: int) -> int | None:
    if offset + 4 > len(data):
        return None
    return struct.unpack_from("<I", data, offset)[0]


def tail_hex(data: bytes, size: int = 48) -> str:
    return data[-size:].hex(" ")


def ipw_report(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    geometry = []
    for marker in (b"$$ILC_RECT", b"$$ILC_TABLE", b"$$ILC_FRAME"):
        for match in re.finditer(re.escape(marker.decode().encode("utf-16le")), data):
            off = match.start()
            pre = data[max(0, off - 24):off]
            pairs = []
            for pos in range(0, min(8, len(pre)), 2):
                pairs.append(struct.unpack_from("<H", pre, pos)[0])
            geometry.append({
                "marker": marker.decode(),
                "offset": off,
                "bytes_before_24": pre.hex(" "),
                "first_4_u16": pairs,
            })
    return {
        "file": str(path),
        "size": len(data),
        "entropy": round(entropy(data), 3),
        "magic": data[:4].hex(" "),
        "magic_ok": data[:4] == IPW_MAGIC,
        "version": data[4:6].hex(" "),
        "header_u16": {
            "0x06": u16(data, 0x06),
            "0x0a_width": u16(data, 0x0a),
            "0x0c_height": u16(data, 0x0c),
            "0x0e_type": u16(data, 0x0e),
            "0x10": u16(data, 0x10),
            "0x12": u16(data, 0x12),
        },
        "header_u32": {
            "0x06": u32(data, 0x06),
            "0x0a": u32(data, 0x0a),
            "0x0e": u32(data, 0x0e),
            "0x12": u32(data, 0x12),
            "0x16": u32(data, 0x16),
            "0x1a": u32(data, 0x1a),
            "0x1e": u32(data, 0x1e),
            "0x22": u32(data, 0x22),
        },
        "header_84_hex": data[:0x54].hex(" "),
        "strings": utf16_strings(data)[:80],
        "ascii": ascii_strings(data)[:40],
        "geometry": geometry[:40],
        "tail": tail_hex(data),
        "has_zip": b"PK\x03\x04" in data,
        "has_zlib": b"\x78\x9c" in data or b"\x78\xda" in data,
    }


def ipp_report(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    return {
        "file": str(path),
        "size": len(data),
        "magic": data[:4].hex(" "),
        "magic_ok": data[:4] == IPP_MAGIC,
        "version": data[4:6].hex(" "),
        "u32_0x06": u32(data, 0x06),
        "header_64_hex": data[:0x40].hex(" "),
        "strings": utf16_strings(data)[:120],
        "tail": tail_hex(data),
        "has_zip": b"PK\x03\x04" in data,
    }


def zip_report(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    result: dict[str, Any] = {
        "file": str(path),
        "size": len(data),
        "is_zip": data[:4] == b"PK\x03\x04",
        "entries": [],
    }
    if not result["is_zip"]:
        result["header_64_hex"] = data[:0x40].hex(" ")
        result["strings"] = utf16_strings(data)[:40]
        return result
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            entry = {"name": info.filename, "size": info.file_size}
            if info.filename.lower().endswith((".xml", ".screen")):
                try:
                    root = ET.fromstring(archive.read(info))
                    entry["xml_root"] = root.tag
                    entry["xml_attrib"] = dict(root.attrib)
                    entry["xml_children"] = len(list(root))
                except ET.ParseError as error:
                    entry["xml_error"] = str(error)
            result["entries"].append(entry)
    return result


def text_or_zip_report(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    report: dict[str, Any] = {
        "file": str(path),
        "size": len(data),
        "is_zip": data[:4] == b"PK\x03\x04",
        "head_hex": data[:0x40].hex(" "),
    }
    if report["is_zip"]:
        return zip_report(path)
    if data.lstrip().startswith(b"<?xml") or data.lstrip().startswith(b"<"):
        report["kind"] = "xml"
        try:
            root = ET.fromstring(data)
            report["xml_root"] = root.tag
            report["xml_attrib"] = dict(root.attrib)
            report["xml_children"] = len(list(root))
        except ET.ParseError as error:
            report["xml_error"] = str(error)
        return report
    if b"<" in data[:4096] and b">" in data[:4096]:
        report["kind"] = "maybe-xml"
    else:
        report["kind"] = "binary"
    report["strings"] = utf16_strings(data)[:40]
    return report


def collect(root: Path, limit_per_kind: int) -> dict[str, list[dict[str, Any]]]:
    report: dict[str, list[dict[str, Any]]] = {"ipw": [], "ipp": [], "nsz": [], "xnp": [], "xnb": []}
    seen: collections.Counter[str] = collections.Counter()
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        suffix = path.suffix.lower()
        kind = suffix.lstrip(".")
        if kind not in report:
            continue
        if seen[kind] >= limit_per_kind:
            continue
        seen[kind] += 1
        try:
            if kind == "ipw":
                report[kind].append(ipw_report(path))
            elif kind == "ipp":
                report[kind].append(ipp_report(path))
            elif kind == "nsz":
                report[kind].append(zip_report(path))
            else:
                report[kind].append(text_or_zip_report(path))
        except OSError as error:
            report[kind].append({"file": str(path), "error": str(error)})
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--root",
        action="append",
        default=[
            r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\Manual\SampleProjectData",
            r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\Screen Data",
            r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\Palette\Template",
        ],
    )
    parser.add_argument("--out", default="docs/probe-report.json")
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()

    output: dict[str, Any] = {"roots": [], "files": {}}
    for raw in args.root:
        root = Path(raw)
        if not root.exists():
            output["roots"].append({"root": str(root), "error": "not found"})
            continue
        output["roots"].append(str(root))
        output["files"].update(collect(root, args.limit))

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")

    for kind, rows in output["files"].items():
        print(f"{kind}: {len(rows)} file(s)")
        for row in rows[:3]:
            print("  ", Path(row.get("file", "?")).name, row.get("size"), row.get("magic", row.get("is_zip")))
    print("wrote", out_path.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
