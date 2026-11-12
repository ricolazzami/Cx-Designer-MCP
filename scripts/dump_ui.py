"""Dump the visible window/control tree of a running CX-Designer process.

Usage:
    python scripts/dump_ui.py --out docs/ui-tree.txt [--title Option]
"""
from __future__ import annotations

import argparse
from pathlib import Path

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def walk(wrapper, indent: int, lines: list[str]) -> None:
    try:
        children = wrapper.children()
    except Exception:
        children = []
    for child in children:
        try:
            text = child.window_text()
        except Exception:
            text = "?"
        try:
            cls = child.class_name()
            cid = child.control_id()
            visible = child.is_visible()
            enabled = child.is_enabled()
        except Exception:
            cls = cid = visible = enabled = "?"
        lines.append(f"{'  ' * indent}{cls} id={cid} visible={visible} enabled={enabled} text={text!r}")
        if indent < 4:
            walk(child, indent + 1, lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--out", default="docs/ui-tree.txt")
    parser.add_argument("--title", default=None, help="Only dump windows whose title contains this")
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    lines: list[str] = []
    for window in app.windows():
        try:
            if not window.is_visible():
                continue
        except Exception:
            continue
        title = window.window_text()
        if args.title and args.title.lower() not in title.lower():
            continue
        lines.append(f"WINDOW class={window.class_name()} title={title!r}")
        walk(window, 1, lines)
        lines.append("")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"windows dumped: {len(lines)} lines -> {out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
