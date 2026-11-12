"""Minimal writer for .nsz (ZIP of XML) used for controlled experiments.

ponytail: this rewrites the whole archive and, for title edits, does a targeted
string replacement on project.xml. Upgrade to lxml tree editing when P2 needs
structural edits.
"""
from __future__ import annotations

import re
import shutil
import zipfile
from pathlib import Path


def rewrite_nsz(src: str | Path, dst: str | Path, updates: dict[str, bytes]) -> Path:
    src, dst = Path(src), Path(dst)
    if src.resolve() == dst.resolve():
        raise ValueError("src and dst must differ")
    with zipfile.ZipFile(src) as archive:
        infos = archive.infolist()
        with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as out:
            for info in infos:
                data = updates.get(info.filename)
                if data is None:
                    data = archive.read(info.filename)
                out.writestr(info, data)
    return dst


def set_screen_title(src: str | Path, dst: str | Path, screen_id: str, title: str) -> Path:
    src = Path(src)
    with zipfile.ZipFile(src) as archive:
        project = archive.read("project.xml").decode("utf-8")
    pattern = re.compile(r'(<screen\b[^>]*\bid="%s"[^>]*\btitle=")[^"]*(")' % re.escape(screen_id))
    new_project, count = pattern.subn(lambda m: m.group(1) + title + m.group(2), project)
    if count == 0:
        raise ValueError(f"screen id {screen_id!r} not found in project.xml")
    return rewrite_nsz(src, dst, {"project.xml": new_project.encode("utf-8")})
