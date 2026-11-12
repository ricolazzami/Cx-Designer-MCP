"""Read-only reader for the CX-Designer SymbolTable.mdb (Microsoft Access)."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from model import Tag

DRIVER = "Microsoft Access Driver (*.mdb, *.accdb)"


def _resolve(path: str | Path) -> Path:
    path = Path(path)
    if path.is_dir():
        candidate = path / "SymbolTable.mdb"
        if candidate.exists():
            return candidate
        matches = list(path.glob("SymbolTable*.mdb"))
        if matches:
            return matches[0]
    return path


def read_symbol_table(path: str | Path) -> list[Tag]:
    """Return the rows of the Symbol table as Tag objects."""
    source = _resolve(path)
    if not source.exists():
        raise FileNotFoundError(source)

    import pyodbc

    with tempfile.TemporaryDirectory(prefix="cxhmi-mdb-") as tmp:
        copy = Path(tmp) / source.name
        shutil.copy2(source, copy)
        connection = pyodbc.connect(f"DRIVER={{{DRIVER}}};DBQ={copy};ReadOnly=1;", timeout=10)
        try:
            cursor = connection.cursor()
            tags: list[Tag] = []
            for row in cursor.execute("SELECT key, host, name, address, datatype FROM [Symbol]"):
                tags.append(Tag(key=row[0], host=row[1], name=row[2], address=row[3], datatype=row[4]))
            return tags
        finally:
            connection.close()


def list_tables(path: str | Path) -> list[str]:
    source = _resolve(path)
    import pyodbc

    with tempfile.TemporaryDirectory(prefix="cxhmi-mdb-") as tmp:
        copy = Path(tmp) / source.name
        shutil.copy2(source, copy)
        connection = pyodbc.connect(f"DRIVER={{{DRIVER}}};DBQ={copy};ReadOnly=1;", timeout=10)
        try:
            return sorted({row.table_name for row in connection.cursor().tables(tableType="TABLE")})
        finally:
            connection.close()
