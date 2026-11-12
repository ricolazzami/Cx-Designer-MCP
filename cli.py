"""Command-line helper for CX-Designer project inspection."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from api import SafeHmiProject


def _project(args) -> SafeHmiProject:
    return SafeHmiProject(args.file, allow_write=False)


def cmd_summary(args) -> None:
    print(json.dumps(_project(args).summary(), ensure_ascii=False, indent=2))


def cmd_screens(args) -> None:
    for screen in _project(args).list_screens():
        print(f"{screen['number']:>4}  {screen['id']!s:<6} {screen['width']}x{screen['height']} "
              f"{screen['part_count']:>3} parts  {screen['title']}")


def cmd_screen(args) -> None:
    print(json.dumps(_project(args).get_screen(args.number), ensure_ascii=False, indent=2))


def cmd_parts(args) -> None:
    for part in _project(args).list_parts(args.number):
        print(f"[{part['index']:>3}] {part['tag']:<12} x={part['x']} y={part['y']} "
              f"w={part['width']} h={part['height']} {part.get('caption') or ''}")


def cmd_tags(args) -> None:
    for tag in _project(args).list_tags():
        print(f"{tag['name']:<24} {tag['address']:<16} {tag['datatype']}")


def cmd_search(args) -> None:
    print(json.dumps(_project(args).search(args.query), ensure_ascii=False, indent=2))


def cmd_validate(args) -> None:
    print(json.dumps(_project(args).validate(), ensure_ascii=False, indent=2))


def cmd_describe(args) -> None:
    print(json.dumps(_project(args).describe_xnp(), ensure_ascii=False, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(description="CX-Designer HMI inspection CLI")
    parser.add_argument("-f", "--file", required=True, help="Path to .ipp / .nsz / .ipw / .xnp project")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("summary").set_defaults(func=cmd_summary)
    sub.add_parser("screens").set_defaults(func=cmd_screens)
    p_screen = sub.add_parser("screen"); p_screen.add_argument("number", type=int); p_screen.set_defaults(func=cmd_screen)
    p_parts = sub.add_parser("parts"); p_parts.add_argument("number", type=int); p_parts.set_defaults(func=cmd_parts)
    sub.add_parser("tags").set_defaults(func=cmd_tags)
    p_search = sub.add_parser("search"); p_search.add_argument("query"); p_search.set_defaults(func=cmd_search)
    sub.add_parser("validate").set_defaults(func=cmd_validate)
    sub.add_parser("describe").set_defaults(func=cmd_describe)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return 0
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
