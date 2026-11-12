"""Reader for legacy NSD v1-v6 projects (.IPP plus its project folder)."""
from __future__ import annotations

from pathlib import Path

from model import HmiProject
from readers.ipw import read_ipw
from readers.mdb import read_symbol_table


def read_ipp(path: str | Path) -> HmiProject:
    path = Path(path)
    folder = path.with_suffix("")
    if not folder.is_dir():
        folder = path.parent
    project = HmiProject(path=str(path), format="ipp")

    mdb = folder / "SymbolTable.mdb"
    if mdb.exists():
        try:
            project.tags = read_symbol_table(mdb)
        except Exception:
            project.tags = []

    for ipw in sorted(folder.glob("*.IPW")) + sorted(folder.glob("*.ipw")):
        try:
            screen = read_ipw(ipw)
        except Exception:
            continue
        screen.source = ipw.name
        stem = ipw.stem
        if stem.startswith("PNLPG"):
            try:
                screen.number = int(stem[5:], 16)
            except ValueError:
                pass
        project.screens.append(screen)

    ini = folder / "System.ini"
    if ini.exists():
        project.system_version = _ini_value(ini, "Initial", None)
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
