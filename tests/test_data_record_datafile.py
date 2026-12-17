# SPDX-License-Identifier: MIT
import unittest
from pathlib import Path
from xml.etree import ElementTree

import jinja2
from packaging.version import Version

import odxtools
from odxtools.datafile import Datafile
from odxtools.datarecord import DataRecord
from odxtools.dataformatselection import DataformatSelection
from odxtools.odxdoccontext import OdxDocContext
from odxtools.odxlink import DocType, OdxDocFragment
from odxtools.writepdxfile import jinja2_odxraise_helper, make_bool_xml_attrib, make_xml_attrib

DATA_RECORD_XML = """
<DATA-RECORD DATAFORMAT="BINARY">
  <SHORT-NAME>my_data_record</SHORT-NAME>
  <DATAFILE LATEBOUND-DATAFILE="false">my_blob.bin</DATAFILE>
</DATA-RECORD>
"""


class TestDataRecordDatafile(unittest.TestCase):

    def test_datafile_is_read(self) -> None:
        context = OdxDocContext(Version("2.2.0"), (OdxDocFragment("doc", DocType.CONTAINER),))
        data_record = DataRecord.from_et(ElementTree.fromstring(DATA_RECORD_XML), context)

        assert data_record.datafile is not None
        self.assertEqual(data_record.datafile.value, "my_blob.bin")
        self.assertFalse(data_record.datafile.latebound_datafile)
        self.assertIsNone(data_record.data)

    def test_datafile_record_is_written_without_data(self) -> None:
        data_record = DataRecord(
            short_name="my_data_record",
            dataformat=DataformatSelection.BINARY,
            datafile=Datafile(value="my_blob.bin", latebound_datafile=False))

        templates_dir = Path(odxtools.__file__).parent / "templates"
        env = jinja2.Environment(loader=jinja2.FileSystemLoader(templates_dir))
        env.globals["odxraise"] = jinja2_odxraise_helper
        env.globals["make_xml_attrib"] = make_xml_attrib
        env.globals["make_bool_xml_attrib"] = make_bool_xml_attrib
        env.globals["getattr"] = getattr
        env.globals["hasattr"] = hasattr
        rendered = env.from_string("{% import 'macros/printDataRecord.xml.jinja2' as m %}"
                                   "{{ m.printDataRecord(dr) }}").render(dr=data_record)

        root = ElementTree.fromstring(rendered)
        self.assertEqual(root.findtext("DATAFILE"), "my_blob.bin")
        self.assertIsNone(root.find("DATA"))
