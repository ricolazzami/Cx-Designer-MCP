"""Reader and writer for the CX-Designer SymbolTable.mdb (Microsoft Access)."""
from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from model import Tag
from safety import write_atomic

DRIVER = "Microsoft Access Driver (*.mdb, *.accdb)"
_ANCHOR_CONN: Any = None


def _ensure_jet_anchor(sample_mdb: Path) -> None:
    """Keep one read-only Jet connection open for the process lifetime so each
    subsequent connection.close() does not trigger the 21-second ACE/Jet engine
    teardown stall."""
    global _ANCHOR_CONN
    if _ANCHOR_CONN is not None:
        return
    try:
        import pyodbc

        anchor_dir = Path(tempfile.gettempdir()) / "cxhmi-jet-anchor"
        anchor_dir.mkdir(parents=True, exist_ok=True)
        anchor_copy = anchor_dir / "anchor.mdb"
        if not anchor_copy.exists():
            shutil.copy2(sample_mdb, anchor_copy)
            anchor_copy.chmod(0o666)
        _ANCHOR_CONN = pyodbc.connect(
            f"DRIVER={{{DRIVER}}};DBQ={anchor_copy};ReadOnly=1;", timeout=10
        )
    except Exception:
        _ANCHOR_CONN = None


def _resolve(path: str | Path) -> Path:
    path = Path(path)
    if path.is_dir():
        candidate = path / "SymbolTable.mdb"
        if candidate.exists():
            return candidate
        matches = list(path.glob("SymbolTable*.mdb"))
        if matches:
            return matches[0]
        return candidate
    if path.suffix.lower() == ".ipp":
        folder = path.with_suffix("")
        if folder.is_dir() and (folder / "SymbolTable.mdb").exists():
            return folder / "SymbolTable.mdb"
        if (path.parent / "SymbolTable.mdb").exists():
            return path.parent / "SymbolTable.mdb"
        return folder / "SymbolTable.mdb"
    return path


def _table_names(cursor: Any) -> set[str]:
    return {row.table_name for row in cursor.tables(tableType="TABLE")}


def _read_comments(cursor: Any, tables: set[str]) -> dict[int, str]:
    comments: dict[int, str] = {}
    if "IOComment" not in tables:
        return comments
    for row in cursor.execute("SELECT [key], [captionno], [comment] FROM [IOComment]"):
        if row[0] is None or not row[2]:
            continue
        k = int(row[0])
        cap_no = int(row[1]) if row[1] is not None else 0
        if cap_no == 0 or k not in comments:
            comments[k] = str(row[2])
    return comments


def _read_from_cursor(cursor: Any) -> list[Tag]:
    tables = _table_names(cursor)
    comments = _read_comments(cursor, tables)
    tags: list[Tag] = []

    if "Symbol" in tables:
        for row in cursor.execute(
            "SELECT [key], [host], [name], [address], [datatype], [visible] FROM [Symbol] ORDER BY [key]"
        ):
            k = int(row[0]) if row[0] is not None else None
            tags.append(
                Tag(
                    key=k,
                    host=int(row[1]) if row[1] is not None else None,
                    name=str(row[2] or ""),
                    address=str(row[3] or ""),
                    datatype=str(row[4]) if row[4] is not None else None,
                    comment=comments.get(k) if k is not None else None,
                    visible=bool(row[5]) if row[5] is not None else True,
                )
            )
    elif "Symbol3" in tables:
        types_map: dict[int, str] = {}
        if "Type" in tables:
            for r in cursor.execute("SELECT [key], [name] FROM [Type]"):
                if r[0] is not None and r[1] is not None:
                    types_map[int(r[0])] = str(r[1])
        addr_map: dict[int, tuple[int | None, str]] = {}
        if "Address" in tables:
            for r in cursor.execute("SELECT [key], [host_key], [url] FROM [Address]"):
                if r[0] is not None:
                    addr_map[int(r[0])] = (
                        int(r[1]) if r[1] is not None else None,
                        str(r[2] or ""),
                    )
        for row in cursor.execute(
            "SELECT [key], [type_key], [name], [visible] FROM [Symbol3] ORDER BY [key]"
        ):
            k = int(row[0]) if row[0] is not None else None
            t_key = int(row[1]) if row[1] is not None else None
            host_val, url_val = addr_map.get(k, (None, "")) if k is not None else (None, "")
            tags.append(
                Tag(
                    key=k,
                    host=host_val,
                    name=str(row[2] or ""),
                    address=url_val,
                    datatype=types_map.get(t_key) if t_key is not None else None,
                    comment=comments.get(k) if k is not None else None,
                    visible=bool(row[3]) if row[3] is not None else True,
                )
            )
    else:
        raise ValueError("SymbolTable.mdb does not contain [Symbol] or [Symbol3] table")

    return tags


