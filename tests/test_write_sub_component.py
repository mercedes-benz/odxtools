# SPDX-License-Identifier: MIT
import unittest
from pathlib import Path
from xml.etree import ElementTree

import jinja2
from packaging.version import Version

import odxtools
from odxtools.odxdoccontext import OdxDocContext
from odxtools.odxlink import DocType, OdxDocFragment
from odxtools.subcomponent import SubComponent
from odxtools.writepdxfile import (jinja2_odxraise_helper, make_bool_xml_attrib, make_ref_attribs,
                                   make_xml_attrib)

DOC_FRAGS = (OdxDocFragment("doc", DocType.CONTAINER),)

SUB_COMPONENT_DTC_CONNECTOR_XML = """
<SUB-COMPONENT ID="my_sub_component">
  <SHORT-NAME>my_sub_component</SHORT-NAME>
  <DTC-CONNECTORS>
    <DTC-CONNECTOR>
      <SHORT-NAME>my_dtc_conn</SHORT-NAME>
      <DTC-DOP-REF ID-REF="my_dtc_dop" />
      <DTC-SNREF SHORT-NAME="my_dtc" />
    </DTC-CONNECTOR>
  </DTC-CONNECTORS>
</SUB-COMPONENT>
"""

SUB_COMPONENT_PATTERN_XML = """
<SUB-COMPONENT ID="my_sub_component">
  <SHORT-NAME>my_sub_component</SHORT-NAME>
  <SUB-COMPONENT-PATTERNS>
    <SUB-COMPONENT-PATTERN>
      <MATCHING-PARAMETERS>
        <MATCHING-PARAMETER>
          <EXPECTED-VALUE>1</EXPECTED-VALUE>
          <DIAG-COMM-SNREF SHORT-NAME="my_service" />
          <OUT-PARAM-IF-SNREF SHORT-NAME="my_param" />
        </MATCHING-PARAMETER>
      </MATCHING-PARAMETERS>
    </SUB-COMPONENT-PATTERN>
  </SUB-COMPONENT-PATTERNS>
</SUB-COMPONENT>
"""


class TestWriteSubComponent(unittest.TestCase):

    def write_and_read(self, sc: SubComponent) -> SubComponent:
        templates_dir = Path(odxtools.__file__).parent / "templates"
        env = jinja2.Environment(loader=jinja2.FileSystemLoader(templates_dir))
        env.globals["odxraise"] = jinja2_odxraise_helper
        env.globals["make_xml_attrib"] = make_xml_attrib
        env.globals["make_bool_xml_attrib"] = make_bool_xml_attrib
        env.globals["make_ref_attribs"] = lambda ref: make_ref_attribs({"cur_docfrags": DOC_FRAGS},
                                                                       ref)
        env.globals["getattr"] = getattr
        env.globals["hasattr"] = hasattr
        rendered = env.from_string("{% import 'macros/printSubComponent.xml.jinja2' as m %}"
                                   "{{ m.printSubComponent(sc) }}").render(sc=sc)

        context = OdxDocContext(Version("2.2.0"), DOC_FRAGS)
        return SubComponent.from_et(ElementTree.fromstring(rendered), context)

    def test_dtc_connector_round_trip(self) -> None:
        context = OdxDocContext(Version("2.2.0"), DOC_FRAGS)
        sc = SubComponent.from_et(ElementTree.fromstring(SUB_COMPONENT_DTC_CONNECTOR_XML), context)
        self.assertEqual(sc.dtc_connectors[0].dtc_snref, "my_dtc")

        self.assertEqual(self.write_and_read(sc), sc)

    def test_sub_component_pattern_round_trip(self) -> None:
        context = OdxDocContext(Version("2.2.0"), DOC_FRAGS)
        sc = SubComponent.from_et(ElementTree.fromstring(SUB_COMPONENT_PATTERN_XML), context)
        self.assertEqual(sc.sub_component_patterns[0].matching_parameters[0].expected_value, "1")

        self.assertEqual(self.write_and_read(sc), sc)


if __name__ == "__main__":
    unittest.main()
