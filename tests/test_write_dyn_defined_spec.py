# SPDX-License-Identifier: MIT
import os
import tempfile
import unittest

import odxtools
from odxtools.diagclasstype import DiagClassType
from odxtools.dyndefinedspec import DynDefinedSpec
from odxtools.dyniddefmodeinfo import DynIdDefModeInfo
from odxtools.odxlink import OdxLinkRef


class TestWriteDynDefinedSpec(unittest.TestCase):

    def test_dyn_defined_spec_round_trip(self) -> None:
        db = odxtools.load_pdx_file("./examples/somersault.pdx")
        layer = db.base_variants.somersault_base_variant
        clear, read, define = list(layer.services)[:3]
        clear.diagnostic_class = DiagClassType.CLEAR_DYN_DEF_MESSAGE
        read.diagnostic_class = DiagClassType.READ_DYN_DEFINED_MESSAGE
        define.diagnostic_class = DiagClassType.DYN_DEF_MESSAGE

        layer.base_variant_raw.dyn_defined_spec = DynDefinedSpec(dyn_id_def_mode_infos=[
            DynIdDefModeInfo(
                def_mode="IDENTIFIER",
                clear_dyn_def_message_ref=OdxLinkRef.from_id(clear.odx_id),
                read_dyn_def_message_ref=OdxLinkRef.from_id(read.odx_id),
                dyn_def_message_ref=OdxLinkRef.from_id(define.odx_id),
                supported_dyn_ids=[bytes.fromhex("f200")],
            )
        ])

        with tempfile.TemporaryDirectory() as tmp_dir:
            pdx_name = os.path.join(tmp_dir, "out.pdx")
            odxtools.write_pdx_file(pdx_name, db)
            db2 = odxtools.load_pdx_file(pdx_name)

        dds = db2.base_variants.somersault_base_variant.base_variant_raw.dyn_defined_spec
        assert dds is not None
        self.assertEqual(len(dds.dyn_id_def_mode_infos), 1)
        info = dds.dyn_id_def_mode_infos[0]
        self.assertEqual(info.def_mode, "IDENTIFIER")
        self.assertEqual(info.clear_dyn_def_message.short_name, clear.short_name)
        self.assertEqual(info.read_dyn_def_message.short_name, read.short_name)
        self.assertEqual(info.dyn_def_message.short_name, define.short_name)
        self.assertEqual(info.supported_dyn_ids, [bytes.fromhex("f200")])
