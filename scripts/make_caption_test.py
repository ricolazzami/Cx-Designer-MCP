"""Create a CSV import folder from the exported files and change one caption."""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from readers.cx_csv import read_cxd_csv, write_cxd_csv


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="docs/csv-export")
    parser.add_argument("--target", default="docs/csv-test")
    parser.add_argument("--key", default="Caption-OFF")
    parser.add_argument("--value", default="Stop Machine A (MCU)")
    args = parser.parse_args()

    source, target = Path(args.source), Path(args.target)
    target.mkdir(parents=True, exist_ok=True)
    for path in source.glob("*.csv"):
        shutil.copy2(path, target / path.name)

    caption_path = source / "Caption.csv"
    data = read_cxd_csv(caption_path)
    changed = 0
    for row in data["rows"]:
        if row.get("Property") == args.key:
            row["English"] = args.value
            changed += 1
    write_cxd_csv(target / "Caption.csv", data["header"], data["rows"], version=data["version"])
    print(f"changed {changed} row(s) -> {target / 'Caption.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())