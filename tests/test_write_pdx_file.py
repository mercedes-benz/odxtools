# SPDX-License-Identifier: MIT
import dataclasses
import os
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree

import odxtools
from odxtools.odxlink import OdxLinkId, OdxLinkRef
from odxtools.odxtypes import DataType
from odxtools.paramlengthinfotype import ParamLengthInfoType
from odxtools.standardlengthtype import StandardLengthType
from odxtools.parameters.lengthkeyparameter import LengthKeyParameter
from odxtools.parameters.valueparameter import ValueParameter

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

    def test_write_param_length_info_type(self) -> None:
        db = odxtools.load_pdx_file("./examples/somersault.pdx")
        layer = db.diag_layers.somersault_base_variant
        # the layer's own DOPs; `layer.diag_data_dictionary_spec` is a merged copy
        dds = layer.diag_layer_raw.diag_data_dictionary_spec
        assert dds is not None
        fragments = dds.data_object_props[0].odx_id.doc_fragments

        # a length key and a byte field whose length it specifies
        request = layer.services.session_start.request
        assert request is not None
        params = request.parameters
        bribe = next(p for p in params if p.short_name == "bribe")
        assert isinstance(bribe, ValueParameter)
        assert bribe.byte_position is not None
        length_key = LengthKeyParameter(
            short_name="length_key",
            byte_position=bribe.byte_position,
            dop_ref=bribe.dop_ref,
            odx_id=OdxLinkId("somersault.session_start.length_key", fragments))
        params[params.index(bribe)] = length_key

        template = dds.data_object_props[0]
        field_dop = dataclasses.replace(
            template,
            short_name="length_info_field",
            odx_id=OdxLinkId("somersault.DOP.length_info_field", fragments),
            diag_coded_type=ParamLengthInfoType(
                base_data_type=DataType.A_BYTEFIELD,
                length_key_ref=OdxLinkRef.from_id(length_key.odx_id)),
            physical_type=dataclasses.replace(
                template.physical_type, base_data_type=DataType.A_BYTEFIELD),
            compu_method=dataclasses.replace(
                template.compu_method,
                physical_type=DataType.A_BYTEFIELD,
                internal_type=DataType.A_BYTEFIELD))
        dds.data_object_props.append(field_dop)
        params.append(
            ValueParameter(
                short_name="length_info_field",
                byte_position=bribe.byte_position + 1,
                dop_ref=OdxLinkRef.from_id(field_dop.odx_id)))

        with tempfile.TemporaryDirectory() as tmp_dir:
            pdx_name = os.path.join(tmp_dir, "out.pdx")
            odxtools.write_pdx_file(pdx_name, db)

            with zipfile.ZipFile(pdx_name) as zf:
                root = ElementTree.fromstring(zf.read("somersault.odx-d"))
            dcts = [
                dct for dct in root.iter("DIAG-CODED-TYPE")
                if dct.get(XSI_TYPE) == "PARAM-LENGTH-INFO-TYPE"
            ]
            self.assertEqual(len(dcts), 1)
            self.assertEqual([child.tag for child in dcts[0]], ["LENGTH-KEY-REF"])
            length_key_ref = dcts[0].find("LENGTH-KEY-REF")
            assert length_key_ref is not None
            self.assertEqual(length_key_ref.get("ID-REF"), length_key.odx_id.local_id)

            # the written file must be loadable again
            db2 = odxtools.load_pdx_file(pdx_name)

        layer2 = db2.diag_layers.somersault_base_variant
        dct2 = layer2.diag_data_dictionary_spec.data_object_props.length_info_field.diag_coded_type
        self.assertIsInstance(dct2, ParamLengthInfoType)
        assert isinstance(dct2, ParamLengthInfoType)
        self.assertEqual(dct2.length_key_ref.ref_id, length_key.odx_id.local_id)
        request2 = layer2.services.session_start.request
        assert request2 is not None
        params2 = request2.parameters
        self.assertIsInstance(params2.length_key, LengthKeyParameter)
