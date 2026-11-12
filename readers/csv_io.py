"""CSV import/export for CX-Designer text tables.

CX-Designer can export and import Caption.csv, StringTable.csv, Alarm.csv and
ConfirmDialog.csv (text and attributes only, never geometry).
"""
from __future__ import annotations

import csv
from pathlib import Path


def detect_delimiter(sample: str) -> str:
    return "\t" if sample.count("\t") >= sample.count(",") else ","


def read_csv(path: str | Path) -> list[dict[str, str]]:
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    if not text.strip():
        return []
    delimiter = detect_delimiter(text.splitlines()[0])
    return list(csv.DictReader(text.splitlines(), delimiter=delimiter))


def write_csv(path: str | Path, rows: list[dict[str, str]], delimiter: str = ",") -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        if not rows:
            return
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()), delimiter=delimiter)
        writer.writeheader()
        writer.writerows(rows)
