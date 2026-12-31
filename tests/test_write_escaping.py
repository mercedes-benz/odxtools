# SPDX-License-Identifier: MIT
import unittest
from functools import partial
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import jinja2
from packaging.version import Version

import odxtools
from odxtools.compumethods.compuscale import CompuScale
from odxtools.configrecord import ConfigRecord
from odxtools.description import Description
from odxtools.library import Library
from odxtools.multiplexer import Multiplexer
from odxtools.odxdoccontext import OdxDocContext
from odxtools.odxlink import DocType, OdxDocFragment
from odxtools.odxtypes import DataType
from odxtools.parameters.createanyparameter import create_any_parameter_from_et
from odxtools.progcode import ProgCode
from odxtools.specialdata import SpecialData
from odxtools.unit import Unit
from odxtools.writepdxfile import (jinja2_odxraise_helper, make_bool_xml_attrib, make_ref_attribs,
                                   make_xml_attrib)

XSI = 'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'

DESC_XML = """
<DESC>
  <p>text</p>
  <EXTERNAL-DOCS>
    <EXTERNAL-DOC HREF="https://example.com/?a=1&amp;b=2">A &amp; B</EXTERNAL-DOC>
    <EXTERNAL-DOC HREF="https://example.com/" />
  </EXTERNAL-DOCS>
</DESC>
"""

PLAIN_DESC_XML = "<DESC>a &lt; b &amp; c</DESC>"

SD_XML = '<SD SI="a &amp; &quot;b&quot;" TI="&lt;id&gt;">value</SD>'

UNIT_XML = """
<UNIT ID="unit">
  <SHORT-NAME>unit</SHORT-NAME>
  <DISPLAY-NAME>&lt;m&gt; &amp; s</DISPLAY-NAME>
</UNIT>
"""

COMPU_SCALE_XML = """
<COMPU-SCALE>
  <LOWER-LIMIT>1</LOWER-LIMIT>
  <COMPU-INVERSE-VALUE>
    <V>1</V>
  </COMPU-INVERSE-VALUE>
  <COMPU-CONST>
    <V>a &amp; b</V>
  </COMPU-CONST>
</COMPU-SCALE>
"""

PROG_CODE_XML = """
<PROG-CODE>
  <CODE-FILE>a&amp;b.jar</CODE-FILE>
  <SYNTAX>JAR</SYNTAX>
  <REVISION>&lt;1.0&gt;</REVISION>
</PROG-CODE>
"""

LIBRARY_XML = """
<LIBRARY ID="lib">
  <SHORT-NAME>lib</SHORT-NAME>
  <CODE-FILE>a&amp;b.jar</CODE-FILE>
  <SYNTAX>JAR</SYNTAX>
  <REVISION>&lt;1.0&gt;</REVISION>
  <ENTRYPOINT>a&amp;b</ENTRYPOINT>
</LIBRARY>
"""

CONFIG_RECORD_XML = """
<CONFIG-RECORD>
  <SHORT-NAME>record</SHORT-NAME>
  <CONFIG-ID TYPE="A_BYTEFIELD">00FF</CONFIG-ID>
</CONFIG-RECORD>
"""

PHYS_CONST_XML = f"""
<PARAM xsi:type="PHYS-CONST" {XSI}>
  <SHORT-NAME>param</SHORT-NAME>
  <PHYS-CONSTANT-VALUE>&lt;a&gt; &amp; b</PHYS-CONSTANT-VALUE>
  <DOP-REF ID-REF="a&amp;b" />
</PARAM>
"""

MUX_XML = """
<MUX ID="mux">
  <SHORT-NAME>mux</SHORT-NAME>
  <BYTE-POSITION>1</BYTE-POSITION>
  <SWITCH-KEY>
    <BYTE-POSITION>0</BYTE-POSITION>
    <DATA-OBJECT-PROP-REF ID-REF="dop" />
  </SWITCH-KEY>
  <DEFAULT-CASE>
    <SHORT-NAME>default_case</SHORT-NAME>
    <STRUCTURE-SNREF SHORT-NAME="default_struct" />
  </DEFAULT-CASE>
  <CASES>
    <CASE>
      <SHORT-NAME>case_1</SHORT-NAME>
      <STRUCTURE-SNREF SHORT-NAME="struct_1" />
      <LOWER-LIMIT>1</LOWER-LIMIT>
      <UPPER-LIMIT>1</UPPER-LIMIT>
    </CASE>
  </CASES>
</MUX>
"""


class TestWriteEscaping(unittest.TestCase):

    def test_round_trip(self) -> None:
        doc_frags = (OdxDocFragment("doc", DocType.CONTAINER),)
        context = OdxDocContext(Version("2.2.0"), doc_frags)

        templates_dir = Path(odxtools.__file__).parent / "templates"
        env = jinja2.Environment(loader=jinja2.FileSystemLoader(templates_dir))
        env.globals["getattr"] = getattr
        env.globals["hasattr"] = hasattr
        env.globals["odxraise"] = jinja2_odxraise_helper
        env.globals["make_xml_attrib"] = make_xml_attrib
        env.globals["make_bool_xml_attrib"] = make_bool_xml_attrib
        env.globals["make_ref_attribs"] = lambda ref: make_ref_attribs({"cur_docfrags": doc_frags},
                                                                       ref)

        compu_scale_from_et = partial(
            CompuScale.compuscale_from_et,
            domain_type=DataType.A_UINT32,
            range_type=DataType.A_UNICODE2STRING)

        from_et: Any
        for from_et, template, macro, xml in [
            (Description.from_et, "printDescription", "printDescription", DESC_XML),
            (Description.from_et, "printDescription", "printDescription", PLAIN_DESC_XML),
            (SpecialData.from_et, "printSpecialData", "printSpecialData", SD_XML),
            (Unit.from_et, "printUnitSpec", "printUnit", UNIT_XML),
            (compu_scale_from_et, "printCompuMethod", "printCompuScale", COMPU_SCALE_XML),
            (ProgCode.from_et, "printCompuMethod", "printProgCode", PROG_CODE_XML),
            (Library.from_et, "printLibrary", "printLibrary", LIBRARY_XML),
            (ConfigRecord.from_et, "printConfigRecord", "printConfigRecord", CONFIG_RECORD_XML),
            (create_any_parameter_from_et, "printParam", "printParam", PHYS_CONST_XML),
            (Multiplexer.from_et, "printMux", "printMux", MUX_XML),
        ]:
            with self.subTest(xml=xml):
                original = from_et(ElementTree.fromstring(xml), context)
                rendered = env.from_string(f"{{% import 'macros/{template}.xml.jinja2' as m %}}"
                                           f"{{{{ m.{macro}(obj) }}}}").render(obj=original)
                root = ElementTree.fromstring(f"<ROOT {XSI}>{rendered}</ROOT>")
                self.assertEqual(from_et(root[0], context), original)
                self.assertNotIn("}", rendered)  # leftover of a template tag


if __name__ == "__main__":
    unittest.main()
