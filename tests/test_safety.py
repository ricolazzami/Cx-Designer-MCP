import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from safety import backup_project  # noqa: E402
from readers.cx_csv import summarize_folder  # noqa: E402


def test_backup_project_copies_document_and_folder(tmp_path):
    project = tmp_path / "Demo.IPP"
    project.write_bytes(b"ipp")
    folder = tmp_path / "Demo"
    folder.mkdir()
    (folder / "PNLPG000.IPW").write_bytes(b"ipw")

    result = backup_project(project, destination=tmp_path / "backups")

    backup = Path(result["backup"])
    assert backup.is_dir()
    assert (backup / "Demo.IPP").read_bytes() == b"ipp"
    assert (backup / "Demo" / "PNLPG000.IPW").read_bytes() == b"ipw"
    assert (backup / "backup-manifest.json").exists()
    assert result["files"] == 2
    assert project.exists()


def test_backup_project_single_file(tmp_path):
    project = tmp_path / "model.nsz"
    project.write_bytes(b"zip")
    result = backup_project(project, destination=tmp_path / "backups")
    backup = Path(result["backup"])
    assert (backup / "model.nsz").read_bytes() == b"zip"
    assert result["files"] == 1


def test_summarize_folder_skips_missing(tmp_path):
    (tmp_path / "Caption.csv").write_bytes(
        '"PRJ"\r\n"Project/Screen No.","Property","English"\r\n"Project","X","Y"\r\n'.encode("utf-16")
    )
    report = summarize_folder(tmp_path)
    assert report[0]["file"] == "Caption.csv"
    assert report[0]["rows"] == 1
    assert report[0]["version"] == "PRJ"