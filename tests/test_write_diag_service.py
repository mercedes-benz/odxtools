# SPDX-License-Identifier: MIT
import os
import tempfile
import unittest

import odxtools
from odxtools.posresponsesuppressible import PosResponseSuppressible


class TestWriteDiagService(unittest.TestCase):

    def test_pos_response_suppressible_round_trip(self) -> None:
        # every kind of reference to the parameter that features the bit
        for ref_name in ("coded_const_snref", "coded_const_snpathref", "value_snref",
                         "value_snpathref", "phys_const_snref", "phys_const_snpathref",
                         "table_key_snref", "table_key_snpathref"):
            with self.subTest(ref_name=ref_name):
                prs = PosResponseSuppressible(bit_mask=0x80, **{ref_name: "my_param"})

                db = odxtools.load_pdx_file("./examples/somersault.pdx")
                services = db.base_variants.somersault_base_variant.services
                services.session_start.pos_response_suppressible = prs

                with tempfile.TemporaryDirectory() as tmp_dir:
                    pdx_name = os.path.join(tmp_dir, "out.pdx")
                    odxtools.write_pdx_file(pdx_name, db)
                    db2 = odxtools.load_pdx_file(pdx_name)

                services2 = db2.base_variants.somersault_base_variant.services
                self.assertEqual(services2.session_start.pos_response_suppressible, prs)
                self.assertIsNone(services2.session_stop.pos_response_suppressible)


if __name__ == "__main__":
    unittest.main()
