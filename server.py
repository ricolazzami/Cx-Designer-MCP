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

READ_TOOLS = [
    "project_summary", "reload_project", "list_screens", "get_screen", "list_parts", "get_part",
    "list_tags", "search_project", "validate_project", "describe_format",
    "export_csv", "csv_list_captions", "csv_list_alarms", "csv_list_strings",
    "get_comp_xml", "copy_comp_xml", "switch_screen", "take_screenshot", "live_mouse_place_part",
    "comp_new_clip", "comp_list_parts", "comp_add_part", "comp_clone_part",
    "comp_set_part_text", "comp_set_part_address",
    "comp_move_part", "comp_resize_part", "comp_delete_part",
    "convert_plc_address", "audit_plc_sync",
]
WRITE_TOOLS = [
    "commit_project", "import_csv", "csv_set_caption", "csv_upsert_alarm", "csv_upsert_string",
    "save_project", "add_screen", "set_screen_title", "update_screen", "clone_screen", "delete_screen",
    "paste_comp_xml", "upsert_tag", "delete_tag", "sync_plc_symbols",
]


def schema(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": required or [], "additionalProperties": False}


def build_tools() -> list[types.Tool]:
    return [
        types.Tool(name="project_summary", description="Summary of project model, system version, screens, parts and tags.", inputSchema=schema({})),
        types.Tool(name="reload_project", description="Reload the project files from disk and return the updated summary.", inputSchema=schema({})),
        types.Tool(name="list_screens", description="List screens with number, id, title and size.", inputSchema=schema({})),
        types.Tool(name="get_screen", description="Read one screen and its placed parts.", inputSchema=schema({"number": {"type": "integer", "minimum": 0}}, ["number"])),
        types.Tool(name="list_parts", description="List the placed parts of one screen.", inputSchema=schema({"number": {"type": "integer", "minimum": 0}}, ["number"])),
        types.Tool(name="get_part", description="Read one placed part by screen number and 0-based index.", inputSchema=schema({"number": {"type": "integer", "minimum": 0}, "index": {"type": "integer", "minimum": 0}}, ["number", "index"])),
        types.Tool(name="list_tags", description="List symbol-table tags (name, address, datatype, host, comment, visible).", inputSchema=schema({})),
        types.Tool(name="upsert_tag", description="Add or update a tag/symbol in SymbolTable.mdb (requires --allow-write).", inputSchema=schema({"name": {"type": "string", "minLength": 1}, "address": {"type": "string", "minLength": 1}, "datatype": {"type": "string"}, "host": {"type": "integer"}, "comment": {"type": "string"}, "visible": {"type": "boolean"}, "key": {"type": "integer", "minimum": 1}, "backup": {"type": "boolean"}}, ["name", "address"])),
        types.Tool(name="delete_tag", description="Delete a tag/symbol from SymbolTable.mdb by name or numeric key (requires --allow-write).", inputSchema=schema({"name": {"type": "string"}, "key": {"type": "integer", "minimum": 1}, "backup": {"type": "boolean"}})),
        types.Tool(name="convert_plc_address", description="Convert between CX-Programmer PLC address (e.g. '0.00', 'W20.05', 'D100') and CX-Designer HMI address (e.g. 'CIO/00000.00', 'WR/00020.05', 'DM/00100').", inputSchema=schema({"address": {"type": "string", "minLength": 1}, "datatype": {"type": "string"}, "host": {"type": "integer"}}, ["address"])),
        types.Tool(name="audit_plc_sync", description="Compare PLC symbols (from a .cxt/.cxp file or symbol list) against HMI SymbolTable.mdb tags and report missing or mismatched tags.", inputSchema=schema({"plc_path": {"type": "string"}, "symbols": {"type": "array", "items": {"type": "object"}}, "host": {"type": "integer"}})),
        types.Tool(name="sync_plc_symbols", description="Synchronize PLC symbols (from a .cxt/.cxp file or symbol list) into HMI SymbolTable.mdb (requires --allow-write unless dry_run=true).", inputSchema=schema({"plc_path": {"type": "string"}, "symbols": {"type": "array", "items": {"type": "object"}}, "host": {"type": "integer"}, "overwrite": {"type": "boolean"}, "dry_run": {"type": "boolean"}, "backup": {"type": "boolean"}})),
        types.Tool(name="search_project", description="Search parts and tags for a text/address value.", inputSchema=schema({"query": {"type": "string", "minLength": 1}}, ["query"])),
        types.Tool(name="validate_project", description="Check screen ids, geometry and stray parts.", inputSchema=schema({})),
        types.Tool(name="describe_format", description="Describe an .xnp/.xnb container (zip/xml/binary, entries, root).", inputSchema=schema({})),
        types.Tool(name="export_csv", description="Export all CX-Designer CSV tables to a folder (requires CX-Designer open).", inputSchema=schema({"folder": {"type": "string", "minLength": 1}}, ["folder"])),
        types.Tool(name="import_csv", description="Import all CSV tables from a folder and save (requires --allow-write and CX-Designer open). Use dry_run=true to validate only.", inputSchema=schema({"folder": {"type": "string", "minLength": 1}, "dry_run": {"type": "boolean"}, "backup": {"type": "boolean"}}, ["folder"])),
        types.Tool(name="csv_list_captions", description="List caption rows from Caption.csv in an exported CSV folder.", inputSchema=schema({"folder": {"type": "string", "minLength": 1}, "screen": {"type": "string"}, "part_id": {"type": "string"}}, ["folder"])),
        types.Tool(name="csv_set_caption", description="Update a caption row in Caption.csv in an exported CSV folder (requires --allow-write).", inputSchema=schema({"folder": {"type": "string", "minLength": 1}, "english": {"type": "string"}, "part_id": {"type": "string"}, "prop": {"type": "string"}, "screen": {"type": "string"}, "japanese": {"type": "string"}}, ["folder", "english"])),
        types.Tool(name="csv_list_alarms", description="List alarm rows from Alarm.csv in an exported CSV folder.", inputSchema=schema({"folder": {"type": "string", "minLength": 1}}, ["folder"])),
        types.Tool(name="csv_upsert_alarm", description="Add or update an alarm row in Alarm.csv in an exported CSV folder (requires --allow-write).", inputSchema=schema({"folder": {"type": "string", "minLength": 1}, "address": {"type": "string", "minLength": 1}, "message_en": {"type": "string"}, "display_type": {"type": "string"}, "priority": {"type": "string"}, "group_no": {"type": "string"}, "screen_no": {"type": "string"}, "auto_switch": {"type": "string"}, "message_ja": {"type": "string"}}, ["folder", "address", "message_en"])),
        types.Tool(name="csv_list_strings", description="List string table rows from StringTable.csv or Caption.csv (StringTable-*) in an exported CSV folder.", inputSchema=schema({"folder": {"type": "string", "minLength": 1}}, ["folder"])),
        types.Tool(name="csv_upsert_string", description="Add or update a StringTable entry by index in an exported CSV folder (requires --allow-write).", inputSchema=schema({"folder": {"type": "string", "minLength": 1}, "index": {"type": "integer", "minimum": 0}, "english": {"type": "string"}, "japanese": {"type": "string"}}, ["folder", "index", "english"])),
        types.Tool(name="save_project", description="Save the open CX-Designer project with a backup (requires --allow-write).", inputSchema=schema({"backup": {"type": "boolean"}})),
        types.Tool(name="add_screen", description="Create a new screen via CX-Designer (requires --allow-write and CX-Designer open).", inputSchema=schema({"number": {"type": "integer", "minimum": 0}, "title": {"type": "string", "minLength": 1}, "backup": {"type": "boolean"}}, ["number", "title"])),
        types.Tool(name="set_screen_title", description="Rename a screen by number offline in .IPW, or rename the active screen in CX-Designer GUI if number is omitted (requires --allow-write).", inputSchema=schema({"title": {"type": "string", "minLength": 1}, "number": {"type": "integer", "minimum": 0}, "backup": {"type": "boolean"}}, ["title"])),
        types.Tool(name="update_screen", description="Update screen properties (title, width, height, bg_color) offline in PNLPGxxx.IPW header (requires --allow-write).", inputSchema=schema({"number": {"type": "integer", "minimum": 0}, "title": {"type": "string"}, "width": {"type": "integer", "minimum": 1}, "height": {"type": "integer", "minimum": 1}, "bg_color": {"type": "integer", "minimum": 0}, "backup": {"type": "boolean"}}, ["number"])),
        types.Tool(name="clone_screen", description="Clone an existing screen (PNLPGxxx.IPW and SymbolTable.mdb form links) to a new screen number offline (requires --allow-write).", inputSchema=schema({"source_number": {"type": "integer", "minimum": 0}, "target_number": {"type": "integer", "minimum": 0}, "title": {"type": "string"}, "width": {"type": "integer", "minimum": 1}, "height": {"type": "integer", "minimum": 1}, "bg_color": {"type": "integer", "minimum": 0}, "overwrite": {"type": "boolean"}, "backup": {"type": "boolean"}}, ["source_number", "target_number"])),
        types.Tool(name="delete_screen", description="Delete a screen (PNLPGxxx.IPW and SymbolTable.mdb form records) by number offline with backup (requires --allow-write).", inputSchema=schema({"number": {"type": "integer", "minimum": 0}, "backup": {"type": "boolean"}}, ["number"])),
        types.Tool(name="switch_screen", description="Activate an open screen MDI window by number in CX-Designer GUI.", inputSchema=schema({"number": {"type": "integer", "minimum": 0}}, ["number"])),
        types.Tool(name="get_comp_xml", description="Read the nsdclip::comp XML currently on the clipboard.", inputSchema=schema({})),
        types.Tool(name="copy_comp_xml", description="Copy all objects on the active screen (Ctrl+A/C) and return the nsdclip::comp XML.", inputSchema=schema({})),
        types.Tool(name="comp_new_clip", description="Create a blank elementclip XML document for authoring parts from scratch.", inputSchema=schema({"system_version": {"type": "string"}, "annexdir": {"type": "string"}})),
        types.Tool(name="comp_list_parts", description="List parts inside an elementclip XML string.", inputSchema=schema({"xml": {"type": "string", "minLength": 1}}, ["xml"])),
        types.Tool(name="comp_add_part", description="Add a new part (label, bitlamp, bitbutton, wordbutton, commandbutton, numeralio, stringio) into elementclip XML.", inputSchema=schema({"xml": {"type": "string", "minLength": 1}, "part_type": {"type": "string", "minLength": 1}, "x": {"type": "integer", "minimum": 0}, "y": {"type": "integer", "minimum": 0}, "width": {"type": "integer", "minimum": 1}, "height": {"type": "integer", "minimum": 1}, "part_id": {"type": "string"}, "text": {"type": "string"}, "address": {"type": "string"}, "screen_number": {"type": "integer", "minimum": 0}, "hostname": {"type": "string"}, "datatype": {"type": "string"}}, ["xml", "part_type", "x", "y"])),
        types.Tool(name="comp_clone_part", description="Duplicate an existing part by ID inside elementclip XML at a new (x, y) position with optional new text/address.", inputSchema=schema({"xml": {"type": "string", "minLength": 1}, "source_id": {"type": "string", "minLength": 1}, "x": {"type": "integer", "minimum": 0}, "y": {"type": "integer", "minimum": 0}, "new_id": {"type": "string"}, "text": {"type": "string"}, "address": {"type": "string"}, "hostname": {"type": "string"}, "datatype": {"type": "string"}}, ["xml", "source_id", "x", "y"])),
        types.Tool(name="comp_set_part_text", description="Edit caption text of a part by ID inside elementclip XML.", inputSchema=schema({"xml": {"type": "string", "minLength": 1}, "part_id": {"type": "string", "minLength": 1}, "text": {"type": "string"}, "caption_index": {"type": "integer", "minimum": 0}}, ["xml", "part_id", "text"])),
        types.Tool(name="comp_set_part_address", description="Update or link symbol address of a part by ID inside elementclip XML.", inputSchema=schema({"xml": {"type": "string", "minLength": 1}, "part_id": {"type": "string", "minLength": 1}, "address": {"type": "string", "minLength": 1}, "hostname": {"type": "string"}, "datatype": {"type": "string"}}, ["xml", "part_id", "address"])),
        types.Tool(name="comp_move_part", description="Move a part (x, y) by ID inside elementclip XML.", inputSchema=schema({"xml": {"type": "string", "minLength": 1}, "part_id": {"type": "string", "minLength": 1}, "x": {"type": "integer", "minimum": 0}, "y": {"type": "integer", "minimum": 0}}, ["xml", "part_id", "x", "y"])),
        types.Tool(name="comp_resize_part", description="Resize a part (width, height) by ID inside elementclip XML.", inputSchema=schema({"xml": {"type": "string", "minLength": 1}, "part_id": {"type": "string", "minLength": 1}, "width": {"type": "integer", "minimum": 1}, "height": {"type": "integer", "minimum": 1}}, ["xml", "part_id", "width", "height"])),
        types.Tool(name="comp_delete_part", description="Remove a part by ID inside elementclip XML.", inputSchema=schema({"xml": {"type": "string", "minLength": 1}, "part_id": {"type": "string", "minLength": 1}}, ["xml", "part_id"])),
        types.Tool(name="paste_comp_xml", description="Paste an elementclip XML into the active screen (set replace=true to clear existing objects first) and save (requires --allow-write).", inputSchema=schema({"xml": {"type": "string", "minLength": 1}, "size": {"type": "integer", "minimum": 1024}, "replace": {"type": "boolean"}, "backup": {"type": "boolean"}}, ["xml"])),
        types.Tool(name="commit_project", description="Backup and save the open CX-Designer project (requires --allow-write).", inputSchema=schema({"backup": {"type": "boolean"}})),
        types.Tool(name="take_screenshot", description="Capture a screenshot of CX-Designer window or specific screen MDI for visual verification and ACC before committing.", inputSchema=schema({"number": {"type": "integer", "minimum": 0}, "output_path": {"type": "string"}, "capture_full_window": {"type": "boolean"}})),
        types.Tool(name="live_mouse_place_part", description="Visibly move mouse cursor across the screen and click-drag on CX-Designer canvas to place buttons, lamps, or labels with human-like motion.", inputSchema=schema({"part_type": {"type": "string", "minLength": 1}, "x": {"type": "integer"}, "y": {"type": "integer"}, "width": {"type": "integer"}, "height": {"type": "integer"}, "caption": {"type": "string"}, "address": {"type": "string"}, "mouse_speed": {"type": "number"}}, ["part_type"])),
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
            elif name == "reload_project":
                result = project.reload()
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
            elif name == "upsert_tag":
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                result = project.upsert_tag(
                    name=arguments["name"],
                    address=arguments["address"],
                    datatype=arguments.get("datatype", "BOOL"),
                    host=int(arguments.get("host", 1)),
                    comment=arguments.get("comment"),
                    visible=bool(arguments.get("visible", True)),
                    key=int(arguments["key"]) if arguments.get("key") is not None else None,
                    backup=bool(arguments.get("backup", True)),
                )
            elif name == "delete_tag":
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                target_id = arguments.get("key") if arguments.get("key") is not None else arguments.get("name")
                if target_id is None or (isinstance(target_id, str) and not target_id.strip()):
                    raise ValueError("provide 'name' or 'key' to delete_tag")
                result = project.delete_tag(
                    target_id,
                    backup=bool(arguments.get("backup", True)),
                )
            elif name == "convert_plc_address":
                result = project.convert_plc_address(
                    arguments["address"],
                    datatype=arguments.get("datatype"),
                    host=int(arguments.get("host", 1)),
                )
            elif name == "audit_plc_sync":
                result = project.audit_plc_sync(
                    plc_path=arguments.get("plc_path"),
                    symbols=arguments.get("symbols"),
                    host=int(arguments.get("host", 1)),
                )
            elif name == "sync_plc_symbols":
                dry_run = bool(arguments.get("dry_run", False))
                if not dry_run and not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                result = project.sync_plc_symbols(
                    plc_path=arguments.get("plc_path"),
                    symbols=arguments.get("symbols"),
                    host=int(arguments.get("host", 1)),
                    overwrite=bool(arguments.get("overwrite", True)),
                    dry_run=dry_run,
                    backup=bool(arguments.get("backup", True)),
                )
            elif name == "search_project":
                result = project.search(arguments["query"])
            elif name == "validate_project":
                result = project.validate()
            elif name == "describe_format":
                result = project.describe_xnp()
            elif name == "export_csv":
                from ui.csv_bridge import CsvBridge
                result = {"ok": True, "folder": str(CsvBridge(nsd_path).export_all(arguments["folder"]))}
            elif name == "csv_list_captions":
                from readers.cx_csv import list_captions
                rows = list_captions(arguments["folder"], screen=arguments.get("screen"), part_id=arguments.get("part_id"))
                result = {"ok": True, "count": len(rows), "rows": rows}
            elif name == "csv_set_caption":
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                from readers.cx_csv import update_caption_file
                res = update_caption_file(
                    arguments["folder"],
                    english=arguments["english"],
                    part_id=arguments.get("part_id"),
                    prop=arguments.get("prop"),
                    screen=arguments.get("screen"),
                    japanese=arguments.get("japanese"),
                )
                result = {"ok": True, **res}
            elif name == "csv_list_alarms":
                from readers.cx_csv import list_alarms
                rows = list_alarms(arguments["folder"])
                result = {"ok": True, "count": len(rows), "rows": rows}
            elif name == "csv_upsert_alarm":
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                from readers.cx_csv import upsert_alarm_file
                res = upsert_alarm_file(
                    arguments["folder"],
                    address=arguments["address"],
                    message_en=arguments["message_en"],
                    display_type=arguments.get("display_type", "lowalarm"),
                    priority=arguments.get("priority", "1"),
                    group_no=arguments.get("group_no", "0"),
                    screen_no=arguments.get("screen_no", "0"),
                    auto_switch=arguments.get("auto_switch", "OFF"),
                    message_ja=arguments.get("message_ja", ""),
                )
                result = {"ok": True, **res}
            elif name == "csv_list_strings":
                from readers.cx_csv import list_strings
                rows = list_strings(arguments["folder"])
                result = {"ok": True, "count": len(rows), "rows": rows}
            elif name == "csv_upsert_string":
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                from readers.cx_csv import upsert_string_file
                res = upsert_string_file(
                    arguments["folder"],
                    index=int(arguments["index"]),
                    english=arguments["english"],
                    japanese=arguments.get("japanese", ""),
                )
                result = {"ok": True, **res}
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
                    project.reload()
                    result = {"ok": True, "folder": str(folder), "saved": True, "backup": saved}
            elif name == "save_project":
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                from safety import backup_project
                from ui.csv_bridge import CsvBridge
                saved = backup_project(project.path) if arguments.get("backup", True) else None
                CsvBridge(nsd_path).save()
                project.reload()
                result = {"ok": True, "saved": True, "backup": saved}
            elif name in {"get_comp_xml", "copy_comp_xml"}:
                from ui.comp_bridge import CompBridge
                bridge = CompBridge(nsd_path)
                xml = bridge.copy_active() if name == "copy_comp_xml" else bridge.extract_xml(bridge.read())
                result = {"ok": True, "xml": xml.decode("utf-8", "replace")}
            elif name == "comp_new_clip":
                import comp_editor
                new_xml = comp_editor.new_clip(
                    system_version=arguments.get("system_version", "200"),
                    annexdir=arguments.get("annexdir", ""),
                )
                result = {"ok": True, "xml": new_xml}
            elif name == "comp_list_parts":
                import comp_editor
                result = {"ok": True, "parts": comp_editor.list_parts(arguments["xml"])}
            elif name == "comp_add_part":
                import comp_editor
                new_xml = comp_editor.add_part(
                    arguments["xml"],
                    part_type=arguments["part_type"],
                    x=arguments["x"],
                    y=arguments["y"],
                    width=arguments.get("width", 100),
                    height=arguments.get("height", 40),
                    part_id=arguments.get("part_id"),
                    text=arguments.get("text"),
                    address=arguments.get("address"),
                    screen_number=arguments.get("screen_number"),
                    hostname=arguments.get("hostname", "HOST1"),
                    datatype=arguments.get("datatype"),
                )
                result = {"ok": True, "xml": new_xml}
            elif name == "comp_clone_part":
                import comp_editor
                new_xml = comp_editor.clone_part(
                    arguments["xml"],
                    source_id=arguments["source_id"],
                    x=arguments["x"],
                    y=arguments["y"],
                    new_id=arguments.get("new_id"),
                    text=arguments.get("text"),
                    address=arguments.get("address"),
                    hostname=arguments.get("hostname", "HOST1"),
                    datatype=arguments.get("datatype", "BOOL"),
                )
                result = {"ok": True, "xml": new_xml}
            elif name == "comp_set_part_text":
                import comp_editor
                new_xml = comp_editor.set_part_text(arguments["xml"], arguments["part_id"], arguments["text"], arguments.get("caption_index", 0))
                result = {"ok": True, "xml": new_xml}
            elif name == "comp_set_part_address":
                import comp_editor
                new_xml = comp_editor.set_part_address(arguments["xml"], arguments["part_id"], arguments["address"], arguments.get("hostname", "HOST1"), arguments.get("datatype", "BOOL"))
                result = {"ok": True, "xml": new_xml}
            elif name == "comp_move_part":
                import comp_editor
                new_xml = comp_editor.move_part(arguments["xml"], arguments["part_id"], arguments["x"], arguments["y"])
                result = {"ok": True, "xml": new_xml}
            elif name == "comp_resize_part":
                import comp_editor
                new_xml = comp_editor.resize_part(arguments["xml"], arguments["part_id"], arguments["width"], arguments["height"])
                result = {"ok": True, "xml": new_xml}
            elif name == "comp_delete_part":
                import comp_editor
                new_xml = comp_editor.delete_part(arguments["xml"], arguments["part_id"])
                result = {"ok": True, "xml": new_xml}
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
                raw_size = arguments.get("size")
                size = bridge.paste_xml(
                    xml,
                    size=int(raw_size) if raw_size is not None else None,
                    replace=bool(arguments.get("replace", False)),
                )
                bridge.designer.main().type_keys("^s")
                project.reload()
                result = {"ok": True, "xml_bytes": size, "replaced": bool(arguments.get("replace", False)), "saved": True, "backup": saved}
            elif name == "switch_screen":
                from ui.screen_bridge import ScreenBridge
                result = {"ok": True, **ScreenBridge(nsd_path, project=project.path).switch_screen(int(arguments["number"]))}
            elif name == "take_screenshot":
                from ui.screen_bridge import ScreenBridge
                bridge = ScreenBridge(nsd_path, project=project.path)
                result = bridge.capture_screenshot(
                    number=arguments.get("number"),
                    output_path=arguments.get("output_path"),
                    capture_full_window=bool(arguments.get("capture_full_window", False)),
                )
            elif name == "live_mouse_place_part":
                from live_mouse import live_mouse_place_part
                result = live_mouse_place_part(
                    part_type=arguments["part_type"],
                    x=int(arguments.get("x", 150)),
                    y=int(arguments.get("y", 150)),
                    width=int(arguments.get("width", 90)),
                    height=int(arguments.get("height", 50)),
                    caption=arguments.get("caption", ""),
                    address=arguments.get("address", ""),
                    mouse_speed=float(arguments.get("mouse_speed", 0.5)),
                )
            elif name == "update_screen":
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                result = project.update_screen(
                    int(arguments["number"]),
                    title=arguments.get("title"),
                    width=int(arguments["width"]) if arguments.get("width") is not None else None,
                    height=int(arguments["height"]) if arguments.get("height") is not None else None,
                    bg_color=int(arguments["bg_color"]) if arguments.get("bg_color") is not None else None,
                    backup=bool(arguments.get("backup", True)),
                )
            elif name == "clone_screen":
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                result = project.clone_screen(
                    int(arguments["source_number"]),
                    int(arguments["target_number"]),
                    title=arguments.get("title"),
                    width=int(arguments["width"]) if arguments.get("width") is not None else None,
                    height=int(arguments["height"]) if arguments.get("height") is not None else None,
                    bg_color=int(arguments["bg_color"]) if arguments.get("bg_color") is not None else None,
                    overwrite=bool(arguments.get("overwrite", False)),
                    backup=bool(arguments.get("backup", True)),
                )
            elif name == "delete_screen":
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                result = project.delete_screen(
                    int(arguments["number"]),
                    backup=bool(arguments.get("backup", True)),
                )
            elif name in {"add_screen", "set_screen_title"}:
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                if name == "set_screen_title" and arguments.get("number") is not None:
                    result = project.update_screen(
                        int(arguments["number"]),
                        title=arguments["title"],
                        backup=bool(arguments.get("backup", True)),
                    )
                else:
                    from safety import backup_project
                    from ui.screen_bridge import ScreenBridge
                    saved = backup_project(project.path) if arguments.get("backup", True) else None
                    bridge = ScreenBridge(nsd_path)
                    if name == "add_screen":
                        changed = bridge.add_screen(arguments["number"], arguments["title"])
                    else:
                        changed = bridge.set_screen_title(arguments["title"])
                    bridge.designer.main().type_keys("^s")
                    project.reload()
                    result = {"ok": True, **changed, "saved": True, "backup": saved}
            elif name == "commit_project":
                if not allow_write:
                    raise PermissionError("Penulisan dinonaktifkan. Jalankan server dengan --allow-write.")
                result = project.commit(backup=bool(arguments.get("backup", True)), nsd_path=nsd_path)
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
