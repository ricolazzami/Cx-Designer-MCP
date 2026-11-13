import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api import SafeHmiProject  # noqa: E402
from readers import read_ipw_header, read_nsz  # noqa: E402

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
