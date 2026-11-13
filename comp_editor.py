"""Pure Python XML editor for nsdclip::comp <elementclip> payloads.

Allows reading, inspecting, creating, cloning, and editing parts inside
clipboard XML (text, address/ref, position, size, deletion) without needing
CX-Designer GUI open.
"""
from __future__ import annotations

import copy
import re
from typing import Any
from xml.etree import ElementTree as ET

PART_TYPE_ALIASES: dict[str, tuple[str, str, str]] = {
    "label": ("label", "LBL", "BOOL"),
    "lbl": ("label", "LBL", "BOOL"),
    "bitlamp": ("bitlamp", "PL", "BOOL"),
    "lamp": ("bitlamp", "PL", "BOOL"),
    "pl": ("bitlamp", "PL", "BOOL"),
    "bitbutton": ("bitbutton", "PB", "BOOL"),
    "onoffbutton": ("bitbutton", "PB", "BOOL"),
    "pb": ("bitbutton", "PB", "BOOL"),
    "wordbutton": ("wordbutton", "PBW", "CHANNEL"),
    "pbw": ("wordbutton", "PBW", "CHANNEL"),
    "commandbutton": ("commandbutton", "PBC", "BOOL"),
    "pbc": ("commandbutton", "PBC", "BOOL"),
    "numeral": ("numeralio", "NUM", "CHANNEL"),
    "numeralio": ("numeralio", "NUM", "CHANNEL"),
    "num": ("numeralio", "NUM", "CHANNEL"),
    "string": ("stringio", "STR", "CHANNEL"),
    "stringio": ("stringio", "STR", "CHANNEL"),
    "str": ("stringio", "STR", "CHANNEL"),
}


def _find_part_by_id(root: ET.Element, part_id: str) -> ET.Element | None:
    for elem in root.iter():
        if elem.get("id") == part_id:
            return elem
    return None


def _next_part_id(root: ET.Element, prefix: str) -> str:
    max_num = 0
    pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$", re.IGNORECASE)
    for elem in root.iter():
        pid = elem.get("id") or ""
        match = pattern.match(pid)
        if match:
            max_num = max(max_num, int(match.group(1)))
    return f"{prefix}{max_num + 1:04d}"


def _next_zorder(root: ET.Element) -> int:
    max_z = -1
    for elem in root.iter():
        z = elem.get("zorder")
        if z is not None and z.lstrip("-").isdigit():
            max_z = max(max_z, int(z))
    return max_z + 1


def new_clip(system_version: str = "200", annexdir: str = "") -> str:
    """Create a fresh empty <elementclip> XML document."""
    root = ET.Element(
        "elementclip",
        {
            "annexdir": annexdir,
            "videoboardtype": "1",
            "systemversion": str(system_version),
            "oldswitchcount": "2",
            "tickcount": "0",
        },
    )
    ET.SubElement(root, "symboltable")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")


def list_parts(xml_content: str | bytes) -> list[dict[str, Any]]:
    """List all parts found inside <elementclip> with their key properties."""
    if isinstance(xml_content, str):
        xml_content = xml_content.encode("utf-8")
    root = ET.fromstring(xml_content)

    symbol_map = {}
    sym_table = root.find("symboltable")
    if sym_table is not None:
        for sym in sym_table.findall("symbol"):
            k = sym.get("key")
            if k:
                symbol_map[k] = {
                    "address": sym.get("address"),
                    "name": sym.get("name"),
                    "datatype": sym.get("datatype"),
                }

    parts = []
    for elem in root.iter():
        pid = elem.get("id")
        if not pid:
            continue
        tag = elem.tag
        if tag in ("elementclip", "symboltable", "tableparts", "page", "pages"):
            continue

        pos = elem.find("pos")
        size = elem.find("size")
        captions = []
        for cap in elem.findall(".//caption"):
            txt = cap.get("caption")
            if txt:
                captions.append(txt)

        ref = elem.get("ref") or elem.get("wref") or elem.get("rref1")
        if not ref:
            sref = elem.find("stringrefs/stringref")
            if sref is not None:
                ref = sref.get("ref")
        if not ref:
            rprop = elem.find("referencelist/refproperty")
            if rprop is not None:
                ref = rprop.get("ref")
        addr = symbol_map.get(ref, {}).get("address") if ref else None
        if not addr:
            addr_elem = elem.find("addresstable/address")
            if addr_elem is None:
                addr_elem = elem.find("address")
            if addr_elem is not None:
                addr = addr_elem.get("address")

        z_str = elem.get("zorder")
        zorder_val = int(z_str) if z_str is not None and z_str.lstrip("-").isdigit() else None
        pos_dict = (
            {"x": int(pos.get("x")), "y": int(pos.get("y"))}
            if pos is not None and pos.get("x") is not None and pos.get("y") is not None
            else None
        )
        size_dict = (
            {"width": int(size.get("width")), "height": int(size.get("height"))}
            if size is not None and size.get("width") is not None and size.get("height") is not None
            else None
        )

        parts.append({
            "id": pid,
            "tag": tag,
            "zorder": zorder_val,
            "ref": ref,
            "address": addr,
            "captions": captions,
            "pos": pos_dict,
            "size": size_dict,
        })
    return parts