def read_symbol_table(path: str | Path) -> list[Tag]:
    """Return the rows of the Symbol / Symbol3 table as Tag objects."""
    source = _resolve(path)
    if not source.exists():
        raise FileNotFoundError(source)

    import pyodbc

    _ensure_jet_anchor(source)
    with tempfile.TemporaryDirectory(prefix="cxhmi-mdb-") as tmp:
        copy = Path(tmp) / source.name
        shutil.copy2(source, copy)
        copy.chmod(0o666)
        connection = pyodbc.connect(f"DRIVER={{{DRIVER}}};DBQ={copy};ReadOnly=1;", timeout=10)
        try:
            return _read_from_cursor(connection.cursor())
        finally:
            connection.close()


def list_tables(path: str | Path) -> list[str]:
    source = _resolve(path)
    if not source.exists():
        raise FileNotFoundError(source)

    import pyodbc

    _ensure_jet_anchor(source)
    with tempfile.TemporaryDirectory(prefix="cxhmi-mdb-") as tmp:
        copy = Path(tmp) / source.name
        shutil.copy2(source, copy)
        copy.chmod(0o666)
        connection = pyodbc.connect(f"DRIVER={{{DRIVER}}};DBQ={copy};ReadOnly=1;", timeout=10)
        try:
            return sorted(_table_names(connection.cursor()))
        finally:
            connection.close()


def _upsert_comment(cursor: Any, tables: set[str], key: int, comment: str | None) -> None:
    if comment is None or "IOComment" not in tables:
        return
    existing = cursor.execute(
        "SELECT [comment] FROM [IOComment] WHERE [key] = ? AND [captionno] = 0",
        (key,),
    ).fetchone()
    if comment == "":
        if existing is not None:
            cursor.execute("DELETE FROM [IOComment] WHERE [key] = ? AND [captionno] = 0", (key,))
        return
    if existing is not None:
        cursor.execute(
            "UPDATE [IOComment] SET [comment] = ? WHERE [key] = ? AND [captionno] = 0",
            (comment, key),
        )
    else:
        cursor.execute(
            "INSERT INTO [IOComment] ([key], [captionno], [comment]) VALUES (?, 0, ?)",
            (key, comment),
        )


def _ensure_v302_type_key(cursor: Any, datatype: str) -> int:
    row = cursor.execute("SELECT [key] FROM [Type] WHERE [name] = ?", (datatype,)).fetchone()
    if row is not None:
        return int(row[0])
    max_k = cursor.execute("SELECT MAX([key]) FROM [Type]").fetchone()[0] or 0
    new_k = int(max_k) + 1
    cursor.execute(
        "INSERT INTO [Type] ([key], [name], [array_size], [array_dim]) VALUES (?, ?, 0, '')",
        (new_k, datatype),
    )
    return new_k


_ADDR_RE = re.compile(r"^(\$?[A-Za-z]+)/(\d+)(?:\.(\d+))?$")


def normalize_address(address: str) -> str:
    """Canonical CX-Designer form: `CIO/2310.1` -> `CIO/02310.01`, `$w/2` -> `$W/00002`."""
    addr = (address or "").strip()
    m = _ADDR_RE.match(addr)
    if not m:
        return addr
    area, word, bit = m.groups()
    out = f"{area.upper()}/{int(word):05d}"
    if bit is not None:
        out += f".{int(bit):02d}"
    return out


