"""Reader for legacy NSD v1-v6 projects (.IPP plus its project folder)."""
from __future__ import annotations

import struct
from pathlib import Path

from model import HmiProject
from readers.ipw import _utf16z, read_ipw
from readers.mdb import read_symbol_table

IPP_MAGIC = bytes.fromhex("43092708")


def _parse_ipp_binary(ipp_file: Path, project: HmiProject) -> None:
    if not ipp_file.is_file():
        return
    try:
        data = ipp_file.read_bytes()
    except OSError:
        return
    if len(data) < 0x5640 or data[:4] != IPP_MAGIC:
        return
    ver_bcd = struct.unpack_from("<H", data, 0x5610)[0]
    if ver_bcd:
        major = (ver_bcd >> 8) & 0xFF
        minor = (ver_bcd >> 4) & 0x0F
        patch = ver_bcd & 0x0F
        project.system_version = f"{major}.{minor}" if patch == 0 else f"{major}.{minor}.{patch}"
    model = _utf16z(data, 0x5616, 64)
    if model:
        project.model = model
    lang = _utf16z(data, 0x0140, 64)
    if lang:
        project.language = lang


def read_ipp(path: str | Path) -> HmiProject:
    path = Path(path)
    if path.is_dir():
        folder = path
        ipp_candidates = list(folder.glob("*.IPP")) + list(folder.glob("*.ipp"))
        ipp_file = ipp_candidates[0] if ipp_candidates else (folder.parent / f"{folder.name}.IPP")
    else:
        ipp_file = path
        folder = path.with_suffix("")
        if not folder.is_dir():
            folder = path.parent
    project = HmiProject(path=str(path), format="ipp")
    _parse_ipp_binary(ipp_file, project)

    mdb = folder / "SymbolTable.mdb"
    if mdb.exists():
        try:
            project.tags = read_symbol_table(mdb)
        except Exception:
            project.tags = []

    seen_ipw: dict[str, Path] = {}
    for candidate in (*folder.glob("*.IPW"), *folder.glob("*.ipw")):
        seen_ipw.setdefault(str(candidate.resolve()).lower(), candidate)

    for ipw in sorted(seen_ipw.values(), key=lambda p: p.name.upper()):
        try:
            screen = read_ipw(ipw)
        except Exception:
            continue
        screen.source = ipw.name
        stem = ipw.stem.upper()
        if stem.startswith("PNLPG"):
            try:
                screen.number = int(stem[5:], 16)
                if not screen.screen_id:
                    screen.screen_id = f"{screen.number:04X}"
            except ValueError:
                pass
        project.screens.append(screen)

    project.screens.sort(key=lambda s: (s.number if s.number is not None else 1 << 30))

    ini = folder / "System.ini"
    if ini.exists() and not project.language:
        lang_num = _ini_value(ini, "Language", "LangNum")
        if lang_num:
            project.language = f"LangNum={lang_num}"
    return project


def _ini_value(path: Path, section: str, key: str | None) -> str | None:
    current = None
    for line in path.read_text(encoding="latin-1", errors="replace").splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            current = line[1:-1]
            continue
        if current != section or key is None:
            continue
        if line.startswith(key + "="):
            return line.split("=", 1)[1]
    return None
