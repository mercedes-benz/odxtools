# SPDX-License-Identifier: MIT
import unittest
from xml.etree import ElementTree

from packaging.version import Version

from odxtools.element import IdentifiableElement
from odxtools.environmentdatadescription import EnvironmentDataDescription
from odxtools.odxdoccontext import OdxDocContext
from odxtools.odxlink import DocType, OdxDocFragment, OdxLinkDatabase, OdxLinkId
from odxtools.specialdatagroup import SpecialDataGroup
from odxtools.subcomponent import SubComponent
from odxtools.variablegroup import VariableGroup

doc_frags = (OdxDocFragment("doc", DocType.CONTAINER),)
context = OdxDocContext(Version("2.2.0"), doc_frags)

ENV_DATA_DESC_XML = """
<ENV-DATA-DESC ID="my_env_data_desc">
  <SHORT-NAME>my_env_data_desc</SHORT-NAME>
  <SDGS>
    <SDG>
      <SDG-CAPTION ID="my_sdg_caption">
        <SHORT-NAME>my_sdg_caption</SHORT-NAME>
      </SDG-CAPTION>
      <SD>some data</SD>
    </SDG>
    <SDG>
      <SDG-CAPTION-REF ID-REF="my_sdg_caption" />
      <SD>more data</SD>
    </SDG>
  </SDGS>
  <PARAM-SNREF SHORT-NAME="my_param" />
  <ENV-DATA-REFS>
    <ENV-DATA-REF ID-REF="my_env_data" />
  </ENV-DATA-REFS>
</ENV-DATA-DESC>
"""


class TestBuildOdxLinks(unittest.TestCase):

    def test_identifiable_element(self) -> None:
        odx_id = OdxLinkId("my_element", doc_frags)
        element = IdentifiableElement(odx_id=odx_id, short_name="my_element")

        self.assertEqual(element._build_odxlinks(), {odx_id: element})

    def test_derived_class_without_own_implementation(self) -> None:
        # classes which do not contain any further identifiable
        # objects do not need to implement _build_odxlinks()
        # themselves
        odx_id = OdxLinkId("my_variable_group", doc_frags)
        variable_group = VariableGroup(odx_id=odx_id, short_name="my_variable_group")

        self.assertEqual(variable_group._build_odxlinks(), {odx_id: variable_group})

    def test_subcomponent_registers_own_id(self) -> None:
        odx_id = OdxLinkId("my_subcomponent", doc_frags)
        subcomponent = SubComponent(odx_id=odx_id, short_name="my_subcomponent")

        self.assertEqual(subcomponent._build_odxlinks(), {odx_id: subcomponent})

    def test_env_data_desc_sdgs(self) -> None:
        # the SDGs of environment data descriptions are handled by
        # its base class
        edd = EnvironmentDataDescription.from_et(ElementTree.fromstring(ENV_DATA_DESC_XML), context)
        caption = edd.sdgs[0].sdg_caption

        odxlinks = edd._build_odxlinks()
        self.assertIs(odxlinks[edd.odx_id], edd)
        self.assertIs(odxlinks[OdxLinkId("my_sdg_caption", doc_frags)], caption)

        # the referenced environment data object is not part of the
        # snippet above
        edd.env_data_refs = []
        db = OdxLinkDatabase()
        db.update(odxlinks)
        edd._resolve_odxlinks(db)

        sdg = edd.sdgs[1]
        assert isinstance(sdg, SpecialDataGroup)
        self.assertIs(sdg.sdg_caption, caption)


if __name__ == "__main__":
    unittest.main()