def _upsert_one_in_cursor(
    cursor: Any,
    tables: set[str],
    *,
    name: str,
    address: str,
    datatype: str = "BOOL",
    host: int = 1,
    comment: str | None = None,
    visible: bool = True,
    key: int | None = None,
) -> tuple[bool, int]:
    name = name.strip()
    address = normalize_address(address)
    datatype = (datatype or "BOOL").strip().upper()
    host = int(host)
    vis_bit = 1 if visible else 0
    created = False
    target_key: int

    if "Symbol" in tables:
        existing = None
        if key is not None:
            existing = cursor.execute(
                "SELECT [key] FROM [Symbol] WHERE [key] = ?", (int(key),)
            ).fetchone()
        if existing is None:
            existing = cursor.execute(
                "SELECT [key] FROM [Symbol] WHERE [name] = ?", (name,)
            ).fetchone()
        if existing is None:
            addr_row = cursor.execute(
                "SELECT [key], [name] FROM [Symbol] WHERE [address] = ?", (address,)
            ).fetchone()
            if addr_row is not None and str(addr_row[1] or "").lower().startswith("autogen"):
                existing = (addr_row[0],)

        if existing is not None:
            target_key = int(existing[0])
            cursor.execute(
                "UPDATE [Symbol] SET [host] = ?, [name] = ?, [address] = ?, [datatype] = ?, [visible] = ?, [modified] = 1, [error] = 0 WHERE [key] = ?",
                (host, name, address, datatype, vis_bit, target_key),
            )
        else:
            created = True
            if key is not None:
                target_key = int(key)
                cursor.execute(
                    "INSERT INTO [Symbol] ([key], [host], [name], [address], [datatype], [visible], [modified], [error]) VALUES (?, ?, ?, ?, ?, ?, 1, 0)",
                    (target_key, host, name, address, datatype, vis_bit),
                )
            else:
                cursor.execute(
                    "INSERT INTO [Symbol] ([host], [name], [address], [datatype], [visible], [modified], [error]) VALUES (?, ?, ?, ?, ?, 1, 0)",
                    (host, name, address, datatype, vis_bit),
                )
                ident = cursor.execute("SELECT @@IDENTITY").fetchone()[0]
                target_key = int(ident)
    elif "Symbol3" in tables:
        type_key = _ensure_v302_type_key(cursor, datatype)
        existing = None
        if key is not None:
            existing = cursor.execute(
                "SELECT [key] FROM [Symbol3] WHERE [key] = ?", (int(key),)
            ).fetchone()
        if existing is None:
            existing = cursor.execute(
                "SELECT [key] FROM [Symbol3] WHERE [name] = ?", (name,)
            ).fetchone()
        if existing is None and "Address" in tables:
            addr_row = cursor.execute(
                "SELECT s.[key], s.[name] FROM [Symbol3] AS s INNER JOIN [Address] AS a ON s.[key] = a.[key] WHERE a.[url] = ?",
                (address,),
            ).fetchone()
            if addr_row is not None and str(addr_row[1] or "").lower().startswith("autogen"):
                existing = (addr_row[0],)

        if existing is not None:
            target_key = int(existing[0])
            cursor.execute(
                "UPDATE [Symbol3] SET [type_key] = ?, [name] = ?, [visible] = ? WHERE [key] = ?",
                (type_key, name, vis_bit, target_key),
            )
            addr_row = cursor.execute(
                "SELECT [key] FROM [Address] WHERE [key] = ?", (target_key,)
            ).fetchone()
            if addr_row is not None:
                cursor.execute(
                    "UPDATE [Address] SET [host_key] = ?, [url] = ?, [error] = 0 WHERE [key] = ?",
                    (host, address, target_key),
                )
            else:
                cursor.execute(
                    "INSERT INTO [Address] ([key], [host_key], [url], [error]) VALUES (?, ?, ?, 0)",
                    (target_key, host, address),
                )
        else:
            created = True
            if key is not None:
                target_key = int(key)
            else:
                max_k = cursor.execute("SELECT MAX([key]) FROM [Symbol3]").fetchone()[0] or 0
                target_key = int(max_k) + 1
            cursor.execute(
                "INSERT INTO [Symbol3] ([key], [type_key], [name], [visible], [ref_type]) VALUES (?, ?, ?, ?, 0)",
                (target_key, type_key, name, vis_bit),
            )
            cursor.execute(
                "INSERT INTO [Address] ([key], [host_key], [url], [error]) VALUES (?, ?, ?, 0)",
                (target_key, host, address),
            )
    else:
        raise ValueError("SymbolTable.mdb does not contain [Symbol] or [Symbol3] table")

    _upsert_comment(cursor, tables, target_key, comment)
    return created, target_key


