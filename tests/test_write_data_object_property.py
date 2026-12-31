# SPDX-License-Identifier: MIT
import os
import tempfile
import unittest

import odxtools
from odxtools.compumethods.limit import Limit
from odxtools.internalconstr import InternalConstr
from odxtools.odxtypes import DataType


def make_constr(lower: int, upper: int) -> InternalConstr:
    return InternalConstr(
        lower_limit=Limit(value_raw=str(lower), value_type=DataType.A_UINT32),
        upper_limit=Limit(value_raw=str(upper), value_type=DataType.A_UINT32),
        value_type=DataType.A_UINT32)


class TestWriteDataObjectProperty(unittest.TestCase):

    def test_constraints_round_trip(self) -> None:
        for internal_constr, physical_constr in (
            (make_constr(0, 10), make_constr(100, 200)),
            (make_constr(0, 10), None),
            (None, make_constr(100, 200)),
        ):
            with self.subTest(internal_constr=internal_constr, physical_constr=physical_constr):
                db = odxtools.load_pdx_file("./examples/somersault.pdx")
                ddds = db.base_variants.somersault_base_variant.diag_data_dictionary_spec
                dop = ddds.data_object_props.num_flips
                dop.internal_constr = internal_constr
                dop.physical_constr = physical_constr

                with tempfile.TemporaryDirectory() as tmp_dir:
                    pdx_name = os.path.join(tmp_dir, "out.pdx")
                    odxtools.write_pdx_file(pdx_name, db)
                    db2 = odxtools.load_pdx_file(pdx_name)

                ddds2 = db2.base_variants.somersault_base_variant.diag_data_dictionary_spec
                dop2 = ddds2.data_object_props.num_flips
                self.assertEqual(dop2.internal_constr, internal_constr)
                self.assertEqual(dop2.physical_constr, physical_constr)


if __name__ == "__main__":
    unittest.main()
