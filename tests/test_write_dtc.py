# SPDX-License-Identifier: MIT
import unittest
from pathlib import Path
from xml.etree import ElementTree

import jinja2
from packaging.version import Version

import odxtools
from odxtools.dtcdop import DtcDop
from odxtools.odxdoccontext import OdxDocContext
from odxtools.odxlink import DocType, OdxDocFragment
from odxtools.writepdxfile import jinja2_odxraise_helper, make_bool_xml_attrib, make_xml_attrib

XSI = "http://www.w3.org/2001/XMLSchema-instance"

DTC_DOP_XML = """
<DTC-DOP ID="my_dtc_dop">
  <SHORT-NAME>my_dtc_dop</SHORT-NAME>
  <DIAG-CODED-TYPE BASE-DATA-TYPE="A_UINT32" xsi:type="STANDARD-LENGTH-TYPE"
                   xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
    <BIT-LENGTH>24</BIT-LENGTH>
  </DIAG-CODED-TYPE>
  <PHYSICAL-TYPE BASE-DATA-TYPE="A_UINT32" />
  <COMPU-METHOD>
    <CATEGORY>IDENTICAL</CATEGORY>
  </COMPU-METHOD>
  <DTCS>
    <DTC ID="my_dtc" IS-TEMPORARY="true">
      <SHORT-NAME>my_dtc</SHORT-NAME>
      <TROUBLE-CODE>4711</TROUBLE-CODE>
      <TEXT>something is wrong</TEXT>
    </DTC>
  </DTCS>
</DTC-DOP>
"""


class TestWriteDtc(unittest.TestCase):

    def test_dtc_is_temporary_survives_writing(self) -> None:
        context = OdxDocContext(Version("2.2.0"), (OdxDocFragment("doc", DocType.CONTAINER),))
        dop = DtcDop.from_et(ElementTree.fromstring(DTC_DOP_XML), context)

        templates_dir = Path(odxtools.__file__).parent / "templates"
        env = jinja2.Environment(loader=jinja2.FileSystemLoader(templates_dir))
        env.globals["odxraise"] = jinja2_odxraise_helper
        env.globals["make_xml_attrib"] = make_xml_attrib
        env.globals["make_bool_xml_attrib"] = make_bool_xml_attrib
        env.globals["getattr"] = getattr
        env.globals["hasattr"] = hasattr
        rendered = env.from_string("{% import 'macros/printDOP.xml.jinja2' as m %}"
                                   "{{ m.printDtcDop(dop) }}").render(dop=dop)

        rendered = rendered.replace("<DTC-DOP", f'<DTC-DOP xmlns:xsi="{XSI}"', 1)
        dop2 = DtcDop.from_et(ElementTree.fromstring(rendered), context)
        dtc = dop2.dtcs_raw[0]
        assert not isinstance(dtc, odxtools.odxlink.OdxLinkRef)
        self.assertTrue(dtc.is_temporary)
