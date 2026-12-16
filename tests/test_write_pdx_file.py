# SPDX-License-Identifier: MIT
import os
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree

import odxtools
from odxtools.database import Database
from odxtools.odxlink import OdxLinkRef
from odxtools.odxtypes import DataType
from odxtools.paramlengthinfotype import ParamLengthInfoType
from odxtools.standardlengthtype import StandardLengthType

XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"


class TestWriteDiagCodedTypes(unittest.TestCase):

    def test_is_condensed_round_trip(self) -> None:
        db = odxtools.load_pdx_file("./examples/somersault.pdx")
        dop = db.diag_layers.somersault_base_variant.diag_data_dictionary_spec.data_object_props[0]
        dct = dop.diag_coded_type
        assert isinstance(dct, StandardLengthType)
        dct.is_condensed_raw = True

        with tempfile.TemporaryDirectory() as tmp_dir:
            pdx_name = os.path.join(tmp_dir, "out.pdx")
            odxtools.write_pdx_file(pdx_name, db)
            db2 = odxtools.load_pdx_file(pdx_name)

        dop2 = db2.diag_layers.somersault_base_variant.diag_data_dictionary_spec.data_object_props[
            0]
        dct2 = dop2.diag_coded_type
        assert isinstance(dct2, StandardLengthType)
        self.assertIs(dct2.is_condensed_raw, True)

    def _write_and_read_back(self, db: Database) -> ElementTree.Element:
        with tempfile.TemporaryDirectory() as tmp_dir:
            pdx_name = os.path.join(tmp_dir, "out.pdx")
            odxtools.write_pdx_file(pdx_name, db)
            with zipfile.ZipFile(pdx_name) as zf:
                return ElementTree.fromstring(zf.read("somersault.odx-d"))

    def test_write_param_length_info_type(self) -> None:
        db = odxtools.load_pdx_file("./examples/somersault.pdx")
        dop = db.diag_layers.somersault_base_variant.diag_data_dictionary_spec.data_object_props[0]
        dop.diag_coded_type = ParamLengthInfoType(
            base_data_type=DataType.A_BYTEFIELD,
            length_key_ref=OdxLinkRef("somersault.length_key", dop.odx_id.doc_fragments))

        root = self._write_and_read_back(db)

        dcts = [
            dct for dct in root.iter("DIAG-CODED-TYPE")
            if dct.get(XSI_TYPE) == "PARAM-LENGTH-INFO-TYPE"
        ]
        self.assertEqual(len(dcts), 1)
        self.assertEqual([child.tag for child in dcts[0]], ["LENGTH-KEY-REF"])
        length_key_ref = dcts[0].find("LENGTH-KEY-REF")
        assert length_key_ref is not None
        self.assertEqual(length_key_ref.get("ID-REF"), "somersault.length_key")
