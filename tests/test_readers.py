import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api import SafeHmiProject  # noqa: E402
from readers import read_ipw_header, read_nsz  # noqa: E402

CX = Path(r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer")
TUTORIAL = CX / "Manual/SampleProjectData/Tutorial_A"
TUTORIAL_IPP = TUTORIAL.parent / "Tutorial_A.IPP"
NSZ = CX / "Palette/Template/Design/Operation/NS5/Project/NS5_E/temp.nsz"


@pytest.mark.skipif(not TUTORIAL.exists(), reason="Tutorial_A sample not installed")
def test_ipw_header_and_parts():
    header = read_ipw_header(TUTORIAL / "PNLPG000.IPW")
    assert header["magic_ok"] is True
    assert header["width"] and header["height"]
    project = SafeHmiProject(TUTORIAL_IPP)
    screens = project.list_screens()
    assert screens, "expected .IPW screens"
    assert any(screen["part_count"] for screen in screens)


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
    for screen in project.screens:
        assert screen.width and screen.height


@pytest.mark.skipif(not TUTORIAL.exists(), reason="Tutorial_A sample not installed")
def test_validate_runs():
    result = SafeHmiProject(TUTORIAL_IPP).validate()
    assert "ok" in result and "warnings" in result

