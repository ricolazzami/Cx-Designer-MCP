"""Offline writer/editor for CX-Designer .IPW screen headers and files.

The 0x20A-byte header of an .IPW screen file is never compressed. The LAST
byte of the file is an 8-bit additive checksum (sum of all preceding bytes
mod 256); any edit must recompute it (see fix_ipw_checksum).
- Offset 0x0A (uint16): width
- Offset 0x0C (uint16): height
- Offset 0x14 (uint16): background color index (bg_color)
- Offset 0x5E..0x9E (64 bytes, WCHAR[32]): screen title (UTF-16LE, null-padded)
"""
from __future__ import annotations

import os
import struct
from pathlib import Path
from typing import Any

from readers.ipw import HEADER_SIZE, MAGIC, read_ipw
from readers.mdb import clone_form_records, delete_form_records
from safety import backup, write_atomic

TITLE_OFFSET = 0x5E
TITLE_MAX_CHARS = 31
TITLE_FIELD_BYTES = 64


def resolve_project_folder(path: str | Path) -> Path:
    path = Path(path).resolve()
    if path.is_dir():
        return path
    if path.suffix.lower() == ".ipp":
        folder = path.with_suffix("")
        if folder.is_dir():
            return folder
        return path.parent
    return path.parent


def resolve_ipp_file(path: str | Path) -> Path | None:
    path = Path(path).resolve()
    if path.is_file() and path.suffix.lower() == ".ipp":
        return path
    folder = resolve_project_folder(path)
    sibling = folder.with_suffix(".IPP")
    if sibling.is_file():
        return sibling
    sibling_lower = folder.with_suffix(".ipp")
    if sibling_lower.is_file():
        return sibling_lower
    for cand in (*folder.parent.glob(f"{folder.name}.[iI][pP][pP]"), *folder.glob("*.[iI][pP][pP]")):
        if cand.is_file():
            return cand
    return None


def ipw_apply_sheet_mask(data: bytes) -> int:
    """Extract the 10-bit Apply Sheet bitmask from an .IPW header."""
    if len(data) < HEADER_SIZE:
        return 0
    if struct.unpack_from("<H", data, 0x1A)[0] != 0:
        return struct.unpack_from("<I", data, 0x1C)[0] & 0x3FF
    return struct.unpack_from("<H", data, 0x1AC)[0] & 0x3FF


def _ipp_apply_sheet_offset(number: int) -> int:
    if number < 0 or number >= 4000:
        raise ValueError(f"screen number out of Apply Sheet table range (0..3999): {number}")
    if number < 256:
        return 0x133E + 2 * number
    return 0x1844 + 2 * (number - 256)


def sync_ipp_apply_sheet(
    project_path: str | Path,
    number: int,
    mask: int,
    *,
    keep_backup: bool = False,
) -> Path | None:
    """Update the Apply Sheet bitmask for screen `number` in the project .IPP file and recompute its sum8 trailer."""
    if number < 0 or number >= 4000:
        return None
    ipp_file = resolve_ipp_file(project_path)
    if ipp_file is None or not ipp_file.exists():
        return None
    raw = ipp_file.read_bytes()
    off = _ipp_apply_sheet_offset(number)
    if len(raw) < off + 3 or raw[:4] != b"\x43\x09\x27\x08":
        return None
    buf = bytearray(raw)
    struct.pack_into("<H", buf, off, int(mask) & 0x3FF)
    buf[-1] = sum(buf[:-1]) & 0xFF
    write_atomic(ipp_file, bytes(buf), keep_backup=keep_backup)
    return ipp_file


def screen_filename(number: int) -> str:
    if number < 0:
        raise ValueError(f"screen number must be >= 0, got {number}")
    if number <= 0xFFF:
        return f"PNLPG{number:03X}.IPW"
    return f"PNLPG{number:04X}.IPW"


def find_screen_file(project_path: str | Path, number: int) -> Path:
    path = Path(project_path).resolve()
    if path.is_file() and path.suffix.lower() == ".ipw":
        return path
    folder = resolve_project_folder(path)
    primary = folder / screen_filename(number)
    if primary.exists():
        return primary
    for candidate in (*folder.glob("PNLPG*.IPW"), *folder.glob("pnlpg*.ipw")):
        stem = candidate.stem.upper()
        if stem.startswith("PNLPG"):
            try:
                if int(stem[5:], 16) == number:
                    return candidate
            except ValueError:
                continue
    return primary


def patch_ipw_header_bytes(
    data: bytes,
    *,
    title: str | None = None,
    width: int | None = None,
    height: int | None = None,
    bg_color: int | None = None,
) -> bytes:
    if len(data) < HEADER_SIZE or data[:4] != MAGIC:
        raise ValueError("not a valid CX-Designer .IPW screen binary")
    buf = bytearray(data)
    if width is not None:
        if width <= 0 or width > 0xFFFF:
            raise ValueError(f"invalid screen width: {width}")
        struct.pack_into("<H", buf, 0x0A, int(width))
    if height is not None:
        if height <= 0 or height > 0xFFFF:
            raise ValueError(f"invalid screen height: {height}")
        struct.pack_into("<H", buf, 0x0C, int(height))
    if bg_color is not None:
        if bg_color < 0 or bg_color > 0xFFFF:
            raise ValueError(f"invalid screen bg_color: {bg_color}")
        struct.pack_into("<H", buf, 0x14, int(bg_color))
    if title is not None:
        encoded = title.encode("utf-16le")
        if len(encoded) // 2 > TITLE_MAX_CHARS:
            raise ValueError(
                f"screen title too long: {len(encoded) // 2} UTF-16 units (max {TITLE_MAX_CHARS})"
            )
        padded = encoded.ljust(TITLE_FIELD_BYTES, b"\x00")
        # Ensure null-termination in the last WCHAR slot
        padded = padded[:-2] + b"\x00\x00"
        buf[TITLE_OFFSET : TITLE_OFFSET + TITLE_FIELD_BYTES] = padded
    return fix_ipw_checksum(bytes(buf))


