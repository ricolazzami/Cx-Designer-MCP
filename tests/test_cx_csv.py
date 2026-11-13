import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from readers.cx_csv import read_cxd_csv, write_cxd_csv  # noqa: E402

EXPORT = ROOT / "docs" / "csv-export"


@pytest.mark.parametrize("name", ["Alarm.csv", "Caption.csv", "ConfirmDialog.csv"])
def test_native_csv_roundtrip_is_byte_identical(tmp_path, name):
    src = EXPORT / name
    data = read_cxd_csv(src)
    out = write_cxd_csv(tmp_path / name, data["header"], data["rows"], version=data["version"])
    assert out.read_bytes() == src.read_bytes()


def test_write_quotes_version_and_all_fields(tmp_path):
    out = write_cxd_csv(tmp_path / "x.csv", ["A", "B"], [{"A": "1", "B": ""}], version="PRJ")
    assert out.read_bytes().decode("utf-16") == '"PRJ"\r\n"A","B"\r\n"1",""\r\n'


@pytest.mark.parametrize(
    "value", ['say "hi", ok', "line1\r\nline2", "a\x0bb", "x\u2028y", "  spaced  ", ""]
)
def test_special_text_survives_roundtrip(tmp_path, value):
    p = write_cxd_csv(tmp_path / "c.csv", ["Id", "English"], [{"Id": "0", "English": value}], version="CXDVER1")
    rows = read_cxd_csv(p)["rows"]
    assert rows == [{"Id": "0", "English": value}]


def test_single_column_header(tmp_path):
    p = write_cxd_csv(tmp_path / "s.csv", ["English"], [{"English": "Hello"}], version="CXDVER1")
    data = read_cxd_csv(p)
    assert data["version"] == "CXDVER1"
    assert data["rows"] == [{"English": "Hello"}]