def set_part_text(xml_content: str | bytes, part_id: str, new_text: str, caption_index: int = 0) -> str:
    """Set caption text for part with matching id across all states for the given caption_index."""
    if isinstance(xml_content, str):
        xml_content = xml_content.encode("utf-8")
    root = ET.fromstring(xml_content)
    part = _find_part_by_id(root, part_id)
    if part is None:
        raise ValueError(f"Part with id '{part_id}' not found in XML")

    caps = part.findall(".//caption")
    if not caps:
        captions_parent = part.find("captions")
        if captions_parent is None:
            captions_parent = ET.SubElement(part, "captions", {"state": "0"})
        ET.SubElement(captions_parent, "caption", {"caption": new_text, "index": str(caption_index)})
    else:
        matched_any = False
        for c in caps:
            if c.get("index") == str(caption_index):
                c.set("caption", new_text)
                matched_any = True
        if not matched_any:
            caps[0].set("caption", new_text)

    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")


def move_part(xml_content: str | bytes, part_id: str, x: int, y: int) -> str:
    """Update position (pos x, y) of part with matching id."""
    if isinstance(xml_content, str):
        xml_content = xml_content.encode("utf-8")
    root = ET.fromstring(xml_content)
    part = _find_part_by_id(root, part_id)
    if part is None:
        raise ValueError(f"Part with id '{part_id}' not found in XML")

    pos = part.find("pos")
    if pos is None:
        pos = ET.SubElement(part, "pos", {"x": str(x), "y": str(y)})
    else:
        pos.set("x", str(x))
        pos.set("y", str(y))

    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")


def resize_part(xml_content: str | bytes, part_id: str, width: int, height: int) -> str:
    """Update size (width, height) of part with matching id."""
    if isinstance(xml_content, str):
        xml_content = xml_content.encode("utf-8")
    root = ET.fromstring(xml_content)
    part = _find_part_by_id(root, part_id)
    if part is None:
        raise ValueError(f"Part with id '{part_id}' not found in XML")

    size = part.find("size")
    if size is None:
        size = ET.SubElement(part, "size", {"width": str(width), "height": str(height)})
    else:
        size.set("width", str(width))
        size.set("height", str(height))

    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")


def _next_symbol_key(sym_table: ET.Element) -> str:
    keys = [int(sym.get("key", "0")) for sym in sym_table.findall("symbol") if (sym.get("key") or "").isdigit()]
    return str(max(keys, default=0) + 1)


