"""Smoke-test ScreenBridge: add a screen, rename it, save."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ui.screen_bridge import ScreenBridge


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--number", type=int, default=5)
    parser.add_argument("--title", default="MCU Screen 5")
    parser.add_argument("--rename", default="MCU Screen 5 Renamed")
    args = parser.parse_args()

    bridge = ScreenBridge()
    print("add:", bridge.add_screen(args.number, args.title))
    time.sleep(1.0)
    print("title:", bridge.set_screen_title(args.rename))
    time.sleep(0.5)
    bridge.designer.main().type_keys("^s")
    time.sleep(2.0)
    print("windows:", [(w.window_text(), w.class_name()) for w in bridge.app.windows() if w.is_visible()])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())