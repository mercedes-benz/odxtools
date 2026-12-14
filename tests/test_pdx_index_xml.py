# SPDX-License-Identifier: MIT
import io
import unittest
import zipfile

from odxtools.database import Database

SOMERSAULT_PDX = "./examples/somersault.pdx"


def _load_with_extra_member(name: str, content: bytes) -> Database:
    buffer = io.BytesIO()
    with zipfile.ZipFile(SOMERSAULT_PDX) as src, zipfile.ZipFile(buffer, "w") as dst:
        for info in src.infolist():
            dst.writestr(info, src.read(info))
        dst.writestr(name, content)

    db = Database()
    db.add_pdx_file(buffer)
    db.refresh()
    return db


class TestPdxIndexXml(unittest.TestCase):

    def test_index_xml_in_subfolder_is_an_auxiliary_file(self) -> None:
        db = _load_with_extra_member(
            "docs/index.xml",
            b"<?xml version='1.0'?><HTML><SHORT-NAME>my_docs_page</SHORT-NAME></HTML>")

        self.assertEqual(db.short_name, "somersault_database")
        self.assertIn("docs/index.xml", db.auxiliary_files)

    def test_index_xml_in_subfolder_does_not_have_to_be_a_catalog(self) -> None:
        db = _load_with_extra_member("docs/index.xml", b"not a catalog")

        self.assertEqual(db.short_name, "somersault_database")
        self.assertIn("docs/index.xml", db.auxiliary_files)


if __name__ == "__main__":
    unittest.main()