def set_part_address(
    xml_content: str | bytes,
    part_id: str,
    new_address: str,
    hostname: str = "HOST1",
    datatype: str = "BOOL",
    force_new_key: bool = False,
) -> str:
    """Update or link symbol address for a part with matching id.

    If part has a ref/wref attribute, updates the symbol entry in symboltable or adds one.
    """
    if isinstance(xml_content, str):
        xml_content = xml_content.encode("utf-8")
    root = ET.fromstring(xml_content)
    part = _find_part_by_id(root, part_id)
    if part is None:
        raise ValueError(f"Part with id '{part_id}' not found in XML")

    sym_table = root.find("symboltable")
    if sym_table is None:
        sym_table = ET.Element("symboltable")
        root.insert(0, sym_table)

    ref_attr = "wref" if (part.tag == "bitbutton" and "ref" not in part.attrib) else ("rref1" if "rref1" in part.attrib and "ref" not in part.attrib else "ref")
    sref = part.find("stringrefs/stringref") if part.tag == "stringio" else None
    rprop = part.find("referencelist/refproperty")

    if force_new_key:
        ref = None
    elif sref is not None:
        ref = sref.get("ref")
    elif rprop is not None and rprop.get("ref"):
        ref = rprop.get("ref")
    else:
        ref = part.get("ref") or part.get("wref") or part.get("rref1")

    if not ref:
        ref = _next_symbol_key(sym_table)
        if sref is not None:
            sref.set("ref", ref)
        elif rprop is not None:
            rprop.set("ref", ref)
        else:
            part.set(ref_attr, ref)

    norm_addr = new_address.strip()

    is_pt_mem = norm_addr.upper().startswith(("$B/", "$W/", "$SB/", "$SW/", "$HW/"))
    host_str = "-1" if is_pt_mem else "1"
    host_name = "PTMEM" if is_pt_mem else (hostname or "HOST1")
    host_type = "-1" if is_pt_mem else "3"

    found_sym = None
    for sym in sym_table.findall("symbol"):
        if sym.get("key") == ref:
            found_sym = sym
            break

    if found_sym is not None:
        found_sym.set("address", norm_addr)
        found_sym.set("host", host_str)
        found_sym.set("hostname", host_name)
        found_sym.set("hosttype", host_type)
        if datatype:
            found_sym.set("datatype", datatype)
    else:
        ET.SubElement(sym_table, "symbol", {
            "key": ref,
            "host": host_str,
            "hostname": host_name,
            "hosttype": host_type,
            "name": f"AutoGen{ref}",
            "address": norm_addr,
            "datatype": datatype,
        })

    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")


def add_part(
    xml_content: str | bytes,
    part_type: str,
    x: int,
    y: int,
    width: int = 100,
    height: int = 40,
    part_id: str | None = None,
    text: str | None = None,
    address: str | None = None,
    screen_number: int | None = None,
    hostname: str = "HOST1",
    datatype: str | None = None,
) -> str:
    """Create a new HMI part inside <elementclip> and optionally bind text/address."""
    key = part_type.strip().lower()
    if key not in PART_TYPE_ALIASES:
        supported = sorted({v[0] for v in PART_TYPE_ALIASES.values()})
        raise ValueError(f"Unsupported part_type '{part_type}'. Supported: {', '.join(supported)}")
    tag, prefix, default_dtype = PART_TYPE_ALIASES[key]
    dtype = datatype or default_dtype

    if isinstance(xml_content, str):
        xml_content = xml_content.encode("utf-8")
    root = ET.fromstring(xml_content)
    if root.tag != "elementclip":
        raise ValueError(f"Expected <elementclip> root, got <{root.tag}>")

    if root.find("symboltable") is None:
        root.insert(0, ET.Element("symboltable"))

    pid = part_id or _next_part_id(root, prefix)
    if _find_part_by_id(root, pid) is not None:
        raise ValueError(f"Part with id '{pid}' already exists in XML")
    zorder = str(_next_zorder(root))

    if tag == "label":
        elem = ET.SubElement(root, "label", {"id": pid, "zorder": zorder, "bgfilltype": "clear"})
        caps = ET.SubElement(elem, "captions", {"state": "0"})
        ET.SubElement(caps, "caption", {"caption": text or "Label", "index": "0"})
        ET.SubElement(elem, "colors", {"elements": "0"})
        ET.SubElement(elem, "bevel", {"linewidth": "0", "size": "0"})
    elif tag == "bitlamp":
        elem = ET.SubElement(root, "bitlamp", {"id": pid, "zorder": zorder})
        colors = ET.SubElement(elem, "colors", {"elements": "2"})
        ET.SubElement(colors, "color", {"color": "silver", "index": "0"})
        ET.SubElement(colors, "color", {"color": "yellow", "index": "1"})
        if text is not None:
            caps = ET.SubElement(elem, "captions", {"state": "0"})
            ET.SubElement(caps, "caption", {"caption": text, "index": "0"})
    elif tag == "bitbutton":
        elem = ET.SubElement(root, "bitbutton", {"bitsynchro": "true", "shapetype": "SpecifyT1", "id": pid, "zorder": zorder})
        for state in ("0", "1"):
            caps = ET.SubElement(elem, "captions", {"state": state})
            ET.SubElement(caps, "caption", {"caption": text or "Button", "index": "0"})
    elif tag == "wordbutton":
        elem = ET.SubElement(root, "wordbutton", {"id": pid, "zorder": zorder})
        caps = ET.SubElement(elem, "captions", {"state": "0"})
        ET.SubElement(caps, "caption", {"caption": text or "Word Button", "index": "0"})
        colors = ET.SubElement(elem, "colors", {"elements": "1"})
        ET.SubElement(colors, "color", {"color": "silver", "index": "0"})
    elif tag == "commandbutton":
        elem = ET.SubElement(root, "commandbutton", {"id": pid, "zorder": zorder})
        colors = ET.SubElement(elem, "colors", {"elements": "1"})
        ET.SubElement(colors, "color", {"color": "silver", "index": "0"})
        caps = ET.SubElement(elem, "captions", {"state": "0"})
        ET.SubElement(caps, "caption", {"caption": text or "Switch Screen", "index": "0"})
        if screen_number is not None:
            alist = ET.SubElement(elem, "actionlist", {"elements": "1"})
            actions = ET.SubElement(alist, "actions", {"name": "0", "elements": "1"})
            ET.SubElement(actions, "openscreen", {"number": str(screen_number), "index": "0"})
            blist = ET.SubElement(elem, "behaviorlist", {"elements": "1"})
            ET.SubElement(blist, "ontouchup", {"action": "0"})
    elif tag == "numeralio":
        elem = ET.SubElement(root, "numeralio", {"storagetype": "UINTunsigned1word", "id": pid, "zorder": zorder, "bgfilltype": "clear"})
        ET.SubElement(elem, "bevel", {"linewidth": "0", "size": "0"})
    elif tag == "stringio":
        elem = ET.SubElement(root, "stringio", {"id": pid, "zorder": zorder, "bgfilltype": "clear"})
        ET.SubElement(elem, "bevel", {"linewidth": "0", "size": "0"})
        srefs = ET.SubElement(elem, "stringrefs")
        ET.SubElement(srefs, "stringref", {"index": "0"})
    else:
        raise ValueError(f"Unhandled tag '{tag}'")

    ET.SubElement(elem, "size", {"height": str(height), "width": str(width)})
    ET.SubElement(elem, "pos", {"x": str(x), "y": str(y)})

    xml_out = ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
    if address:
        xml_out = set_part_address(xml_out, pid, address, hostname=hostname, datatype=dtype, force_new_key=True)
    return xml_out


