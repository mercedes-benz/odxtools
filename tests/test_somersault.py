# SPDX-License-Identifier: MIT
import unittest
from dataclasses import replace
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from packaging.version import Version

from odxtools.admindata import AdminData
from odxtools.compumethods.compucategory import CompuCategory
from odxtools.compumethods.identicalcompumethod import IdenticalCompuMethod
from odxtools.database import Database
from odxtools.dataobjectproperty import DataObjectProperty
from odxtools.description import Description
from odxtools.determinenumberofitems import DetermineNumberOfItems
from odxtools.dynamicendmarkerfield import DynamicEndmarkerField
from odxtools.dynamiclengthfield import DynamicLengthField
from odxtools.dynenddopref import DynEndDopRef
from odxtools.encodestate import EncodeState
from odxtools.endofpdufield import EndOfPduField
from odxtools.environmentdatadescription import EnvironmentDataDescription
from odxtools.exceptions import DecodeError, EncodeError, OdxError, odxrequire
from odxtools.loadfile import load_pdx_file
from odxtools.odxlink import OdxLinkId, OdxLinkRef
from odxtools.odxtypes import DataType
from odxtools.parameters.nrcconstparameter import NrcConstParameter
from odxtools.parameters.systemparameter import SystemParameter
from odxtools.parameters.tablekeyparameter import TableKeyParameter
from odxtools.parameters.valueparameter import ValueParameter
from odxtools.physicaltype import PhysicalType
from odxtools.preconditionstateref import PreConditionStateRef
from odxtools.specialdata import SpecialData
from odxtools.specialdatagroup import SpecialDataGroup
from odxtools.standardlengthtype import StandardLengthType
from odxtools.staticfield import StaticField
from odxtools.tablediagcommconnector import TableDiagCommConnector
from odxtools.tablerow import TableRow
from odxtools.utils import retarget_snrefs
from odxtools.writepdxfile import write_pdx_file

odxdb = load_pdx_file("./examples/somersault.pdx")


