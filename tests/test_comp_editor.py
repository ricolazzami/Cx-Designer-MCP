import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import comp_editor

SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<elementclip annexdir="C:\\test\\" videoboardtype="1" systemversion="200" oldswitchcount="2">
\t<symboltable>
\t\t<symbol key="8" host="1" hostname="HOST1" hosttype="3" name="AutoGen8" address="CIO/00001.03" datatype="BOOL" />
\t</symboltable>
\t<label id="LBL0001" zorder="1">
\t\t<captions state="0">
\t\t\t<caption caption="Stop Machine" index="0" />
\t\t</captions>
\t\t<size height="25" width="100" />
\t\t<pos x="10" y="20" />
\t</label>
\t<bitlamp id="PL0001" zorder="2" ref="8">
\t\t<size height="30" width="30" />
\t\t<pos x="120" y="20" />
\t</bitlamp>
</elementclip>"""


def test_list_parts():
    parts = comp_editor.list_parts(SAMPLE_XML)
    assert len(parts) == 2
    lbl = next(p for p in parts if p["id"] == "LBL0001")
    assert lbl["tag"] == "label"
    assert lbl["captions"] == ["Stop Machine"]
    assert lbl["pos"] == {"x": 10, "y": 20}
    assert lbl["size"] == {"width": 100, "height": 25}

    lamp = next(p for p in parts if p["id"] == "PL0001")
    assert lamp["tag"] == "bitlamp"
    assert lamp["address"] == "CIO/00001.03"


def test_set_part_text():
    edited = comp_editor.set_part_text(SAMPLE_XML, "LBL0001", "Start Machine")
    parts = comp_editor.list_parts(edited)
    lbl = next(p for p in parts if p["id"] == "LBL0001")
    assert lbl["captions"] == ["Start Machine"]


def test_move_and_resize_part():
    moved = comp_editor.move_part(SAMPLE_XML, "LBL0001", 50, 75)
    resized = comp_editor.resize_part(moved, "LBL0001", 200, 40)
    parts = comp_editor.list_parts(resized)
    lbl = next(p for p in parts if p["id"] == "LBL0001")
    assert lbl["pos"] == {"x": 50, "y": 75}
    assert lbl["size"] == {"width": 200, "height": 40}


def test_set_part_address():
    # Update existing ref
    updated = comp_editor.set_part_address(SAMPLE_XML, "PL0001", "CIO/00002.00")
    parts = comp_editor.list_parts(updated)
    lamp = next(p for p in parts if p["id"] == "PL0001")
    assert lamp["address"] == "CIO/00002.00"

    # Add address to part without ref
    updated_lbl = comp_editor.set_part_address(SAMPLE_XML, "LBL0001", "D100", datatype="CHANNEL")
    parts_lbl = comp_editor.list_parts(updated_lbl)
    lbl = next(p for p in parts_lbl if p["id"] == "LBL0001")
    assert lbl["address"] == "D100"


def test_delete_part():
    deleted = comp_editor.delete_part(SAMPLE_XML, "LBL0001")
    parts = comp_editor.list_parts(deleted)
    assert len(parts) == 1
    assert parts[0]["id"] == "PL0001"


def test_new_clip_and_add_parts():
    xml = comp_editor.new_clip(system_version="840")
    xml = comp_editor.add_part(xml, "label", x=10, y=10, width=120, height=30, text="Header")
    xml = comp_editor.add_part(xml, "bitbutton", x=10, y=50, width=80, height=40, text="RUN", address="CIO/00000.00")
    xml = comp_editor.add_part(xml, "bitlamp", x=100, y=50, width=40, height=40, address="CIO/00001.00")
    xml = comp_editor.add_part(xml, "numeralio", x=10, y=100, width=90, height=30, address="D00100")
    xml = comp_editor.add_part(xml, "commandbutton", x=10, y=150, width=100, height=40, text="Go Menu", screen_number=0)

    parts = comp_editor.list_parts(xml)
    assert len(parts) == 5
    by_id = {p["id"]: p for p in parts}
    assert by_id["LBL0001"]["captions"] == ["Header"]
    assert by_id["PB0001"]["address"] == "CIO/00000.00"
    assert by_id["PL0001"]["address"] == "CIO/00001.00"
    assert by_id["NUM0001"]["address"] == "D00100"
    assert by_id["PBC0001"]["captions"] == ["Go Menu"]


def test_clone_part_isolates_symbol():
    cloned = comp_editor.clone_part(
        SAMPLE_XML,
        source_id="PL0001",
        x=200,
        y=20,
        address="CIO/00001.04",
    )
    parts = comp_editor.list_parts(cloned)
    by_id = {p["id"]: p for p in parts}
    assert "PL0002" in by_id
    assert by_id["PL0001"]["address"] == "CIO/00001.03"
    assert by_id["PL0002"]["address"] == "CIO/00001.04"
    assert by_id["PL0002"]["pos"] == {"x": 200, "y": 20}


BITBUTTON_XML = """<?xml version="1.0" encoding="UTF-8"?>
<elementclip systemversion="200">
\t<symboltable />
\t<bitbutton id="BB0001" zorder="1">
\t\t<captions state="0"><caption caption="OFF" index="0" /></captions>
\t\t<captions state="1"><caption caption="ON" index="0" /></captions>
\t\t<size height="30" width="60" />
\t\t<pos x="0" y="0" />
\t</bitbutton>
</elementclip>"""


def test_set_part_text_multistate_bitbutton():
    out = comp_editor.set_part_text(BITBUTTON_XML, "BB0001", "START")
    assert out.count('caption="START"') == 2
    assert 'caption="ON"' not in out


def test_set_part_address_pt_memory_host():
    out = comp_editor.set_part_address(SAMPLE_XML, "LBL0001", "$B/00010")
    assert 'host="-1"' in out
    assert 'hostname="PTMEM"' in out