def clone_part(
    xml_content: str | bytes,
    source_id: str,
    x: int,
    y: int,
    new_id: str | None = None,
    text: str | None = None,
    address: str | None = None,
    hostname: str = "HOST1",
    datatype: str = "BOOL",
) -> str:
    """Deep-copy an existing part inside <elementclip>, assign a new id/pos, and optionally update text/address."""
    if isinstance(xml_content, str):
        xml_content = xml_content.encode("utf-8")
    root = ET.fromstring(xml_content)
    source = _find_part_by_id(root, source_id)
    if source is None:
        raise ValueError(f"Part with id '{source_id}' not found in XML")

    prefix_match = re.match(r"^([A-Za-z]+)", source_id)
    prefix = prefix_match.group(1) if prefix_match else "PRT"
    pid = new_id or _next_part_id(root, prefix)
    if _find_part_by_id(root, pid) is not None:
        raise ValueError(f"Part with id '{pid}' already exists in XML")

    cloned = copy.deepcopy(source)
    cloned.set("id", pid)
    cloned.set("zorder", str(_next_zorder(root)))

    pos = cloned.find("pos")
    if pos is None:
        ET.SubElement(cloned, "pos", {"x": str(x), "y": str(y)})
    else:
        pos.set("x", str(x))
        pos.set("y", str(y))

    parent_map = {c: p for p in root.iter() for c in p}
    parent = parent_map.get(source, root)
    parent.append(cloned)

    xml_out = ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
    if text is not None:
        xml_out = set_part_text(xml_out, pid, text)
    if address is not None:
        xml_out = set_part_address(xml_out, pid, address, hostname=hostname, datatype=datatype, force_new_key=True)
    return xml_out


def delete_part(xml_content: str | bytes, part_id: str) -> str:
    """Remove a part with matching id from the XML tree."""
    if isinstance(xml_content, str):
        xml_content = xml_content.encode("utf-8")
    root = ET.fromstring(xml_content)

    parent_map = {c: p for p in root.iter() for c in p}
    part = _find_part_by_id(root, part_id)
    if part is None:
        raise ValueError(f"Part with id '{part_id}' not found in XML")

    parent = parent_map.get(part)
    if parent is not None:
        parent.remove(part)
    else:
        raise ValueError(f"Cannot delete root or orphan part '{part_id}'")

    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")