class TestDatabase(unittest.TestCase):

    def test_db_structure(self) -> None:
        self.assertEqual(odxdb.model_version, Version("2.2.0"))
        self.assertEqual([x.short_name for x in odxdb.diag_layer_containers], ["somersault"])

        self.assertEqual(
            {x.short_name
             for x in odxdb.diag_layers},
            {
                "somersault_base_variant", "somersault_assiduous", "somersault_lazy",
                "somersault_protocol"
            },
        )

        self.assertEqual([x.short_name for x in odxdb.ecus],
                         ["somersault_lazy", "somersault_assiduous"])

    def test_admin_data(self) -> None:
        dlc = odxdb.diag_layer_containers.somersault

        self.assertTrue(dlc.admin_data is not None)
        ad = odxrequire(dlc.admin_data)

        self.assertEqual(ad.language, "en-US")

        self.assertTrue(ad.company_doc_infos is not None)
        cdi = ad.company_doc_infos

        self.assertEqual(len(cdi), 1)
        self.assertEqual(cdi[0].company_data_ref.ref_id, "CD.Suncus")
        self.assertTrue(cdi[0].company_data is not None)
        self.assertEqual(odxrequire(cdi[0].team_member_ref).ref_id, "TM.Doggy")
        self.assertTrue(cdi[0].team_member is not None)
        self.assertEqual(cdi[0].doc_label, "A really meaningful label")

        self.assertTrue(ad.doc_revisions is not None)
        dr = ad.doc_revisions[0]

        self.assertEqual(len(dr.modifications), 2)
        mod = dr.modifications[0]

        self.assertEqual(mod.change, "add somersault ECU")
        self.assertEqual(mod.reason, "we needed a new artist")

        self.assertEqual(dr.revision_label, "1.0")
        self.assertEqual(odxrequire(dr.team_member_ref).ref_id, "TM.Doggy")
        self.assertTrue(dr.team_member is not None)
        self.assertEqual(dr.tool, "odxtools 0.0.1")

    def test_company_datas(self) -> None:
        dlc = odxdb.diag_layer_containers.somersault

        self.assertTrue(dlc.company_datas is not None)
        cds = dlc.company_datas

        self.assertEqual([x.short_name for x in cds], ["Suncus", "ACME_Corporation"])

        cd = cds.Suncus
        self.assertEqual(cd.odx_id.local_id, "CD.Suncus")
        self.assertEqual(cd.short_name, "Suncus")
        self.assertEqual(cd.long_name, "Circus of the sun")
        self.assertEqual(cd.description,
                         Description.from_string("<p>Prestigious group of performers</p>"))
        self.assertEqual(cd.roles, ["circus", "gym"])

        self.assertEqual([x.short_name for x in cd.team_members], ["Doggy", "Horsey"])

        doggy = cd.team_members.Doggy
        self.assertEqual(doggy.odx_id.local_id, "TM.Doggy")
        self.assertEqual(doggy.short_name, "Doggy")
        self.assertEqual(doggy.long_name, "Doggy the dog")
        self.assertEqual(doggy.description,
                         Description.from_string("<p>Dog is man's best friend</p>"))
        self.assertEqual(doggy.roles, ["gymnast", "tracker"])
        self.assertEqual(doggy.department, "sniffers")
        self.assertEqual(doggy.address, "Some road")
        self.assertEqual(doggy.zipcode, "12345")
        self.assertEqual(doggy.city, "New Dogsville")
        self.assertEqual(doggy.phone, "+0 1234/5678-9")
        self.assertEqual(doggy.fax, "+0 1234/5678-0")
        self.assertEqual(doggy.email, "info@suncus.com")

        self.assertTrue(cd.company_specific_info is not None)
        self.assertTrue(odxrequire(cd.company_specific_info).related_docs is not None)

        rd = odxrequire(cd.company_specific_info).related_docs[0]

        self.assertEqual(rd.description, Description.from_string("<p>We are the best!</p>"))
        self.assertTrue(rd.xdoc is not None)

        xdoc = odxrequire(rd.xdoc)
        self.assertEqual(xdoc.short_name, "best")
        self.assertEqual(xdoc.long_name, "suncus is the best")
        self.assertEqual(xdoc.description, Description.from_string("<p>great propaganda...</p>"))
        self.assertEqual(xdoc.number, "1")
        self.assertEqual(xdoc.state, "published")
        self.assertEqual(xdoc.date, "2015-01-15T20:15:20+05:00")
        self.assertEqual(xdoc.publisher, "Suncus Publishing")
        self.assertEqual(xdoc.url, "https://suncus-is-the-best.com")
        self.assertEqual(xdoc.position, "first!")

    def test_somersault_lazy(self) -> None:
        # TODO: this test is far from exhaustive
        ecu = odxdb.ecus.somersault_lazy

        self.assertEqual(
            {x.short_name
             for x in ecu.diag_comms},
            {
                "compulsory_program",
                "do_forward_flips",
                "report_mishap",
                "report_status",
                "session_start",
                "session_stop",
                "tester_present",
                "schroedinger",
            },
        )

        service = ecu.services.do_forward_flips
        self.assertEqual(
            [x.short_name for x in odxrequire(service.request).parameters],
            ["sid", "forward_soberness_check", "num_flips"],
        )
        self.assertEqual(
            [x.short_name for x in odxrequire(service.request).required_parameters],
            ["forward_soberness_check", "num_flips"],
        )
        self.assertEqual(odxrequire(service.request).get_static_bit_length(), 24)

        self.assertEqual([x.short_name for x in service.positive_responses], ["grudging_forward"])
        self.assertEqual([x.short_name for x in service.negative_responses], ["flips_not_done"])

        pr = service.positive_responses.grudging_forward
        self.assertEqual([x.short_name for x in pr.parameters],
                         ["sid", "num_flips_done", "sault_time"])
        self.assertEqual([x.short_name for x in pr.required_parameters], [])
        self.assertEqual([x.short_name for x in pr.free_parameters], ["sault_time"])
        self.assertEqual(pr.get_static_bit_length(), 24)

        nr = service.negative_responses.flips_not_done
        self.assertEqual(
            [x.short_name for x in nr.parameters],
            ["sid", "rq_sid", "reason", "reason_value", "flips_successfully_done"],
        )
        self.assertEqual(nr.get_static_bit_length(), 32)

        nrc_const = nr.parameters.reason
        self.assertEqual(nrc_const.parameter_type, "NRC-CONST")
        assert isinstance(nrc_const, NrcConstParameter)
        self.assertEqual(nrc_const.coded_values, [0, 1, 2])


