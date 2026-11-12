"""Reader/writer for CX-Designer CSV exports.

CX-Designer writes UTF-16 text with a leading version line (`CXDVER1`, `PRJ`)
followed by a quoted comma-separated header and rows. Text and attributes are
covered; geometry is not.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

VERSION_PREFIXES = ("CXDVER", "PRJ")


def _decode(data: bytes) -> tuple[str, str]:
    for encoding in ("utf-16", "utf-8-sig", "cp932", "latin-1"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" not in text[:200]:
            return text, encoding
    return data.decode("latin-1"), "latin-1"


def read_cxd_csv(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    text, encoding = _decode(path.read_bytes())
    lines = text.splitlines()
    version = None
    header_index = 0
    for index, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        candidate = stripped.strip('"')
        if index == 0 and candidate.startswith(VERSION_PREFIXES):
            version = candidate
            continue
        if "," in line or "\t" in line:
            header_index = index
            break
        version = candidate
    sample = next((line for line in lines if "," in line or "\t" in line), "")
    delimiter = "\t" if sample.count("\t") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO("\n".join(lines[header_index:])), delimiter=delimiter)
    rows = [dict(row) for row in reader]
    return {
        "path": str(path),
        "encoding": encoding,
        "version": version,
        "delimiter": delimiter,
        "header": reader.fieldnames or [],
        "rows": rows,
    }


def write_cxd_csv(path: str | Path, header: list[str], rows: list[dict[str, Any]], version: str | None = None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.StringIO()
    if version:
        buffer.write(version + "\r\n")
    writer = csv.DictWriter(buffer, fieldnames=header, extrasaction="ignore", quoting=csv.QUOTE_MINIMAL)
    writer.writeheader()
    for row in rows:
        writer.writerow({key: row.get(key, "") for key in header})
    path.write_bytes(buffer.getvalue().encode("utf-16"))
    return path


def summarize_folder(folder: str | Path) -> list[dict[str, Any]]:
    """Parse every CSV in a folder and return a compact validation report."""
    report: list[dict[str, Any]] = []
    for path in sorted(Path(folder).glob("*.csv")):
        try:
            data = read_cxd_csv(path)
            report.append({
                "file": path.name,
                "version": data["version"],
                "rows": len(data["rows"]),
                "header": data["header"],
            })
        except Exception as error:
            report.append({"file": path.name, "error": str(error)})
    return report


def caption_by_key(rows: list[dict[str, Any]], key: str) -> dict[str, Any] | None:
    for row in rows:
        if row.get("Property") == key:
            return row
    return None


def set_caption(rows: list[dict[str, Any]], key: str, english: str) -> bool:
    row = caption_by_key(rows, key)
    if row is None:
        return False
    row["English"] = english
    return True