def upsert_symbol(
    path: str | Path,
    name: str,
    address: str,
    datatype: str = "BOOL",
    host: int = 1,
    comment: str | None = None,
    visible: bool = True,
    key: int | None = None,
    keep_backup: bool = True,
) -> dict[str, Any]:
    """Insert or update a symbol in SymbolTable.mdb atomically with backup."""
    if not name or not name.strip():
        raise ValueError("symbol name must not be empty")
    if not address or not address.strip():
        raise ValueError("symbol address must not be empty")

    source = _resolve(path)
    if not source.exists():
        raise FileNotFoundError(source)

    import pyodbc

    _ensure_jet_anchor(source)
    with tempfile.TemporaryDirectory(prefix="cxhmi-mdb-") as tmp:
        copy = Path(tmp) / source.name
        shutil.copy2(source, copy)
        copy.chmod(0o666)
        connection = pyodbc.connect(f"DRIVER={{{DRIVER}}};DBQ={copy};", autocommit=True, timeout=10)
        try:
            cursor = connection.cursor()
            tables = _table_names(cursor)
            created, target_key = _upsert_one_in_cursor(
                cursor,
                tables,
                name=name,
                address=address,
                datatype=datatype,
                host=host,
                comment=comment,
                visible=visible,
                key=key,
            )
            all_tags = _read_from_cursor(cursor)
            saved_tag = next((t for t in all_tags if t.key == target_key), None)
            norm = normalize_address(address)
            duplicates = [
                {"key": t.key, "name": t.name}
                for t in all_tags
                if t.key != target_key and normalize_address(t.address or "") == norm
            ]
        finally:
            connection.close()

        write_res = write_atomic(source, copy.read_bytes(), keep_backup=keep_backup)

    tag_obj = saved_tag or Tag(
        key=target_key,
        name=name.strip(),
        address=normalize_address(address),
        datatype=(datatype or "BOOL").strip().upper(),
        host=int(host),
        comment=comment,
        visible=visible,
    )
    result = {
        "created": created,
        "tag": tag_obj.as_dict(),
        "path": write_res["path"],
        "backup": write_res["backup"],
    }
    if duplicates:
        # Not auto-deleted: screen parts may still reference these keys.
        result["duplicates"] = duplicates
        result["warning"] = f"{len(duplicates)} other symbol(s) share address {norm}"
    return result