class TestEnDecode(unittest.TestCase):

    def test_encode_specify_unknown_param(self) -> None:
        ecu = odxdb.ecus.somersault_lazy
        service = ecu.services.do_forward_flips
        request = odxrequire(service.request)
        with self.assertRaises(OdxError) as eo:
            request.encode(forward_soberness_check=0x12, num_flips=5, grass_level="what grass?")

        self.assertEqual(
            str(eo.exception),
            "Value for unknown parameter 'grass_level' specified for composite codec object do_forward_flips"
        )

    def test_decode_request(self) -> None:
        messages = odxdb.ecus.somersault_assiduous.decode(bytes([0x03, 0x45]))
        self.assertTrue(len(messages) == 1)
        m = messages[0]
        self.assertEqual(m.coded_message, bytes([0x03, 0x45]))
        self.assertEqual(m.service, odxdb.ecus.somersault_assiduous.services.headstand)
        self.assertEqual(m.coding_object,
                         odxdb.ecus.somersault_assiduous.services.headstand.request)
        self.assertEqual(m.param_dict, {"sid": 0x03, "duration": 0x45})

    def test_decode_global_negative_response(self) -> None:
        ecu = odxdb.ecus.somersault_assiduous
        coded_request = bytes([0x03, 0x45])

        self.assertEqual(len(ecu.global_negative_responses), 1)

        gnr = ecu.global_negative_responses.too_hot
        coded_response = gnr.encode(coded_request=coded_request, temperature=35)

        decoded = ecu.decode(coded_response)
        # the global negative response for the somersault ECUs does
        # not include any matching-request parameter, so decode()
        # returns one possible instance per service
        self.assertEqual(len(decoded), len(ecu.services))

        # if we specify the request, the result should become unique
        decoded_resp = ecu.decode_response(coded_response, request=coded_request)
        self.assertEqual(len(decoded_resp), 1)

        # make sure that the global negative response was decoded
        # correctly
        resp = decoded_resp[0]
        self.assertEqual(resp.param_dict['temperature'], 35)

    def test_code_static_table_row(self) -> None:
        """en- and decode a table key which references a fixed table row"""
        # use a separate database because the table key gets modified
        db = load_pdx_file("./examples/somersault.pdx")
        raw_layer = db.diag_layers.somersault_base_variant.diag_layer_raw
        table_key = raw_layer.positive_responses.status_report.parameters.last_pos_response_key
        assert isinstance(table_key, TableKeyParameter)
        table_key.table_row_ref = OdxLinkRef.from_id(table_key.table.table_rows.none.odx_id)
        table_key.table_ref = None
        db.refresh()

        pr = db.ecus.somersault_assiduous.services.report_status.positive_responses.status_report
        table_key = pr.parameters.last_pos_response_key
        assert isinstance(table_key, TableKeyParameter)
        self.assertEqual(odxrequire(table_key.table_row).short_name, "none")

        # the key can be omitted or specified explicitly
        resp_data = pr.encode(
            dizzyness_level=12, happiness_level=100, last_pos_response=("none", 123))
        self.assertEqual(resp_data.hex(), "620c64007b")
        resp_data = pr.encode(
            dizzyness_level=12,
            happiness_level=100,
            last_pos_response_key="none",
            last_pos_response=("none", 123))
        self.assertEqual(resp_data.hex(), "620c64007b")

        decoded_resp_data = pr.decode(resp_data)
        self.assertEqual(decoded_resp_data["last_pos_response_key"], "none")
        self.assertEqual(decoded_resp_data["last_pos_response"], ("none", 123))

        # the key is encoded even if there is no table struct using it
        encode_state = EncodeState()
        table_key.encode_placeholder_into_pdu(None, encode_state)
        table_key.encode_value_into_pdu(encode_state)
        self.assertEqual(encode_state.coded_message.hex(), "00000000")
        self.assertEqual(encode_state.used_mask.hex(), "000000ff")

        # other table rows are rejected when encoding...
        with self.assertRaises(EncodeError):
            pr.encode(
                dizzyness_level=12,
                happiness_level=100,
                last_pos_response_key="forward_grudging",
                last_pos_response=("none", 123))

        # ... and when decoding
        with self.assertRaises(DecodeError):
            pr.decode(bytes.fromhex("620c64037b"))

    def test_code_table_params(self) -> None:
        """en- and decode table parameters"""
        ecu = odxdb.ecus.somersault_assiduous
        pr = ecu.services.report_status.positive_responses.status_report

        # test the "no flips done yet" response
        resp_data = pr.encode(
            dizzyness_level=12,
            happiness_level=100,
            last_pos_response_key="none",  # <- name of the selected table row
            last_pos_response=("none", 123))
        self.assertEqual(resp_data.hex(), "620c64007b")

        decoded_resp_data = pr.decode(resp_data)
        assert isinstance(decoded_resp_data, dict)
        self.assertEqual(decoded_resp_data["dizzyness_level"], 12)
        self.assertEqual(decoded_resp_data["happiness_level"], 100)
        self.assertEqual(decoded_resp_data["last_pos_response_key"], "none")
        self.assertEqual(decoded_resp_data["last_pos_response"], ("none", 123))

        # test the "forward flips grudgingly done" response. we define
        # the table key implicitly by the 'last_pos_response'
        # table-struct parameter this time
        resp_data = pr.encode(
            coded_request=bytearray([123] * 15),
            dizzyness_level=42,
            happiness_level=92,
            last_pos_response=("forward_grudging", {
                "sault_time": 249
            }))
        self.assertEqual(resp_data.hex(), "622a5c03fa7bf9")

        # test decoding an object featuring a TableStruct parameter
        decoded_resp_data = pr.decode(resp_data)
        assert isinstance(decoded_resp_data, dict)
        self.assertEqual(decoded_resp_data["dizzyness_level"], 42)
        self.assertEqual(decoded_resp_data["happiness_level"], 92)
        self.assertEqual(decoded_resp_data["last_pos_response_key"], "forward_grudging")
        last_pos_response = decoded_resp_data["last_pos_response"]
        assert isinstance(last_pos_response, tuple)
        lpr_name, lpr_value = last_pos_response
        assert isinstance(lpr_name, str)
        assert isinstance(lpr_value, dict)
        self.assertEqual(lpr_name, "forward_grudging")
        self.assertEqual(set(lpr_value.keys()), {"sid", "num_flips_done", "sault_time"})
        # the num_flips_done parameter is a matching request parameter
        # for this response, so it produces a binary blob. possibly,
        # it should be changed to a ValueParameter...
        self.assertEqual(lpr_value["num_flips_done"], 123)
        self.assertEqual(lpr_value["sault_time"], 249)

        # test the "backward flips grudgingly done" response
        resp_data = pr.encode(
            dizzyness_level=75,
            happiness_level=3,
            last_pos_response=("backward_grudging", {
                'num_flips_done': 5,
                'grumpiness_level': 150
            }))
        self.assertEqual(resp_data.hex(), "624b030afb0596")

        decoded_resp_data = pr.decode(resp_data)
        assert isinstance(decoded_resp_data, dict)
        self.assertEqual(decoded_resp_data["dizzyness_level"], 75)
        self.assertEqual(decoded_resp_data["happiness_level"], 3)
        self.assertEqual(decoded_resp_data["last_pos_response_key"], "backward_grudging")
        last_pos_response = decoded_resp_data["last_pos_response"]
        self.assertTrue(isinstance(last_pos_response, tuple))
        assert isinstance(last_pos_response, tuple)
        self.assertEqual(len(last_pos_response), 2)
        self.assertEqual(last_pos_response[0], "backward_grudging")
        assert isinstance(last_pos_response[1], dict)
        self.assertEqual(
            set(last_pos_response[1].keys()), {"sid", "num_flips_done", "grumpiness_level"})
        self.assertEqual(last_pos_response[0], "backward_grudging")
        self.assertEqual(last_pos_response[1]["num_flips_done"], 5)
        self.assertEqual(last_pos_response[1]["grumpiness_level"], 150)

    def test_decode_inherited_request(self) -> None:
        raw_message = odxdb.ecus.somersault_assiduous.services.do_backward_flips(
            backward_soberness_check=0x21, num_flips=2)
        messages = odxdb.ecus.somersault_assiduous.decode(raw_message)
        self.assertTrue(len(messages) == 1)
        m = messages[0]
        self.assertEqual(m.coded_message, bytes([0xBB, 0x21, 0x02]))
        self.assertEqual(m.service, odxdb.ecus.somersault_assiduous.services.do_backward_flips)
        self.assertEqual(m.coding_object,
                         odxdb.ecus.somersault_assiduous.services.do_backward_flips.request)
        self.assertEqual(m.param_dict, {
            "sid": 0xBB,
            "backward_soberness_check": 0x21,
            "num_flips": 0x02
        })

    def test_free_param_info(self) -> None:
        ecu = odxdb.ecus.somersault_lazy
        service = ecu.services.do_forward_flips
        request = odxrequire(service.request)
        pos_response = service.positive_responses.grudging_forward
        neg_response = service.negative_responses.flips_not_done

        stdout = StringIO()
        with patch("sys.stdout", stdout):
            request.print_free_parameters_info()
            expected_output = "forward_soberness_check: uint8\nnum_flips: uint8\n"
            actual_output = stdout.getvalue()
            self.assertEqual(actual_output, expected_output)

        with patch("sys.stdout", stdout):
            pos_response.print_free_parameters_info()
            expected_output = "forward_soberness_check: uint8\nnum_flips: uint8\nsault_time: uint8\n"
            actual_output = stdout.getvalue()
            self.assertEqual(actual_output, expected_output)

        with patch("sys.stdout", stdout):
            neg_response.print_free_parameters_info()
            expected_output = ("forward_soberness_check: uint8\n"
                               "num_flips: uint8\n"
                               "sault_time: uint8\n"
                               "reason_value: uint8\n"
                               "flips_successfully_done: uint8\n")
            actual_output = stdout.getvalue()
            self.assertEqual(expected_output, actual_output)

    def test_decode_response(self) -> None:
        ecu = odxdb.ecus.somersault_lazy
        service = ecu.services.do_forward_flips
        raw_request_message = service(forward_soberness_check=0x12, num_flips=3)
        pos_response = service.positive_responses.grudging_forward

        raw_response_message = pos_response.encode(raw_request_message)

        messages = ecu.decode_response(raw_response_message, raw_request_message)
        self.assertTrue(
            len(messages) == 1,
            f"There should be only one service for 0x0145 but there are: {messages}",
        )
        m = messages[0]
        self.assertEqual(m.coded_message.hex(), "fa03ff")
        self.assertEqual(m.coding_object, pos_response)
        self.assertEqual(m.param_dict, {"sid": 0xFA, "num_flips_done": 0x03, "sault_time": 255})

    def test_retarget_snrefs(self) -> None:
        base_variant = odxdb.base_variants.somersault_base_variant
        ecu_lazy = odxdb.ecu_variants.somersault_lazy
        ecu_assiduous = odxdb.ecu_variants.somersault_assiduous

        schroedinger_param_base = odxrequire(
            base_variant.services.schroedinger.request).parameters.schroedinger_param
        schroedinger_param_lazy = odxrequire(
            ecu_lazy.services.schroedinger.request).parameters.schroedinger_param
        schroedinger_param_assiduous = odxrequire(
            ecu_assiduous.services.schroedinger.request).parameters.schroedinger_param

        # the parameter object is the same regardless of how it has
        # been accessed.
        self.assertEqual(id(schroedinger_param_base), id(schroedinger_param_lazy))
        self.assertEqual(id(schroedinger_param_base), id(schroedinger_param_assiduous))

        # all Schroedinger parameters are the same, so let's skip the
        # qualifier from here on out
        schroedinger_param = schroedinger_param_base

        # by default, the DOP referenced by the Schroedinger parameter
        # is the one defined by the base variant
        assert isinstance(schroedinger_param, ValueParameter)
        self.assertEqual(schroedinger_param.dop.odx_id.local_id, "somersault.DOP.schroedinger_base")

        # if we retarget all short name references towards the lazy or
        # assiduous ECUs, the schroedinger parameter's DOP will change
        # accordingly (note that the parameter always references a DOP
        # called "schroedinger_dop" via SNREF but each diag layer
        # redefines this DOP)
        retarget_snrefs(odxdb, ecu_lazy)
        self.assertEqual(schroedinger_param.dop.odx_id.local_id, "somersault.DOP.schroedinger_lazy")

        retarget_snrefs(odxdb, ecu_assiduous)
        self.assertEqual(schroedinger_param.dop.odx_id.local_id,
                         "somersault.DOP.schroedinger_assiduous")

        # after the database is refreshed, it is back to the original state
        odxdb.refresh()
        self.assertEqual(schroedinger_param.dop.odx_id.local_id, "somersault.DOP.schroedinger_base")


