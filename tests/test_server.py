import asyncio
import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import server  # noqa: E402

CX = Path(r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer")
TUTORIAL_IPP = CX / "Manual/SampleProjectData/Tutorial_A.IPP"
EXPORT = ROOT / "docs" / "csv-export"


def test_tool_catalog_matches_read_write_lists():
    tools = server.build_tools()
    tool_names = [t.name for t in tools]
    expected = set(server.READ_TOOLS) | set(server.WRITE_TOOLS)
    assert set(tool_names) == expected
    assert len(tool_names) == len(expected)


@pytest.mark.skipif(not TUTORIAL_IPP.exists(), reason="Tutorial_A sample not installed")
def test_server_comp_and_csv_tools(tmp_path):
    shutil.copy2(EXPORT / "Caption.csv", tmp_path / "Caption.csv")
    shutil.copy2(EXPORT / "Alarm.csv", tmp_path / "Alarm.csv")

    srv_ro = server.create_server(TUTORIAL_IPP, allow_write=False)

    async def invoke(srv, name: str, arguments: dict | None = None):
        handler = srv.get_request_handler("tools/call").handler
        result = await handler(None, SimpleNamespace(name=name, arguments=arguments or {}))
        payload = json.loads(result.content[0].text)
        return result.is_error, payload

    err, summary = asyncio.run(invoke(srv_ro, "project_summary"))
    assert not err
    assert summary["screens"] == 5

    err, clip_res = asyncio.run(invoke(srv_ro, "comp_new_clip", {"system_version": "840"}))
    assert not err
    xml = clip_res["xml"]

    err, add_res = asyncio.run(
        invoke(
            srv_ro,
            "comp_add_part",
            {"xml": xml, "part_type": "bitbutton", "x": 20, "y": 30, "text": "START", "address": "CIO/00000.01"},
        )
    )
    assert not err
    xml2 = add_res["xml"]

    err, clone_res = asyncio.run(
        invoke(
            srv_ro,
            "comp_clone_part",
            {"xml": xml2, "source_id": "PB0001", "x": 140, "y": 30, "text": "STOP", "address": "CIO/00000.02"},
        )
    )
    assert not err
    xml3 = clone_res["xml"]

    err, list_res = asyncio.run(invoke(srv_ro, "comp_list_parts", {"xml": xml3}))
    assert not err
    assert len(list_res["parts"]) == 2

    # Write tools must fail when allow_write=False
    err, denied = asyncio.run(
        invoke(srv_ro, "csv_set_caption", {"folder": str(tmp_path), "english": "Blocked", "part_id": "LBL0005"})
    )
    assert err is True
    assert "allow-write" in denied["error"]

    # Write tools succeed when allow_write=True
    srv_rw = server.create_server(TUTORIAL_IPP, allow_write=True)
    err, updated = asyncio.run(
        invoke(
            srv_rw,
            "csv_set_caption",
            {"folder": str(tmp_path), "english": "Target Value", "screen": "0", "part_id": "LBL0005", "prop": "Caption"},
        )
    )
    assert not err
    assert updated["updated"]["English"] == "Target Value"

    err, alarm_res = asyncio.run(
        invoke(
            srv_rw,
            "csv_upsert_alarm",
            {"folder": str(tmp_path), "address": "HOST1:00009.00", "message_en": "Emergency Stop"},
        )
    )
    assert not err
    assert alarm_res["created"] is True


@pytest.mark.skipif(not TUTORIAL_IPP.exists(), reason="Tutorial_A sample not installed")
def test_server_upsert_and_delete_tag_tools(tmp_path):
    proj_dir = tmp_path / "Tutorial_A"
    shutil.copytree(TUTORIAL_IPP.with_suffix(""), proj_dir)
    ipp_copy = tmp_path / "Tutorial_A.IPP"
    shutil.copy2(TUTORIAL_IPP, ipp_copy)

    async def invoke(srv, name: str, arguments: dict | None = None):
        handler = srv.get_request_handler("tools/call").handler
        result = await handler(None, SimpleNamespace(name=name, arguments=arguments or {}))
        payload = json.loads(result.content[0].text)
        return result.is_error, payload

    srv_ro = server.create_server(ipp_copy, allow_write=False)
    err, denied = asyncio.run(
        invoke(srv_ro, "upsert_tag", {"name": "VALVE_1", "address": "CIO/00002.00"})
    )
    assert err is True
    assert "allow-write" in denied["error"]

    srv_rw = server.create_server(ipp_copy, allow_write=True)
    err, added = asyncio.run(
        invoke(
            srv_rw,
            "upsert_tag",
            {
                "name": "VALVE_1",
                "address": "CIO/00002.00",
                "datatype": "BOOL",
                "host": 1,
                "comment": "Inlet Valve Solenoid",
                "backup": False,
            },
        )
    )
    assert not err
    assert added["created"] is True
    assert added["tag"]["name"] == "VALVE_1"
    assert added["tag"]["comment"] == "Inlet Valve Solenoid"

    err, hits = asyncio.run(invoke(srv_rw, "search_project", {"query": "Solenoid"}))
    assert not err
    assert any(h["type"] == "tag" and h["name"] == "VALVE_1" for h in hits)

    err, deleted = asyncio.run(
        invoke(srv_rw, "delete_tag", {"name": "VALVE_1", "backup": False})
    )
    assert not err
    assert deleted["deleted"]["name"] == "VALVE_1"

    err, hits_after = asyncio.run(invoke(srv_rw, "search_project", {"query": "VALVE_1"}))
    assert not err
    assert hits_after == []

    # Screen management tools (clone_screen, update_screen, set_screen_title offline, delete_screen)
    err, denied_scr = asyncio.run(
        invoke(srv_ro, "clone_screen", {"source_number": 0, "target_number": 6, "title": "Denied"})
    )
    assert err is True
    assert "allow-write" in denied_scr["error"]

    err, cloned = asyncio.run(
        invoke(
            srv_rw,
            "clone_screen",
            {"source_number": 0, "target_number": 6, "title": "Cloned Menu", "backup": False},
        )
    )
    assert not err
    assert cloned["screen"]["number"] == 6
    assert cloned["screen"]["title"] == "Cloned Menu"

    err, renamed = asyncio.run(
        invoke(
            srv_rw,
            "set_screen_title",
            {"number": 6, "title": "Renamed Offline", "backup": False},
        )
    )
    assert not err
    assert renamed["screen"]["title"] == "Renamed Offline"

    err, updated_scr = asyncio.run(
        invoke(
            srv_rw,
            "update_screen",
            {"number": 6, "width": 640, "height": 480, "bg_color": 3, "backup": False},
        )
    )
    assert not err
    assert updated_scr["screen"]["width"] == 640
    assert updated_scr["screen"]["height"] == 480
    assert updated_scr["screen"]["bg_color"] == 3

    err, del_scr = asyncio.run(invoke(srv_rw, "delete_screen", {"number": 6, "backup": False}))
    assert not err
    assert del_scr["deleted"]["number"] == 6
