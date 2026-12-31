# SPDX-License-Identifier: MIT
import dataclasses
import io
import os
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree

import odxtools
from odxtools.compumethods.compuconst import CompuConst
from odxtools.database import Database
from odxtools.diagservice import DiagService
from odxtools.exceptions import OdxError
from odxtools.odxlink import OdxLinkId, OdxLinkRef
from odxtools.odxtypes import DataType
from odxtools.parameters.lengthkeyparameter import LengthKeyParameter
from odxtools.parameters.valueparameter import ValueParameter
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


class TestWriteTexts(unittest.TestCase):

    def test_multiline_texts_round_trip(self) -> None:
        db = odxtools.load_pdx_file("./examples/somersault.pdx")
        text = "first line\n  second line\r\n\tthird line"

        def get_objects(db: Database) -> tuple[DiagService, CompuConst]:
            layer_raw = db.diag_layers.somersault_base_variant.diag_layer_raw
            service = layer_raw.diag_comms_raw[0]
            assert isinstance(service, DiagService)
            assert layer_raw.diag_data_dictionary_spec is not None
            dop = layer_raw.diag_data_dictionary_spec.data_object_props.boolean
            itp = dop.compu_method.compu_internal_to_phys
            assert itp is not None
            compu_const = itp.compu_scales[0].compu_const
            assert compu_const is not None
            return service, compu_const

        service, compu_const = get_objects(db)
        service.long_name = text
        service.semantic = text
        compu_const.vt = text

        # the texts must not change, regardless of how often they are written
        for _ in range(2):
            pdx_file = io.BytesIO()
            odxtools.write_pdx_file(pdx_file, db)
            db = Database()
            db.add_pdx_file(pdx_file)
            db.refresh()

            service, compu_const = get_objects(db)
            self.assertEqual(service.long_name, text)
            self.assertEqual(service.semantic, text)
            self.assertEqual(compu_const.vt, text)


class TestWriteComparams(unittest.TestCase):

    def test_display_level_round_trip(self) -> None:
        db = odxtools.load_pdx_file("./examples/somersault.pdx")
        subset = db.comparam_subsets.ISO_15765_2
        subset.comparams.CP_Ar.display_level = 3
        subset.complex_comparams.CP_UniqueRespIdTable.display_level = 2

        with tempfile.TemporaryDirectory() as tmp_dir:
            pdx_name = os.path.join(tmp_dir, "out.pdx")
            odxtools.write_pdx_file(pdx_name, db)

            with zipfile.ZipFile(pdx_name) as zf:
                root = ElementTree.fromstring(zf.read("ISO_15765_2.odx-cs"))
            display_levels = {
                elem.findtext("SHORT-NAME"): elem.get("DISPLAY-LEVEL")
                for elem in root.iter()
                if "DISPLAY-LEVEL" in elem.attrib
            }
            self.assertEqual(display_levels, {"CP_Ar": "3", "CP_UniqueRespIdTable": "2"})

            db2 = odxtools.load_pdx_file(pdx_name)

        subset2 = db2.comparam_subsets.ISO_15765_2
        self.assertEqual(subset2.comparams.CP_Ar.display_level, 3)
        self.assertEqual(subset2.complex_comparams.CP_UniqueRespIdTable.display_level, 2)
        self.assertIsNone(subset2.comparams.CP_As.display_level)