class TestNavigation(unittest.TestCase):

    def test_finding_services(self) -> None:
        # Find base variant
        self.assertIsNotNone(odxdb.diag_layers.somersault_base_variant.services.do_backward_flips)
        self.assertIsNotNone(odxdb.diag_layers.somersault_base_variant.services.do_forward_flips)
        self.assertIsNotNone(odxdb.diag_layers.somersault_base_variant.services.report_status)

        # Find ECU variant
        self.assertIsNotNone(odxdb.ecus.somersault_assiduous.services.headstand)
        # Inherited services
        self.assertIsNotNone(odxdb.ecus.somersault_assiduous.services.do_backward_flips)
        self.assertIsNotNone(odxdb.ecus.somersault_assiduous.services.do_forward_flips)
        self.assertIsNotNone(odxdb.ecus.somersault_assiduous.services.report_status)
        self.assertIsNotNone(odxdb.ecus.somersault_assiduous.single_ecu_jobs.compulsory_program)

        # The lazy ECU variant only inherits services but does not add any.
        self.assertIsNotNone(odxdb.ecus.somersault_lazy.services.do_forward_flips)
        self.assertIsNotNone(odxdb.ecus.somersault_lazy.services.report_status)

        # also, the lazy ECU does not do backward flips. (this is
        # reserved for swots...)
        with self.assertRaises(AttributeError):
            odxdb.ecus.somersault_lazy.services.do_backward_flips  # noqa: B018


