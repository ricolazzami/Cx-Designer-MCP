"""Create one screen through ScreenBridge."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ui.screen_bridge import ScreenBridge


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--number", type=int, required=True)
    parser.add_argument("--title", required=True)
    args = parser.parse_args()
    bridge = ScreenBridge()
    print(bridge.add_screen(args.number, args.title))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())