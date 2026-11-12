"""Reader for the NSD source projects (.xnp) and v7 projects (.xnb).

P0 has not produced a sample yet, so the reader detects the container and, when
the payload is XML or a ZIP of XML, reuses the .nsz parser.
"""
from __future__ import annotations

import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from model import HmiProject
from readers.nsz import read_nsz


def describe(path: str | Path) -> dict:
    path = Path(path)
    data = path.read_bytes()
    info = {"path": str(path), "size": len(data), "kind": "binary", "head": data[:16].hex(" ")}
    if data[:4] == b"PK\x03\x04":
        info["kind"] = "zip"
        with zipfile.ZipFile(path) as archive:
            info["entries"] = archive.namelist()[:40]
    elif data.lstrip()[:1] == b"<":
        info["kind"] = "xml"
        try:
            info["root"] = ET.fromstring(data).tag
        except ET.ParseError as error:
            info["xml_error"] = str(error)
    else:
        info["kind"] = "binary"
    return info


def read_xnp(path: str | Path) -> HmiProject:
    path = Path(path)
    data = path.read_bytes()
    if data[:4] == b"PK\x03\x04":
        with zipfile.ZipFile(path) as archive:
            if "project.xml" in archive.namelist():
                return read_nsz(path)
        raise NotImplementedError("zip container without project.xml; inspect docs/format-notes.md")
    if data.lstrip()[:1] == b"<":
        project = HmiProject(path=str(path), format=path.suffix.lstrip("."))
        root = ET.fromstring(data)
        prop = root.find("projectproperty")
        if prop is not None:
            project.language = prop.get("language")
            project.model = prop.get("modelname")
            project.system_version = prop.get("systemversion")
        return project
    raise NotImplementedError("binary .xnp/.xnb not decoded yet; see docs/decisions/ADR-001-authoring-format.md")
