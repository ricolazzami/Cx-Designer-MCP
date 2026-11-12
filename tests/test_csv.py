import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from readers.cx_csv import read_cxd_csv, set_caption, write_cxd_csv  # noqa: E402

EXPORT = ROOT / "docs" / "csv-export"


@pytest.mark.skipif(not (EXPORT / "Caption.csv").exists(), reason="CSV export not captured")
def test_caption_parse_and_update():
    data = read_cxd_csv(EXPORT / "Caption.csv")
    assert data["version"] == "PRJ"
    assert "Property" in data["header"]
    assert data["rows"]
    first = data["rows"][0]
    key = first["Property"]
    assert set_caption(data["rows"], key, "changed") is True
    assert data["rows"][0]["English"] == "changed"


@pytest.mark.skipif(not (EXPORT / "Alarm.csv").exists(), reason="CSV export not captured")
def test_alarm_parse():
    data = read_cxd_csv(EXPORT / "Alarm.csv")
    assert data["version"] == "CXDVER1"
    assert "Address" in data["header"]
    assert data["rows"][0]["Address"]


@pytest.mark.skipif(not (EXPORT / "Caption.csv").exists(), reason="CSV export not captured")
def test_csv_roundtrip(tmp_path):
    data = read_cxd_csv(EXPORT / "Caption.csv")
    target = tmp_path / "Caption.csv"
    write_cxd_csv(target, data["header"], data["rows"], version=data["version"])
    again = read_cxd_csv(target)
    assert again["version"] == data["version"]
    assert again["header"] == data["header"]
    assert again["rows"] == data["rows"]