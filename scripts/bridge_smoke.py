"""Smoke-test ui.csv_bridge against a running CX-Designer."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ui.csv_bridge import CsvBridge


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["export", "import"], default="export")
    parser.add_argument("--folder", required=True)
    args = parser.parse_args()

    bridge = CsvBridge()
    if args.mode == "export":
        folder = bridge.export_all(args.folder)
        print("exported to", folder)
    else:
        folder = bridge.import_all(args.folder)
        bridge.save()
        print("imported and saved", folder)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())