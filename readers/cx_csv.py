"""Reader/writer for CX-Designer CSV exports.

CX-Designer writes UTF-16 text with a leading version line (`CXDVER1`, `PRJ`)
followed by a quoted comma-separated header and rows. Text and attributes are
covered; geometry is not.
"""
from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import Any

VERSION_PREFIXES = ("CXDVER", "PRJ")


def _decode(data: bytes) -> tuple[str, str]:
    for encoding in ("utf-16", "utf-8-sig", "cp932", "latin-1"):
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" not in text[:200]:
            return text, encoding
    return data.decode("latin-1"), "latin-1"


def read_cxd_csv(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    text, encoding = _decode(path.read_bytes())
    # Do NOT use str.splitlines(): it also splits on \x0b, \u2028 ... and
    # normalises CRLF inside quoted multi-line captions. Only peel off the
    # first physical line (version marker) and let csv handle the rest.
    version = None
    body = text
    first, sep, rest = text.partition("\n")
    candidate = first.rstrip("\r").strip().strip('"')
    if candidate.startswith(VERSION_PREFIXES) and "," not in first and "\t" not in first:
        version = candidate
        body = rest
    while body.startswith(("\r\n", "\n")):
        body = body[2:] if body.startswith("\r\n") else body[1:]
    header_line = body.partition("\n")[0]
    delimiter = "\t" if header_line.count("\t") > header_line.count(",") else ","
    reader = csv.DictReader(io.StringIO(body, newline=""), delimiter=delimiter)
    rows = [dict(row) for row in reader]
    return {
        "path": str(path),
        "encoding": encoding,
        "version": version,
        "delimiter": delimiter,
        "header": reader.fieldnames or [],
        "rows": rows,
    }


def write_cxd_csv(path: str | Path, header: list[str], rows: list[dict[str, Any]], version: str | None = None) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.StringIO()
    if version:
        clean_ver = version.strip().strip('"')
        buffer.write(f'"{clean_ver}"\r\n')
    writer = csv.DictWriter(
        buffer,
        fieldnames=header,
        extrasaction="ignore",
        quoting=csv.QUOTE_ALL,
        lineterminator="\r\n",
    )
    writer.writeheader()
    for row in rows:
        writer.writerow({key: row.get(key, "") for key in header})
    path.write_bytes(buffer.getvalue().encode("utf-16"))
    return path


def summarize_folder(folder: str | Path) -> list[dict[str, Any]]:
    """Parse every CSV in a folder and return a compact validation report."""
    report: list[dict[str, Any]] = []
    for path in sorted(Path(folder).glob("*.csv")):
        try:
            data = read_cxd_csv(path)
            report.append({
                "file": path.name,
                "version": data["version"],
                "rows": len(data["rows"]),
                "header": data["header"],
            })
        except Exception as error:
            report.append({"file": path.name, "error": str(error)})
    return report


def caption_by_key(
    rows: list[dict[str, Any]],
    key: str | None = None,
    part_id: str | None = None,
    screen: str | None = None,
) -> dict[str, Any] | None:
    norm_screen = f"Screen-{screen}" if screen is not None and str(screen).isdigit() else screen
    for row in rows:
        if key is not None and row.get("Property") != key:
            continue
        if part_id is not None and row.get("Parts ID") != part_id:
            continue
        if norm_screen is not None and row.get("Project/Screen No.") != norm_screen:
            continue
        return row
    return None


def set_caption(
    rows: list[dict[str, Any]],
    key: str | None,
    english: str,
    part_id: str | None = None,
    screen: str | None = None,
    japanese: str | None = None,
) -> bool:
    row = caption_by_key(rows, key=key, part_id=part_id, screen=screen)
    if row is None:
        return False
    row["English"] = english
    if japanese is not None and "Japanese" in row:
        row["Japanese"] = japanese
    return True


def list_captions(
    folder: str | Path,
    screen: str | None = None,
    part_id: str | None = None,
) -> list[dict[str, Any]]:
    path = Path(folder) / "Caption.csv"
    data = read_cxd_csv(path)
    norm_screen = f"Screen-{screen}" if screen is not None and str(screen).isdigit() else screen
    results = []
    for row in data["rows"]:
        if norm_screen is not None and row.get("Project/Screen No.") != norm_screen:
            continue
        if part_id is not None and row.get("Parts ID") != part_id:
            continue
        results.append(row)
    return results


def update_caption_file(
    folder: str | Path,
    english: str,
    part_id: str | None = None,
    prop: str | None = None,
    screen: str | None = None,
    japanese: str | None = None,
) -> dict[str, Any]:
    if part_id is None and prop is None:
        raise ValueError("Provide at least part_id or prop to target a caption row")
    path = Path(folder) / "Caption.csv"
    data = read_cxd_csv(path)
    matched = caption_by_key(data["rows"], key=prop, part_id=part_id, screen=screen)
    if matched is None:
        raise ValueError(f"Caption row not found for screen={screen!r}, part_id={part_id!r}, prop={prop!r}")
    matched["English"] = english
    if japanese is not None and "Japanese" in matched:
        matched["Japanese"] = japanese
    write_cxd_csv(path, data["header"], data["rows"], version=data["version"])
    return {"path": str(path), "updated": matched}


def list_alarms(folder: str | Path) -> list[dict[str, Any]]:
    path = Path(folder) / "Alarm.csv"
    data = read_cxd_csv(path)
    return data["rows"]


def upsert_alarm_file(
    folder: str | Path,
    address: str,
    message_en: str,
    display_type: str = "lowalarm",
    priority: str = "1",
    group_no: str = "0",
    screen_no: str = "0",
    auto_switch: str = "OFF",
    message_ja: str = "",
) -> dict[str, Any]:
    path = Path(folder) / "Alarm.csv"
    data = read_cxd_csv(path)
    target = None
    for row in data["rows"]:
        if row.get("Address") == address:
            target = row
            break
    created = False
    if target is None:
        created = True
        target = {col: "" for col in data["header"]}
        target.update({
            "Address": address,
            "Priority": str(priority),
            "Display Type": display_type,
            "Group No.": str(group_no),
            "Group Name": "",
            "Auto Switch Screen": auto_switch,
            "Screen No.": str(screen_no),
            "Auto Deletion": "OFF",
            "Save History": "ON",
            "Occurred Text": "0",
            "Released Text": "0",
            "Detection Type": "posedge",
            "Label(English)Alarm Message": message_en,
            "Label(Japanese)Alarm Message": message_ja,
        })
        data["rows"].append(target)
    else:
        target["Label(English)Alarm Message"] = message_en
        target["Display Type"] = display_type
        target["Priority"] = str(priority)
        target["Group No."] = str(group_no)
        target["Screen No."] = str(screen_no)
        target["Auto Switch Screen"] = auto_switch
        if message_ja:
            target["Label(Japanese)Alarm Message"] = message_ja
    write_cxd_csv(path, data["header"], data["rows"], version=data["version"])
    return {"path": str(path), "created": created, "row": target}


def list_strings(folder: str | Path) -> list[dict[str, Any]]:
    folder_path = Path(folder)
    st_path = folder_path / "StringTable.csv"
    if st_path.exists():
        return read_cxd_csv(st_path)["rows"]
    cap_path = folder_path / "Caption.csv"
    if cap_path.exists():
        data = read_cxd_csv(cap_path)
        return [r for r in data["rows"] if (r.get("Property") or "").startswith("StringTable-")]
    raise FileNotFoundError(f"Neither StringTable.csv nor Caption.csv found in {folder_path}")


def upsert_string_file(
    folder: str | Path,
    index: int,
    english: str,
    japanese: str = "",
) -> dict[str, Any]:
    folder_path = Path(folder)
    st_path = folder_path / "StringTable.csv"
    if st_path.exists():
        data = read_cxd_csv(st_path)
        key_col = data["header"][0] if data["header"] else "No."
        en_col = next((c for c in data["header"] if "English" in c), "English")
        ja_col = next((c for c in data["header"] if "Japanese" in c), "Japanese")
        target = next((r for r in data["rows"] if r.get(key_col) in {str(index), f"StringTable-{index}"}), None)
        created = target is None
        if target is None:
            target = {col: "" for col in data["header"]}
            target[key_col] = str(index)
            data["rows"].append(target)
        target[en_col] = english
        if japanese or ja_col in target:
            target[ja_col] = japanese
        write_cxd_csv(st_path, data["header"], data["rows"], version=data["version"])
        return {"path": str(st_path), "created": created, "row": target}

    cap_path = folder_path / "Caption.csv"
    data = read_cxd_csv(cap_path)
    prop_key = f"StringTable-{index}"
    target = caption_by_key(data["rows"], key=prop_key)
    created = target is None
    if target is None:
        target = {col: "" for col in data["header"]}
        target.update({
            "Project/Screen No.": "Project",
            "Title": "",
            "Parts ID": "",
            "Parts Comment": "",
            "Property": prop_key,
            "English": english,
            "Japanese": japanese,
        })
        data["rows"].append(target)
    else:
        target["English"] = english
        if japanese:
            target["Japanese"] = japanese
    write_cxd_csv(cap_path, data["header"], data["rows"], version=data["version"])
    return {"path": str(cap_path), "created": created, "row": target}