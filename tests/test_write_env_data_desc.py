# SPDX-License-Identifier: MIT
import unittest
from pathlib import Path
from xml.etree import ElementTree

import jinja2
from packaging.version import Version

import odxtools
from odxtools.environmentdatadescription import EnvironmentDataDescription
from odxtools.odxdoccontext import OdxDocContext
from odxtools.odxlink import DocType, OdxDocFragment
from odxtools.writepdxfile import (jinja2_odxraise_helper, make_bool_xml_attrib, make_ref_attribs,
                                   make_xml_attrib)

ENV_DATA_DESC_XML = """
<ENV-DATA-DESC ID="my_env_data_desc">
  <SHORT-NAME>my_env_data_desc</SHORT-NAME>
  <PARAM-SNPATHREF SHORT-NAME-PATH="my_response/my_param" />
  <ENV-DATA-REFS>
    <ENV-DATA-REF ID-REF="my_env_data" />
  </ENV-DATA-REFS>
</ENV-DATA-DESC>
"""


class TestWriteEnvDataDesc(unittest.TestCase):

    def test_param_snpathref_round_trip(self) -> None:
        doc_frags = (OdxDocFragment("doc", DocType.CONTAINER),)
        context = OdxDocContext(Version("2.2.0"), doc_frags)
        edd = EnvironmentDataDescription.from_et(ElementTree.fromstring(ENV_DATA_DESC_XML), context)
        self.assertIsNone(edd.param_snref)
        self.assertEqual(edd.param_snpathref, "my_response/my_param")

        templates_dir = Path(odxtools.__file__).parent / "templates"
        env = jinja2.Environment(loader=jinja2.FileSystemLoader(templates_dir))
        env.globals["odxraise"] = jinja2_odxraise_helper
        env.globals["make_xml_attrib"] = make_xml_attrib
        env.globals["make_bool_xml_attrib"] = make_bool_xml_attrib
        env.globals["make_ref_attribs"] = lambda ref: make_ref_attribs({"cur_docfrags": doc_frags},
                                                                       ref)
        env.globals["getattr"] = getattr
        env.globals["hasattr"] = hasattr
        rendered = env.from_string("{% import 'macros/printEnvDataDesc.xml.jinja2' as m %}"
                                   "{{ m.printEnvDataDesc(edd) }}").render(edd=edd)

        edd2 = EnvironmentDataDescription.from_et(ElementTree.fromstring(rendered), context)
        self.assertIsNone(edd2.param_snref)
        self.assertEqual(edd2.param_snpathref, "my_response/my_param")