def ipw_checksum(data: bytes) -> int:
    """Trailing byte of every .IPW = sum of all preceding bytes mod 256.

    CX-Designer reports "A mismatch is found in Apply Sheet" when it is wrong.
    """
    return sum(data[:-1]) & 0xFF


def fix_ipw_checksum(data: bytes) -> bytes:
    if len(data) < 2:
        raise ValueError("IPW data too short for checksum")
    return data[:-1] + bytes([ipw_checksum(data)])


def update_ipw_screen(
    project_path: str | Path,
    number: int,
    *,
    title: str | None = None,
    width: int | None = None,
    height: int | None = None,
    bg_color: int | None = None,
    keep_backup: bool = True,
) -> dict[str, Any]:
    """Update title, width, height, or bg_color in PNLPGxxx.IPW header atomically."""
    ipw_file = find_screen_file(project_path, number)
    if not ipw_file.exists():
        raise FileNotFoundError(f"screen {number} file not found: {ipw_file}")
    updated_bytes = patch_ipw_header_bytes(
        ipw_file.read_bytes(),
        title=title,
        width=width,
        height=height,
        bg_color=bg_color,
    )
    write_res = write_atomic(ipw_file, updated_bytes, keep_backup=keep_backup)
    screen = read_ipw(ipw_file)
    screen.number = number
    screen.screen_id = f"{number:04X}"
    screen.source = ipw_file.name
    return {
        "screen": screen.as_dict(),
        "path": write_res["path"],
        "backup": write_res["backup"],
    }


def clone_ipw_screen(
    project_path: str | Path,
    source_number: int,
    target_number: int,
    *,
    title: str | None = None,
    width: int | None = None,
    height: int | None = None,
    bg_color: int | None = None,
    overwrite: bool = False,
    keep_backup: bool = True,
) -> dict[str, Any]:
    """Clone source_number (.IPW + SymbolTable.mdb form links) to target_number."""
    if source_number == target_number:
        raise ValueError("source_number and target_number must differ")
    src_file = find_screen_file(project_path, source_number)
    if not src_file.exists():
        raise FileNotFoundError(f"source screen {source_number} not found: {src_file}")
    folder = resolve_project_folder(project_path)
    dst_file = folder / screen_filename(target_number)
    if dst_file.exists() and not overwrite:
        raise FileExistsError(f"target screen {target_number} already exists: {dst_file}")

    src_screen = read_ipw(src_file)
    new_title = title if title is not None else f"{src_screen.title or 'Screen'} ({target_number})"
    cloned_bytes = patch_ipw_header_bytes(
        src_file.read_bytes(),
        title=new_title,
        width=width,
        height=height,
        bg_color=bg_color,
    )
    write_res = write_atomic(dst_file, cloned_bytes, keep_backup=keep_backup and dst_file.exists())
    try:
        sync_ipp_apply_sheet(project_path, target_number, ipw_apply_sheet_mask(cloned_bytes), keep_backup=False)
    except Exception:
        pass
    try:
        clone_form_records(folder, source_number, target_number, keep_backup=False)
    except Exception:
        pass

    screen = read_ipw(dst_file)
    screen.number = target_number
    screen.screen_id = f"{target_number:04X}"
    screen.source = dst_file.name
    return {
        "source_number": source_number,
        "screen": screen.as_dict(),
        "path": write_res["path"],
        "backup": write_res["backup"],
    }


def delete_ipw_screen(
    project_path: str | Path,
    number: int,
    *,
    keep_backup: bool = True,
) -> dict[str, Any]:
    """Delete PNLPGxxx.IPW for screen number (with optional backup) and clean SymbolTable.mdb."""
    ipw_file = find_screen_file(project_path, number)
    if not ipw_file.exists():
        raise FileNotFoundError(f"screen {number} not found: {ipw_file}")
    screen = read_ipw(ipw_file)
    screen.number = number
    screen.screen_id = f"{number:04X}"
    screen.source = ipw_file.name

    saved_bak = backup(ipw_file) if keep_backup else None
    os.remove(ipw_file)
    folder = resolve_project_folder(project_path)
    try:
        sync_ipp_apply_sheet(project_path, number, 0, keep_backup=False)
    except Exception:
        pass
    try:
        delete_form_records(folder, number, keep_backup=False)
    except Exception:
        pass

    return {
        "deleted": screen.as_dict(),
        "path": str(ipw_file),
        "backup": str(saved_bak) if saved_bak else None,
    }
