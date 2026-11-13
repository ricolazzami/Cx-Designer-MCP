"""Backup and atomic-write helpers shared by the write paths."""
from __future__ import annotations

import datetime as dt
import fnmatch
import json
import os
import shutil
from pathlib import Path

# CX-Designer keeps zero-byte .ipx locks and Access .ldb locks while a project
# is open; its own 000Backup_* folder is not part of the source state.
IGNORE_PATTERNS = ("*.ipx", "*.ldb", "*.laccdb", "000Backup_*")


def timestamp() -> str:
    return dt.datetime.now().strftime("%Y%m%d-%H%M%S")


def backup(path: str | Path) -> Path | None:
    path = Path(path)
    if not path.exists():
        return None
    target = path.with_name(f"{path.name}.bak-{timestamp()}")
    shutil.copy2(path, target)
    return target


def atomic_replace(tmp: str | Path, target: str | Path) -> Path:
    tmp, target = Path(tmp), Path(target)
    if target.exists():
        try:
            target.chmod(0o666)
        except OSError:
            pass
    os.replace(tmp, target)
    return target


def write_atomic(target: str | Path, data: bytes, keep_backup: bool = True) -> dict:
    """Write bytes to target through a temporary sibling file."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    saved = backup(target) if keep_backup else None
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_bytes(data)
    atomic_replace(tmp, target)
    return {"path": str(target), "backup": str(saved) if saved else None}


def _ignored(path: Path) -> bool:
    return any(fnmatch.fnmatch(part, pattern) for part in path.parts for pattern in IGNORE_PATTERNS)


def _copy_tree(source: Path, destination: Path, skipped: list[dict]) -> int:
    count = 0
    for item in source.rglob("*"):
        relative = item.relative_to(source)
        if _ignored(relative):
            continue
        target = destination / relative
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(item, target)
            count += 1
        except OSError as error:
            skipped.append({"file": str(relative), "error": str(error)})
    return count


def _copy_item(item: Path, destination: Path, skipped: list[dict]) -> int:
    if item.is_dir():
        target = destination / item.name
        target.mkdir(parents=True, exist_ok=True)
        return _copy_tree(item, target, skipped)
    if item.is_file():
        try:
            shutil.copy2(item, destination / item.name)
            return 1
        except OSError as error:
            skipped.append({"file": item.name, "error": str(error)})
    return 0


def backup_project(project_path: str | Path, destination: str | Path | None = None) -> dict:
    """Copy a whole project (document + sibling folder) into a timestamped backup.

    Returns the backup folder and a file count. The backup is created next to the
    project unless `destination` is given.
    """
    path = Path(project_path).resolve()
    if not path.exists():
        raise FileNotFoundError(path)

    stamp = timestamp()
    if path.suffix.lower() == ".ipp":
        parent = path.parent
        folder = path.with_suffix("")
        name = f"{path.stem}.bak-{stamp}"
        items = [path] + ([folder] if folder.is_dir() else [])
    elif path.is_dir():
        parent = path.parent
        name = f"{path.name}.bak-{stamp}"
        items = [path]
    else:
        parent = path.parent
        name = f"{path.stem}.bak-{stamp}"
        items = [path]

    base = Path(destination).resolve() if destination else parent
    target = base / name
    if target.exists():
        raise FileExistsError(target)
    target.mkdir(parents=True, exist_ok=False)

    files = 0
    skipped: list[dict] = []
    for item in items:
        files += _copy_item(item, target, skipped)

    manifest = {
        "source": str(path),
        "created": dt.datetime.now().isoformat(timespec="seconds"),
        "files": files,
        "items": [str(item) for item in items],
        "skipped": skipped,
    }
    manifest_path = target / "backup-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"backup": str(target), "files": files, "skipped": skipped, "manifest": str(manifest_path)}
