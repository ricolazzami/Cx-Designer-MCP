"""Reader for the .nsz template container (a ZIP of XML project data)."""
from __future__ import annotations

import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from model import HmiProject, Screen, Tag, screen_from_element


def _text(elem: ET.Element | None, attr: str) -> str | None:
    return elem.get(attr) if elem is not None else None


def _parse_symbols(root: ET.Element) -> tuple[dict[str, str], list[Tag]]:
    symbol_map: dict[str, str] = {}
    tags: list[Tag] = []
    sym_table = root.find("symboltable")
    if sym_table is None:
        return symbol_map, tags
    for sym in sym_table.findall("symbol"):
        key_str = sym.get("key")
        address = sym.get("address") or ""
        name = sym.get("name") or (f"Sym{key_str}" if key_str else "")
        if key_str and address:
            symbol_map[key_str] = address
        tags.append(
            Tag(
                key=_int(key_str),
                name=name,
                address=address,
                datatype=sym.get("datatype"),
                host=_int(sym.get("host")),
                comment=sym.get("comment"),
            )
        )
    return symbol_map, tags


def read_nsz(path: str | Path) -> HmiProject:
    path = Path(path)
    project = HmiProject(path=str(path), format="nsz")
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if "project.xml" in names:
            root = ET.fromstring(archive.read("project.xml"))
            prop = root.find("projectproperty")
            project.language = _text(prop, "language")
            project.model = _text(prop, "modelname")
            project.system_version = _text(prop, "systemversion")
            project_symbols, project_tags = _parse_symbols(root)
            project.tags.extend(project_tags)
            meta: dict[int, ET.Element] = {}
            table = root.find("screentable")
            if table is not None:
                for elem in table.findall("screen"):
                    try:
                        number = int(elem.get("number", "-1"))
                    except ValueError:
                        continue
                    meta[number] = elem

            for name in sorted(n for n in names if n.endswith(".screen")):
                try:
                    number = int(Path(name).stem)
                except ValueError:
                    number = None
                try:
                    elementclip = ET.fromstring(archive.read(name))
                except ET.ParseError:
                    continue
                screen_elem = elementclip.find("screen")
                if screen_elem is None:
                    continue
                clip_symbols, _ = _parse_symbols(elementclip)
                merged_symbols = {**project_symbols, **clip_symbols}
                screen = screen_from_element(screen_elem, source=name, symbols=merged_symbols)
                if number is not None:
                    screen.number = number
                reference = meta.get(screen.number) if screen.number is not None else None
                if reference is not None:
                    screen.title = screen.title or reference.get("title")
                    screen.width = screen.width or _int(reference.get("width"))
                    screen.height = screen.height or _int(reference.get("height"))
                    screen.screen_id = screen.screen_id or reference.get("id")
                project.screens.append(screen)

        for alarm_name in ("AlarmTable.xml", "TroubleShooterTable.xml"):
            if alarm_name in names:
                try:
                    root = ET.fromstring(archive.read(alarm_name))
                except ET.ParseError:
                    continue
                project.alarms.extend({"tag": child.tag, **child.attrib} for child in root)

        if "StringTable.xml" in names:
            try:
                root = ET.fromstring(archive.read("StringTable.xml"))
            except ET.ParseError:
                root = None
            if root is not None:
                for child in root.iter():
                    if child.tag in {"string", "text"} and (child.text or child.attrib):
                        project.strings.append({"tag": child.tag, **child.attrib, "text": (child.text or "").strip()})

    project.screens.sort(key=lambda screen: (screen.number if screen.number is not None else 1 << 30))
    return project


def _int(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(value, 0)
    except ValueError:
        return None
