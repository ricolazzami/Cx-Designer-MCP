"""Read-only parser for CX-Designer .IPW screen files.

The format consists of a fixed 0x20A-byte header followed by a serialized
object tree. In newer CX-Designer projects (System Ver 5.0+, flagged by
uint16 at 0x1BA != 0), the body starting at header_size (0x20A) is compressed
using byte-pair run-length encoding (any two identical consecutive bytes
``b, b`` are followed by a ``count`` byte encoding ``2 + count`` copies of ``b``).
Writing .IPW is out of scope for v1.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path

from model import Part, Screen

MAGIC = bytes.fromhex("44092708")
HEADER_SIZE = 0x20A
PART_MARKERS = (
    "$$ILC_RECT", "$$ILC_TABLE", "$$ILC_FRAME", "$$ILC_GROUP", "$$ILC_LINE",
    "PBW", "PBC", "PB", "PL", "WL", "LBL", "NUM", "STR", "LST", "BMP", "TMP",
    "MF", "ALS", "ALM", "THW", "DAT", "TIM",
)
OBJECT_ID_PREFIX: dict[str, str] = {
    "$$ILC_RECT": "RECT",
    "$$ILC_TABLE": "TBL",
    "$$ILC_FRAME": "FRM",
    "$$ILC_GROUP": "GRP",
    "$$ILC_LINE": "LIN",
}
_FONT_NAMES = frozenset({
    "Standard", "Arial", "Verdana", "Fine", "Rough",
    "NUMERAL_GOTHIC", "OMR_COOL_7SEG", "ARP_MB_GOTHIC",
})
_UTF16 = re.compile(rb"(?:[\x20-\x7e]\x00){3,}")
_UTF16Z = re.compile(rb"(?:[\x20-\x7e]\x00){2,}\x00\x00")


def _u16(data: bytes, offset: int) -> int | None:
    if offset < 0 or offset + 2 > len(data):
        return None
    return struct.unpack_from("<H", data, offset)[0]


def _utf16z(data: bytes, offset: int, max_bytes: int = 64) -> str | None:
    if offset < 0 or offset >= len(data):
        return None
    chunk = data[offset : offset + max_bytes]
    end = 0
    while end + 1 < len(chunk) and not (chunk[end] == 0 and chunk[end + 1] == 0):
        end += 2
    if end == 0:
        return None
    return chunk[:end].decode("utf-16le", errors="replace")


def decompress_rle(body: bytes) -> bytes:
    """Expand CX-Designer byte-pair RLE stream (`b, b, count` -> `2 + count` copies of `b`)."""
    out = bytearray()
    i = 0
    n = len(body)
    while i < n:
        b = body[i]
        if i + 2 < n and body[i + 1] == b:
            out.extend([b] * (2 + body[i + 2]))
            i += 3
        else:
            out.append(b)
            i += 1
    return bytes(out)


def read_ipw_header(path: str | Path) -> dict:
    data = Path(path).read_bytes()
    names = [match.group().decode("utf-16le") for match in _UTF16.finditer(data[:0x200])]
    raw_title = _utf16z(data, 0x5E, 64)
    if raw_title is not None:
        title = raw_title
    elif len(data) >= 0x60 and data[0x5E:0x60] == b"\x00\x00":
        title = ""
    else:
        title = names[0] if names else None
    return {
        "magic_ok": data[:4] == MAGIC,
        "version": data[4:6].hex(" "),
        "format": _u16(data, 0x06),
        "width": _u16(data, 0x0A),
        "height": _u16(data, 0x0C),
        "screen_type": _u16(data, 0x0E),
        "flags": _u16(data, 0x10),
        "bg_color": _u16(data, 0x14),
        "rle_compressed": (_u16(data, 0x1BA) or 0) != 0,
        "title": title,
        "names": names,
    }


def _extract_caption(data: bytes, start: int, end: int, marker: str) -> str | None:
    if start >= end:
        return None
    for match in _UTF16Z.finditer(data, start, end):
        text = match.group()[:-2].decode("utf-16le", errors="ignore")
        if not text or text in _FONT_NAMES:
            continue
        lower = text.lower()
        if marker != "BMP" and lower.endswith((".bmp", ".jpg", ".vec")):
            continue
        return text
    return None


def read_ipw(path: str | Path) -> Screen:
    path = Path(path)
    raw = path.read_bytes()
    header = read_ipw_header(path)
    hdr_size = header.get("format") or HEADER_SIZE
    if hdr_size > len(raw):
        hdr_size = min(HEADER_SIZE, len(raw))
    if header.get("rle_compressed"):
        data = raw[:hdr_size] + decompress_rle(raw[hdr_size:])
    else:
        data = raw

    raw_hits: list[tuple[int, str, int, int, int, int, int]] = []
    for marker in PART_MARKERS:
        pat = re.escape(marker.encode("utf-16le")) + b"\x00\x00"
        for match in re.finditer(pat, data, hdr_size):
            offset = match.start()
            if offset < hdr_size + 28:
                continue
            if data[offset - 16 : offset - 4].count(0) < 10:
                continue
            _ptype, pid, x1, y1, x2, y2 = struct.unpack_from("<HHhhhh", data, offset - 28)
            width = x2 - x1
            height = y2 - y1
            if width < 0 or height < 0:
                continue
            raw_hits.append((offset, marker, pid, x1, y1, width, height))

    raw_hits.sort(key=lambda item: item[0])
    parts: list[Part] = []
    for index, (offset, marker, pid, x, y, width, height) in enumerate(raw_hits):
        next_offset = raw_hits[index + 1][0] - 28 if index + 1 < len(raw_hits) else len(data)
        prefix = OBJECT_ID_PREFIX.get(marker, marker)
        caption = _extract_caption(data, offset + 32, next_offset, marker)
        parts.append(Part(
            tag=marker,
            index=index,
            object_id=f"{prefix}{pid:04d}",
            x=x,
            y=y,
            width=width,
            height=height,
            caption=caption,
            address=f"@0x{offset:06x}",
        ))
    screen_type = header.get("screen_type")
    stem = path.stem.upper()
    number: int | None = None
    screen_id: str | None = None
    if stem.startswith("PNLPG"):
        hex_part = stem[5:]
        try:
            number = int(hex_part, 16)
            screen_id = f"{number:04X}"
        except ValueError:
            screen_id = stem
    return Screen(
        number=number,
        screen_id=screen_id or header["title"],
        title=header["title"],
        width=header["width"],
        height=header["height"],
        parts=parts,
        source=f"ipw:{screen_type}",
        bg_color=header.get("bg_color"),
    )
