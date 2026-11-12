"""Inspect an nsdclip::comp clipboard dump (XML + padding)."""
from __future__ import annotations

import argparse
from pathlib import Path
from xml.etree import ElementTree as ET


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="docs/clipboard")
    parser.add_argument("--out", default="docs/comp-clip.xml")
    args = parser.parse_args()

    candidates = sorted(Path(args.root).glob("*/format_*_nsdclip__comp.bin"))
    if not candidates:
        raise SystemExit("no nsdclip::comp dump found")
    source = candidates[-1]
    data = source.read_bytes()
    start = data.find(b"<?xml")
    end = data.rfind(b"</elementclip>")
    if start < 0 or end < 0:
        raise SystemExit("XML markers not found")
    end += len(b"</elementclip>")
    xml = data[start:end]
    print("source", source)
    print("size", len(data), "xml", len(xml), "offset", start, "trailing", len(data) - end)
    print("tail:", data[end:end + 32].hex(" "))
    root = ET.fromstring(xml)
    print("root", root.tag, dict(root.attrib))
    for child in root:
        print("  child", child.tag, len(list(child)), dict(child.attrib))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(xml)
    print("wrote", out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())