def batch_upsert_symbols(
    path: str | Path,
    items: list[dict[str, Any]],
    keep_backup: bool = True,
) -> dict[str, Any]:
    """Batch insert or update multiple symbols in SymbolTable.mdb in a single ODBC session."""
    source = _resolve(path)
    if not source.exists():
        raise FileNotFoundError(source)
    if not items:
        return {"results": [], "path": str(source), "backup": None}

    import pyodbc

    _ensure_jet_anchor(source)
    with tempfile.TemporaryDirectory(prefix="cxhmi-mdb-") as tmp:
        copy = Path(tmp) / source.name
        shutil.copy2(source, copy)
        copy.chmod(0o666)
        connection = pyodbc.connect(f"DRIVER={{{DRIVER}}};DBQ={copy};", autocommit=True, timeout=10)
        try:
            cursor = connection.cursor()
            tables = _table_names(cursor)
            outcomes: list[tuple[bool, int, dict[str, Any]]] = []
            for item in items:
                created, target_key = _upsert_one_in_cursor(
                    cursor,
                    tables,
                    name=str(item["name"]),
                    address=str(item["address"]),
                    datatype=str(item.get("datatype") or "BOOL"),
                    host=int(item.get("host", 1)),
                    comment=item.get("comment"),
                    visible=bool(item.get("visible", True)),
                    key=int(item["key"]) if item.get("key") is not None else None,
                )
                outcomes.append((created, target_key, item))
            all_tags = {t.key: t for t in _read_from_cursor(cursor)}
        finally:
            connection.close()

        write_res = write_atomic(source, copy.read_bytes(), keep_backup=keep_backup)

    results: list[dict[str, Any]] = []
    for created, target_key, item in outcomes:
        tag_obj = all_tags.get(target_key) or Tag(
            key=target_key,
            name=str(item["name"]),
            address=str(item["address"]),
            datatype=str(item.get("datatype") or "BOOL"),
            host=int(item.get("host", 1)),
            comment=item.get("comment"),
            visible=bool(item.get("visible", True)),
        )
        results.append({"created": created, "tag": tag_obj.as_dict(), "meta": item})

    return {
        "results": results,
        "path": write_res["path"],
        "backup": write_res["backup"],
    }


def delete_symbol(
    path: str | Path,
    name_or_key: str | int,
    keep_backup: bool = True,
) -> dict[str, Any]:
    """Delete a symbol by name or key from SymbolTable.mdb atomically with backup."""
    source = _resolve(path)
    if not source.exists():
        raise FileNotFoundError(source)

    import pyodbc

    _ensure_jet_anchor(source)
    with tempfile.TemporaryDirectory(prefix="cxhmi-mdb-") as tmp:
        copy = Path(tmp) / source.name
        shutil.copy2(source, copy)
        copy.chmod(0o666)
        connection = pyodbc.connect(f"DRIVER={{{DRIVER}}};DBQ={copy};", autocommit=True, timeout=10)
        try:
            cursor = connection.cursor()
            tables = _table_names(cursor)
            all_tags = _read_from_cursor(cursor)

            target: Tag | None = None
            if isinstance(name_or_key, int) and not isinstance(name_or_key, bool):
                target = next((t for t in all_tags if t.key == name_or_key), None)
            else:
                needle = str(name_or_key).strip()
                target = next((t for t in all_tags if t.name == needle), None)
                if target is None:
                    target = next((t for t in all_tags if t.name.lower() == needle.lower()), None)
                if target is None and needle.isdigit():
                    k_val = int(needle)
                    target = next((t for t in all_tags if t.key == k_val), None)

            if target is None or target.key is None:
                raise KeyError(f"symbol not found: {name_or_key}")

            k = target.key
            if "IOComment" in tables:
                cursor.execute("DELETE FROM [IOComment] WHERE [key] = ?", (k,))
            if "SymbolFormRelation" in tables:
                cursor.execute("DELETE FROM [SymbolFormRelation] WHERE [key] = ?", (k,))
            if "Symbol" in tables:
                cursor.execute("DELETE FROM [Symbol] WHERE [key] = ?", (k,))
            elif "Symbol3" in tables:
                if "Address" in tables:
                    cursor.execute("DELETE FROM [Address] WHERE [key] = ?", (k,))
                cursor.execute("DELETE FROM [Symbol3] WHERE [key] = ?", (k,))
        finally:
            connection.close()

        write_res = write_atomic(source, copy.read_bytes(), keep_backup=keep_backup)

    return {
        "deleted": target.as_dict(),
        "path": write_res["path"],
        "backup": write_res["backup"],
    }


