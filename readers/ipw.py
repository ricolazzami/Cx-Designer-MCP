"""Read-only parser for CX-Designer .IPW screen files.

The format is an uncompressed serialized object tree. Only the fixed header,
the UTF-16 string pool and the placed-object markers with their leading
geometry are decoded here. Writing .IPW is out of scope for v1.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

from model import Part, Screen

MAGIC = bytes.fromhex("44092708")
HEADER_SIZE = 0x54
PART_MARKERS = (
    "$$ILC_RECT", "$$ILC_TABLE", "$$ILC_FRAME", "$$ILC_GROUP",
    "LABEL", "NUM", "LBL", "PBW", "PBC",
)
_UTF16 = re.compile(rb"(?:[\x20-\x7e]\x00){3,}")


def _u16(data: bytes, offset: int) -> int | None:
    if offset < 0 or offset + 2 > len(data):
        return None
    return struct.unpack_from("<H", data, offset)[0]


def read_ipw_header(path: str | Path) -> dict:
    data = Path(path).read_bytes()
    names = [match.group().decode("utf-16le") for match in _UTF16.finditer(data[: 0x200])]
    return {
        "magic_ok": data[:4] == MAGIC,
        "version": data[4:6].hex(" "),
        "format": _u16(data, 0x06),
        "width": _u16(data, 0x0A),
        "height": _u16(data, 0x0C),
        "screen_type": _u16(data, 0x0E),
        "flags": _u16(data, 0x10),
        "names": names,
    }


def read_ipw(path: str | Path) -> Screen:
    path = Path(path)
    data = path.read_bytes()
    header = read_ipw_header(path)
    parts: list[Part] = []
    for marker in PART_MARKERS:
        for match in re.finditer(re.escape(marker.encode("utf-16le")), data):
            offset = match.start()
            x = _u16(data, offset - 24)
            y = _u16(data, offset - 22)
            width = _u16(data, offset - 20)
            height = _u16(data, offset - 18)
            parts.append(Part(
                tag=marker,
                index=len(parts),
                x=x,
                y=y,
                width=width,
                height=height,
                address=f"@0x{offset:06x}",
            ))
    parts.sort(key=lambda part: int(part.address[3:], 16))
    for index, part in enumerate(parts):
        part.index = index
    screen_type = header.get("screen_type")
    return Screen(
        number=None,
        screen_id=header["names"][0] if header["names"] else None,
        title=header["names"][1] if len(header["names"]) > 1 else None,
        width=header["width"],
        height=header["height"],
        parts=parts,
        source=f"ipw:{screen_type}",
    )