class TestWritePdxAuxiliaryFiles(unittest.TestCase):

    def test_write_pdx_auxiliary_strips_cross_platform_separators(self) -> None:
        db = Database()
        db.add_auxiliary_file(r"flash\firmware.bin", io.BytesIO(b"fw"))
        db.add_auxiliary_file(r"..\..\nested\payload.bin", io.BytesIO(b"abc"))
        db.add_auxiliary_file("posix/sub/other.bin", io.BytesIO(b"def"))
        db.add_auxiliary_file(r"C:\flash\win.bin", io.BytesIO(b"win"))

        with tempfile.TemporaryDirectory() as tmp_dir:
            out_pdx = os.path.join(tmp_dir, "aux.pdx")
            odxtools.write_pdx_file(out_pdx, db)

            with zipfile.ZipFile(out_pdx) as zf:
                names = set(zf.namelist())
                self.assertIn("firmware.bin", names)
                self.assertIn("payload.bin", names)
                self.assertIn("other.bin", names)
                self.assertIn("win.bin", names)
                self.assertTrue(
                    all("/" not in name and "\\" not in name and ".." not in name
                        for name in names))

                index_root = ElementTree.fromstring(zf.read("index.xml"))
                indexed_files = {elem.text for elem in index_root.iter("FILE")}
                self.assertTrue({"firmware.bin", "payload.bin", "other.bin",
                                 "win.bin"}.issubset(indexed_files))

    def test_write_pdx_rejects_invalid_auxiliary_member_name(self) -> None:
        invalid_names = [
            "",
            ".",
            "..",
            "sub/..",
            "docs/",
            "docs\\",
            "C:drive_relative.bin",
            "bad\x00name.bin",
        ]
        for bad_name in invalid_names:
            with self.subTest(bad_name=bad_name):
                db = Database()
                db.add_auxiliary_file(bad_name, io.BytesIO(b"abc"))

                with tempfile.TemporaryDirectory() as tmp_dir:
                    out_pdx = os.path.join(tmp_dir, "bad_aux.pdx")
                    with self.assertRaises(OdxError):
                        odxtools.write_pdx_file(out_pdx, db)

    def test_auxiliary_files_are_written_every_time(self) -> None:
        with zipfile.ZipFile("./examples/somersault.pdx") as zf:
            expected = zf.read("jobs.py")

        db = odxtools.load_pdx_file("./examples/somersault.pdx")
        with tempfile.TemporaryDirectory() as tmp_dir:
            out_pdx = os.path.join(tmp_dir, "out.pdx")
            for _ in range(2):
                odxtools.write_pdx_file(out_pdx, db)
                with zipfile.ZipFile(out_pdx) as zf:
                    self.assertEqual(zf.read("jobs.py"), expected)

    def test_round_trip_pdx_with_directory_entries(self) -> None:
        src_buf = io.BytesIO()
        with zipfile.ZipFile("./examples/somersault.pdx") as src, zipfile.ZipFile(src_buf,
                                                                                  "w") as dst:
            for info in src.infolist():
                dst.writestr(info, src.read(info))
            dst.writestr("docs/", b"")
            dst.writestr("docs\\", b"")
            dst.writestr("docs/readme.txt", b"hello")

        db = Database()
        db.add_pdx_file(src_buf)
        db.refresh()

        self.assertNotIn("docs/", db.auxiliary_files)
        self.assertNotIn("docs\\", db.auxiliary_files)
        self.assertIn("docs/readme.txt", db.auxiliary_files)

        with tempfile.TemporaryDirectory() as tmp_dir:
            out_pdx = os.path.join(tmp_dir, "out.pdx")
            odxtools.write_pdx_file(out_pdx, db)

            with zipfile.ZipFile(out_pdx) as zf:
                names = set(zf.namelist())
                self.assertIn("readme.txt", names)
                self.assertNotIn("", names)
                self.assertEqual(zf.read("readme.txt"), b"hello")


class TestWritePdxDuplicateMembers(unittest.TestCase):

    def test_write_pdx_rejects_duplicate_auxiliary_member_names(self) -> None:
        db = Database()
        db.add_auxiliary_file("dir1/payload.bin", io.BytesIO(b"first"))
        db.add_auxiliary_file("dir2/payload.bin", io.BytesIO(b"second"))

        with tempfile.TemporaryDirectory() as tmp_dir:
            out_pdx = os.path.join(tmp_dir, "dup.pdx")
            with self.assertRaises(OdxError):
                odxtools.write_pdx_file(out_pdx, db)

    def test_write_pdx_rejects_cross_platform_duplicate_auxiliary_names(self) -> None:
        db = Database()
        db.add_auxiliary_file("dir1/payload.bin", io.BytesIO(b"first"))
        db.add_auxiliary_file(r"dir2\payload.bin", io.BytesIO(b"second"))

        with tempfile.TemporaryDirectory() as tmp_dir:
            out_pdx = os.path.join(tmp_dir, "dup_sep.pdx")
            with self.assertRaises(OdxError):
                odxtools.write_pdx_file(out_pdx, db)

    def test_write_pdx_rejects_case_insensitive_duplicate_auxiliary_names(self) -> None:
        db = Database()
        db.add_auxiliary_file("dir1/Payload.bin", io.BytesIO(b"first"))
        db.add_auxiliary_file("dir2/payload.bin", io.BytesIO(b"second"))

        with tempfile.TemporaryDirectory() as tmp_dir:
            out_pdx = os.path.join(tmp_dir, "dup_case.pdx")
            with self.assertRaises(OdxError):
                odxtools.write_pdx_file(out_pdx, db)

    def test_write_pdx_rejects_auxiliary_colliding_with_index_xml(self) -> None:
        for aux_path in ("docs/index.xml", "docs/INDEX.XML"):
            with self.subTest(aux_path=aux_path):
                db = Database()
                db.add_auxiliary_file(aux_path, io.BytesIO(b"not a catalog"))

                with tempfile.TemporaryDirectory() as tmp_dir:
                    out_pdx = os.path.join(tmp_dir, "dup_index.pdx")
                    with self.assertRaises(OdxError):
                        odxtools.write_pdx_file(out_pdx, db)

    def test_write_pdx_rejects_auxiliary_colliding_with_odx_category(self) -> None:
        db = odxtools.load_pdx_file("./examples/somersault.pdx")
        db.add_auxiliary_file("extra/somersault.odx-d", io.BytesIO(b"collision"))

        with tempfile.TemporaryDirectory() as tmp_dir:
            out_pdx = os.path.join(tmp_dir, "dup_category.pdx")
            with self.assertRaises(OdxError):
                odxtools.write_pdx_file(out_pdx, db)
