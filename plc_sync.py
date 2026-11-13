"""Cross-backend synchronization and address mapping between Omron CX-Programmer
PLC projects (.cxt / .cxp) and CX-Designer HMI projects (SymbolTable.mdb).
"""
from __future__ import annotations

import csv
import io
import re
from pathlib import Path
from typing import Any

from readers.mdb import batch_upsert_symbols, read_symbol_table

# Area mapping between CX-Programmer PLC and CX-Designer HMI
PLC_TO_HMI_AREA: dict[str, str] = {
    "": "CIO",
    "CIO": "CIO",
    "W": "WR",
    "WR": "WR",
    "H": "HR",
    "HR": "HR",
    "A": "AR",
    "AR": "AR",
    "D": "DM",
    "DM": "DM",
    "E": "EM",
    "EM": "EM",
    "T": "TU",
    "TIM": "TU",
    "TU": "TU",
    "C": "CU",
    "CNT": "CU",
    "CU": "CU",
    "$B": "$B",
    "$W": "$W",
    "$SB": "$SB",
    "$SW": "$SW",
    "$HW": "$HW",
}

HMI_TO_PLC_AREA: dict[str, str] = {
    "CIO": "",
    "WR": "W",
    "HR": "H",
    "AR": "A",
    "DM": "D",
    "EM": "E",
    "TU": "T",
    "TIM": "T",
    "CU": "C",
    "CNT": "C",
    "$B": "$B",
    "$W": "$W",
    "$SB": "$SB",
    "$SW": "$SW",
    "$HW": "$HW",
}

PT_MEMORY_AREAS = frozenset({"$B", "$W", "$SB", "$SW", "$HW"})

PLC_TO_HMI_DTYPE: dict[str, str] = {
    "BOOL": "BOOL",
    "BIT": "BOOL",
    "TIMER": "BOOL",
    "COUNTER": "BOOL",
    "CHANNEL": "CHANNEL",
    "WORD": "CHANNEL",
    "UINT": "UINT",
    "INT": "INT",
    "DINT": "DINT",
    "UDINT": "UDINT",
    "DWORD": "UDINT",
    "REAL": "REAL",
    "STRING": "STRING",
}

HMI_TO_PLC_DTYPE: dict[str, str] = {
    "BOOL": "BOOL",
    "CHANNEL": "CHANNEL",
    "UINT": "UINT",
    "INT": "INT",
    "DINT": "DINT",
    "UDINT": "UDINT",
    "REAL": "REAL",
    "STRING": "STRING",
}

_HMI_ADDR_RE = re.compile(
    r"^(?:[A-Za-z0-9_]+:)?(\$?[A-Za-z]+)/(\d+)(?:\.(\d{1,2}))?$"
)
_PLC_ADDR_RE = re.compile(
    r"^(?:[A-Za-z0-9_]+:)?(\$?[A-Za-z]*)\s*(\d+)(?:\.(\d{1,2}))?$"
)


def plc_to_hmi_datatype(plc_dtype: str | None, is_bit: bool = False) -> str:
    if not plc_dtype:
        return "BOOL" if is_bit else "CHANNEL"
    upper = plc_dtype.strip().upper()
    return PLC_TO_HMI_DTYPE.get(upper, "BOOL" if is_bit else "CHANNEL")


def hmi_to_plc_datatype(hmi_dtype: str | None, is_bit: bool = False) -> str:
    if not hmi_dtype:
        return "BOOL" if is_bit else "CHANNEL"
    upper = hmi_dtype.strip().upper()
    return HMI_TO_PLC_DTYPE.get(upper, "BOOL" if is_bit else "CHANNEL")


