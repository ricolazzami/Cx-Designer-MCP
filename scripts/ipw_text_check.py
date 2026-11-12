"""Search .IPW files for UTF-16 text and report offsets."""
from __future__ import annotations

import argparse
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", required=True)
    parser.add_argument("--text", action="append", required=True)
    args = parser.parse_args()

    folder = Path(args.folder)
    for path in sorted(folder.glob("*.IPW")) + sorted(folder.glob("*.ipw")):
        data = path.read_bytes()
        for text in args.text:
            offset = data.find(text.encode("utf-16le"))
            if offset >= 0:
                print(f"{path.name}: {text!r} at 0x{offset:06x}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())