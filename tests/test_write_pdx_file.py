# SPDX-License-Identifier: MIT
import os
import tempfile
import unittest

import odxtools
from odxtools.standardlengthtype import StandardLengthType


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
