"""Print the schema and first rows of exported CX-Designer CSV files."""
from __future__ import annotations

import argparse
import csv
import io
from pathlib import Path


def decode(data: bytes) -> tuple[str, str]:
    for encoding in ("utf-8-sig", "utf-16", "cp932", "latin-1"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" not in text[:200]:
            return text, encoding
    return data.decode("latin-1"), "latin-1"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", default="docs/csv-export")
    parser.add_argument("--rows", type=int, default=3)
    args = parser.parse_args()

    folder = Path(args.folder)
    for path in sorted(folder.glob("*.csv")):
        text, encoding = decode(path.read_bytes())
        lines = text.splitlines()
        sample = next((line for line in lines if "," in line or "\t" in line), "")
        delimiter = "\t" if sample.count("\t") > sample.count(",") else ","
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        rows = []
        for index, row in enumerate(reader):
            rows.append(row)
            if index >= args.rows:
                break
        print("=" * 70)
        print(path.name, "encoding=", encoding, "delimiter=", repr(delimiter), "lines=", len(lines))
        for row in rows:
            print("  ", row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())