def clone_form_records(
    path: str | Path,
    source_number: int,
    target_number: int,
    keep_backup: bool = False,
) -> bool:
    """Clone [Form] and [SymbolFormRelation] rows from source_number to target_number if SymbolTable.mdb exists."""
    source = _resolve(path)
    if not source.exists():
        return False

    import pyodbc

    _ensure_jet_anchor(source)
    with tempfile.TemporaryDirectory(prefix="cxhmi-mdb-") as tmp:
        copy = Path(tmp) / source.name
        shutil.copy2(source, copy)
        copy.chmod(0o666)
        connection = pyodbc.connect(f"DRIVER={{{DRIVER}}};DBQ={copy};", autocommit=True, timeout=10)
        try:
            cursor = connection.cursor()
            tables = _table_names(cursor)
            if "Form" in tables:
                src_form = cursor.execute(
                    "SELECT [lasttimehigh], [lasttimelow] FROM [Form] WHERE [number] = ?",
                    (int(source_number),),
                ).fetchone()
                if src_form is None:
                    src_form = cursor.execute(
                        "SELECT [lasttimehigh], [lasttimelow] FROM [Form]"
                    ).fetchone()
                high = int(src_form[0]) if src_form and src_form[0] is not None else 0
                low = int(src_form[1]) if src_form and src_form[1] is not None else 0
                existing_form = cursor.execute(
                    "SELECT [number] FROM [Form] WHERE [number] = ?", (int(target_number),)
                ).fetchone()
                if existing_form is not None:
                    cursor.execute(
                        "UPDATE [Form] SET [lasttimehigh] = ?, [lasttimelow] = ?, [update] = 0 WHERE [number] = ?",
                        (high, low, int(target_number)),
                    )
                else:
                    cursor.execute(
                        "INSERT INTO [Form] ([number], [lasttimehigh], [lasttimelow], [update]) VALUES (?, ?, ?, 0)",
                        (int(target_number), high, low),
                    )
            if "SymbolFormRelation" in tables:
                cols = {c.column_name.lower() for c in cursor.columns(table="SymbolFormRelation")}
                cursor.execute(
                    "DELETE FROM [SymbolFormRelation] WHERE [number] = ?", (int(target_number),)
                )
                if "refcount" in cols:
                    rows = cursor.execute(
                        "SELECT [key], [refcount] FROM [SymbolFormRelation] WHERE [number] = ?",
                        (int(source_number),),
                    ).fetchall()
                    for r in rows:
                        cursor.execute(
                            "INSERT INTO [SymbolFormRelation] ([key], [number], [refcount]) VALUES (?, ?, ?)",
                            (int(r[0]), int(target_number), int(r[1]) if r[1] is not None else 1),
                        )
                else:
                    rows = cursor.execute(
                        "SELECT [key] FROM [SymbolFormRelation] WHERE [number] = ?",
                        (int(source_number),),
                    ).fetchall()
                    for r in rows:
                        cursor.execute(
                            "INSERT INTO [SymbolFormRelation] ([key], [number]) VALUES (?, ?)",
                            (int(r[0]), int(target_number)),
                        )
        finally:
            connection.close()

        write_atomic(source, copy.read_bytes(), keep_backup=keep_backup)
    return True


def delete_form_records(
    path: str | Path,
    number: int,
    keep_backup: bool = False,
) -> bool:
    """Remove [Form], [ActiveForm], and [SymbolFormRelation] rows for a screen number if SymbolTable.mdb exists."""
    source = _resolve(path)
    if not source.exists():
        return False

    import pyodbc

    _ensure_jet_anchor(source)
    with tempfile.TemporaryDirectory(prefix="cxhmi-mdb-") as tmp:
        copy = Path(tmp) / source.name
        shutil.copy2(source, copy)
        copy.chmod(0o666)
        connection = pyodbc.connect(f"DRIVER={{{DRIVER}}};DBQ={copy};", autocommit=True, timeout=10)
        try:
            cursor = connection.cursor()
            tables = _table_names(cursor)
            for tbl in ("Form", "ActiveForm", "SymbolFormRelation"):
                if tbl in tables:
                    cursor.execute(f"DELETE FROM [{tbl}] WHERE [number] = ?", (int(number),))
        finally:
            connection.close()

        write_atomic(source, copy.read_bytes(), keep_backup=keep_backup)
    return True
