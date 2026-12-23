# SPDX-License-Identifier: MIT
import unittest
from xml.etree import ElementTree

from odxtools.database import Database
from odxtools.decodestate import DecodeState
from odxtools.dtcdop import DtcDop

ODX_XML = """
<ODX MODEL-VERSION="2.2.0" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <DIAG-LAYER-CONTAINER ID="dlc">
    <SHORT-NAME>dlc</SHORT-NAME>
    <BASE-VARIANTS>
      <BASE-VARIANT ID="base_variant">
        <SHORT-NAME>base_variant</SHORT-NAME>
        <DIAG-DATA-DICTIONARY-SPEC>
          <DTC-DOPS>
            <DTC-DOP ID="linking_dop">
              <SHORT-NAME>linking_dop</SHORT-NAME>
              <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
                <BIT-LENGTH>8</BIT-LENGTH>
              </DIAG-CODED-TYPE>
              <PHYSICAL-TYPE BASE-DATA-TYPE="A_UINT32" />
              <COMPU-METHOD>
                <CATEGORY>IDENTICAL</CATEGORY>
              </COMPU-METHOD>
              <DTCS>
                <DTC ID="local_dtc">
                  <SHORT-NAME>local_dtc</SHORT-NAME>
                  <TROUBLE-CODE>1</TROUBLE-CODE>
                  <TEXT>defined by the DOP itself</TEXT>
                </DTC>
              </DTCS>
              <LINKED-DTC-DOPS>
                <LINKED-DTC-DOP>
                  <NOT-INHERITED-DTC-SNREFS>
                    <NOT-INHERITED-DTC-SNREF SHORT-NAME="excluded_dtc" />
                  </NOT-INHERITED-DTC-SNREFS>
                  <DTC-DOP-REF ID-REF="linked_dop" />
                </LINKED-DTC-DOP>
              </LINKED-DTC-DOPS>
            </DTC-DOP>
            <DTC-DOP ID="linked_dop">
              <SHORT-NAME>linked_dop</SHORT-NAME>
              <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE">
                <BIT-LENGTH>8</BIT-LENGTH>
              </DIAG-CODED-TYPE>
              <PHYSICAL-TYPE BASE-DATA-TYPE="A_UINT32" />
              <COMPU-METHOD>
                <CATEGORY>IDENTICAL</CATEGORY>
              </COMPU-METHOD>
              <DTCS>
                <DTC ID="inherited_dtc">
                  <SHORT-NAME>inherited_dtc</SHORT-NAME>
                  <TROUBLE-CODE>2</TROUBLE-CODE>
                  <TEXT>inherited via the link</TEXT>
                </DTC>
                <DTC ID="excluded_dtc">
                  <SHORT-NAME>excluded_dtc</SHORT-NAME>
                  <TROUBLE-CODE>3</TROUBLE-CODE>
                  <TEXT>excluded from inheritance</TEXT>
                </DTC>
              </DTCS>
            </DTC-DOP>
          </DTC-DOPS>
        </DIAG-DATA-DICTIONARY-SPEC>
      </BASE-VARIANT>
    </BASE-VARIANTS>
  </DIAG-LAYER-CONTAINER>
</ODX>
"""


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
        db = Database()
        db.add_odx_xml_tree(ElementTree.fromstring(ODX_XML))

        db.refresh()
        self._check_linking_dop(db)

        db.refresh()
        self._check_linking_dop(db)


if __name__ == "__main__":
    unittest.main()
