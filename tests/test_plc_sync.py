import asyncio
import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import comp_editor  # noqa: E402
import server  # noqa: E402
from api import SafeHmiProject  # noqa: E402
from plc_sync import convert_address, read_plc_symbols  # noqa: E402

CX = Path(r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer")
TUTORIAL_IPP = CX / "Manual/SampleProjectData/Tutorial_A.IPP"
TRAFFIC_CXT = Path(r"C:\Users\ricou\Cx-Proggrammer-MCP\project\Traffic_Light.cxt")
CP1E_CXP = Path(r"C:\Users\ricou\Cx-Proggrammer-MCP\templates\CP1E\CP1E-NA.cxp")


def test_convert_address_roundtrip():
    cases = [
        ("0.00", "BOOL", "0.00", "CIO/00000.00", 1, "BOOL"),
        ("100.02", "BOOL", "100.02", "CIO/00100.02", 1, "BOOL"),
        ("W20.05", "BOOL", "W20.05", "WR/00020.05", 1, "BOOL"),
        ("H5.01", "BOOL", "H5.01", "HR/00005.01", 1, "BOOL"),
        ("A351.00", "BOOL", "A351.00", "AR/00351.00", 1, "BOOL"),
        ("D100", "CHANNEL", "D100", "DM/00100", 1, "CHANNEL"),
        ("T001", "BOOL", "T1", "TU/00001", 1, "BOOL"),
        ("C002", "BOOL", "C2", "CU/00002", 1, "BOOL"),
        ("$B/00010", "BOOL", "$B10", "$B/00010", -1, "BOOL"),
        ("$W/00200", "UINT", "$W200", "$W/00200", -1, "UINT"),
    ]
    for raw, dtype, exp_plc, exp_hmi, exp_host, exp_hdtype in cases:
        res_from_plc = convert_address(raw, datatype=dtype)
        assert res_from_plc["plc_address"] == exp_plc
        assert res_from_plc["hmi_address"] == exp_hmi
        assert res_from_plc["host"] == exp_host
        assert res_from_plc["hmi_datatype"] == exp_hdtype

        res_from_hmi = convert_address(exp_hmi, datatype=exp_hdtype)
        assert res_from_hmi["plc_address"] == exp_plc
        assert res_from_hmi["hmi_address"] == exp_hmi


@pytest.mark.skipif(not TRAFFIC_CXT.exists(), reason="Traffic_Light.cxt not found")
def test_read_plc_symbols_cxt_and_cxp():
    syms = read_plc_symbols(TRAFFIC_CXT)
    assert len(syms) >= 6
    by_name = {s["name"]: s for s in syms}
    assert by_name["PB_START"]["address"] == "0.00"
    assert by_name["LAMPU_MERAH"]["address"] == "100.00"
    if CP1E_CXP.exists():
        cxp_syms = read_plc_symbols(CP1E_CXP)
        assert isinstance(cxp_syms, list)


@pytest.mark.skipif(
    not (TUTORIAL_IPP.exists() and TRAFFIC_CXT.exists()),
    reason="Tutorial_A.IPP or Traffic_Light.cxt not installed",
)
def test_e2e_plc_hmi_sync_and_authoring(tmp_path):
    proj_dir = tmp_path / "Tutorial_A"
    shutil.copytree(TUTORIAL_IPP.with_suffix(""), proj_dir)
    ipp_copy = tmp_path / "Tutorial_A.IPP"
    shutil.copy2(TUTORIAL_IPP, ipp_copy)

    async def invoke(srv, name: str, arguments: dict | None = None):
        handler = srv.get_request_handler("tools/call").handler
        result = await handler(None, SimpleNamespace(name=name, arguments=arguments or {}))
        payload = json.loads(result.content[0].text)
        return result.is_error, payload

    srv = server.create_server(ipp_copy, allow_write=True)

    # 1. Audit before sync -> Traffic_Light PLC symbols should be missing in HMI
    err, audit_before = asyncio.run(
        invoke(srv, "audit_plc_sync", {"plc_path": str(TRAFFIC_CXT)})
    )
    assert not err
    assert audit_before["in_sync"] is False
    assert audit_before["missing_in_hmi_count"] >= 6

    # 2. Dry-run sync preview
    err, preview = asyncio.run(
        invoke(srv, "sync_plc_symbols", {"plc_path": str(TRAFFIC_CXT), "dry_run": True})
    )
    assert not err
    assert preview["dry_run"] is True
    assert preview["synced_count"] == audit_before["plc_symbol_count"]

    # 3. Execute PLC -> HMI symbol synchronization into SymbolTable.mdb
    err, sync_res = asyncio.run(
        invoke(srv, "sync_plc_symbols", {"plc_path": str(TRAFFIC_CXT), "backup": True})
    )
    assert not err
    assert sync_res["dry_run"] is False
    assert sync_res["synced_count"] >= 6
    assert sync_res["backup"] and Path(sync_res["backup"]).exists()

    # 4. Audit after sync -> all PLC symbols now exist and match in HMI!
    err, audit_after = asyncio.run(
        invoke(srv, "audit_plc_sync", {"plc_path": str(TRAFFIC_CXT)})
    )
    assert not err
    assert audit_after["in_sync"] is True
    assert audit_after["missing_in_hmi_count"] == 0
    assert audit_after["mismatch_count"] == 0

    # 5. Clone screen 0 -> screen 9 for Traffic Light HMI screen and author parts bound to synced PLC tags
    err, cloned = asyncio.run(
        invoke(
            srv,
            "clone_screen",
            {"source_number": 0, "target_number": 9, "title": "Traffic Light HMI", "backup": False},
        )
    )
    assert not err
    assert cloned["screen"]["title"] == "Traffic Light HMI"

    clip_xml = comp_editor.new_clip("200")
    for idx, (sym_name, plc_addr, y_pos) in enumerate(
        [("PB_START", "0.00", 40), ("PB_STOP", "0.01", 100)]
    ):
        err, conv = asyncio.run(invoke(srv, "convert_plc_address", {"address": plc_addr}))
        assert not err
        clip_xml = comp_editor.add_part(
            clip_xml,
            "bitbutton",
            x=40,
            y=y_pos,
            width=120,
            height=50,
            part_id=f"PB000{idx + 1}",
            text=sym_name,
            address=conv["hmi_address"],
        )

    for idx, (sym_name, plc_addr, x_pos) in enumerate(
        [("LAMPU_MERAH", "100.00", 220), ("LAMPU_KUNING", "100.01", 340), ("LAMPU_HIJAU", "100.02", 460)]
    ):
        err, conv = asyncio.run(invoke(srv, "convert_plc_address", {"address": plc_addr}))
        assert not err
        clip_xml = comp_editor.add_part(
            clip_xml,
            "bitlamp",
            x=x_pos,
            y=60,
            width=80,
            height=80,
            part_id=f"PL000{idx + 1}",
            text=sym_name,
            address=conv["hmi_address"],
        )

    parts = comp_editor.list_parts(clip_xml)
    assert len(parts) == 5

    # 6. Validate entire HMI project
    err, val = asyncio.run(invoke(srv, "validate_project"))
    assert not err
    assert val["ok"] is True
    assert val["errors"] == []
