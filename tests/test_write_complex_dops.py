# SPDX-License-Identifier: MIT
import unittest
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import jinja2
from packaging.version import Version

import odxtools
from odxtools.environmentdatadescription import EnvironmentDataDescription
from odxtools.multiplexer import Multiplexer
from odxtools.odxdoccontext import OdxDocContext
from odxtools.odxlink import DocType, OdxDocFragment
from odxtools.parameters.createanyparameter import create_any_parameter_from_et
from odxtools.structure import Structure
from odxtools.writepdxfile import (jinja2_odxraise_helper, make_bool_xml_attrib, make_ref_attribs,
                                   make_xml_attrib)

XSI = 'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'

ADMIN_DATA_AND_SDGS = """
  <ADMIN-DATA>
    <LANGUAGE>en-US</LANGUAGE>
  </ADMIN-DATA>
  <SDGS>
    <SDG SI="my_group">
      <SD SI="R&amp;D" TI="&lt;id&gt;">my value</SD>
    </SDG>
  </SDGS>
"""

STRUCTURE_XML = f"""
<STRUCTURE ID="st" OID="st.oid" IS-VISIBLE="true">
  <SHORT-NAME>st</SHORT-NAME>
  {ADMIN_DATA_AND_SDGS}
  <BYTE-SIZE>2</BYTE-SIZE>
  <PARAMS>
    <PARAM xsi:type="RESERVED" {XSI}>
      <SHORT-NAME>reserved</SHORT-NAME>
      <BIT-LENGTH>16</BIT-LENGTH>
    </PARAM>
  </PARAMS>
</STRUCTURE>
"""

MUX_XML = f"""
<MUX ID="mux">
  <SHORT-NAME>mux</SHORT-NAME>
  {ADMIN_DATA_AND_SDGS}
  <BYTE-POSITION>1</BYTE-POSITION>
  <SWITCH-KEY>
    <BYTE-POSITION>0</BYTE-POSITION>
    <DATA-OBJECT-PROP-REF ID-REF="dop" />
  </SWITCH-KEY>
</MUX>
"""

ENV_DATA_DESC_XML = f"""
<ENV-DATA-DESC ID="edd">
  <SHORT-NAME>edd</SHORT-NAME>
  {ADMIN_DATA_AND_SDGS}
  <PARAM-SNREF SHORT-NAME="dtc" />
  <ENV-DATA-REFS>
    <ENV-DATA-REF ID-REF="env_data" />
  </ENV-DATA-REFS>
</ENV-DATA-DESC>
"""

MATCHING_REQUEST_PARAM_XML = f"""
<PARAM xsi:type="MATCHING-REQUEST-PARAM" {XSI}>
  <SHORT-NAME>matching</SHORT-NAME>
  <BYTE-POSITION>1</BYTE-POSITION>
  <BIT-POSITION>0</BIT-POSITION>
  <REQUEST-BYTE-POS>2</REQUEST-BYTE-POS>
  <BYTE-LENGTH>1</BYTE-LENGTH>
</PARAM>
"""

TABLE_ENTRY_PARAM_XML = f"""
<PARAM xsi:type="TABLE-ENTRY" {XSI}>
  <SHORT-NAME>entry</SHORT-NAME>
  <BYTE-POSITION>1</BYTE-POSITION>
  <TARGET>KEY</TARGET>
  <TABLE-ROW-REF ID-REF="row" />
</PARAM>
"""

# ODX 2.0 nests the ENV-DATA objects instead of referencing them
NESTED_ENV_DATA_DESC_XML = """
<ENV-DATA-DESC ID="edd">
  <SHORT-NAME>edd</SHORT-NAME>
  <PARAM-SNREF SHORT-NAME="dtc" />
  <ENV-DATAS>
    <ENV-DATA ID="env_data">
      <SHORT-NAME>env_data</SHORT-NAME>
      <PARAMS />
      <ALL-VALUE />
    </ENV-DATA>
  </ENV-DATAS>
</ENV-DATA-DESC>
"""

DOC_FRAGS = (OdxDocFragment("doc", DocType.CONTAINER),)


class TestWriteComplexDops(unittest.TestCase):

    def _render(self, macro: str, obj: Any) -> ElementTree.Element:
        templates_dir = Path(odxtools.__file__).parent / "templates"
        env = jinja2.Environment(loader=jinja2.FileSystemLoader(templates_dir))
        env.globals["getattr"] = getattr
        env.globals["hasattr"] = hasattr
        env.globals["odxraise"] = jinja2_odxraise_helper
        env.globals["make_xml_attrib"] = make_xml_attrib
        env.globals["make_bool_xml_attrib"] = make_bool_xml_attrib
        env.globals["make_ref_attribs"] = lambda ref: make_ref_attribs({"cur_docfrags": DOC_FRAGS},
                                                                       ref)

        rendered = env.from_string(f"{{% import 'macros/{macro}.xml.jinja2' as m %}}"
                                   f"{{{{ m.{macro}(obj) }}}}").render(obj=obj)

        return ElementTree.fromstring(f"<ROOT {XSI}>{rendered}</ROOT>")[0]

    def test_round_trip(self) -> None:
        context = OdxDocContext(Version("2.2.0"), DOC_FRAGS)

        from_et: Any
        for from_et, macro, xml in [
            (Structure.from_et, "printStructure", STRUCTURE_XML),
            (Multiplexer.from_et, "printMux", MUX_XML),
            (EnvironmentDataDescription.from_et, "printEnvDataDesc", ENV_DATA_DESC_XML),
            (create_any_parameter_from_et, "printParam", MATCHING_REQUEST_PARAM_XML),
            (create_any_parameter_from_et, "printParam", TABLE_ENTRY_PARAM_XML),
        ]:
            with self.subTest(xml=xml):
                original = from_et(ElementTree.fromstring(xml), context)
                self.assertEqual(from_et(self._render(macro, original), context), original)

    def test_nested_env_datas_are_referenced(self) -> None:
        context = OdxDocContext(Version("2.0.0"), DOC_FRAGS)
        original = EnvironmentDataDescription.from_et(
            ElementTree.fromstring(NESTED_ENV_DATA_DESC_XML), context)

        rendered = self._render("printEnvDataDesc", original)
        refs = rendered.findall("ENV-DATA-REFS/ENV-DATA-REF")
        self.assertEqual([ref.attrib["ID-REF"] for ref in refs], ["env_data"])


if __name__ == "__main__":
    unittest.main()