def convert_address(address: str, datatype: str | None = None, default_host: int = 1) -> dict[str, Any]:
    """Convert either a PLC or HMI address into normalized PLC and HMI representations."""
    raw = address.strip()
    if not raw:
        raise ValueError("address must not be empty")

    m_hmi = _HMI_ADDR_RE.match(raw)
    if m_hmi:
        area_raw = m_hmi.group(1).upper()
        word = int(m_hmi.group(2))
        bit_str = m_hmi.group(3)
        bit = int(bit_str) if bit_str is not None else None
        hmi_area = PLC_TO_HMI_AREA.get(area_raw, area_raw)
    else:
        m_plc = _PLC_ADDR_RE.match(raw)
        if not m_plc:
            raise ValueError(f"unrecognized PLC/HMI address format: {address!r}")
        area_raw = m_plc.group(1).upper()
        word = int(m_plc.group(2))
        bit_str = m_plc.group(3)
        bit = int(bit_str) if bit_str is not None else None
        if area_raw not in PLC_TO_HMI_AREA:
            raise ValueError(f"unsupported memory area {area_raw!r} in address {address!r}")
        hmi_area = PLC_TO_HMI_AREA[area_raw]

    is_bit = bit is not None or hmi_area in {"TU", "CU", "$B", "$SB"}
    if bit is not None and not (0 <= bit <= 15):
        raise ValueError(f"bit index out of range (0..15): {bit} in {address!r}")

    if bit is not None:
        hmi_address = f"{hmi_area}/{word:05d}.{bit:02d}"
    else:
        hmi_address = f"{hmi_area}/{word:05d}"

    plc_prefix = HMI_TO_PLC_AREA.get(hmi_area, hmi_area)
    if bit is not None:
        plc_address = f"{plc_prefix}{word}.{bit:02d}"
    else:
        plc_address = f"{plc_prefix}{word}"

    host = -1 if hmi_area in PT_MEMORY_AREAS else int(default_host)
    hmi_dtype = plc_to_hmi_datatype(datatype, is_bit=is_bit)
    plc_dtype = hmi_to_plc_datatype(hmi_dtype, is_bit=is_bit)

    return {
        "input": raw,
        "plc_address": plc_address,
        "hmi_address": hmi_address,
        "area": hmi_area,
        "word": word,
        "bit": bit,
        "is_bit": is_bit,
        "host": host,
        "hmi_datatype": hmi_dtype,
        "plc_datatype": plc_dtype,
    }


def _decode_cxp_if_needed(path: Path) -> str:
    raw = path.read_bytes()
    if path.suffix.lower() == ".cxp":
        # Standalone PKWARE DCL explode used by CX-Programmer .cxp files
        from struct import unpack  # noqa: F401
        raw = _explode_cxp(raw)
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def _explode_cxp(data: bytes) -> bytes:
    """Minimal PKWARE DCL Explode for reading .cxp files directly."""
    maxbits = 13
    litlen = [
        11, 124, 8, 7, 28, 7, 188, 13, 76, 4, 10, 8, 12, 10, 12, 10, 8, 23, 8,
        9, 7, 6, 7, 8, 7, 6, 55, 8, 23, 24, 12, 11, 7, 9, 11, 12, 6, 7, 22, 5,
        7, 24, 6, 11, 9, 6, 7, 22, 7, 11, 38, 7, 9, 8, 25, 11, 8, 11, 9, 12,
        8, 12, 5, 38, 5, 38, 5, 11, 7, 5, 6, 21, 6, 10, 53, 8, 7, 24, 10, 27,
        44, 253, 253, 253, 252, 252, 252, 13, 12, 45, 12, 45, 12, 61, 12, 45,
        44, 173,
    ]
    lenlen = [2, 35, 36, 53, 38, 23]
    distlen = [2, 20, 53, 230, 247, 151, 248]
    base = [3, 2, 4, 5, 6, 7, 8, 9, 10, 12, 16, 24, 40, 72, 136, 264]
    extra = [0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8]

    def construct(rep: list[int]) -> tuple[list[int], list[int]]:
        lengths: list[int] = []
        for b in rep:
            lengths.extend([b & 15] * ((b >> 4) + 1))
        count = [0] * (maxbits + 1)
        for length in lengths:
            count[length] += 1
        offs = [0] * (maxbits + 1)
        for length in range(1, maxbits):
            offs[length + 1] = offs[length] + count[length]
        symbol = [0] * sum(count[1:])
        pos = offs[:]
        for sym, length in enumerate(lengths):
            if length:
                symbol[pos[length]] = sym
                pos[length] += 1
        return count, symbol

    idx = 0
    bitbuf = 0
    bitcnt = 0

    def bits(need: int) -> int:
        nonlocal idx, bitbuf, bitcnt
        val = bitbuf
        while bitcnt < need:
            if idx >= len(data):
                raise EOFError("Unexpected end of .cxp stream")
            val |= data[idx] << bitcnt
            idx += 1
            bitcnt += 8
        bitbuf = val >> need
        bitcnt -= need
        return val & ((1 << need) - 1) if need else 0

    def decode(table: tuple[list[int], list[int]]) -> int:
        count, symbol = table
        code = first = index = 0
        for length in range(1, maxbits + 1):
            code |= bits(1) ^ 1
            cnt = count[length]
            if code < first + cnt:
                return symbol[index + (code - first)]
            index += cnt
            first = (first + cnt) << 1
            code <<= 1
        raise ValueError("Invalid Huffman code in .cxp stream")

    lit_flag = bits(8)
    dict_bits = bits(8)
    lit_h = construct(litlen)
    len_h = construct(lenlen)
    dist_h = construct(distlen)
    out = bytearray()
    while True:
        if bits(1):
            sym = decode(len_h)
            length = base[sym] + bits(extra[sym])
            if length == 519:
                break
            d_bits = 2 if length == 2 else dict_bits
            dist = (decode(dist_h) << d_bits) + bits(d_bits) + 1
            for _ in range(length):
                out.append(out[-dist])
        else:
            sym = decode(lit_h) if lit_flag else bits(8)
            out.append(sym)
    return bytes(out)


