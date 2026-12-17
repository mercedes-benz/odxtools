# SPDX-License-Identifier: MIT
import os
import tempfile
import unittest

import odxtools
from odxtools.commrelation import CommRelation
from odxtools.commrelationvaluetype import CommRelationValueType
from odxtools.diagvariable import DiagVariable
from odxtools.odxlink import OdxLinkId, OdxLinkRef
from odxtools.swvariable import SwVariable


class TestWriteDiagVariables(unittest.TestCase):

    def test_diag_variable_round_trip(self) -> None:
        db = odxtools.load_pdx_file("./examples/somersault.pdx")
        layer = db.base_variants.somersault_base_variant
        service = layer.services.session_start
        doc_fragments = layer.diag_layer_raw.odx_id.doc_fragments

        var_id = OdxLinkId("my_var_id", doc_fragments)
        layer.base_variant_raw.diag_variables_raw.append(
            DiagVariable(
                short_name="my_var",
                odx_id=var_id,
                is_read_before_write_raw=True,
                sw_variables=[SwVariable(short_name="my_sw_var", origin="somewhere", oid="42")],
                comm_relations=[
                    CommRelation(
                        relation_type="READ",
                        value_type_raw=CommRelationValueType.STORED,
                        diag_comm_ref=OdxLinkRef.from_id(service.odx_id),
                    )
                ],
            ))
        layer.base_variant_raw.diag_variables_raw.append(OdxLinkRef.from_id(var_id))

        with tempfile.TemporaryDirectory() as tmp_dir:
            pdx_name = os.path.join(tmp_dir, "out.pdx")
            odxtools.write_pdx_file(pdx_name, db)
            db2 = odxtools.load_pdx_file(pdx_name)

            # a database loaded from a PDX that contains DIAG-VARIABLEs
            # must be writable again
            pdx_name2 = os.path.join(tmp_dir, "out2.pdx")
            odxtools.write_pdx_file(pdx_name2, db2)
            db3 = odxtools.load_pdx_file(pdx_name2)

        raw3 = db3.base_variants.somersault_base_variant.diag_variables_raw
        self.assertEqual([type(dv) for dv in raw3], [DiagVariable, OdxLinkRef])

        dvs = db2.base_variants.somersault_base_variant.diag_variables
        self.assertEqual([dv.short_name for dv in dvs], ["my_var"])
        dv = dvs[0]
        self.assertTrue(dv.is_read_before_write)
        self.assertEqual([(sv.short_name, sv.origin, sv.oid) for sv in dv.sw_variables],
                         [("my_sw_var", "somewhere", "42")])
        self.assertEqual([(cr.relation_type, cr.value_type) for cr in dv.comm_relations],
                         [("READ", CommRelationValueType.STORED)])
        self.assertEqual(dv.comm_relations[0].diag_comm.short_name, service.short_name)
