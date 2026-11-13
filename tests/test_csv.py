import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from readers.cx_csv import (  # noqa: E402
    list_alarms,
    list_captions,
    list_strings,
    read_cxd_csv,
    set_caption,
    update_caption_file,
    upsert_alarm_file,
    upsert_string_file,
    write_cxd_csv,
)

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


@pytest.mark.skipif(not (EXPORT / "Caption.csv").exists(), reason="CSV export not captured")
def test_caption_and_alarm_folder_helpers(tmp_path):
    import shutil
    shutil.copy2(EXPORT / "Caption.csv", tmp_path / "Caption.csv")
    shutil.copy2(EXPORT / "Alarm.csv", tmp_path / "Alarm.csv")

    rows = list_captions(tmp_path, screen="0", part_id="LBL0005")
    assert len(rows) == 1
    assert rows[0]["English"] == "Present Value"

    update_caption_file(tmp_path, english="Current Temperature", screen="0", part_id="LBL0005", prop="Caption")
    rows_after = list_captions(tmp_path, screen="0", part_id="LBL0005")
    assert rows_after[0]["English"] == "Current Temperature"

    alarms_before = list_alarms(tmp_path)
    res = upsert_alarm_file(tmp_path, address="HOST1:00002.00", message_en="Overheat Alarm", display_type="highalarm")
    assert res["created"] is True
    alarms_after = list_alarms(tmp_path)
    assert len(alarms_after) == len(alarms_before) + 1

    st_res = upsert_string_file(tmp_path, index=0, english="String Zero", japanese="文字列0")
    assert st_res["created"] is True
    strings = list_strings(tmp_path)
    assert len(strings) == 1
    assert strings[0]["English"] == "String Zero"