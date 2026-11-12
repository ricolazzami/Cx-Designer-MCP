"""Read-only probe for CX-Designer SymbolTable.mdb.

The source file is copied to a temporary folder first so Access cannot leave a
lock file next to the installed sample.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

WANTED = (
    "Symbol", "Symbol3", "Address", "view_symbolvariable", "SymbolFormRelation",
    "SymbolComposite", "Form", "IOComment", "ActiveForm", "File", "Version",
)


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def via_pyodbc(path: Path) -> dict[str, Any]:
    import pyodbc

    drivers = [d for d in pyodbc.drivers() if "Access" in d or "Access" in d]
    attempts = []
    for driver in drivers or ["Microsoft Access Driver (*.mdb, *.accdb)"]:
        conn_str = f"DRIVER={{{driver}}};DBQ={path};ReadOnly=1;"
        try:
            conn = pyodbc.connect(conn_str, timeout=10)
        except Exception as error:
            attempts.append({"driver": driver, "error": str(error)})
            continue
        try:
            cursor = conn.cursor()
            tables = sorted({row.table_name for row in cursor.tables(tableType="TABLE")})
            result: dict[str, Any] = {"driver": driver, "tables": tables, "samples": {}}
            for table in tables:
                if table not in WANTED:
                    continue
                try:
                    cur = cursor.execute(f"SELECT TOP 5 * FROM [{table}]")
                    columns = [column[0] for column in cur.description]
                    rows = [[_jsonable(value) for value in row] for row in cur.fetchall()]
                    result["samples"][table] = {"columns": columns, "rows": rows}
                except Exception as error:
                    result["samples"][table] = {"error": str(error)}
            return result
        finally:
            conn.close()
    return {"error": "no Access driver could open the database", "attempts": attempts}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True, help="Project folder containing SymbolTable.mdb")
    parser.add_argument("--out", default="docs/mdb-report.json")
    args = parser.parse_args()

    source = Path(args.project)
    if source.is_file():
        source = source.parent
    mdb = source / "SymbolTable.mdb"
    if not mdb.exists():
        candidates = list(source.glob("SymbolTable*.mdb"))
        if not candidates:
            raise SystemExit(f"no SymbolTable.mdb under {source}")
        mdb = candidates[0]

    with tempfile.TemporaryDirectory(prefix="cxhmi-mdb-") as tmp:
        copy = Path(tmp) / mdb.name
        shutil.copy2(mdb, copy)
        report = {"source": str(mdb), "copy": str(copy), **via_pyodbc(copy)}

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report.get(k) for k in ("source", "driver", "tables", "error")}, indent=2))
    print("wrote", out.resolve())
    return 0 if "error" not in report else 1


if __name__ == "__main__":
    raise SystemExit(main())