class TestCommunicationParameters(unittest.TestCase):

    def test_protocol_specific_comparam_takes_precedence(self) -> None:
        # use a private database since the layers get modified
        db = load_pdx_file("./examples/somersault.pdx")
        protocol = db.protocols.somersault_protocol
        ecu = db.ecu_variants.somersault_lazy

        # the protocol layer (a parent of the ECU) specifies the
        # baudrate for any protocol, ...
        protocol_cps = protocol.hierarchy_element_raw.comparam_refs
        idx = [cp.short_name for cp in protocol_cps].index("CP_Baudrate")
        specific = protocol_cps[idx]
        protocol_cps[idx] = replace(specific, value="250000", protocol_snref=None)

        # ... while the ECU specifies it for the somersault protocol
        ecu.hierarchy_element_raw.comparam_refs.append(specific)
        db.refresh()

        self.assertEqual(ecu.get_can_baudrate("somersault_protocol"), 500000)
        self.assertEqual(ecu.get_can_baudrate("other_protocol"), 250000)


class TestWritePdx(unittest.TestCase):

    def _write_and_load(self, db: Database) -> Database:
        with TemporaryDirectory() as tmp_dir:
            pdx_path = Path(tmp_dir) / "somersault.pdx"
            write_pdx_file(str(pdx_path), db)
            pdx_data = BytesIO(pdx_path.read_bytes())

        # load the written file from memory: a loaded database keeps
        # the auxiliary files of its PDX archive open
        db2 = Database()
        db2.add_pdx_file(pdx_data)
        db2.refresh()
        return db2

    def test_write_table(self) -> None:
        # use a private copy of the database because it gets modified
        db = load_pdx_file("./examples/somersault.pdx")
        base_variant = db.diag_layers.somersault_base_variant
        table = odxrequire(base_variant.diag_data_dictionary_spec).tables.last_flip_details
        table.key_label = "key"
        table.struct_label = "response"
        table.admin_data = AdminData(language="en-US")
        session_start = base_variant.services.session_start
        table.table_diag_comm_connectors.append(
            TableDiagCommConnector(semantic="READ", diag_comm_snref="report_status"))
        table.table_diag_comm_connectors.append(
            TableDiagCommConnector(
                semantic="START & STOP", diag_comm_ref=OdxLinkRef.from_id(session_start.odx_id)))
        db.refresh()

        db2 = self._write_and_load(db)

        table2 = odxrequire(db2.diag_layers.somersault_base_variant.diag_data_dictionary_spec
                           ).tables.last_flip_details
        self.assertEqual(table2.key_label, "key")
        self.assertEqual(table2.struct_label, "response")
        self.assertEqual(odxrequire(table2.admin_data).language, "en-US")
        tdccs = table2.table_diag_comm_connectors
        self.assertEqual([x.semantic for x in tdccs], ["READ", "START & STOP"])
        self.assertEqual(tdccs[0].diag_comm_snref, "report_status")
        self.assertEqual(tdccs[0].diag_comm.short_name, "report_status")
        self.assertEqual(odxrequire(tdccs[1].diag_comm_ref).ref_id, session_start.odx_id.local_id)
        self.assertEqual(tdccs[1].diag_comm.short_name, "session_start")

    def test_write_table_row(self) -> None:
        # use a private copy of the database because it gets modified
        db = load_pdx_file("./examples/somersault.pdx")
        base_variant = db.diag_layers.somersault_base_variant
        ddds = odxrequire(base_variant.diag_layer_raw.diag_data_dictionary_spec)
        table = ddds.tables.last_flip_details

        # use a bytefield DOP for the keys: the decoded keys are then
        # bytearrays, so writing them instead of the raw key strings
        # produces files that cannot be read back
        key_dop = DataObjectProperty(
            odx_id=OdxLinkId("somersault.DOP.bytefield_key", table.odx_id.doc_fragments),
            short_name="bytefield_key",
            diag_coded_type=StandardLengthType(base_data_type=DataType.A_BYTEFIELD, bit_length=16),
            physical_type=PhysicalType(base_data_type=DataType.A_BYTEFIELD),
            compu_method=IdenticalCompuMethod(
                category=CompuCategory.IDENTICAL,
                internal_type=DataType.A_BYTEFIELD,
                physical_type=DataType.A_BYTEFIELD))
        ddds.data_object_props.append(key_dop)
        table.key_dop_ref = OdxLinkRef.from_id(key_dop.odx_id)

        table_row = table.table_rows_raw[1]
        assert isinstance(table_row, TableRow)
        table_row.key_raw = "0a1b"
        table_row.is_executable_raw = False
        table_row.is_mandatory_raw = True
        table_row.is_final_raw = True
        pcs_ref = base_variant.services.session_start.pre_condition_state_refs[0]
        table_row.pre_condition_state_refs.append(
            PreConditionStateRef(ref_id=pcs_ref.ref_id, ref_docs=pcs_ref.ref_docs))
        db.refresh()

        db2 = self._write_and_load(db)

        table2 = odxrequire(db2.diag_layers.somersault_base_variant.diag_data_dictionary_spec
                           ).tables.last_flip_details
        table_row2 = table2.table_rows_raw[1]
        assert isinstance(table_row2, TableRow)
        self.assertEqual(table_row2.key_raw, "0a1b")
        self.assertEqual(table_row2.key, bytearray([0x0a, 0x1b]))
        self.assertFalse(table_row2.is_executable)
        self.assertTrue(table_row2.is_mandatory)
        self.assertTrue(table_row2.is_final)
        self.assertEqual(len(table_row2.pre_condition_state_refs), 1)
        self.assertEqual(table_row2.pre_condition_state_refs[0].ref_id, pcs_ref.ref_id)

    def test_write_fields(self) -> None:
        # use a private copy of the database because it gets modified
        db = load_pdx_file("./examples/somersault.pdx")
        dds = odxrequire(
            db.diag_layers.somersault_base_variant.diag_layer_raw.diag_data_dictionary_spec)
        doc_frags = dds.data_object_props.num_flips.odx_id.doc_fragments
        struct = dds.structures.forward_flips_grudgingly_done_recall
        num_flips_id = dds.data_object_props.num_flips.odx_id

        # an environment data description which the fields can refer to
        env_data_desc = EnvironmentDataDescription(
            short_name="env_data_desc",
            odx_id=OdxLinkId("somersault.EDD.env_data_desc", doc_frags),
            param_snref="dtc")
        dds.env_data_descs.append(env_data_desc)

        # a field which references its structure by short name and
        # which is not visible
        dds.static_fields.append(
            StaticField(
                short_name="static_field",
                odx_id=OdxLinkId("somersault.SF.static_field", doc_frags),
                structure_snref=struct.short_name,
                is_visible_raw=False,
                admin_data=AdminData(language="en-US"),
                sdgs=[SpecialDataGroup(values=[SpecialData(semantic_info="si", value="hello")])],
                fixed_number_of_items=2,
                item_byte_size=4))
        dds.dynamic_length_fields.append(
            DynamicLengthField(
                short_name="dynamic_length_field",
                odx_id=OdxLinkId("somersault.DLF.dynamic_length_field", doc_frags),
                env_data_desc_ref=OdxLinkRef.from_id(env_data_desc.odx_id),
                offset=1,
                determine_number_of_items=DetermineNumberOfItems(
                    byte_position=0,
                    dop_ref=OdxLinkRef(ref_id=num_flips_id.local_id, ref_docs=doc_frags))))
        dds.dynamic_endmarker_fields.append(
            DynamicEndmarkerField(
                short_name="endmarker_field",
                odx_id=OdxLinkId("somersault.DEMF.endmarker_field", doc_frags),
                structure_ref=OdxLinkRef.from_id(struct.odx_id),
                dyn_end_dop_ref=DynEndDopRef(
                    ref_id=num_flips_id.local_id, ref_docs=doc_frags, termination_value_raw="255")))
        dds.end_of_pdu_fields.append(
            EndOfPduField(
                short_name="end_of_pdu_field",
                odx_id=OdxLinkId("somersault.EOPDU.end_of_pdu_field", doc_frags),
                env_data_desc_snref=env_data_desc.short_name,
                is_visible_raw=True))

        db2 = self._write_and_load(db)
        dds2 = odxrequire(
            db2.diag_layers.somersault_base_variant.diag_layer_raw.diag_data_dictionary_spec)

        sf = dds2.static_fields.static_field
        self.assertIsNone(sf.structure_ref)
        self.assertEqual(sf.structure_snref, struct.short_name)
        self.assertEqual(sf.structure.short_name, struct.short_name)
        self.assertIs(sf.is_visible_raw, False)
        self.assertEqual((sf.fixed_number_of_items, sf.item_byte_size), (2, 4))
        self.assertEqual(odxrequire(sf.admin_data).language, "en-US")
        self.assertEqual(len(sf.sdgs), 1)
        sd = sf.sdgs[0].values[0]
        assert isinstance(sd, SpecialData)
        self.assertEqual((sd.semantic_info, sd.value), ("si", "hello"))

        dlf = dds2.dynamic_length_fields.dynamic_length_field
        self.assertIsNone(dlf.structure_ref)
        self.assertEqual(odxrequire(dlf.env_data_desc_ref).ref_id, env_data_desc.odx_id.local_id)
        self.assertEqual(odxrequire(dlf._env_data_desc).short_name, env_data_desc.short_name)
        self.assertEqual(dlf.offset, 1)
        self.assertEqual(dlf.determine_number_of_items.dop.short_name, "num_flips")

        demf = dds2.dynamic_endmarker_fields.endmarker_field
        self.assertEqual(odxrequire(demf.structure_ref).ref_id, struct.odx_id.local_id)
        self.assertIsNone(demf.is_visible_raw)
        self.assertEqual(demf.dyn_end_dop.short_name, "num_flips")
        self.assertEqual(demf.termination_value, 255)

        eopdu = dds2.end_of_pdu_fields.end_of_pdu_field
        self.assertIsNone(eopdu.structure_ref)
        self.assertEqual(eopdu.env_data_desc_snref, env_data_desc.short_name)
        self.assertEqual(odxrequire(eopdu._env_data_desc).short_name, env_data_desc.short_name)
        self.assertIs(eopdu.is_visible_raw, True)

    def test_write_diag_layer_oids(self) -> None:
        # use a private copy of the database because it gets modified
        db = load_pdx_file("./examples/somersault.pdx")
        for dl in db.diag_layers:
            dl.diag_layer_raw.oid = f"oid.{dl.short_name}"

        db2 = self._write_and_load(db)

        self.assertEqual([dl.diag_layer_raw.oid for dl in db2.diag_layers],
                         [f"oid.{dl.short_name}" for dl in db.diag_layers])

    def test_write_param_oids(self) -> None:
        # use a private copy of the database because it gets modified
        db = load_pdx_file("./examples/somersault.pdx")
        request = odxrequire(db.diag_layers.somersault_base_variant.services.session_start.request)
        params = request.parameters
        params.sid.oid = "oid.sid"
        # SYSTEM parameters are written by a separate branch of the template
        bribe = params.bribe
        assert isinstance(bribe, ValueParameter)
        params[params.index(bribe)] = SystemParameter(
            short_name="bribe",
            oid="oid.bribe",
            byte_position=bribe.byte_position,
            dop_ref=bribe.dop_ref,
            sysparam="USERID")

        db2 = self._write_and_load(db)

        request2 = odxrequire(
            db2.diag_layers.somersault_base_variant.services.session_start.request)
        params2 = request2.parameters
        self.assertIsInstance(params2.bribe, SystemParameter)
        self.assertEqual([p.oid for p in params2], ["oid.sid", None, "oid.bribe"])


if __name__ == "__main__":
    unittest.main()
