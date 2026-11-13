import shutil
import struct
from pathlib import Path

import pytest

from writers.ipw import (
    _ipp_apply_sheet_offset,
    clone_ipw_screen,
    delete_ipw_screen,
    ipw_apply_sheet_mask,
    ipw_checksum,
    patch_ipw_header_bytes,
)

SAMPLE = Path(r"C:\Program Files (x86)\OMRON\CX-One\CX-Designer\Manual\SampleProjectData\Tutorial_A")
SAMPLE_IPP = SAMPLE.with_suffix(".IPP")


@pytest.mark.skipif(not SAMPLE.exists(), reason="CX-Designer sample not installed")
@pytest.mark.parametrize("name", ["PNLPG000.IPW", "PNLPG001.IPW", "PNLPG003.IPW", "PNLPGFFF.IPW"])
def test_vendor_files_have_sum8_trailer(name):
    data = (SAMPLE / name).read_bytes()
    assert data[-1] == ipw_checksum(data)


@pytest.mark.skipif(not SAMPLE.exists(), reason="CX-Designer sample not installed")
@pytest.mark.parametrize("title", ["Judul Baru", "", "Layar Ünïcode 画面"])
def test_patch_recomputes_checksum(title):
    out = patch_ipw_header_bytes((SAMPLE / "PNLPG001.IPW").read_bytes(), title=title, width=640)
    assert out[-1] == ipw_checksum(out)


@pytest.mark.skipif(not SAMPLE.exists(), reason="CX-Designer sample not installed")
def test_clone_and_delete_sync_ipp_apply_sheet_and_checksum(tmp_path):
    ipp_dst = tmp_path / "Tutorial_A.IPP"
    fol_dst = tmp_path / "Tutorial_A"
    fol_dst.mkdir()
    shutil.copy2(SAMPLE_IPP, ipp_dst)
    shutil.copy2(SAMPLE / "PNLPG000.IPW", fol_dst / "PNLPG000.IPW")
    ipp_dst.chmod(0o666)
    (fol_dst / "PNLPG000.IPW").chmod(0o666)

    clone_ipw_screen(ipp_dst, 0, 10, title="Klon 10")
    clone_ipw_screen(ipp_dst, 0, 300, title="Klon 300")

    ipp_bytes = ipp_dst.read_bytes()
    assert ipp_bytes[-1] == (sum(ipp_bytes[:-1]) & 0xFF)
    src_mask = ipw_apply_sheet_mask((fol_dst / "PNLPG000.IPW").read_bytes())
    assert src_mask == 1
    assert struct.unpack_from("<H", ipp_bytes, _ipp_apply_sheet_offset(10))[0] == src_mask
    assert struct.unpack_from("<H", ipp_bytes, _ipp_apply_sheet_offset(300))[0] == src_mask

    delete_ipw_screen(ipp_dst, 10, keep_backup=False)
    ipp_after = ipp_dst.read_bytes()
    assert ipp_after[-1] == (sum(ipp_after[:-1]) & 0xFF)
    assert struct.unpack_from("<H", ipp_after, _ipp_apply_sheet_offset(10))[0] == 0