def read_plc_symbols(plc_path: str | Path) -> list[dict[str, str]]:
    """Read global VariableList symbols from a CX-Programmer .cxt or .cxp project."""
    path = Path(plc_path).expanduser().resolve()
    if not path.exists():
        if path.with_suffix(".cxt").exists():
            path = path.with_suffix(".cxt")
        elif path.with_suffix(".cxp").exists():
            path = path.with_suffix(".cxp")
        else:
            raise FileNotFoundError(f"PLC project not found: {plc_path}")

    text = _decode_cxp_if_needed(path)
    lines = text.splitlines()
    # Find the first (global) VariableList:= block
    in_var_list = False
    symbols: list[dict[str, str]] = []
    for i, raw_line in enumerate(lines):
        stripped = raw_line.strip()
        if stripped == "VariableList:=":
            in_var_list = True
            continue
        if in_var_list:
            if stripped.startswith("BEGIN_LIST_"):
                continue
            if stripped.startswith("END_LIST_"):
                break
            if not stripped:
                continue
            row_str = stripped[:-1] if stripped.endswith(";") else stripped
            fields = next(csv.reader(io.StringIO(row_str), delimiter=",", quotechar='"'), [])
            if len(fields) >= 3:
                name, addr, dtype = fields[0].strip(), fields[1].strip(), fields[2].strip()
                cmt = fields[4].strip() if len(fields) >= 5 else ""
                if name and addr:
                    symbols.append({
                        "name": name,
                        "address": addr,
                        "type": dtype or "BOOL",
                        "comment": cmt,
                    })
    return symbols


def sync_plc_to_hmi(
    hmi_project_path: str | Path,
    *,
    plc_path: str | Path | None = None,
    symbols: list[dict[str, Any]] | None = None,
    host: int = 1,
    overwrite: bool = True,
    dry_run: bool = False,
    keep_backup: bool = True,
) -> dict[str, Any]:
    """Synchronize PLC symbols (from .cxt/.cxp or symbol list) into HMI SymbolTable.mdb."""
    if symbols is None:
        if plc_path is None:
            raise ValueError("provide either 'plc_path' or 'symbols'")
        raw_symbols = read_plc_symbols(plc_path)
    else:
        raw_symbols = list(symbols)

    existing_tags = read_symbol_table(hmi_project_path)
    by_name = {t.name.lower(): t for t in existing_tags}
    by_addr = {t.address.upper(): t for t in existing_tags}

    planned: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    for sym in raw_symbols:
        name = str(sym.get("name") or "").strip()
        addr = str(sym.get("address") or "").strip()
        dtype = str(sym.get("type") or sym.get("datatype") or "BOOL").strip()
        comment = sym.get("comment")
        if not name or not addr:
            continue
        try:
            conv = convert_address(addr, datatype=dtype, default_host=host)
        except ValueError as exc:
            skipped.append({"name": name, "address": addr, "reason": str(exc)})
            continue

        hmi_addr = conv["hmi_address"]
        hmi_dtype = conv["hmi_datatype"]
        sym_host = conv["host"]
        existing = by_name.get(name.lower()) or by_addr.get(hmi_addr.upper())

        if existing is not None and not overwrite:
            skipped.append({"name": name, "address": hmi_addr, "reason": "already exists"})
            continue

        planned.append({
            "action": "update" if existing is not None else "create",
            "key": existing.key if existing is not None else None,
            "name": name,
            "plc_address": conv["plc_address"],
            "hmi_address": hmi_addr,
            "datatype": hmi_dtype,
            "host": sym_host,
            "comment": comment if comment is not None else (existing.comment if existing else None),
        })

    if dry_run:
        return {
            "dry_run": True,
            "total_plc_symbols": len(raw_symbols),
            "synced_count": len(planned),
            "skipped_count": len(skipped),
            "synced": planned,
            "skipped": skipped,
            "backup": None,
        }

    batch_items = [
        {
            "key": item["key"],
            "name": item["name"],
            "address": item["hmi_address"],
            "plc_address": item["plc_address"],
            "datatype": item["datatype"],
            "host": item["host"],
            "comment": item["comment"],
            "visible": True,
        }
        for item in planned
    ]
    batch_res = batch_upsert_symbols(hmi_project_path, batch_items, keep_backup=keep_backup)
    synced_results: list[dict[str, Any]] = [
        {
            "action": "created" if r["created"] else "updated",
            "plc_address": r["meta"]["plc_address"],
            **r["tag"],
        }
        for r in batch_res["results"]
    ]

    return {
        "dry_run": False,
        "total_plc_symbols": len(raw_symbols),
        "synced_count": len(synced_results),
        "skipped_count": len(skipped),
        "synced": synced_results,
        "skipped": skipped,
        "backup": batch_res["backup"],
    }


