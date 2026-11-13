"""In-memory model for an CX-Designer HMI project.

The model is deliberately small: it holds what an agent needs to answer
questions and to make safe edits, not a full copy of every vendor attribute.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from xml.etree import ElementTree as ET

# Tags that appear inside <screen> but are not placed objects.
META_TAGS = {
    "oldflickers", "oldflicker", "multicontents", "addresstable", "address",
    "colors", "color", "fonts", "font", "captions", "caption", "bevel",
    "advancedraw", "parts", "tag", "tags", "banks", "bank", "keypads", "keypad",
    "flickers", "flickeritem", "texts", "text", "strings", "string", "rows",
    "row", "columns", "column", "sheets", "sheet", "words", "word",
    "numeraliobank", "datalogs", "datalog", "graphs", "graph",
}


@dataclass
class Part:
    tag: str
    index: int
    x: int | None = None
    y: int | None = None
    width: int | None = None
    height: int | None = None
    object_id: str | None = None
    zorder: int | None = None
    caption: str | None = None
    address: str | None = None
    attributes: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "tag": self.tag,
            "index": self.index,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "id": self.object_id,
            "zorder": self.zorder,
            "caption": self.caption,
            "address": self.address,
        }


@dataclass
class Screen:
    number: int | None
    screen_id: str | None
    title: str | None
    width: int | None
    height: int | None
    parts: list[Part] = field(default_factory=list)
    source: str | None = None
    bg_color: int | None = None

    def as_dict(self) -> dict[str, Any]:
        data = {
            "number": self.number,
            "id": self.screen_id,
            "title": self.title,
            "width": self.width,
            "height": self.height,
            "part_count": len(self.parts),
            "source": self.source,
        }
        if self.bg_color is not None:
            data["bg_color"] = self.bg_color
        return data


@dataclass
class Tag:
    key: int | None
    name: str
    address: str
    datatype: str | None = None
    host: int | None = None
    comment: str | None = None
    visible: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "name": self.name,
            "address": self.address,
            "datatype": self.datatype,
            "host": self.host,
            "comment": self.comment,
            "visible": self.visible,
        }


@dataclass
class HmiProject:
    path: str
    format: str
    model: str | None = None
    system_version: str | None = None
    language: str | None = None
    screens: list[Screen] = field(default_factory=list)
    tags: list[Tag] = field(default_factory=list)
    alarms: list[dict[str, Any]] = field(default_factory=list)
    strings: list[dict[str, Any]] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "format": self.format,
            "model": self.model,
            "system_version": self.system_version,
            "language": self.language,
            "screens": len(self.screens),
            "parts": sum(len(screen.parts) for screen in self.screens),
            "tags": len(self.tags),
            "alarms": len(self.alarms),
        }


def _int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(value, 0)
    except ValueError:
        try:
            return int(float(value))
        except ValueError:
            return None


def _resolve_part_address(elem: ET.Element, symbols: dict[str, str] | None = None) -> str | None:
    address = elem.find("addresstable/address")
    if address is None:
        address = elem.find("address")
    if address is not None and address.get("address"):
        return address.get("address")
    symbols = symbols or {}
    for attr in ("ref", "wref", "rref1"):
        ref_key = elem.get(attr)
        if ref_key and ref_key in symbols:
            return symbols[ref_key]
    str_ref = elem.find("stringrefs/stringref")
    if str_ref is not None and str_ref.get("ref") in symbols:
        return symbols[str_ref.get("ref", "")]
    ref_prop = elem.find("referencelist/refproperty")
    if ref_prop is not None and ref_prop.get("ref") in symbols:
        return symbols[ref_prop.get("ref", "")]
    return None


def part_from_element(elem: ET.Element, index: int, symbols: dict[str, str] | None = None) -> Part:
    pos = elem.find("pos")
    size = elem.find("size")
    caption = elem.find("captions/caption")
    if caption is None:
        caption = elem.find("caption")
    part = Part(
        tag=elem.tag,
        index=index,
        x=_int(pos.get("x")) if pos is not None else None,
        y=_int(pos.get("y")) if pos is not None else None,
        width=_int(size.get("width")) if size is not None else None,
        height=_int(size.get("height")) if size is not None else None,
        object_id=elem.get("id"),
        zorder=_int(elem.get("zorder")),
        caption=caption.get("caption") if caption is not None else None,
        address=_resolve_part_address(elem, symbols),
    )
    return part


def parts_from_screen(elem: ET.Element, symbols: dict[str, str] | None = None) -> list[Part]:
    parts: list[Part] = []
    for child in elem:
        if child.tag in META_TAGS:
            continue
        if child.find("pos") is None and child.tag not in {"rect", "table"}:
            continue
        parts.append(part_from_element(child, len(parts), symbols=symbols))
    return parts


def screen_from_element(elem: ET.Element, source: str | None = None, symbols: dict[str, str] | None = None) -> Screen:
    return Screen(
        number=_int(elem.get("number")),
        screen_id=elem.get("id"),
        title=elem.get("title"),
        width=_int(elem.get("width")),
        height=_int(elem.get("height")),
        parts=parts_from_screen(elem, symbols=symbols),
        source=source,
    )
