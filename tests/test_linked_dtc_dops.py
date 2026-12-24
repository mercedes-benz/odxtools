# SPDX-License-Identifier: MIT
import unittest

from odxtools.database import Database
from odxtools.decodestate import DecodeState
from odxtools.dtcdop import DtcDop
from odxtools.loadfile import load_odx_file


class TestLinkedDtcDops(unittest.TestCase):

    def _check_linking_dop(self, db: Database) -> None:
        ddds = db.base_variants.base_variant.diag_data_dictionary_spec
        dop = ddds.dtc_dops.linking_dop
        assert isinstance(dop, DtcDop)

        self.assertEqual([dtc.short_name for dtc in dop.dtcs], ["local_dtc", "inherited_dtc"])
        self.assertEqual([x.short_name for x in dop.linked_dtc_dops], ["linked_dop"])
        self.assertIs(
            dop.decode_from_pdu(DecodeState(coded_message=b"\x02")),
            ddds.dtc_dops.linked_dop.dtcs.inherited_dtc)

    def test_refresh_keeps_inherited_dtcs(self) -> None:
        # loading the file refreshes the database for the first time
        db = load_odx_file("./tests/files/linked_dtc_dops.odx-d")
        self._check_linking_dop(db)

        db.refresh()
        self._check_linking_dop(db)


if __name__ == "__main__":
    unittest.main()
