"""High-level safe API for CX-Designer HMI projects."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from model import HmiProject
from plc_sync import audit_plc_hmi, convert_address, sync_plc_to_hmi
from readers import delete_symbol, describe_xnp, read_ipp, read_ipw, read_nsz, read_xnp, upsert_symbol
from writers.ipw import clone_ipw_screen, delete_ipw_screen, update_ipw_screen


class HmiError(RuntimeError):
    pass


class SafeHmiProject:
    def __init__(self, target_path: str | Path, allow_write: bool = False):
        self.path = Path(target_path).resolve()
        self.allow_write = allow_write
        self.offline_dirty = False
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

    def _after_offline_write(self) -> None:
        # Files changed on disk behind the GUI's back: a later Ctrl+S would overwrite them.
        self.offline_dirty = True
        self.project = self._load()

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
            tag_fields = [tag.name, tag.address, tag.comment or ""]
            if any(needle in f.lower() for f in tag_fields):
                hits.append({"type": "tag", **tag.as_dict()})
        return hits

    # -- writes (SymbolTable.mdb) ----------------------------------------
    def upsert_tag(
        self,
        name: str,
        address: str,
        datatype: str = "BOOL",
        host: int = 1,
        comment: str | None = None,
        visible: bool = True,
        key: int | None = None,
        backup: bool = True,
    ) -> dict[str, Any]:
        if not self.allow_write:
            raise HmiError("writing disabled; start the server with --allow-write")
        res = upsert_symbol(
            self.path,
            name=name,
            address=address,
            datatype=datatype,
            host=host,
            comment=comment,
            visible=visible,
            key=key,
            keep_backup=backup,
        )
        self._after_offline_write()
        return {"ok": True, **res}

    def delete_tag(self, name_or_key: str | int, backup: bool = True) -> dict[str, Any]:
        if not self.allow_write:
            raise HmiError("writing disabled; start the server with --allow-write")
        try:
            res = delete_symbol(self.path, name_or_key, keep_backup=backup)
        except KeyError as exc:
            raise HmiError(str(exc)) from exc
        self._after_offline_write()
        return {"ok": True, **res}

    # -- writes (Screens: .IPW + SymbolTable.mdb) ------------------------
    def update_screen(
        self,
        number: int,
        *,
        title: str | None = None,
        width: int | None = None,
        height: int | None = None,
        bg_color: int | None = None,
        backup: bool = True,
    ) -> dict[str, Any]:
        if not self.allow_write:
            raise HmiError("writing disabled; start the server with --allow-write")
        try:
            res = update_ipw_screen(
                self.path,
                number,
                title=title,
                width=width,
                height=height,
                bg_color=bg_color,
                keep_backup=backup,
            )
        except (FileNotFoundError, ValueError) as exc:
            raise HmiError(str(exc)) from exc
        self._after_offline_write()
        return {"ok": True, **res}

    def clone_screen(
        self,
        source_number: int,
        target_number: int,
        *,
        title: str | None = None,
        width: int | None = None,
        height: int | None = None,
        bg_color: int | None = None,
        overwrite: bool = False,
        backup: bool = True,
    ) -> dict[str, Any]:
        if not self.allow_write:
            raise HmiError("writing disabled; start the server with --allow-write")
        try:
            res = clone_ipw_screen(
                self.path,
                source_number,
                target_number,
                title=title,
                width=width,
                height=height,
                bg_color=bg_color,
                overwrite=overwrite,
                keep_backup=backup,
            )
        except (FileNotFoundError, FileExistsError, ValueError) as exc:
            raise HmiError(str(exc)) from exc
        self._after_offline_write()
        return {"ok": True, **res}

    def delete_screen(self, number: int, *, backup: bool = True) -> dict[str, Any]:
        if not self.allow_write:
            raise HmiError("writing disabled; start the server with --allow-write")
        try:
            res = delete_ipw_screen(self.path, number, keep_backup=backup)
        except FileNotFoundError as exc:
            raise HmiError(str(exc)) from exc
        self._after_offline_write()
        return {"ok": True, **res}

    # -- cross-backend PLC <-> HMI sync ----------------------------------
    def convert_plc_address(
        self,
        address: str,
        datatype: str | None = None,
        host: int = 1,
    ) -> dict[str, Any]:
        try:
            return {"ok": True, **convert_address(address, datatype=datatype, default_host=host)}
        except ValueError as exc:
            raise HmiError(str(exc)) from exc

    def audit_plc_sync(
        self,
        *,
        plc_path: str | Path | None = None,
        symbols: list[dict[str, Any]] | None = None,
        host: int = 1,
    ) -> dict[str, Any]:
        try:
            res = audit_plc_hmi(self.path, plc_path=plc_path, symbols=symbols, host=host)
            return {"ok": True, **res}
        except (FileNotFoundError, ValueError) as exc:
            raise HmiError(str(exc)) from exc

    def sync_plc_symbols(
        self,
        *,
        plc_path: str | Path | None = None,
        symbols: list[dict[str, Any]] | None = None,
        host: int = 1,
        overwrite: bool = True,
        dry_run: bool = False,
        backup: bool = True,
    ) -> dict[str, Any]:
        if not dry_run and not self.allow_write:
            raise HmiError("writing disabled; start the server with --allow-write")
        try:
            res = sync_plc_to_hmi(
                self.path,
                plc_path=plc_path,
                symbols=symbols,
                host=host,
                overwrite=overwrite,
                dry_run=dry_run,
                keep_backup=backup,
            )
        except (FileNotFoundError, ValueError) as exc:
            raise HmiError(str(exc)) from exc
        if not dry_run:
            self._after_offline_write()
        return {"ok": True, **res}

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

    def commit(self, backup: bool = True, nsd_path: str | Path | None = None) -> dict[str, Any]:
        if not self.allow_write:
            raise HmiError("writing disabled; start the server with --allow-write")
        val = self.validate()
        if not val["ok"]:
            raise HmiError(f"validation failed: {val['errors']}")
        from safety import backup_project

        saved = backup_project(self.path) if backup else None
        gui_saved = False
        skipped = None
        try:
            if self.offline_dirty:
                skipped = "offline edits on disk; GUI Ctrl+S skipped to avoid overwriting them (reopen project in CX-Designer)"
                raise RuntimeError(skipped)
            from ui.csv_bridge import CsvBridge

            bridge = CsvBridge(nsd_path, timeout=2.0)
            title = (bridge.designer.main().window_text() or "").lower()
            # Only Ctrl+S when the GUI has *this* project open; never save an unrelated one.
            if Path(self.path).stem.lower() in title:
                bridge.save()
                gui_saved = True
        except Exception:
            gui_saved = False
        self.project = self._load()
        out = {"ok": True, "saved": True, "gui_saved": gui_saved, "validation": val, "backup": saved}
        if skipped:
            out["warning"] = skipped
        return out

    # -- helpers ---------------------------------------------------------
    def _screen(self, number: int):
        for screen in self.project.screens:
            if screen.number == number:
                return screen
        raise HmiError(f"screen not found: {number}")
