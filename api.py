"""High-level safe API for CX-Designer HMI projects."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from model import HmiProject
from readers import describe_xnp, read_ipp, read_ipw, read_nsz, read_xnp


class HmiError(RuntimeError):
    pass


class SafeHmiProject:
    def __init__(self, target_path: str | Path, allow_write: bool = False):
        self.path = Path(target_path).resolve()
        self.allow_write = allow_write
        self.project: HmiProject = self._load()

    def _load(self) -> HmiProject:
        if not self.path.exists():
            raise HmiError(f"project not found: {self.path}")
        suffix = self.path.suffix.lower()
        if self.path.is_dir():
            return read_ipp(self.path / (self.path.name + ".IPP")) if (self.path / (self.path.name + ".IPP")).exists() else read_ipp(self.path)
        if suffix == ".nsz":
            return read_nsz(self.path)
        if suffix == ".ipp":
            return read_ipp(self.path)
        if suffix == ".ipw":
            project = HmiProject(path=str(self.path), format="ipw")
            project.screens.append(read_ipw(self.path))
            return project
        if suffix in {".xnp", ".xnb"}:
            return read_xnp(self.path)
        raise HmiError(f"unsupported project type: {suffix}")

    def reload(self) -> dict[str, Any]:
        self.project = self._load()
        return self.summary()

    # -- reads -----------------------------------------------------------
    def summary(self) -> dict[str, Any]:
        return self.project.summary()

    def list_screens(self) -> list[dict[str, Any]]:
        return [screen.as_dict() for screen in self.project.screens]

    def get_screen(self, number: int) -> dict[str, Any]:
        screen = self._screen(number)
        data = screen.as_dict()
        data["parts"] = [part.as_dict() for part in screen.parts]
        return data

    def list_parts(self, number: int) -> list[dict[str, Any]]:
        return [part.as_dict() for part in self._screen(number).parts]

    def get_part(self, number: int, index: int) -> dict[str, Any]:
        screen = self._screen(number)
        if index < 0 or index >= len(screen.parts):
            raise HmiError(f"part index out of range: {number}/{index}")
        return screen.parts[index].as_dict()

    def list_tags(self) -> list[dict[str, Any]]:
        return [tag.as_dict() for tag in self.project.tags]

    def search(self, query: str) -> list[dict[str, Any]]:
        needle = query.lower()
        hits: list[dict[str, Any]] = []
        for screen in self.project.screens:
            for part in screen.parts:
                fields = [part.tag, part.caption or "", part.address or "", part.object_id or ""]
                if any(needle in field.lower() for field in fields):
                    hits.append({"type": "part", "screen": screen.number, **part.as_dict()})
        for tag in self.project.tags:
            if needle in tag.name.lower() or needle in tag.address.lower():
                hits.append({"type": "tag", **tag.as_dict()})
        return hits

    # -- safety ----------------------------------------------------------
    def validate(self) -> dict[str, Any]:
        errors: list[str] = []
        warnings: list[str] = []
        seen: set[str] = set()
        for screen in self.project.screens:
            key = screen.screen_id or str(screen.number)
            if key in seen:
                errors.append(f"duplicate screen id: {key}")
            seen.add(key)
            if not screen.parts:
                warnings.append(f"screen {key} has no placed parts")
            for part in screen.parts:
                if None in (part.x, part.y, part.width, part.height):
                    warnings.append(f"screen {key} part {part.index} ({part.tag}) has no geometry")
                    continue
                if screen.width and screen.height and (
                    part.x + part.width > screen.width + 1 or part.y + part.height > screen.height + 1
                ):
                    warnings.append(
                        f"screen {key} part {part.index} ({part.tag}) protrudes outside the screen"
                    )
        return {"ok": not errors, "errors": errors, "warnings": warnings}

    def describe_xnp(self) -> dict[str, Any]:
        return describe_xnp(self.path)

    def commit(self) -> dict[str, Any]:
        if not self.allow_write:
            raise HmiError("writing disabled; start the server with --allow-write")
        raise HmiError("write path not implemented yet (P2); see docs/decisions/ADR-001-authoring-format.md")

    # -- helpers ---------------------------------------------------------
    def _screen(self, number: int):
        for screen in self.project.screens:
            if screen.number == number:
                return screen
        raise HmiError(f"screen not found: {number}")
