"""Dump the subtree under a control whose window text matches a pattern."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from pywinauto import Application

DEFAULT_NSD = r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\nsd.exe"


def walk(wrapper, depth: int, max_depth: int, rows: list[dict]) -> None:
    if depth > max_depth:
        return
    try:
        children = wrapper.children()
    except Exception:
        return
    for child in children:
        try:
            rows.append({
                "depth": depth,
                "class": child.class_name(),
                "id": child.control_id(),
                "text": child.window_text(),
                "visible": child.is_visible(),
                "enabled": child.is_enabled(),
            })
        except Exception:
            continue
        walk(child, depth + 1, max_depth, rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--nsd", default=DEFAULT_NSD)
    parser.add_argument("--text", required=True)
    parser.add_argument("--depth", type=int, default=8)
    parser.add_argument("--out", default="docs/ui-subtree.json")
    args = parser.parse_args()

    app = Application(backend="win32").connect(path=args.nsd, timeout=15)
    root = None
    for window in app.windows():
        for control in window.descendants():
            try:
                if control.is_visible() and args.text.lower() in control.window_text().lower():
                    root = control
                    break
            except Exception:
                continue
        if root:
            break
    if root is None:
        raise SystemExit(f"control not found: {args.text}")

    rows: list[dict] = []
    walk(root, 1, args.depth, rows)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"root": root.window_text(), "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    for row in rows:
        text = row["text"]
        print("  " * row["depth"] + f"{row['class']} id={row['id']} visible={row['visible']} text={text!r}")
    print("wrote", out.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())