import shutil
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api import SafeHmiProject  # noqa: E402
from readers.mdb import normalize_address, read_symbol_table, upsert_symbol  # noqa: E402

CX = Path(r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer")
SAMPLES = CX / "Manual/SampleProjectData"
TUTORIAL_IPP = SAMPLES / "Tutorial_A.IPP"
MDBS = {
    "V201": SAMPLES / "Tutorial_A/SymbolTable.mdb",
    "V302": CX / "Palette/Template/Design/Operation/NS5/Project/NS5_E/SymbolTable.mdb",
}


def _project(tmp_path):
    shutil.copytree(SAMPLES / "Tutorial_A", tmp_path / "Tutorial_A")
    shutil.copy2(TUTORIAL_IPP, tmp_path / "Tutorial_A.IPP")
    return SafeHmiProject(tmp_path / "Tutorial_A.IPP", allow_write=True)


# ---- Bug 5: screen titles / ordering ----------------------------------------
@pytest.mark.skipif(not TUTORIAL_IPP.exists(), reason="Tutorial_A not installed")
def test_screens_sorted_numerically(tmp_path):
    p = _project(tmp_path)
    src = p.list_screens()[0]["number"]
    for n in (10, 16, 9):  # PNLPG00A / 010 / 009 sort wrong alphabetically
        p.clone_screen(src, n, backup=False)
    nums = [s["number"] for s in p.list_screens()]
    assert nums == sorted(nums)


@pytest.mark.skipif(not TUTORIAL_IPP.exists(), reason="Tutorial_A not installed")
@pytest.mark.parametrize("title", ["", "Ünïcødé 画面", "X" * 31])
def test_screen_title_roundtrip(tmp_path, title):
    p = _project(tmp_path)
    src = p.list_screens()[0]["number"]
    p.update_screen(src, title=title, backup=False)
    assert p.get_screen(src)["title"] == title


@pytest.mark.skipif(not TUTORIAL_IPP.exists(), reason="Tutorial_A not installed")
def test_screen_title_too_long_rejected(tmp_path):
    p = _project(tmp_path)
    src = p.list_screens()[0]["number"]
    with pytest.raises(Exception, match="too long"):
        p.update_screen(src, title="X" * 32, backup=False)


# ---- Bug 6: AutoGen upsert --------------------------------------------------
def test_normalize_address():
    assert normalize_address("CIO/2310") == "CIO/02310"
    assert normalize_address("cio/1.3") == "CIO/00001.03"
    assert normalize_address("$w/2") == "$W/00002"
    assert normalize_address("HOST1:00009.00") == "HOST1:00009.00"


@pytest.mark.parametrize("ver", list(MDBS))
def test_upsert_renames_autogen_in_place(tmp_path, ver):
    if not MDBS[ver].exists():
        pytest.skip("sample not installed")
    mdb = tmp_path / "SymbolTable.mdb"
    shutil.copy2(MDBS[ver], mdb)
    tags = read_symbol_table(mdb)
    ag = next(t for t in tags if t.name.lower().startswith("autogen"))
    res = upsert_symbol(mdb, "NEW_NAME", ag.address, datatype=ag.datatype or "BOOL", keep_backup=False)
    after = read_symbol_table(mdb)
    assert res["created"] is False and res["tag"]["key"] == ag.key
    assert len(after) == len(tags)
    assert Counter(t.address for t in after)[ag.address] == 1


@pytest.mark.parametrize("ver", list(MDBS))
def test_upsert_unpadded_address_matches_autogen(tmp_path, ver):
    if not MDBS[ver].exists():
        pytest.skip("sample not installed")
    mdb = tmp_path / "SymbolTable.mdb"
    shutil.copy2(MDBS[ver], mdb)
    tags = read_symbol_table(mdb)
    ag = next(t for t in tags if t.name.lower().startswith("autogen") and t.address.startswith("$W/"))
    short = "$W/" + str(int(ag.address.split("/")[1]))
    res = upsert_symbol(mdb, "SHORT_ADDR", short, datatype=ag.datatype or "INT", keep_backup=False)
    assert res["created"] is False
    assert res["tag"]["address"] == ag.address
    assert len(read_symbol_table(mdb)) == len(tags)


@pytest.mark.parametrize("ver", list(MDBS))
def test_upsert_warns_on_duplicate_address(tmp_path, ver):
    if not MDBS[ver].exists():
        pytest.skip("sample not installed")
    mdb = tmp_path / "SymbolTable.mdb"
    shutil.copy2(MDBS[ver], mdb)
    ags = [t for t in read_symbol_table(mdb) if t.name.lower().startswith("autogen")]
    upsert_symbol(mdb, "MOVER", ags[0].address, datatype=ags[0].datatype or "BOOL", keep_backup=False)
    res = upsert_symbol(mdb, "MOVER", ags[1].address, datatype=ags[1].datatype or "BOOL", keep_backup=False)
    assert res["duplicates"] == [{"key": ags[1].key, "name": ags[1].name}]
    assert "warning" in res
