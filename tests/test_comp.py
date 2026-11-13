import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ui.comp_bridge import CompBridge  # noqa: E402

XML = b'<?xml version="1.0" encoding="UTF-8"?>\n<elementclip><label id="LBL1"/></elementclip>'


def test_extract_xml_strips_padding():
    payload = XML + b"\x00" * 100
    assert CompBridge.extract_xml(payload) == XML


def test_pad_to_size():
    padded = CompBridge.pad(XML, 4096)
    assert len(padded) == 4096
    assert padded.startswith(XML)
    assert padded[len(XML):] == b"\x00" * (4096 - len(XML))


def test_pad_rejects_oversize():
    try:
        CompBridge.pad(XML, 8)
    except Exception as error:
        assert "larger" in str(error)
    else:
        raise AssertionError("expected failure")


def test_pad_auto_scales_above_default():
    big_xml = b'<?xml version="1.0" encoding="UTF-8"?>\n<elementclip>' + (b"x" * 13000) + b"</elementclip>"
    padded = CompBridge.pad(big_xml, None)
    assert len(padded) == 16384
    assert padded.startswith(big_xml)