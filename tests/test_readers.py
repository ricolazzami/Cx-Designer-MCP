import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api import SafeHmiProject  # noqa: E402
from readers import delete_symbol, read_ipw_header, read_nsz, read_symbol_table, upsert_symbol  # noqa: E402

CX = Path(r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer")
TUTORIAL = CX / "Manual/SampleProjectData/Tutorial_A"
TUTORIAL_IPP = TUTORIAL.parent / "Tutorial_A.IPP"
NS8_SAMPLE_IPP = CX / "Screen Data/NS8_sample_E.IPP"
NS5_IPP = CX / "Palette/Template/Design/Operation/NS5/Project/NS5_E.IPP"
NS8_IPP = CX / "Palette/Template/Design/Operation/NS8/Project/NS8_E.IPP"
NS12_IPP = CX / "Palette/Template/Design/Operation/NS12/Project/NS12_E.IPP"
NSZ = CX / "Palette/Template/Design/Operation/NS5/Project/NS5_E/temp.nsz"


@pytest.mark.skipif(not TUTORIAL.exists(), reason="Tutorial_A sample not installed")
def test_ipw_header_and_parts():
    header = read_ipw_header(TUTORIAL / "PNLPG000.IPW")
    assert header["magic_ok"] is True
    assert header["width"] and header["height"]
    assert header["title"] == "Screen1"
    project = SafeHmiProject(TUTORIAL_IPP)
    summary = project.summary()
    assert summary["system_version"] == "2.0"
    assert summary["model"] and summary["model"].startswith("NS12")
    assert summary["language"] == "English"
    screens = project.list_screens()
    assert len(screens) == 5
    assert screens[0]["title"] == "Screen1"
    assert screens[0]["id"] == "0000"
    assert any(screen["part_count"] for screen in screens)

    parts_s1 = project.list_parts(1)
    by_id = {p["id"]: p for p in parts_s1}
    assert by_id["FRM0000"]["x"] == 47 and by_id["FRM0000"]["y"] == 47
    assert by_id["FRM0000"]["width"] == 531 and by_id["FRM0000"]["height"] == 231
    assert by_id["PBW0017"]["x"] == 50 and by_id["PBW0017"]["y"] == 313
    assert by_id["PBW0017"]["width"] == 144 and by_id["PBW0017"]["height"] == 80
    assert by_id["PBW0017"]["caption"] == "Switch Label"
    assert by_id["PBC0018"]["x"] == 615 and by_id["PBC0018"]["y"] == 47
    assert by_id["PBC0018"]["width"] == 142 and by_id["PBC0018"]["height"] == 76
    assert by_id["LBL0001"]["caption"] == "Low Alarm"
    assert by_id["LBL0002"]["caption"] == "High Alarm"


@pytest.mark.skipif(not NS8_SAMPLE_IPP.exists(), reason="NS8_sample_E not installed")
def test_ipw_rle_multi_model_samples():
    for ipp_path, expected_ver, expected_prefix in (
        (NS8_SAMPLE_IPP, "7.0", "NS8"),
        (NS5_IPP, "8.4", "NS5"),
        (NS8_IPP, "8.4", "NS8"),
        (NS12_IPP, "8.4", "NS12"),
    ):
        if not ipp_path.exists():
            continue
        proj = SafeHmiProject(ipp_path)
        s = proj.summary()
        assert s["system_version"] == expected_ver
        assert s["model"].startswith(expected_prefix)
        val = proj.validate()
        assert val["ok"] is True
        assert val["errors"] == []
        assert val["warnings"] == []

    ns8 = SafeHmiProject(NS8_SAMPLE_IPP)
    parts0 = {p["id"]: p for p in ns8.list_parts(0)}
    assert parts0["LBL0001"]["x"] == 120 and parts0["LBL0001"]["y"] == 30
    assert parts0["LBL0001"]["width"] == 400 and parts0["LBL0001"]["height"] == 50
    assert parts0["PBC0003"]["x"] == 60 and parts0["PBC0003"]["y"] == 170
    assert parts0["PBC0003"]["width"] == 240 and parts0["PBC0003"]["height"] == 100
    assert "Monitor screen" in (parts0["PBC0003"]["caption"] or "")


@pytest.mark.skipif(not TUTORIAL.exists(), reason="Tutorial_A sample not installed")
def test_symbol_table_tags():
    project = SafeHmiProject(TUTORIAL_IPP)
    tags = project.list_tags()
    assert tags, "expected SymbolTable.mdb tags"
    assert tags[0]["address"]
    assert "visible" in tags[0]


@pytest.mark.skipif(not TUTORIAL.exists(), reason="Tutorial_A sample not installed")
def test_symbol_table_v201_upsert_and_delete(tmp_path):
    import shutil

    mdb_copy = tmp_path / "SymbolTable.mdb"
    shutil.copy2(TUTORIAL / "SymbolTable.mdb", mdb_copy)

    before = read_symbol_table(mdb_copy)
    res_add = upsert_symbol(
        mdb_copy,
        name="MOTOR_RUN",
        address="CIO/00010.00",
        datatype="BOOL",
        host=1,
        comment="Main conveyor motor",
        visible=True,
    )
    assert res_add["created"] is True
    assert res_add["tag"]["name"] == "MOTOR_RUN"
    assert res_add["tag"]["address"] == "CIO/00010.00"
    assert res_add["tag"]["comment"] == "Main conveyor motor"
    assert res_add["backup"] and Path(res_add["backup"]).exists()

    after_add = read_symbol_table(mdb_copy)
    assert len(after_add) == len(before) + 1
    added = next(t for t in after_add if t.name == "MOTOR_RUN")
    assert added.comment == "Main conveyor motor"
    assert added.address == "CIO/00010.00"

    # Update existing symbol by name
    res_upd = upsert_symbol(
        mdb_copy,
        name="MOTOR_RUN",
        address="CIO/00010.05",
        datatype="BOOL",
        host=1,
        comment="Updated conveyor motor",
        visible=False,
        keep_backup=False,
    )
    assert res_upd["created"] is False
    assert res_upd["tag"]["key"] == added.key
    assert res_upd["tag"]["address"] == "CIO/00010.05"
    assert res_upd["tag"]["comment"] == "Updated conveyor motor"
    assert res_upd["tag"]["visible"] is False

    # Delete symbol by name
    res_del = delete_symbol(mdb_copy, "MOTOR_RUN", keep_backup=False)
    assert res_del["deleted"]["key"] == added.key
    after_del = read_symbol_table(mdb_copy)
    assert len(after_del) == len(before)
    assert all(t.name != "MOTOR_RUN" for t in after_del)


@pytest.mark.skipif(not NS5_IPP.exists(), reason="NS5_E sample not installed")
def test_symbol_table_v302_upsert_and_delete(tmp_path):
    import shutil

    v302_mdb = NS5_IPP.with_suffix("") / "SymbolTable.mdb"
    mdb_copy = tmp_path / "SymbolTable.mdb"
    shutil.copy2(v302_mdb, mdb_copy)

    before = read_symbol_table(mdb_copy)
    assert len(before) == 81

    res_add = upsert_symbol(
        mdb_copy,
        name="TANK_LEVEL",
        address="DM/00500",
        datatype="UDINT",
        host=1,
        comment="Tank level sensor",
        keep_backup=False,
    )
    assert res_add["created"] is True
    assert res_add["tag"]["name"] == "TANK_LEVEL"
    assert res_add["tag"]["datatype"] == "UDINT"
    assert res_add["tag"]["comment"] == "Tank level sensor"

    after_add = read_symbol_table(mdb_copy)
    assert len(after_add) == len(before) + 1
    added = next(t for t in after_add if t.name == "TANK_LEVEL")
    assert added.address == "DM/00500"
    assert added.datatype == "UDINT"
    assert added.comment == "Tank level sensor"

    # Delete by numeric key
    res_del = delete_symbol(mdb_copy, added.key, keep_backup=False)
    assert res_del["deleted"]["name"] == "TANK_LEVEL"
    assert len(read_symbol_table(mdb_copy)) == len(before)


@pytest.mark.skipif(not NSZ.exists(), reason="template .nsz not installed")
def test_nsz_reader():
    project = read_nsz(NSZ)
    assert project.model
    assert project.system_version
    assert project.screens
    assert project.tags, "expected symboltable tags from project.xml"
    assert any(part.address for screen in project.screens for part in screen.parts)
    for screen in project.screens:
        assert screen.width and screen.height


@pytest.mark.skipif(not TUTORIAL.exists(), reason="Tutorial_A sample not installed")
def test_validate_runs():
    result = SafeHmiProject(TUTORIAL_IPP).validate()
    assert result["ok"] is True
    assert result["errors"] == []
    assert "warnings" in result


@pytest.mark.skipif(not TUTORIAL.exists(), reason="Tutorial_A sample not installed")
def test_screen_clone_update_and_delete(tmp_path):
    import shutil

    proj_dir = tmp_path / "Tutorial_A"
    shutil.copytree(TUTORIAL, proj_dir)
    ipp_copy = tmp_path / "Tutorial_A.IPP"
    shutil.copy2(TUTORIAL_IPP, ipp_copy)

    project = SafeHmiProject(ipp_copy, allow_write=True)
    initial_screens = project.list_screens()
    assert len(initial_screens) == 5

    # Clone screen 1 -> screen 4 with new title and dimensions
    res_clone = project.clone_screen(1, 4, title="Cloned Screen 4", bg_color=5, backup=False)
    assert res_clone["ok"] is True
    assert res_clone["screen"]["number"] == 4
    assert res_clone["screen"]["id"] == "0004"
    assert res_clone["screen"]["title"] == "Cloned Screen 4"
    assert res_clone["screen"]["bg_color"] == 5
    assert res_clone["screen"]["part_count"] == project.get_screen(1)["part_count"]

    # Update screen 4 properties
    res_upd = project.update_screen(4, title="Popup Screen 4", width=640, height=480, bg_color=2, backup=True)
    assert res_upd["ok"] is True
    assert res_upd["screen"]["title"] == "Popup Screen 4"
    assert res_upd["screen"]["width"] == 640
    assert res_upd["screen"]["height"] == 480
    assert res_upd["screen"]["bg_color"] == 2
    assert res_upd["backup"] and Path(res_upd["backup"]).exists()

    # Delete screen 4
    res_del = project.delete_screen(4, backup=False)
    assert res_del["ok"] is True
    assert res_del["deleted"]["number"] == 4
    assert len(project.list_screens()) == 5