def audit_plc_hmi(
    hmi_project_path: str | Path,
    *,
    plc_path: str | Path | None = None,
    symbols: list[dict[str, Any]] | None = None,
    host: int = 1,
) -> dict[str, Any]:
    """Compare PLC symbols against HMI SymbolTable.mdb tags and report discrepancies."""
    if symbols is None:
        if plc_path is None:
            raise ValueError("provide either 'plc_path' or 'symbols'")
        raw_symbols = read_plc_symbols(plc_path)
    else:
        raw_symbols = list(symbols)

    hmi_tags = read_symbol_table(hmi_project_path)
    hmi_by_addr: dict[str, list[Any]] = {}
    for t in hmi_tags:
        norm_key = t.address.upper()
        try:
            norm_key = convert_address(t.address, datatype=t.datatype)["hmi_address"].upper()
        except ValueError:
            pass
        hmi_by_addr.setdefault(norm_key, []).append(t)

    matched: list[dict[str, Any]] = []
    mismatches: list[dict[str, Any]] = []
    missing_in_hmi: list[dict[str, Any]] = []
    seen_hmi_addrs: set[str] = set()

    for sym in raw_symbols:
        name = str(sym.get("name") or "").strip()
        addr = str(sym.get("address") or "").strip()
        dtype = str(sym.get("type") or sym.get("datatype") or "BOOL").strip()
        comment = sym.get("comment") or ""
        if not name or not addr:
            continue
        try:
            conv = convert_address(addr, datatype=dtype, default_host=host)
        except ValueError:
            continue
        hmi_addr = conv["hmi_address"]
        expected_dtype = conv["hmi_datatype"]
        seen_hmi_addrs.add(hmi_addr.upper())

        candidates = hmi_by_addr.get(hmi_addr.upper(), [])
        if not candidates:
            missing_in_hmi.append({
                "name": name,
                "plc_address": conv["plc_address"],
                "hmi_address": hmi_addr,
                "datatype": expected_dtype,
                "comment": comment,
            })
            continue

        tag = candidates[0]
        name_ok = tag.name.lower() == name.lower() or tag.name.lower().startswith("autogen")
        dtype_ok = (tag.datatype or "").upper() == expected_dtype.upper()
        entry = {
            "plc_name": name,
            "hmi_name": tag.name,
            "hmi_key": tag.key,
            "plc_address": conv["plc_address"],
            "hmi_address": tag.address,
            "plc_datatype": expected_dtype,
            "hmi_datatype": tag.datatype,
            "comment": tag.comment or comment,
        }
        if name_ok and dtype_ok:
            matched.append(entry)
        else:
            mismatches.append(entry)

    missing_in_plc: list[dict[str, Any]] = []
    for t in hmi_tags:
        area_prefix = t.address.split("/", 1)[0].upper() if "/" in t.address else ""
        if (t.host is not None and t.host < 0) or area_prefix in PT_MEMORY_AREAS:
            continue
        norm_t_addr = t.address.upper()
        try:
            norm_t_addr = convert_address(t.address, datatype=t.datatype)["hmi_address"].upper()
        except ValueError:
            pass
        if norm_t_addr not in seen_hmi_addrs:
            missing_in_plc.append(t.as_dict())

    return {
        "in_sync": len(missing_in_hmi) == 0 and len(mismatches) == 0,
        "plc_symbol_count": len(raw_symbols),
        "hmi_tag_count": len(hmi_tags),
        "matched_count": len(matched),
        "mismatch_count": len(mismatches),
        "missing_in_hmi_count": len(missing_in_hmi),
        "missing_in_plc_count": len(missing_in_plc),
        "matched": matched,
        "mismatches": mismatches,
        "missing_in_hmi": missing_in_hmi,
        "missing_in_plc": missing_in_plc,
    }
