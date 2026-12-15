# SPDX-License-Identifier: MIT
from copy import copy
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest

import odxtools
import odxtools.exceptions
from examples import somersaultecu
from odxtools.database import Database
from odxtools.exceptions import OdxError
from odxtools.loadfile import load_pdx_file
from odxtools.writepdxfile import write_pdx_file


@pytest.mark.parametrize(
    "bad_short_name",
    [
        "../../outside",
        "..\\..\\outside",
        "nested/dlc",
        "nested\\dlc",
        "C:outside",
        "..",
        ".",
        "",
    ],
)
def test_write_pdx_rejects_escaping_category_short_name(tmp_path: Path,
                                                        bad_short_name: str) -> None:
    db = copy(somersaultecu.database)
    dlc = copy(db.diag_layer_containers[0])
    db.diag_layer_containers = odxtools.nameditemlist.NamedItemList([dlc])
    dlc.short_name = bad_short_name

    out_pdx = tmp_path / "out.pdx"
    with pytest.raises(OdxError):
        write_pdx_file(str(out_pdx), db)

    orig_strict = odxtools.exceptions.strict_mode
    try:
        odxtools.exceptions.strict_mode = False
        with pytest.raises(OdxError):
            write_pdx_file(str(out_pdx), db)
    finally:
        odxtools.exceptions.strict_mode = orig_strict


def test_write_pdx_auxiliary_strips_cross_platform_separators(tmp_path: Path) -> None:
    db = Database()
    db.add_auxiliary_file("..\\..\\nested\\payload.bin", BytesIO(b"abc"))
    db.add_auxiliary_file("posix/sub/other.bin", BytesIO(b"def"))

    out_pdx = tmp_path / "aux.pdx"
    write_pdx_file(str(out_pdx), db)

    with ZipFile(out_pdx) as zf:
        names = set(zf.namelist())
        assert "payload.bin" in names
        assert "other.bin" in names
        assert all("/" not in name and "\\" not in name and ".." not in name for name in names)


@pytest.mark.parametrize(
    "bad_aux_name",
    [
        "..",
        ".",
        "trailing/",
        "trailing\\",
        "C:drive_relative.bin",
    ],
)
def test_write_pdx_rejects_invalid_auxiliary_member_name(tmp_path: Path, bad_aux_name: str) -> None:
    db = Database()
    db.add_auxiliary_file(bad_aux_name, BytesIO(b"abc"))

    out_pdx = tmp_path / "bad_aux.pdx"
    with pytest.raises(OdxError):
        write_pdx_file(str(out_pdx), db)


@pytest.mark.parametrize(
    "bad_zip_member",
    [
        "../../outside.bin",
        "..\\..\\outside.bin",
        "sub/../../outside.odx-d",
        "/abs/outside.bin",
        "\\abs\\outside.bin",
        "C:outside.bin",
    ],
)
def test_load_pdx_rejects_escaping_archive_members(tmp_path: Path, bad_zip_member: str) -> None:
    bad_pdx = tmp_path / "bad.pdx"
    with ZipFile(bad_pdx, mode="w") as zf:
        zf.writestr(bad_zip_member, b"payload")

    with pytest.raises(OdxError):
        load_pdx_file(bad_pdx)
