"""MCP stdio server for inspecting CX-Designer HMI projects.

Run from multi-plc-agent as the ``cx-designer`` backend; the router adds the
``omron_hmi_`` prefix to every tool name.
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

try:
    from mcp import types
    from mcp.server.lowlevel import Server
    from mcp.server.stdio import stdio_server
except ImportError as exc:  # pragma: no cover
    raise ImportError("Install the MCP Python package with: pip install mcp") from exc

from api import HmiError, SafeHmiProject

READ_TOOLS = ["project_summary", "list_screens", "get_screen", "list_parts", "get_part",
              "list_tags", "search_project", "validate_project", "describe_format",
              "export_csv", "get_comp_xml", "copy_comp_xml"]
WRITE_TOOLS = ["commit_project", "import_csv", "save_project", "add_screen", "set_screen_title",
               "paste_comp_xml"]


def schema(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required or [], "additionalProperties": False}


def build_tools() -> list[types.Tool]:
    return [
        types.Tool(name="project_summary", description="Summary of project model, system version, screens, parts and tags.", inputSchema=schema({})),
        types.Tool(name="list_screens", description="List screens with number, id, title and size.", inputSchema=schema({})),
        types.Tool(name="get_screen", description="Read one screen and its placed parts.", inputSchema=schema({"number": {"type": "integer", "minimum": 0}}, ["number"])),
        types.Tool(name="list_parts", description="List the placed parts of one screen.", inputSchema=schema({"number": {"type": "integer", "minimum": 0}}, ["number"])),
        types.Tool(name="get_part", description="Read one placed part by screen number and 0-based index.", inputSchema=schema({"number": {"type": "integer", "minimum": 0}, "index": {"type": "integer", "minimum": 0}}, ["number", "index"])),
        types.Tool(name="list_tags", description="List symbol-table tags (name, address, datatype).", inputSchema=schema({})),
        types.Tool(name="search_project", description="Search parts and tags for a text/address value.", inputSchema=schema({"query": {"type": "string", "minLength": 1}}, ["query"])),
        types.Tool(name="validate_project", description="Check screen ids, geometry and stray parts.", inputSchema=schema({})),
        types.Tool(name="describe_format", description="Describe an .xnp/.xnb container (zip/xml/binary, entries, root).", inputSchema=schema({})),
        types.Tool(name="export_csv", description="Export all CX-Designer CSV tables to a folder (requires CX-Designer open).", inputSchema=schema({"folder": {"type": "string", "minLength": 1}}, ["folder"])),
        types.Tool(name="import_csv", description="Import all CSV tables from a folder and save (requires --allow-write and CX-Designer open). Use dry_run=true to validate only.", inputSchema=schema({"folder": {"type": "string", "minLength": 1}, "dry_run": {"type": "boolean"}, "backup": {"type": "boolean"}}, ["folder"])),
        types.Tool(name="save_project", description="Save the open CX-Designer project with a backup (requires --allow-write).", inputSchema=schema({"backup": {"type": "boolean"}})),
        types.Tool(name="add_screen", description="Create a new screen via CX-Designer (requires --allow-write and CX-Designer open).", inputSchema=schema({"number": {"type": "integer", "minimum": 0}, "title": {"type": "string", "minLength": 1}, "backup": {"type": "boolean"}}, ["number", "title"])),
        types.Tool(name="set_screen_title", description="Rename the active screen through Screen/Sheet Properties (requires --allow-write).", inputSchema=schema({"title": {"type": "string", "minLength": 1}, "backup": {"type": "boolean"}}, ["title"])),
        types.Tool(name="get_comp_xml", description="Read the nsdclip::comp XML currently on the clipboard.", inputSchema=schema({})),
        types.Tool(name="copy_comp_xml", description="Copy all objects on the active screen (Ctrl+A/C) and return the nsdclip::comp XML.", inputSchema=schema({})),
        types.Tool(name="paste_comp_xml", description="Paste an elementclip XML into the active screen and save (requires --allow-write).", inputSchema=schema({"xml": {"type": "string", "minLength": 1}, "size": {"type": "integer", "minimum": 1024}, "backup": {"type": "boolean"}}, ["xml"])),
        types.Tool(name="commit_project", description="Save pending changes with backup (requires --allow-write).", inputSchema=schema({})),
    ]


def create_server(project_path: str | Path, allow_write: bool = False, nsd_path: str | Path | None = None) -> Server:
    project = SafeHmiProject(project_path, allow_write=allow_write)
    tools = build_tools()

    async def list_tools(_ctx: Any = None, _params: Any = None) -> types.ListToolsResult:
        return types.ListToolsResult(tools=tools)

    async def call_tool(_ctx: Any, params: Any) -> types.CallToolResult:
        name = params.name
        arguments = params.arguments or {}
        try:
            if name == "project_summary":
                result = project.summary()
            elif name == "list_screens":
                result = project.list_screens()
            elif name == "get_screen":
                result = project.get_screen(arguments["number"])
            elif name == "list_parts":
                result = project.list_parts(arguments["number"])
            elif name == "get_part":
                result = project.get_part(arguments["number"], arguments["index"])
            elif name == "list_tags":
                result = project.list_tags()
            elif name == "search_project":
                result = project.search(arguments["query"])
            elif name == "validate_project":
                result = project.validate()
            elif name == "describe_format":
                result = project.describe_xnp()
            elif name == "export_csv":
                from ui.csv_bridge import CsvBridge
                result = {"ok": True, "folder": str(CsvBridge(nsd_path).export_all(arguments["folder"]))}
            elif name == "import_csv":
                folder = arguments["folder"]
                if arguments.get("dry_run"):
                    from readers.cx_csv import summarize_folder
                    result = {"ok": True, "dry_run": True, "files": summarize_folder(folder)}
                else:
                    if not allow_write:
                        raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                    from safety import backup_project
                    from ui.csv_bridge import CsvBridge
                    saved = backup_project(project.path) if arguments.get("backup", True) else None
                    bridge = CsvBridge(nsd_path)
                    bridge.import_all(folder)
                    bridge.save()
                    result = {"ok": True, "folder": str(folder), "saved": True, "backup": saved}
            elif name == "save_project":
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                from safety import backup_project
                from ui.csv_bridge import CsvBridge
                saved = backup_project(project.path) if arguments.get("backup", True) else None
                CsvBridge(nsd_path).save()
                result = {"ok": True, "saved": True, "backup": saved}
            elif name in {"get_comp_xml", "copy_comp_xml"}:
                from ui.comp_bridge import CompBridge
                bridge = CompBridge(nsd_path)
                xml = bridge.copy_active() if name == "copy_comp_xml" else bridge.extract_xml(bridge.read())
                result = {"ok": True, "xml": xml.decode("utf-8", "replace")}
            elif name == "paste_comp_xml":
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                from xml.etree import ElementTree as ET
                from safety import backup_project
                from ui.comp_bridge import CompBridge
                xml = arguments["xml"]
                root = ET.fromstring(xml)
                if root.tag != "elementclip":
                    raise ValueError(f"expected elementclip XML, got {root.tag}")
                saved = backup_project(project.path) if arguments.get("backup", True) else None
                bridge = CompBridge(nsd_path)
                size = bridge.paste_xml(xml, int(arguments.get("size", 12288)))
                bridge.designer.main().type_keys("^s")
                result = {"ok": True, "xml_bytes": size, "saved": True, "backup": saved}
            elif name in {"add_screen", "set_screen_title"}:
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                from safety import backup_project
                from ui.screen_bridge import ScreenBridge
                saved = backup_project(project.path) if arguments.get("backup", True) else None
                bridge = ScreenBridge(nsd_path)
                if name == "add_screen":
                    changed = bridge.add_screen(arguments["number"], arguments["title"])
                else:
                    changed = bridge.set_screen_title(arguments["title"])
                bridge.designer.main().type_keys("^s")
                result = {"ok": True, **changed, "saved": True, "backup": saved}
            elif name == "commit_project":
                result = project.commit()
            else:
                raise ValueError(f"unknown tool: {name}")
            return types.CallToolResult(content=[types.TextContent(text=json.dumps(result, ensure_ascii=False, default=str))])
        except Exception as exc:
            return types.CallToolResult(
                content=[types.TextContent(text=json.dumps({"error": str(exc)}, ensure_ascii=False))],
                isError=True,
            )

    return Server("omron-cx-designer", version="0.1.0", on_list_tools=list_tools, on_call_tool=call_tool)


async def _run(project_path: Path, allow_write: bool, nsd_path: Path | None = None) -> None:
    server = create_server(project_path, allow_write, nsd_path=nsd_path)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP server for Omron CX-Designer HMI projects")
    parser.add_argument("--project", type=Path, default=Path("project/Tutorial_A.IPP"))
    parser.add_argument("--allow-write", action="store_true", help="Enable commit tools")
    parser.add_argument("--nsd", type=Path, default=None, help="Path to nsd.exe (GUI bridge)")
    args = parser.parse_args()
    try:
        asyncio.run(_run(args.project, args.allow_write, args.nsd))
    except (OSError, HmiError) as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
