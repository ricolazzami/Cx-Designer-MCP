"""Pure Python XML editor for nsdclip::comp <elementclip> payloads.

Allows reading, inspecting, and editing parts inside clipboard XML (text,
address/ref, position, size, deletion) without needing CX-Designer GUI open.
"""
from __future__ import annotations

import io
from typing import Any
from xml.etree import ElementTree as ET


def _find_part_by_id(root: ET.Element, part_id: str) -> ET.Element | None:
    for elem in root.iter():
        if elem.get("id") == part_id:
            return elem
    return None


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

        ref = elem.get("ref")
        addr = symbol_map.get(ref, {}).get("address") if ref else None

        parts.append({
            "id": pid,
            "tag": tag,
            "zorder": int(elem.get("zorder")) if elem.get("zorder") else None,
            "ref": ref,
            "address": addr,
            "captions": captions,
            "pos": {"x": int(pos.get("x")), "y": int(pos.get("y"))} if pos is not None and pos.get("x") and pos.get("y") else None,
            "size": {"width": int(size.get("width")), "height": int(size.get("height"))} if size is not None and size.get("width") and size.get("height") else None,
        })
    return parts


def set_part_text(xml_content: str | bytes, part_id: str, new_text: str, caption_index: int = 0) -> str:
    """Set caption text for part with matching id."""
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
        cap_elem = ET.SubElement(captions_parent, "caption", {"caption": new_text, "index": str(caption_index)})
    else:
        target = None
        for c in caps:
            if c.get("index") == str(caption_index) or (c.get("caption") and target is None):
                target = c
                break
        if target is None:
            target = caps[0]
        target.set("caption", new_text)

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


def set_part_address(xml_content: str | bytes, part_id: str, new_address: str, hostname: str = "HOST1", datatype: str = "BOOL") -> str:
    """Update or link symbol address for a part with matching id.
    
    If part has a ref attribute, updates the symbol entry in symboltable or adds one.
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

    ref = part.get("ref")
    if not ref:
        keys = []
        for sym in sym_table.findall("symbol"):
            k = sym.get("key")
            if k and k.isdigit():
                keys.append(int(k))
        new_key = str(max(keys, default=0) + 1)
        part.set("ref", new_key)
        ref = new_key

    found_sym = None
    for sym in sym_table.findall("symbol"):
        if sym.get("key") == ref:
            found_sym = sym
            break

    if found_sym is not None:
        found_sym.set("address", new_address)
        if hostname:
            found_sym.set("hostname", hostname)
        if datatype:
            found_sym.set("datatype", datatype)
    else:
        ET.SubElement(sym_table, "symbol", {
            "key": ref,
            "host": "1",
            "hostname": hostname,
            "hosttype": "3",
            "name": f"AutoGen{ref}",
            "address": new_address,
            "datatype": datatype,
        })

    return ET.tostring(root, encoding="utf-8", xml_declaration=True).decode("utf-8")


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
