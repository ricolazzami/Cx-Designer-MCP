import shutil
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import api  # noqa: E402

CX = Path(r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer")
TUTORIAL_IPP = CX / "Manual/SampleProjectData/Tutorial_A.IPP"
pytestmark = pytest.mark.skipif(not TUTORIAL_IPP.exists(), reason="Tutorial_A sample not installed")


def _copy(tmp_path):
    shutil.copytree(TUTORIAL_IPP.with_suffix(""), tmp_path / "Tutorial_A")
    shutil.copy2(TUTORIAL_IPP, tmp_path / "Tutorial_A.IPP")
    return tmp_path / "Tutorial_A.IPP"


def _fake_bridge(monkeypatch, title=None, fail=False):
    calls = []

    class Main:
        def window_text(self):
            return title

    class Bridge:
        def __init__(self, nsd=None, timeout=30.0):
            if fail:
                raise RuntimeError("CX-Designer not running")
            self.designer = types.SimpleNamespace(main=lambda: Main())

        def save(self):
            calls.append("save")

    mod = types.ModuleType("ui.csv_bridge")
    mod.CsvBridge = Bridge
    monkeypatch.setitem(sys.modules, "ui.csv_bridge", mod)
    return calls


def test_commit_requires_allow_write(tmp_path):
    proj = api.SafeHmiProject(_copy(tmp_path), allow_write=False)
    with pytest.raises(api.HmiError):
        proj.commit()


def test_commit_offline_without_gui(tmp_path, monkeypatch):
    calls = _fake_bridge(monkeypatch, fail=True)
    proj = api.SafeHmiProject(_copy(tmp_path), allow_write=True)
    res = proj.commit(backup=True)
    assert res["ok"] and res["gui_saved"] is False
    assert calls == []
    assert list(tmp_path.glob("Tutorial_A.bak-*")), "backup not created"


def test_commit_does_not_save_other_project(tmp_path, monkeypatch):
    calls = _fake_bridge(monkeypatch, title="CX-Designer - [OtherProject]")
    proj = api.SafeHmiProject(_copy(tmp_path), allow_write=True)
    res = proj.commit(backup=False)
    assert res["gui_saved"] is False
    assert calls == [], "Ctrl+S must not hit an unrelated project"


def test_commit_saves_matching_gui_project(tmp_path, monkeypatch):
    calls = _fake_bridge(monkeypatch, title="CX-Designer - Tutorial_A")
    proj = api.SafeHmiProject(_copy(tmp_path), allow_write=True)
    res = proj.commit(backup=False)
    assert res["gui_saved"] is True
    assert calls == ["save"]


def test_commit_skips_gui_save_after_offline_edit(tmp_path, monkeypatch):
    calls = _fake_bridge(monkeypatch, title="CX-Designer - Tutorial_A")
    proj = api.SafeHmiProject(_copy(tmp_path), allow_write=True)
    proj.upsert_tag(name="OFFLINE_T", address="CIO/00005.00", datatype="BOOL", backup=False)
    res = proj.commit(backup=False)
    assert res["gui_saved"] is False
    assert calls == []
    assert "warning" in res
    assert any(t.name == "OFFLINE_T" for t in proj.project.tags)
