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
