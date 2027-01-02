# SPDX-License-Identifier: MIT
import math
import unittest
import warnings
from datetime import datetime, timedelta
from unittest.mock import patch

from odxtools.compumethods.compucategory import CompuCategory
from odxtools.compumethods.compuinternaltophys import CompuInternalToPhys
from odxtools.compumethods.compurationalcoeffs import CompuRationalCoeffs
from odxtools.compumethods.compuscale import CompuScale
from odxtools.compumethods.identicalcompumethod import IdenticalCompuMethod
from odxtools.compumethods.linearcompumethod import LinearCompuMethod
from odxtools.database import Database
from odxtools.dataobjectproperty import DataObjectProperty
from odxtools.decodestate import DecodeState
from odxtools.description import Description
from odxtools.diagcodedtype import DiagCodedType
from odxtools.diagdatadictionaryspec import DiagDataDictionarySpec
from odxtools.diaglayers.diaglayertype import DiagLayerType
from odxtools.diaglayers.ecuvariant import EcuVariant
from odxtools.diaglayers.ecuvariantraw import EcuVariantRaw
from odxtools.diagnostictroublecode import DiagnosticTroubleCode
from odxtools.diagservice import DiagService
from odxtools.dopbase import DopBase
from odxtools.dtcdop import DtcDop
from odxtools.encodestate import EncodeState
from odxtools.encoding import Encoding
from odxtools.endofpdufield import EndOfPduField
from odxtools.environmentdata import EnvironmentData
from odxtools.environmentdatadescription import EnvironmentDataDescription
from odxtools.exceptions import DecodeError, EncodeError, OdxError, OdxWarning
from odxtools.nameditemlist import NamedItemList
from odxtools.odxlink import DocType, OdxDocFragment, OdxLinkDatabase, OdxLinkId, OdxLinkRef
from odxtools.odxtypes import DataType, ParameterValueDict
from odxtools.parameters.codedconstparameter import CodedConstParameter
from odxtools.parameters.lengthkeyparameter import LengthKeyParameter
from odxtools.parameters.matchingrequestparameter import MatchingRequestParameter
from odxtools.parameters.nrcconstparameter import NrcConstParameter
from odxtools.parameters.parameter import Parameter
from odxtools.parameters.physicalconstantparameter import PhysicalConstantParameter
from odxtools.parameters.systemparameter import SystemParameter
from odxtools.parameters.tablekeyparameter import TableKeyParameter
from odxtools.parameters.tablestructparameter import TableStructParameter
from odxtools.parameters.valueparameter import ValueParameter
from odxtools.paramlengthinfotype import ParamLengthInfoType
from odxtools.physicaltype import PhysicalType
from odxtools.radix import Radix
from odxtools.request import Request
from odxtools.response import Response, ResponseType
from odxtools.snrefcontext import SnRefContext
from odxtools.standardlengthtype import StandardLengthType
from odxtools.staticfield import StaticField
from odxtools.structure import Structure
from odxtools.table import Table
from odxtools.tablerow import TableRow
from odxtools.text import Text

doc_frags = (OdxDocFragment("UnitTest", DocType.CONTAINER),)


class TestEncodeRequest(unittest.TestCase):

    def test_encode_coded_const_infer_order(self) -> None:
        diag_coded_type = StandardLengthType(
            base_data_type=DataType.A_UINT32,
            bit_length=8,
        )
        param1 = CodedConstParameter(
            short_name="coded_const_parameter",
            diag_coded_type=diag_coded_type,
            coded_value_raw=str(0x7D),
            byte_position=0,
        )
        param2 = CodedConstParameter(
            short_name="coded_const_parameter",
            diag_coded_type=diag_coded_type,
            coded_value_raw=str(0xAB),
        )
        req = Request(
            odx_id=OdxLinkId("request_id", doc_frags),
            short_name="request_sn",
            parameters=NamedItemList([param1, param2]),
        )
        self.assertEqual(req.encode(), bytearray([0x7D, 0xAB]))

    def test_string_encodings(self) -> None:
        # ISO 8859-1 (latin1)
        encode_state = EncodeState()
        encode_state.emplace_atomic_value(
            internal_value="ä?a",
            bit_length=24,
            base_data_type=DataType.A_UTF8STRING,
            base_type_encoding=Encoding.ISO_8859_1,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, bytes([0xe4, 0x3f, 0x61]))

        decode_state = DecodeState(bytes(encode_state.coded_message))
        decoded = decode_state.extract_atomic_value(
            bit_length=24,
            base_data_type=DataType.A_UTF8STRING,
            base_type_encoding=Encoding.ISO_8859_1,
            is_highlow_byte_order=True)
        self.assertEqual(decoded, "ä?a")

        # UTF-8
        encode_state = EncodeState()
        encode_state.emplace_atomic_value(
            internal_value="ä?",
            bit_length=24,
            base_data_type=DataType.A_UTF8STRING,
            base_type_encoding=Encoding.UTF8,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, bytes([0xc3, 0xa4, 0x3f]))

        decode_state = DecodeState(bytes(encode_state.coded_message))
        decoded = decode_state.extract_atomic_value(
            bit_length=24,
            base_data_type=DataType.A_UTF8STRING,
            base_type_encoding=Encoding.UTF8,
            is_highlow_byte_order=True)
        self.assertEqual(decoded, "ä?")

        # big-endian UTF-16
        encode_state = EncodeState()
        encode_state.emplace_atomic_value(
            internal_value="ä",
            bit_length=16,
            base_data_type=DataType.A_UTF8STRING,
            base_type_encoding=Encoding.UCS2,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, bytes([0x00, 0xe4]))

        decode_state = DecodeState(bytes(encode_state.coded_message))
        decoded = decode_state.extract_atomic_value(
            bit_length=16,
            base_data_type=DataType.A_UTF8STRING,
            base_type_encoding=Encoding.UCS2,
            is_highlow_byte_order=True)
        self.assertEqual(decoded, "ä")

        # little-endian UTF-16
        encode_state = EncodeState()
        encode_state.emplace_atomic_value(
            internal_value="ä",
            bit_length=16,
            base_data_type=DataType.A_UTF8STRING,
            base_type_encoding=Encoding.UCS2,
            is_highlow_byte_order=False,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, bytes([0xe4, 0x00]))

        decode_state = DecodeState(bytes(encode_state.coded_message))
        decoded = decode_state.extract_atomic_value(
            bit_length=16,
            base_data_type=DataType.A_UTF8STRING,
            base_type_encoding=Encoding.UCS2,
            is_highlow_byte_order=False)
        self.assertEqual(decoded, "ä")

    def test_int_encodings(self) -> None:
        # packed BCD
        encode_state = EncodeState()
        encode_state.emplace_atomic_value(
            internal_value=1234,
            bit_length=24,
            base_data_type=DataType.A_UINT32,
            base_type_encoding=Encoding.BCD_P,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, bytes([0x00, 0x12, 0x34]))

        decode_state = DecodeState(bytes(encode_state.coded_message))
        decoded = decode_state.extract_atomic_value(
            bit_length=24,
            base_data_type=DataType.A_UINT32,
            base_type_encoding=Encoding.BCD_P,
            is_highlow_byte_order=True)
        self.assertEqual(decoded, 1234)

        # unpacked BCD
        encode_state = EncodeState()
        with self.assertRaises(OdxError):
            encode_state.emplace_atomic_value(
                internal_value=12,
                bit_length=24,
                base_data_type=DataType.A_INT32,
                base_type_encoding=Encoding.BCD_UP,
                is_highlow_byte_order=True,
                used_mask=None)
        encode_state.emplace_atomic_value(
            internal_value=12,
            bit_length=24,
            base_data_type=DataType.A_UINT32,
            base_type_encoding=Encoding.BCD_UP,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, bytes([0x00, 0x01, 0x02]))

        decode_state = DecodeState(bytes(encode_state.coded_message))
        decoded = decode_state.extract_atomic_value(
            bit_length=24,
            base_data_type=DataType.A_UINT32,
            base_type_encoding=Encoding.BCD_UP,
            is_highlow_byte_order=True)
        self.assertEqual(decoded, 12)

        # one complement
        encode_state = EncodeState()
        encode_state.emplace_atomic_value(
            internal_value=0x1234,
            bit_length=24,
            base_data_type=DataType.A_INT32,
            base_type_encoding=Encoding.ONEC,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, bytes([0x00, 0x12, 0x34]))

        decode_state = DecodeState(bytes(encode_state.coded_message))
        decoded = decode_state.extract_atomic_value(
            bit_length=24,
            base_data_type=DataType.A_INT32,
            base_type_encoding=Encoding.ONEC,
            is_highlow_byte_order=True)
        self.assertEqual(decoded, 0x1234)

        encode_state = EncodeState()
        encode_state.emplace_atomic_value(
            internal_value=-0x1234,
            bit_length=24,
            base_data_type=DataType.A_INT32,
            base_type_encoding=Encoding.ONEC,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, bytes([0xff, 0xed, 0xcb]))

        decode_state = DecodeState(bytes(encode_state.coded_message))
        decoded = decode_state.extract_atomic_value(
            bit_length=24,
            base_data_type=DataType.A_INT32,
            base_type_encoding=Encoding.ONEC,
            is_highlow_byte_order=True)
        self.assertEqual(decoded, -0x1234)

        # two complement
        encode_state = EncodeState()
        encode_state.emplace_atomic_value(
            internal_value=0x1234,
            bit_length=24,
            base_data_type=DataType.A_INT32,
            base_type_encoding=Encoding.TWOC,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, bytes([0x00, 0x12, 0x34]))

        decode_state = DecodeState(encode_state.coded_message)
        decoded = decode_state.extract_atomic_value(
            bit_length=24,
            base_data_type=DataType.A_INT32,
            base_type_encoding=Encoding.TWOC,
            is_highlow_byte_order=True)
        self.assertEqual(decoded, 0x1234)

        encode_state = EncodeState()
        encode_state.emplace_atomic_value(
            internal_value=-0x1234,
            bit_length=24,
            base_data_type=DataType.A_INT32,
            base_type_encoding=Encoding.TWOC,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, bytes([0xff, 0xed, 0xcc]))

        decode_state = DecodeState(encode_state.coded_message)
        decoded = decode_state.extract_atomic_value(
            bit_length=24,
            base_data_type=DataType.A_INT32,
            base_type_encoding=Encoding.TWOC,
            is_highlow_byte_order=True)
        self.assertEqual(decoded, -0x1234)

        # sign-magnitude
        encode_state = EncodeState()
        encode_state.emplace_atomic_value(
            internal_value=0x1234,
            bit_length=24,
            base_data_type=DataType.A_INT32,
            base_type_encoding=Encoding.SM,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, bytes([0x00, 0x12, 0x34]))

        decode_state = DecodeState(encode_state.coded_message)
        decoded = decode_state.extract_atomic_value(
            bit_length=24,
            base_data_type=DataType.A_INT32,
            base_type_encoding=Encoding.SM,
            is_highlow_byte_order=True)
        self.assertEqual(decoded, 0x1234)

        encode_state = EncodeState()
        encode_state.emplace_atomic_value(
            internal_value=-0x1234,
            bit_length=24,
            base_data_type=DataType.A_INT32,
            base_type_encoding=Encoding.SM,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, bytes([0x80, 0x12, 0x34]))

        decode_state = DecodeState(encode_state.coded_message)
        decoded = decode_state.extract_atomic_value(
            bit_length=24,
            base_data_type=DataType.A_INT32,
            base_type_encoding=Encoding.SM,
            is_highlow_byte_order=True)
        self.assertEqual(decoded, -0x1234)

    def test_decode_invalid_bcd_digits(self) -> None:
        # nibbles above 9 are not decimal digits. Decoding them used to
        # silently produce values like 20 for 0x1a (which encodes back
        # to 0x20) or 165 for 0xff (which cannot be encoded using 8 bits)
        for coded, bit_length, encoding in [
            (bytes([0x1a]), 8, Encoding.BCD_P),
            (bytes([0xff]), 8, Encoding.BCD_P),
            (bytes([0x12, 0x3c]), 16, Encoding.BCD_P),
            (bytes([0x01, 0x0a]), 16, Encoding.BCD_UP),
            (bytes([0x0f, 0x02]), 16, Encoding.BCD_UP),
        ]:
            with self.subTest(coded=coded.hex(), encoding=encoding):
                decode_state = DecodeState(coded)
                with self.assertRaises(DecodeError):
                    decode_state.extract_atomic_value(
                        bit_length=bit_length,
                        base_data_type=DataType.A_UINT32,
                        base_type_encoding=encoding,
                        is_highlow_byte_order=True)

        # valid digits are still decoded
        decode_state = DecodeState(bytes([0x99, 0x09]))
        self.assertEqual(
            decode_state.extract_atomic_value(
                bit_length=8,
                base_data_type=DataType.A_UINT32,
                base_type_encoding=Encoding.BCD_P,
                is_highlow_byte_order=True), 99)
        self.assertEqual(
            decode_state.extract_atomic_value(
                bit_length=8,
                base_data_type=DataType.A_UINT32,
                base_type_encoding=Encoding.BCD_UP,
                is_highlow_byte_order=True), 9)

    def test_float_encodings(self) -> None:
        # FLOAT32
        encode_state = EncodeState()
        with self.assertRaises(OdxError):
            encode_state.emplace_atomic_value(
                internal_value=-1.234,
                bit_length=24,
                base_data_type=DataType.A_FLOAT32,
                base_type_encoding=Encoding.NONE,
                is_highlow_byte_order=True,
                used_mask=None)
        encode_state.emplace_atomic_value(
            internal_value=-1.234,
            bit_length=32,
            base_data_type=DataType.A_FLOAT32,
            base_type_encoding=Encoding.NONE,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, b'\xbf\x9d\xf3\xb6')

        decode_state = DecodeState(encode_state.coded_message)
        with self.assertRaises(OdxError):
            decoded = decode_state.extract_atomic_value(
                bit_length=24,
                base_data_type=DataType.A_FLOAT32,
                base_type_encoding=Encoding.NONE,
                is_highlow_byte_order=True)
        decoded = decode_state.extract_atomic_value(
            bit_length=32,
            base_data_type=DataType.A_FLOAT32,
            base_type_encoding=Encoding.NONE,
            is_highlow_byte_order=True)
        # allow rounding errors due to Python's float objects
        # potentially using a different representation
        assert isinstance(decoded, float)
        self.assertTrue(abs(decoded - (-1.234)) < 1e-6)

        # FLOAT32 little-endian
        encode_state = EncodeState()
        encode_state.emplace_atomic_value(
            internal_value=-1.234,
            bit_length=32,
            base_data_type=DataType.A_FLOAT32,
            base_type_encoding=Encoding.NONE,
            is_highlow_byte_order=False,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, b'\xb6\xf3\x9d\xbf')

        decode_state = DecodeState(encode_state.coded_message)
        decoded = decode_state.extract_atomic_value(
            bit_length=32,
            base_data_type=DataType.A_FLOAT32,
            base_type_encoding=Encoding.NONE,
            is_highlow_byte_order=False)
        # allow rounding errors due to Python's float objects
        # potentially using a different representation
        assert isinstance(decoded, float)
        self.assertTrue(abs(decoded - (-1.234)) < 1e-6)

        # check if NaN can be handled
        encode_state = EncodeState()
        encode_state.emplace_atomic_value(
            internal_value=float("nan"),
            bit_length=32,
            base_data_type=DataType.A_FLOAT32,
            base_type_encoding=Encoding.NONE,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, b'\x7f\xc0\x00\x00')

        decode_state = DecodeState(encode_state.coded_message)
        decoded = decode_state.extract_atomic_value(
            bit_length=32,
            base_data_type=DataType.A_FLOAT32,
            base_type_encoding=Encoding.NONE,
            is_highlow_byte_order=True)
        assert isinstance(decoded, float)
        self.assertTrue(math.isnan(decoded))

        # FLOAT64
        encode_state = EncodeState()
        with self.assertRaises(OdxError):
            encode_state.emplace_atomic_value(
                internal_value=-1.234,
                bit_length=24,
                base_data_type=DataType.A_FLOAT64,
                base_type_encoding=Encoding.NONE,
                is_highlow_byte_order=True,
                used_mask=None)
        encode_state.emplace_atomic_value(
            internal_value=-1.234,
            bit_length=64,
            base_data_type=DataType.A_FLOAT64,
            base_type_encoding=Encoding.NONE,
            is_highlow_byte_order=True,
            used_mask=None)
        self.assertEqual(encode_state.coded_message, b'\xbf\xf3\xbev\xc8\xb49X')

        decode_state = DecodeState(encode_state.coded_message)
        with self.assertRaises(OdxError):
            decoded = decode_state.extract_atomic_value(
                bit_length=24,
                base_data_type=DataType.A_FLOAT64,
                base_type_encoding=Encoding.NONE,
                is_highlow_byte_order=True)
        decoded = decode_state.extract_atomic_value(
            bit_length=64,
            base_data_type=DataType.A_FLOAT64,
            base_type_encoding=Encoding.NONE,
            is_highlow_byte_order=True)
        # allow rounding errors due to Python's float objects
        # potentially using a different representation
        assert isinstance(decoded, float)
        self.assertTrue(abs(decoded - (-1.234)) < 1e-9)

    def test_encode_coded_const_reorder(self) -> None:
        diag_coded_type = StandardLengthType(
            base_data_type=DataType.A_UINT32,
            bit_length=8,
        )
        param1 = CodedConstParameter(
            short_name="param1",
            diag_coded_type=diag_coded_type,
            coded_value_raw=str(0x34),
            byte_position=1,
        )
        param2 = CodedConstParameter(
            short_name="param2",
            diag_coded_type=diag_coded_type,
            coded_value_raw=str(0x12),
            byte_position=0,
        )
        req = Request(
            odx_id=OdxLinkId("request_id", doc_frags),
            short_name="request_sn",
            parameters=NamedItemList([param1, param2]),
        )
        self.assertEqual(req.encode(), bytearray([0x12, 0x34]))

    def test_encode_linear(self) -> None:
        odxlinks = OdxLinkDatabase()
        diag_coded_type = StandardLengthType(
            base_data_type=DataType.A_UINT32,
            bit_length=8,
        )
        # This CompuMethod represents the linear function: decode(x) = 2*x + 8 and encode(x) = (x-8)/2
        compu_method = LinearCompuMethod(
            category=CompuCategory.LINEAR,
            compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                CompuScale(
                    compu_rational_coeffs=CompuRationalCoeffs(
                        value_type=DataType.A_INT32,
                        numerators=[8, 2],
                        denominators=[1],
                    ),
                    domain_type=DataType.A_INT32,
                    range_type=DataType.A_INT32),
            ]),
            internal_type=DataType.A_UINT32,
            physical_type=DataType.A_UINT32)
        dop = DataObjectProperty(
            odx_id=OdxLinkId("dop.id", doc_frags),
            short_name="dop_sn",
            long_name="example dop",
            diag_coded_type=diag_coded_type,
            physical_type=PhysicalType(base_data_type=DataType.A_UINT32),
            compu_method=compu_method,
        )
        odxlinks.update({dop.odx_id: dop})
        param1 = ValueParameter(
            short_name="value_parameter",
            dop_ref=OdxLinkRef.from_id(dop.odx_id),
        )
        req = Request(
            odx_id=OdxLinkId("request.id", doc_frags),
            short_name="request_sn",
            parameters=NamedItemList([param1]),
        )

        snref_ctx = SnRefContext(parameters=req.parameters, use_weakrefs=False)
        param1._resolve_odxlinks(odxlinks)
        param1._resolve_snrefs(snref_ctx)

        # Missing mandatory parameter.
        with self.assertRaises(EncodeError):
            req.encode()

        self.assertEqual(
            req.encode(value_parameter=14),
            bytearray([0x3])  # encode(14) = (14-8)/2 = 3
        )

    def test_encode_nrc_const(self) -> None:
        diag_coded_type = StandardLengthType(
            base_data_type=DataType.A_UINT32,
            bit_length=8,
        )
        dop = DataObjectProperty(
            odx_id=OdxLinkId("dop.id", doc_frags),
            short_name="dop_sn",
            long_name="example dop",
            diag_coded_type=diag_coded_type,
            physical_type=PhysicalType(base_data_type=DataType.A_UINT32),
            compu_method=IdenticalCompuMethod(
                category=CompuCategory.IDENTICAL,
                internal_type=DataType.A_UINT32,
                physical_type=DataType.A_UINT32),
        )
        param1 = CodedConstParameter(
            short_name="param1",
            diag_coded_type=diag_coded_type,
            coded_value_raw=str(0x12),
            byte_position=0,
        )
        param2 = NrcConstParameter(
            short_name="param2",
            diag_coded_type=diag_coded_type,
            coded_values_raw=[str(0x34), str(0xAB)],
            byte_position=1,
        )
        param3 = ValueParameter(
            short_name="param3",
            dop_ref=OdxLinkRef.from_id(dop.odx_id),
            byte_position=1,
        )
        resp = Response(
            odx_id=OdxLinkId("response_id", doc_frags),
            short_name="response_sn",
            response_type=ResponseType.POSITIVE,
            parameters=NamedItemList([param1, param2, param3]),
        )

        req = Request(
            odx_id=OdxLinkId("request_id", doc_frags),
            short_name="request_sn",
            parameters=NamedItemList([
                CodedConstParameter(
                    short_name="req_param1",
                    diag_coded_type=diag_coded_type,
                    coded_value_raw=str(0xB0),
                    byte_position=0,
                )
            ]),
        )

        service = DiagService(
            odx_id=OdxLinkId("service_id", doc_frags),
            short_name="service_sn",
            request_ref=OdxLinkRef.from_id(req.odx_id),
            neg_response_refs=[OdxLinkRef.from_id(resp.odx_id)],
        )

        ecu_variant_raw = EcuVariantRaw(
            variant_type=DiagLayerType.ECU_VARIANT,
            odx_id=OdxLinkId("dl_id", doc_frags),
            short_name="dl_sn",
            diag_data_dictionary_spec=DiagDataDictionarySpec(
                data_object_props=NamedItemList([dop])),
            diag_comms_raw=[service],
            requests=NamedItemList([req]),
            negative_responses=NamedItemList([resp]),
        )

        ecu_variant = EcuVariant(diag_layer_raw=ecu_variant_raw)
        db = Database()
        odxlinks = OdxLinkDatabase()
        odxlinks.update(ecu_variant._build_odxlinks())
        ecu_variant._resolve_odxlinks(odxlinks)
        ecu_variant._finalize_init(db, odxlinks)

        with self.assertRaises(EncodeError):
            resp.encode()  # "No value for required parameter param3 specified"
        self.assertEqual(resp.encode(param3=0xAB).hex(), "12ab")
        with self.assertRaises(EncodeError):
            # Should raise an EncodeError because the value of
            # NRC-CONST parameters cannot be directly specified
            resp.encode(param2=0xEF, param3=0xAB)

    def test_encode_system_parameter(self) -> None:
        diag_coded_type = StandardLengthType(
            base_data_type=DataType.A_UINT32,
            bit_length=16,
        )
        dop = DataObjectProperty(
            odx_id=OdxLinkId("dop.year", doc_frags),
            short_name="dop_year_sn",
            diag_coded_type=diag_coded_type,
            physical_type=PhysicalType(base_data_type=DataType.A_UINT32),
            compu_method=IdenticalCompuMethod(
                category=CompuCategory.IDENTICAL,
                internal_type=DataType.A_UINT32,
                physical_type=DataType.A_UINT32),
        )
        param1 = SystemParameter(
            short_name="year_param",
            dop_ref=OdxLinkRef.from_id(dop.odx_id),
            sysparam="YEAR",
            byte_position=0,
        )

        odxlinks = OdxLinkDatabase()
        odxlinks.update(dop._build_odxlinks())

        param1._resolve_odxlinks(odxlinks)

        encode_state = EncodeState()
        param1.encode_into_pdu(physical_value=2024, encode_state=encode_state)
        self.assertEqual(encode_state.coded_message, b'\x07\xe8')

        # test auto-determination of parameter value
        cur_year = datetime.now().year
        encode_state = EncodeState()
        param1.encode_into_pdu(physical_value=None, encode_state=encode_state)

        # there is a (rather theoretical) race condition here: if the
        # cur_year variable was assigned before the year of the system
        # date changes (e.g., because it is new-year's eve) and the
        # encoding was done after that, we will get an incorrect value
        # here. (good luck exploiting this!)
        self.assertEqual(encode_state.coded_message, cur_year.to_bytes(2, 'big'))

        # ensure that decoding works as well
        decode_state = DecodeState(coded_message=encode_state.coded_message)
        self.assertEqual(param1.decode_from_pdu(decode_state), cur_year)

    def test_encode_system_parameter_timezone(self) -> None:
        diag_coded_type = StandardLengthType(
            base_data_type=DataType.A_INT32,
            bit_length=16,
        )
        dop = DataObjectProperty(
            odx_id=OdxLinkId("dop.timezone", doc_frags),
            short_name="dop_timezone_sn",
            diag_coded_type=diag_coded_type,
            physical_type=PhysicalType(base_data_type=DataType.A_INT32),
            compu_method=IdenticalCompuMethod(
                category=CompuCategory.IDENTICAL,
                internal_type=DataType.A_INT32,
                physical_type=DataType.A_INT32),
        )
        param1 = SystemParameter(
            short_name="timezone_param",
            dop_ref=OdxLinkRef.from_id(dop.odx_id),
            sysparam="TIMEZONE",
            byte_position=0,
        )

        odxlinks = OdxLinkDatabase()
        odxlinks.update(dop._build_odxlinks())

        param1._resolve_odxlinks(odxlinks)

        # the value of the TIMEZONE parameter is the offset of the
        # local time to UTC in minutes, i.e., it is negative for time
        # zones west of UTC
        for utc_offset, expected_minutes in [
            (timedelta(hours=2), 120),
            (timedelta(hours=5, minutes=30), 330),
            (timedelta(0), 0),
            (timedelta(hours=-5), -300),
            (timedelta(hours=-3, minutes=-30), -210),
        ]:
            with (self.subTest(utc_offset=utc_offset),
                  patch("odxtools.parameters.systemparameter.datetime") as datetime_mock):
                now = datetime_mock.now.return_value
                now.astimezone.return_value.utcoffset.return_value = utc_offset

                encode_state = EncodeState()
                param1.encode_into_pdu(physical_value=None, encode_state=encode_state)
                self.assertEqual(encode_state.coded_message,
                                 expected_minutes.to_bytes(2, "big", signed=True))

                decode_state = DecodeState(coded_message=encode_state.coded_message)
                self.assertEqual(param1.decode_from_pdu(decode_state), expected_minutes)

    def test_encode_env_data_desc(self) -> None:
        dct = StandardLengthType(
            base_data_type=DataType.A_UINT32,
            bit_length=8,
        )
        dop = DataObjectProperty(
            odx_id=OdxLinkId("dop.id", doc_frags),
            short_name="dop_sn",
            long_name="example dop",
            diag_coded_type=dct,
            physical_type=PhysicalType(base_data_type=DataType.A_UINT32),
            compu_method=IdenticalCompuMethod(
                category=CompuCategory.IDENTICAL,
                internal_type=DataType.A_UINT32,
                physical_type=DataType.A_UINT32),
        )

        dtc_dct = StandardLengthType(
            base_data_type=DataType.A_UINT32,
            bit_length=24,
        )
        dtc_dop = DtcDop(
            odx_id=OdxLinkId("dtcdop.id", doc_frags),
            short_name="dtcdop_sn",
            description=Description.from_string(
                "DOP containing all possible diagnostic trouble codes"),
            diag_coded_type=dtc_dct,
            physical_type=PhysicalType(base_data_type=DataType.A_UINT32, display_radix=Radix.HEX),
            compu_method=IdenticalCompuMethod(
                category=CompuCategory.IDENTICAL,
                internal_type=DataType.A_UINT32,
                physical_type=DataType.A_UINT32),
            dtcs_raw=[
                DiagnosticTroubleCode(
                    odx_id=OdxLinkId("DTCs.first_trouble", doc_frags),
                    short_name="first_trouble",
                    trouble_code=0x112233,
                    text=Text.from_string("The first trouble is the deepest"),
                    display_trouble_code="Z123"),
                DiagnosticTroubleCode(
                    odx_id=OdxLinkId("DTCs.follow_up_trouble", doc_frags),
                    short_name="follow_up_trouble",
                    trouble_code=0x445566,
                    text=Text.from_string(""),
                    display_trouble_code="Y456"),
                DiagnosticTroubleCode(
                    odx_id=OdxLinkId("DTCs.screwed_up_hard", doc_frags),
                    short_name="screwed_up_hard",
                    trouble_code=0xf00de5,
                    text=Text.from_string(""),
                    display_trouble_code="SCREW"),
            ],
        )

        env_data_desc = EnvironmentDataDescription(
            odx_id=OdxLinkId("DTCs.trouble_explanation", doc_frags),
            short_name="trouble_explanation",
            param_snref="DTC",
            env_datas=NamedItemList([
                EnvironmentData(
                    odx_id=OdxLinkId("DTCs.trouble_explanation.boiler_plate", doc_frags),
                    short_name="boiler_plate",
                    all_value=True,
                    parameters=NamedItemList([
                        CodedConstParameter(
                            short_name="blabla_boiler",
                            diag_coded_type=dct,
                            coded_value_raw=str(0xee),
                            byte_position=0,
                        )
                    ])),
                EnvironmentData(
                    odx_id=OdxLinkId("DTCs.trouble_explanation.reason_for_1", doc_frags),
                    short_name="reason_for_1",
                    dtc_values=[0x112233],
                    parameters=NamedItemList([
                        CodedConstParameter(
                            short_name="blabla_1",
                            diag_coded_type=dct,
                            coded_value_raw=str(0x01),
                        ),
                        # the value of PHYS-CONST parameters is set up
                        # when resolving short name references
                        PhysicalConstantParameter(
                            short_name="blabla_phys",
                            dop_ref=OdxLinkRef.from_id(dop.odx_id),
                            physical_constant_value_raw=str(0x42),
                        ),
                    ])),
                EnvironmentData(
                    odx_id=OdxLinkId("DTCs.trouble_explanation.reason_for_2", doc_frags),
                    short_name="reason_for_2",
                    dtc_values=[0x445566],
                    parameters=NamedItemList([
                        CodedConstParameter(
                            short_name="blabla_3",
                            diag_coded_type=dct,
                            coded_value_raw=str(0x03),
                            byte_position=1,
                        ),
                        CodedConstParameter(
                            short_name="blabla_2",
                            diag_coded_type=dct,
                            coded_value_raw=str(0x02),
                            byte_position=0,
                        ),
                    ])),
            ]),
        )

        param1 = ValueParameter(
            short_name="DTC",
            dop_ref=OdxLinkRef.from_id(dtc_dop.odx_id),
        )
        param2 = ValueParameter(
            short_name="dtc_info",
            description=Description.from_string("Supplemental info why the error happened"),
            dop_ref=OdxLinkRef.from_id(env_data_desc.odx_id),
        )

        resp = Response(
            odx_id=OdxLinkId("DTCs.report_dtc.answer", doc_frags),
            short_name="report_dtc_answer",
            parameters=NamedItemList([param1, param2]),
            response_type=ResponseType.POSITIVE,
        )

        odxlinks = OdxLinkDatabase()
        odxlinks.update(dop._build_odxlinks())
        odxlinks.update(dtc_dop._build_odxlinks())
        odxlinks.update(env_data_desc._build_odxlinks())
        odxlinks.update(resp._build_odxlinks())

        dop._resolve_odxlinks(odxlinks)
        dtc_dop._resolve_odxlinks(odxlinks)
        env_data_desc._resolve_odxlinks(odxlinks)
        resp._resolve_odxlinks(odxlinks)

        snref_ctx = SnRefContext(use_weakrefs=False)

        dop._resolve_snrefs(snref_ctx)
        dtc_dop._resolve_snrefs(snref_ctx)
        env_data_desc._resolve_snrefs(snref_ctx)
        resp._resolve_snrefs(snref_ctx)

        # test environment data for DCT 0x112233
        raw_data = resp.encode(DTC=0x112233, dtc_info={})
        self.assertEqual(raw_data.hex(), "112233ee0142")
        decoded = resp.decode(raw_data)
        self.assertEqual(decoded["dtc_info"], {
            "blabla_boiler": 0xee,
            "blabla_1": 0x01,
            "blabla_phys": 0x42
        })

        # test environment data for DCT 0x445566
        raw_data = resp.encode(DTC=0x445566, dtc_info={})
        self.assertEqual(raw_data.hex(), "445566ee0203")

        # test for a DCT without any special environment data (just
        # the all-data boilerplate)
        raw_data = resp.encode(DTC=0xf00de5, dtc_info={})
        self.assertEqual(raw_data.hex(), "f00de5ee")

        # test an unspecified DCT (raises EncodeError)
        with self.assertRaises(EncodeError):
            raw_data = resp.encode(DTC=0x00c007, dtc_info={})

    def test_encode_overlapping(self) -> None:
        uint24 = StandardLengthType(
            base_data_type=DataType.A_UINT32,
            bit_length=24,
        )
        uint8 = StandardLengthType(
            base_data_type=DataType.A_UINT32,
            bit_length=8,
        )
        param1 = CodedConstParameter(
            short_name="code",
            diag_coded_type=uint24,
            coded_value_raw=str(0x123456),
            byte_position=0,
        )
        param2 = CodedConstParameter(
            short_name="part1",
            diag_coded_type=uint8,
            coded_value_raw=str(0x23),
            byte_position=0,
            bit_position=4,
        )
        param3 = CodedConstParameter(
            short_name="part2",
            diag_coded_type=uint8,
            coded_value_raw=str(0x45),
            byte_position=1,
            bit_position=4,
        )
        req = Request(
            odx_id=OdxLinkId("request_id", doc_frags),
            short_name="request_sn",
            parameters=NamedItemList([param1, param2, param3]),
        )
        self.assertEqual(req.encode().hex(), "123456")
        self.assertEqual(req.get_static_bit_length(), 24)

    def test_encode_repeated_key_parameters(self) -> None:
        """Length- and table keys of structures which occur multiple times"""

        def create_dop(short_name: str, diag_coded_type: DiagCodedType,
                       physical_type: DataType) -> DataObjectProperty:
            return DataObjectProperty(
                odx_id=OdxLinkId(f"dop.{short_name}", doc_frags),
                short_name=short_name,
                diag_coded_type=diag_coded_type,
                physical_type=PhysicalType(base_data_type=physical_type),
                compu_method=IdenticalCompuMethod(
                    category=CompuCategory.IDENTICAL,
                    internal_type=physical_type,
                    physical_type=physical_type))

        length_key_ref = OdxLinkRef("param.length", doc_frags)
        uint8 = create_dop("uint8",
                           StandardLengthType(base_data_type=DataType.A_UINT32, bit_length=8),
                           DataType.A_UINT32)
        uint16 = create_dop("uint16",
                            StandardLengthType(base_data_type=DataType.A_UINT32, bit_length=16),
                            DataType.A_UINT32)
        blob = create_dop(
            "blob",
            ParamLengthInfoType(base_data_type=DataType.A_BYTEFIELD, length_key_ref=length_key_ref),
            DataType.A_BYTEFIELD)

        table_id = OdxLinkId("table", doc_frags)
        table = Table(
            odx_id=table_id,
            short_name="table",
            key_dop_ref=OdxLinkRef.from_id(uint8.odx_id),
            table_rows_raw=[
                TableRow(
                    odx_id=OdxLinkId(f"table.{dop.short_name}", doc_frags),
                    short_name=f"{dop.short_name}_row",
                    table_ref=OdxLinkRef.from_id(table_id),
                    key_raw=key,
                    dop_ref=OdxLinkRef.from_id(dop.odx_id))
                for key, dop in (("1", uint8), ("2", uint16))
            ])

        blob_struct = Structure(
            odx_id=OdxLinkId("struct.blob", doc_frags),
            short_name="blob_struct",
            parameters=NamedItemList([
                LengthKeyParameter(
                    odx_id=OdxLinkId("param.length", doc_frags),
                    short_name="length",
                    dop_ref=OdxLinkRef.from_id(uint8.odx_id)),
                ValueParameter(short_name="data", dop_ref=OdxLinkRef.from_id(blob.odx_id)),
            ]))
        table_struct = Structure(
            odx_id=OdxLinkId("struct.table", doc_frags),
            short_name="table_struct",
            parameters=NamedItemList([
                TableKeyParameter(
                    odx_id=OdxLinkId("param.key", doc_frags),
                    short_name="key",
                    table_ref=OdxLinkRef.from_id(table_id)),
                TableStructParameter(
                    short_name="data", table_key_ref=OdxLinkRef("param.key", doc_frags)),
            ]))
        blob_field = EndOfPduField(
            odx_id=OdxLinkId("field.blob", doc_frags),
            short_name="blob_field",
            structure_ref=OdxLinkRef.from_id(blob_struct.odx_id))
        table_field = EndOfPduField(
            odx_id=OdxLinkId("field.table", doc_frags),
            short_name="table_field",
            structure_ref=OdxLinkRef.from_id(table_struct.odx_id))

        def create_request(short_name: str, *dops: DopBase) -> Request:
            return Request(
                odx_id=OdxLinkId(f"request.{short_name}", doc_frags),
                short_name=short_name,
                parameters=NamedItemList([
                    ValueParameter(short_name=f"param{i}", dop_ref=OdxLinkRef.from_id(dop.odx_id))
                    for i, dop in enumerate(dops)
                ]))

        blob_field_req = create_request("blob_field_req", blob_field)
        table_field_req = create_request("table_field_req", table_field)
        struct_req = create_request("struct_req", blob_struct, table_struct, uint8)

        ecu_variant = EcuVariant(
            diag_layer_raw=EcuVariantRaw(
                variant_type=DiagLayerType.ECU_VARIANT,
                odx_id=OdxLinkId("dl_id", doc_frags),
                short_name="dl_sn",
                diag_data_dictionary_spec=DiagDataDictionarySpec(
                    data_object_props=NamedItemList([uint8, uint16, blob]),
                    tables=NamedItemList([table]),
                    structures=NamedItemList([blob_struct, table_struct]),
                    end_of_pdu_fields=NamedItemList([blob_field, table_field])),
                requests=NamedItemList([blob_field_req, table_field_req, struct_req])))
        odxlinks = OdxLinkDatabase()
        odxlinks.update(ecu_variant._build_odxlinks())
        ecu_variant._resolve_odxlinks(odxlinks)
        ecu_variant._finalize_init(Database(), odxlinks)

        with warnings.catch_warnings():
            # there must not be any overlapping objects
            warnings.simplefilter("error", OdxWarning)

            # items of different lengths
            raw_data = blob_field_req.encode(param0=[{
                "data": b"\xaa"
            }, {
                "data": b"\xbb\xcc"
            }, {
                "length": 8,
                "data": b"\xdd"
            }])
            self.assertEqual(raw_data.hex(), "08aa10bbcc08dd")
            self.assertEqual(
                blob_field_req.decode(raw_data)["param0"], [{
                    "length": 8,
                    "data": b"\xaa"
                }, {
                    "length": 16,
                    "data": b"\xbb\xcc"
                }, {
                    "length": 8,
                    "data": b"\xdd"
                }])

            # items using different table rows
            raw_data = table_field_req.encode(param0=[{
                "data": ("uint16_row", 0x1234)
            }, {
                "data": ("uint8_row", 0x56)
            }, {
                "key": "uint16_row",
                "data": ("uint16_row", 0x789a)
            }])
            self.assertEqual(raw_data.hex(), "021234015602789a")

            # parameters located after structures featuring keys
            raw_data = struct_req.encode(
                param0={"data": b"\xaa\xbb"}, param1={"data": ("uint16_row", 0x1234)}, param2=0x77)
            self.assertEqual(raw_data.hex(), "10aabb02123477")

        # conflicting values within the same item are still an error
        with self.assertRaises(EncodeError):
            table_field_req.encode(param0=[{"key": "uint8_row", "data": ("uint16_row", 0x1234)}])

    def test_encode_nested_key_parameters(self) -> None:
        """Nested structures which define keys exhibiting the same short name"""

        def create_dop(short_name: str, diag_coded_type: DiagCodedType,
                       physical_type: DataType) -> DataObjectProperty:
            return DataObjectProperty(
                odx_id=OdxLinkId(f"dop.{short_name}", doc_frags),
                short_name=short_name,
                diag_coded_type=diag_coded_type,
                physical_type=PhysicalType(base_data_type=physical_type),
                compu_method=IdenticalCompuMethod(
                    category=CompuCategory.IDENTICAL,
                    internal_type=physical_type,
                    physical_type=physical_type))

        uint8 = create_dop("uint8",
                           StandardLengthType(base_data_type=DataType.A_UINT32, bit_length=8),
                           DataType.A_UINT32)
        uint16 = create_dop("uint16",
                            StandardLengthType(base_data_type=DataType.A_UINT32, bit_length=16),
                            DataType.A_UINT32)
        table_id = OdxLinkId("table", doc_frags)
        table = Table(
            odx_id=table_id,
            short_name="table",
            key_dop_ref=OdxLinkRef.from_id(uint8.odx_id),
            table_rows_raw=[
                TableRow(
                    odx_id=OdxLinkId(f"table.{dop.short_name}", doc_frags),
                    short_name=f"{dop.short_name}_row",
                    table_ref=OdxLinkRef.from_id(table_id),
                    key_raw=key,
                    dop_ref=OdxLinkRef.from_id(dop.odx_id))
                for key, dop in (("1", uint8), ("2", uint16))
            ])

        blobs = {
            name:
                create_dop(
                    f"{name}_blob",
                    ParamLengthInfoType(
                        base_data_type=DataType.A_BYTEFIELD,
                        length_key_ref=OdxLinkRef(f"{name}.length", doc_frags)),
                    DataType.A_BYTEFIELD)
            for name in ("inner", "outer", "late")
        }

        def length_key(name: str, byte_position: int | None = None) -> LengthKeyParameter:
            return LengthKeyParameter(
                odx_id=OdxLinkId(f"{name}.length", doc_frags),
                short_name="length",
                byte_position=byte_position,
                dop_ref=OdxLinkRef.from_id(uint8.odx_id))

        def table_key(name: str) -> TableKeyParameter:
            return TableKeyParameter(
                odx_id=OdxLinkId(f"{name}.key", doc_frags),
                short_name="key",
                table_ref=OdxLinkRef.from_id(table_id))

        def blob_param(name: str, byte_position: int | None = None) -> ValueParameter:
            return ValueParameter(
                short_name="data",
                byte_position=byte_position,
                dop_ref=OdxLinkRef.from_id(blobs[name].odx_id))

        def row_param(name: str) -> TableStructParameter:
            return TableStructParameter(
                short_name="row", table_key_ref=OdxLinkRef(f"{name}.key", doc_frags))

        inner = Structure(
            odx_id=OdxLinkId("struct.inner", doc_frags),
            short_name="inner",
            parameters=NamedItemList(
                [length_key("inner"),
                 blob_param("inner"),
                 table_key("inner"),
                 row_param("inner")]))
        inner_param = ValueParameter(short_name="inner", dop_ref=OdxLinkRef.from_id(inner.odx_id))

        # the keys of the outer object are located before the inner one
        outer_req = Request(
            odx_id=OdxLinkId("request.outer", doc_frags),
            short_name="outer_req",
            parameters=NamedItemList([
                length_key("outer"),
                table_key("outer"), inner_param,
                blob_param("outer"),
                row_param("outer")
            ]))
        # the key of the outer object is specified after the inner one,
        # i.e., its value is already known when the inner one is encoded
        late_req = Request(
            odx_id=OdxLinkId("request.late", doc_frags),
            short_name="late_req",
            parameters=NamedItemList(
                [blob_param("late", byte_position=1), inner_param,
                 length_key("late", 0)]))

        ecu_variant = EcuVariant(
            diag_layer_raw=EcuVariantRaw(
                variant_type=DiagLayerType.ECU_VARIANT,
                odx_id=OdxLinkId("dl_id", doc_frags),
                short_name="dl_sn",
                diag_data_dictionary_spec=DiagDataDictionarySpec(
                    data_object_props=NamedItemList([uint8, uint16, *blobs.values()]),
                    tables=NamedItemList([table]),
                    structures=NamedItemList([inner])),
                requests=NamedItemList([outer_req, late_req])))
        odxlinks = OdxLinkDatabase()
        odxlinks.update(ecu_variant._build_odxlinks())
        ecu_variant._resolve_odxlinks(odxlinks)
        ecu_variant._finalize_init(Database(), odxlinks)

        inner_value = {"data": b"\xaa", "row": ("uint8_row", 0x55)}
        inner_decoded = {"length": 8, "key": "uint8_row", **inner_value}

        with warnings.catch_warnings():
            # there must not be any overlapping objects
            warnings.simplefilter("error", OdxWarning)

            for keys in ({}, {
                    "length": 16
            }, {
                    "key": "uint16_row"
            }, {
                    "length": 16,
                    "key": "uint16_row"
            }):
                with self.subTest(keys=keys):
                    raw_data = outer_req.encode(
                        inner=inner_value, data=b"\xbb\xcc", row=("uint16_row", 0x1234), **keys)
                    self.assertEqual(raw_data.hex(), "100208aa0155bbcc1234")
                    self.assertEqual(
                        outer_req.decode(raw_data), {
                            "length": 16,
                            "key": "uint16_row",
                            "inner": inner_decoded,
                            "data": b"\xbb\xcc",
                            "row": ("uint16_row", 0x1234)
                        })

            raw_data = late_req.encode(data=b"\xbb\xcc", inner=inner_value)
            self.assertEqual(raw_data.hex(), "10bbcc08aa0155")

    def test_encode_nested_keys_of_different_kinds(self) -> None:
        """A length key and a table key of nested objects exhibiting the same short name"""

        def create_dop(short_name: str, diag_coded_type: DiagCodedType,
                       physical_type: DataType) -> DataObjectProperty:
            return DataObjectProperty(
                odx_id=OdxLinkId(f"dop.{short_name}", doc_frags),
                short_name=short_name,
                diag_coded_type=diag_coded_type,
                physical_type=PhysicalType(base_data_type=physical_type),
                compu_method=IdenticalCompuMethod(
                    category=CompuCategory.IDENTICAL,
                    internal_type=physical_type,
                    physical_type=physical_type))

        uint8 = create_dop("uint8",
                           StandardLengthType(base_data_type=DataType.A_UINT32, bit_length=8),
                           DataType.A_UINT32)
        blob = create_dop(
            "blob",
            ParamLengthInfoType(
                base_data_type=DataType.A_BYTEFIELD,
                length_key_ref=OdxLinkRef("inner.x", doc_frags)), DataType.A_BYTEFIELD)
        table_id = OdxLinkId("table", doc_frags)
        table = Table(
            odx_id=table_id,
            short_name="table",
            key_dop_ref=OdxLinkRef.from_id(uint8.odx_id),
            table_rows_raw=[
                TableRow(
                    odx_id=OdxLinkId("table.uint8", doc_frags),
                    short_name="uint8_row",
                    table_ref=OdxLinkRef.from_id(table_id),
                    key_raw="1",
                    dop_ref=OdxLinkRef.from_id(uint8.odx_id))
            ])

        inner = Structure(
            odx_id=OdxLinkId("struct.inner", doc_frags),
            short_name="inner",
            parameters=NamedItemList([
                LengthKeyParameter(
                    odx_id=OdxLinkId("inner.x", doc_frags),
                    short_name="x",
                    dop_ref=OdxLinkRef.from_id(uint8.odx_id)),
                ValueParameter(short_name="data", dop_ref=OdxLinkRef.from_id(blob.odx_id)),
            ]))
        # the outer object defines a table key named like the length
        # key of the inner one, and its last parameter uses the latter
        req = Request(
            odx_id=OdxLinkId("request", doc_frags),
            short_name="req",
            parameters=NamedItemList([
                TableKeyParameter(
                    odx_id=OdxLinkId("outer.x", doc_frags),
                    short_name="x",
                    table_ref=OdxLinkRef.from_id(table_id)),
                TableStructParameter(
                    short_name="row", table_key_ref=OdxLinkRef("outer.x", doc_frags)),
                ValueParameter(short_name="inner", dop_ref=OdxLinkRef.from_id(inner.odx_id)),
                ValueParameter(short_name="tail", dop_ref=OdxLinkRef.from_id(blob.odx_id)),
            ]))

        ecu_variant = EcuVariant(
            diag_layer_raw=EcuVariantRaw(
                variant_type=DiagLayerType.ECU_VARIANT,
                odx_id=OdxLinkId("dl_id", doc_frags),
                short_name="dl_sn",
                diag_data_dictionary_spec=DiagDataDictionarySpec(
                    data_object_props=NamedItemList([uint8, blob]),
                    tables=NamedItemList([table]),
                    structures=NamedItemList([inner])),
                requests=NamedItemList([req])))
        odxlinks = OdxLinkDatabase()
        odxlinks.update(ecu_variant._build_odxlinks())
        ecu_variant._resolve_odxlinks(odxlinks)
        ecu_variant._finalize_init(Database(), odxlinks)

        with warnings.catch_warnings():
            # there must not be any overlapping objects
            warnings.simplefilter("error", OdxWarning)

            raw_data = req.encode(
                row=("uint8_row", 0x55), inner={"data": b"\xaa\xbb"}, tail=b"\xcc\xdd")
            self.assertEqual(raw_data.hex(), "015510aabbccdd")
            self.assertEqual(
                req.decode(raw_data), {
                    "x": "uint8_row",
                    "row": ("uint8_row", 0x55),
                    "inner": {
                        "x": 16,
                        "data": b"\xaa\xbb"
                    },
                    "tail": b"\xcc\xdd"
                })

    def test_encode_shared_length_key(self) -> None:
        """A single length key which is used by multiple objects"""

        def create_dop(short_name: str, diag_coded_type: DiagCodedType,
                       physical_type: DataType) -> DataObjectProperty:
            return DataObjectProperty(
                odx_id=OdxLinkId(f"dop.{short_name}", doc_frags),
                short_name=short_name,
                diag_coded_type=diag_coded_type,
                physical_type=PhysicalType(base_data_type=physical_type),
                compu_method=IdenticalCompuMethod(
                    category=CompuCategory.IDENTICAL,
                    internal_type=physical_type,
                    physical_type=physical_type))

        uint8 = create_dop("uint8",
                           StandardLengthType(base_data_type=DataType.A_UINT32, bit_length=8),
                           DataType.A_UINT32)
        blob = create_dop(
            "blob",
            ParamLengthInfoType(
                base_data_type=DataType.A_BYTEFIELD,
                length_key_ref=OdxLinkRef("param.length", doc_frags)), DataType.A_BYTEFIELD)

        # the items of the field use the length key of the request
        item = Structure(
            odx_id=OdxLinkId("struct.item", doc_frags),
            short_name="item",
            parameters=NamedItemList(
                [ValueParameter(short_name="data", dop_ref=OdxLinkRef.from_id(blob.odx_id))]))
        item_field = EndOfPduField(
            odx_id=OdxLinkId("field.item", doc_frags),
            short_name="item_field",
            structure_ref=OdxLinkRef.from_id(item.odx_id))
        req = Request(
            odx_id=OdxLinkId("request.shared", doc_frags),
            short_name="shared_req",
            parameters=NamedItemList([
                LengthKeyParameter(
                    odx_id=OdxLinkId("param.length", doc_frags),
                    short_name="length",
                    dop_ref=OdxLinkRef.from_id(uint8.odx_id)),
                ValueParameter(short_name="data", dop_ref=OdxLinkRef.from_id(blob.odx_id)),
                ValueParameter(short_name="items", dop_ref=OdxLinkRef.from_id(item_field.odx_id)),
            ]))

        ecu_variant = EcuVariant(
            diag_layer_raw=EcuVariantRaw(
                variant_type=DiagLayerType.ECU_VARIANT,
                odx_id=OdxLinkId("dl_id", doc_frags),
                short_name="dl_sn",
                diag_data_dictionary_spec=DiagDataDictionarySpec(
                    data_object_props=NamedItemList([uint8, blob]),
                    structures=NamedItemList([item]),
                    end_of_pdu_fields=NamedItemList([item_field])),
                requests=NamedItemList([req])))
        odxlinks = OdxLinkDatabase()
        odxlinks.update(ecu_variant._build_odxlinks())
        ecu_variant._resolve_odxlinks(odxlinks)
        ecu_variant._finalize_init(Database(), odxlinks)

        values: ParameterValueDict = {
            "data": b"\xaa\xbb",
            "items": [{
                "data": b"\xcc\xdd"
            }, {
                "data": b"\xee\xff"
            }]
        }
        for keys in ({}, {"length": 16}):
            with self.subTest(keys=keys):
                raw_data = req.encode(**values, **keys)
                self.assertEqual(raw_data.hex(), "10aabbccddeeff")
                self.assertEqual(req.decode(raw_data), {"length": 16, **values})

        # the length of all objects must fit the common key
        with self.assertRaises(EncodeError):
            req.encode(data=b"\xaa", items=[{"data": b"\xcc\xdd"}])

    def test_encode_padded_structures(self) -> None:
        """Structures which are smaller than their BYTE-SIZE"""

        def create_dop(short_name: str, diag_coded_type: DiagCodedType,
                       physical_type: DataType) -> DataObjectProperty:
            return DataObjectProperty(
                odx_id=OdxLinkId(f"dop.{short_name}", doc_frags),
                short_name=short_name,
                diag_coded_type=diag_coded_type,
                physical_type=PhysicalType(base_data_type=physical_type),
                compu_method=IdenticalCompuMethod(
                    category=CompuCategory.IDENTICAL,
                    internal_type=physical_type,
                    physical_type=physical_type))

        uint8 = create_dop("uint8",
                           StandardLengthType(base_data_type=DataType.A_UINT32, bit_length=8),
                           DataType.A_UINT32)
        blob = create_dop(
            "blob",
            ParamLengthInfoType(
                base_data_type=DataType.A_BYTEFIELD,
                length_key_ref=OdxLinkRef("param.length", doc_frags)), DataType.A_BYTEFIELD)
        plain_struct = Structure(
            odx_id=OdxLinkId("struct.plain", doc_frags),
            short_name="plain_struct",
            byte_size=3,
            parameters=NamedItemList(
                [ValueParameter(short_name="value", dop_ref=OdxLinkRef.from_id(uint8.odx_id))]))
        key_struct = Structure(
            odx_id=OdxLinkId("struct.key", doc_frags),
            short_name="key_struct",
            byte_size=4,
            parameters=NamedItemList([
                LengthKeyParameter(
                    odx_id=OdxLinkId("param.length", doc_frags),
                    short_name="length",
                    dop_ref=OdxLinkRef.from_id(uint8.odx_id)),
                ValueParameter(short_name="data", dop_ref=OdxLinkRef.from_id(blob.odx_id)),
            ]))
        req = self._create_request([
            ValueParameter(short_name=f"param{i}", dop_ref=OdxLinkRef.from_id(dop.odx_id))
            for i, dop in enumerate((uint8, plain_struct, key_struct, uint8))
        ])

        odxlinks = OdxLinkDatabase()
        for obj in (uint8, blob, plain_struct, key_struct, req):
            odxlinks.update(obj._build_odxlinks())
        for obj in (uint8, blob, plain_struct, key_struct, req):
            obj._resolve_odxlinks(odxlinks)

        with warnings.catch_warnings():
            # there must not be any overlapping objects
            warnings.simplefilter("error", OdxWarning)
            raw_data = req.encode(
                param0=0x11, param1={"value": 0x22}, param2={"data": b"\xaa\xbb"}, param3=0x33)

        self.assertEqual(raw_data.hex(), "1122000010aabb0033")
        self.assertEqual(
            req.decode(raw_data), {
                "param0": 0x11,
                "param1": {
                    "value": 0x22
                },
                "param2": {
                    "length": 16,
                    "data": b"\xaa\xbb"
                },
                "param3": 0x33
            })

    def test_encode_padded_unordered_structures(self) -> None:
        """Padding must not depend on the order in which the parameters are listed"""
        uint8 = DataObjectProperty(
            odx_id=OdxLinkId("dop.uint8", doc_frags),
            short_name="uint8",
            diag_coded_type=StandardLengthType(base_data_type=DataType.A_UINT32, bit_length=8),
            physical_type=PhysicalType(base_data_type=DataType.A_UINT32),
            compu_method=IdenticalCompuMethod(
                category=CompuCategory.IDENTICAL,
                internal_type=DataType.A_UINT32,
                physical_type=DataType.A_UINT32))
        uint8_ref = OdxLinkRef.from_id(uint8.odx_id)
        parameters: NamedItemList[Parameter] = NamedItemList([
            ValueParameter(short_name="last", byte_position=2, dop_ref=uint8_ref),
            ValueParameter(short_name="first", byte_position=0, dop_ref=uint8_ref),
        ])
        padded_struct = Structure(
            odx_id=OdxLinkId("struct.padded", doc_frags),
            short_name="padded_struct",
            byte_size=4,
            parameters=parameters)
        item_struct = Structure(
            odx_id=OdxLinkId("struct.item", doc_frags),
            short_name="item_struct",
            parameters=parameters)
        static_field = StaticField(
            odx_id=OdxLinkId("static_field", doc_frags),
            short_name="static_field",
            structure_ref=OdxLinkRef.from_id(item_struct.odx_id),
            fixed_number_of_items=2,
            item_byte_size=4)
        req = self._create_request([
            ValueParameter(short_name="struct", dop_ref=OdxLinkRef.from_id(padded_struct.odx_id)),
            ValueParameter(short_name="field", dop_ref=OdxLinkRef.from_id(static_field.odx_id)),
            ValueParameter(short_name="end", dop_ref=uint8_ref),
        ])

        odxlinks = OdxLinkDatabase()
        for obj in (uint8, padded_struct, item_struct, static_field, req):
            odxlinks.update(obj._build_odxlinks())
        for obj in (uint8, padded_struct, item_struct, static_field, req):
            obj._resolve_odxlinks(odxlinks)

        values: ParameterValueDict = {
            "struct": {
                "last": 0x22,
                "first": 0x11
            },
            "field": [{
                "last": 0x44,
                "first": 0x33
            }, {
                "last": 0x66,
                "first": 0x55
            }],
            "end": 0x77
        }
        with warnings.catch_warnings():
            # there must not be any overlapping objects
            warnings.simplefilter("error", OdxWarning)
            raw_data = req.encode(**values)

        self.assertEqual(raw_data.hex(), "11002200330044005500660077")
        self.assertEqual(req.decode(raw_data), values)

    def _create_request(self, parameters: list[Parameter]) -> Request:
        return Request(
            odx_id=OdxLinkId("request_id", doc_frags),
            short_name="request_sn",
            parameters=NamedItemList(parameters),
        )

    def test_bit_mask(self) -> None:
        inner_dct = StandardLengthType(
            bit_mask=0x3fc, base_data_type=DataType.A_UINT32, bit_length=14)
        outer_dct = StandardLengthType(
            bit_mask=0xf00f, base_data_type=DataType.A_UINT32, bit_length=16)

        physical_type = PhysicalType(base_data_type=DataType.A_UINT32)
        compu_method = IdenticalCompuMethod(
            category=CompuCategory.IDENTICAL,
            internal_type=DataType.A_UINT32,
            physical_type=DataType.A_UINT32)

        inner_dop = DataObjectProperty(
            odx_id=OdxLinkId('dop.inner', doc_frags),
            short_name="inner_dop",
            diag_coded_type=inner_dct,
            physical_type=physical_type,
            compu_method=compu_method)

        outer_dop = DataObjectProperty(
            odx_id=OdxLinkId('dop.outer', doc_frags),
            short_name="outer_dop",
            diag_coded_type=outer_dct,
            physical_type=physical_type,
            compu_method=compu_method)

        odxlinks = OdxLinkDatabase()
        odxlinks.update(inner_dop._build_odxlinks())
        odxlinks.update(outer_dop._build_odxlinks())
        odxlinks.update(inner_dct._build_odxlinks())
        odxlinks.update(outer_dct._build_odxlinks())

        # Inner
        inner_param = ValueParameter(
            short_name="inner_param",
            byte_position=0,
            bit_position=2,
            dop_ref=OdxLinkRef.from_id(inner_dop.odx_id))
        snref_ctx = SnRefContext(use_weakrefs=False)
        inner_param._resolve_odxlinks(odxlinks)
        inner_param._resolve_snrefs(snref_ctx)

        # Outer
        outer_param = ValueParameter(
            short_name="outer_param", byte_position=0, dop_ref=OdxLinkRef.from_id(outer_dop.odx_id))
        outer_param._resolve_odxlinks(odxlinks)
        outer_param._resolve_snrefs(snref_ctx)

        req = self._create_request([inner_param, outer_param])

        # the bit shifts here stem from the fact that we placed the
        # inner parameter at bit position 2...
        self.assertEqual(req.encode(inner_param=0x1234 >> 2, outer_param=0x4568).hex(), "4238")
        self.assertEqual(
            req.decode(bytes.fromhex('abcd')), {
                "inner_param": (0xbc << 2),
                "outer_param": 0xa00d
            })

    def test_bit_mask_little_endian(self) -> None:
        physical_type = PhysicalType(base_data_type=DataType.A_UINT32)
        compu_method = IdenticalCompuMethod(
            category=CompuCategory.IDENTICAL,
            internal_type=DataType.A_UINT32,
            physical_type=DataType.A_UINT32)

        def create_param(short_name: str, bit_mask: int,
                         is_highlow_byte_order: bool) -> ValueParameter:
            dct = StandardLengthType(
                bit_mask=bit_mask,
                base_data_type=DataType.A_UINT32,
                bit_length=16,
                is_highlow_byte_order_raw=is_highlow_byte_order)
            dop = DataObjectProperty(
                odx_id=OdxLinkId(f"dop.{short_name}", doc_frags),
                short_name=f"{short_name}_dop",
                diag_coded_type=dct,
                physical_type=physical_type,
                compu_method=compu_method)

            odxlinks = OdxLinkDatabase()
            odxlinks.update(dop._build_odxlinks())
            odxlinks.update(dct._build_odxlinks())

            param = ValueParameter(
                short_name=short_name, byte_position=0, dop_ref=OdxLinkRef.from_id(dop.odx_id))
            param._resolve_odxlinks(odxlinks)
            param._resolve_snrefs(SnRefContext(use_weakrefs=False))

            return param

        # a single little endian parameter: the masked value 0x0bc0
        # is sent with the low byte first
        req = self._create_request([create_param("le_param", 0x0ff0, False)])
        self.assertEqual(req.encode(le_param=0xabcd).hex(), "c00b")
        self.assertEqual(req.decode(bytes.fromhex("c00b")), {"le_param": 0x0bc0})

        # a little endian and a big endian parameter which share the
        # same two bytes. The mask 0xf00f covers the bits 0x0ff0 of
        # the PDU for the little endian parameter, i.e., the two
        # parameters do not overlap.
        req = self._create_request([
            create_param("le_param", 0xf00f, False),
            create_param("be_param", 0xf00f, True),
        ])
        with warnings.catch_warnings():
            warnings.simplefilter("error", OdxWarning)
            coded = req.encode(le_param=0x4568, be_param=0x1234)
        self.assertEqual(coded.hex(), "1844")
        self.assertEqual(req.decode(coded), {"le_param": 0x4008, "be_param": 0x1004})

    def test_condensed_bit_mask(self) -> None:
        dct = StandardLengthType(
            bit_mask=0xf00f, base_data_type=DataType.A_UINT32, is_condensed_raw=True, bit_length=16)

        self.assertEqual(dct.get_static_bit_length(), 8)

        physical_type = PhysicalType(base_data_type=DataType.A_UINT32)
        compu_method = IdenticalCompuMethod(
            category=CompuCategory.IDENTICAL,
            internal_type=DataType.A_UINT32,
            physical_type=DataType.A_UINT32)

        dop = DataObjectProperty(
            odx_id=OdxLinkId('dop.inner', doc_frags),
            short_name="dop",
            diag_coded_type=dct,
            physical_type=physical_type,
            compu_method=compu_method)

        odxlinks = OdxLinkDatabase()
        odxlinks.update(dop._build_odxlinks())
        odxlinks.update(dct._build_odxlinks())

        # Inner
        param = ValueParameter(
            short_name="param",
            byte_position=0,
            bit_position=2,
            dop_ref=OdxLinkRef.from_id(dop.odx_id))
        param._resolve_odxlinks(odxlinks)

        req = self._create_request([param])

        # the values here stem from the fact that we placed the
        # parameter at bit position 2...
        self.assertEqual(req.encode(param=0x1ff4).hex(), "000050")
        self.assertEqual(req.decode(bytes.fromhex('000050')), {
            "param": 0x1004,
        })

    def test_condensed_bit_mask_byte_aligned(self) -> None:
        physical_type = PhysicalType(base_data_type=DataType.A_UINT32)
        compu_method = IdenticalCompuMethod(
            category=CompuCategory.IDENTICAL,
            internal_type=DataType.A_UINT32,
            physical_type=DataType.A_UINT32)

        def create_param(short_name: str, is_highlow_byte_order: bool) -> ValueParameter:
            dct = StandardLengthType(
                bit_mask=0xf00f,
                base_data_type=DataType.A_UINT32,
                is_condensed_raw=True,
                bit_length=16,
                is_highlow_byte_order_raw=is_highlow_byte_order)
            dop = DataObjectProperty(
                odx_id=OdxLinkId(f"dop.{short_name}", doc_frags),
                short_name=f"{short_name}_dop",
                diag_coded_type=dct,
                physical_type=physical_type,
                compu_method=compu_method)

            odxlinks = OdxLinkDatabase()
            odxlinks.update(dop._build_odxlinks())
            odxlinks.update(dct._build_odxlinks())

            param = ValueParameter(
                short_name=short_name, byte_position=0, dop_ref=OdxLinkRef.from_id(dop.odx_id))
            param._resolve_odxlinks(odxlinks)
            param._resolve_snrefs(SnRefContext(use_weakrefs=False))

            return param

        # the condensed value 0x14 occupies the lowest 8 bits of
        # the 16 bit object
        req = self._create_request([create_param("be_param", True)])
        self.assertEqual(req.encode(be_param=0x1ff4).hex(), "0014")
        self.assertEqual(req.decode(bytes.fromhex("0014")), {"be_param": 0x1004})

        req = self._create_request([create_param("le_param", False)])
        self.assertEqual(req.encode(le_param=0x1ff4).hex(), "1400")
        self.assertEqual(req.decode(bytes.fromhex("1400")), {"le_param": 0x1004})

    def test_used_mask_restricted_to_object_bits(self) -> None:
        # a used mask which is wider than the object must only mark
        # the bits of the object as used
        encode_state = EncodeState(cursor_bit_position=2)
        encode_state.emplace_atomic_value(
            internal_value=0x5,
            bit_length=4,
            base_data_type=DataType.A_UINT32,
            base_type_encoding=None,
            is_highlow_byte_order=True,
            used_mask=b"\xff")
        self.assertEqual(encode_state.coded_message.hex(), "14")
        self.assertEqual(encode_state.used_mask.hex(), "3c")

    def test_encode_state_and_prefix_accept_bytearray(self) -> None:
        encode_state = EncodeState(triggering_request=bytearray(b"\xba\x12"))
        encode_state.emplace_bytes(bytearray(b"\x12\x34"), obj_used_mask=bytearray(b"\xff\x0f"))
        self.assertEqual(encode_state.coded_message, bytearray(b"\x12\x04"))
        self.assertEqual(encode_state.used_mask, bytearray(b"\xff\x0f"))

        masked_state = EncodeState(cursor_bit_position=2)
        masked_state.emplace_atomic_value(
            internal_value=0x5,
            bit_length=4,
            base_data_type=DataType.A_UINT32,
            base_type_encoding=None,
            is_highlow_byte_order=True,
            used_mask=bytearray(b"\xff"))
        self.assertEqual(masked_state.coded_message.hex(), "14")
        self.assertEqual(masked_state.used_mask.hex(), "3c")

        req = Request(
            odx_id=OdxLinkId("req.bytearray_prefix", doc_frags),
            short_name="req_bytearray_prefix",
            parameters=NamedItemList([
                CodedConstParameter(
                    short_name="sid",
                    diag_coded_type=StandardLengthType(
                        base_data_type=DataType.A_UINT32, bit_length=8),
                    coded_value_raw="0x22",
                    byte_position=0)
            ]))
        resp = Response(
            odx_id=OdxLinkId("resp.bytearray_prefix", doc_frags),
            short_name="resp_bytearray_prefix",
            response_type=ResponseType.POSITIVE,
            parameters=NamedItemList([
                CodedConstParameter(
                    short_name="sid",
                    diag_coded_type=StandardLengthType(
                        base_data_type=DataType.A_UINT32, bit_length=8),
                    coded_value_raw="0x62",
                    byte_position=0),
                MatchingRequestParameter(
                    short_name="did", request_byte_position=1, byte_length=2, byte_position=1),
            ]))
        self.assertEqual(req.coded_const_prefix(bytearray(b"\x22")), bytearray(b"\x22"))
        self.assertEqual(
            resp.coded_const_prefix(bytearray(b"\x22\xf1\x90")), bytearray(b"\x62\xf1\x90"))

    def test_param_length_info_type_accepts_supports_bytes_without_len(self) -> None:

        class BytesLike:

            def __bytes__(self) -> bytes:
                return b"\xde\xad\xbe"

        length_key_id = OdxLinkId("param.length_key_supports_bytes", doc_frags)
        length_key = LengthKeyParameter(
            odx_id=length_key_id,
            short_name="length_key",
            dop_ref=OdxLinkRef("dop.unused", doc_frags),
        )
        dct = ParamLengthInfoType(
            base_data_type=DataType.A_BYTEFIELD,
            length_key_ref=OdxLinkRef.from_id(length_key_id),
        )
        odxlinks = OdxLinkDatabase()
        odxlinks.update({length_key_id: length_key})
        dct._resolve_odxlinks(odxlinks)

        encode_state = EncodeState()
        dct.encode_into_pdu(BytesLike(), encode_state)

        self.assertEqual(encode_state.length_keys["length_key"], 24)
        self.assertEqual(encode_state.coded_message, bytearray(b"\xde\xad\xbe"))

    def test_emplace_bytes_handles_aliased_buffers(self) -> None:
        aliased = EncodeState()
        aliased.emplace_bytes(b"\x12")
        aliased.emplace_bytes(aliased.coded_message)

        expected = EncodeState()
        expected.emplace_bytes(b"\x12")
        expected.emplace_bytes(bytes(expected.coded_message))

        self.assertEqual(aliased.coded_message, expected.coded_message)
        self.assertEqual(aliased.used_mask, expected.used_mask)
        self.assertEqual(aliased.cursor_byte_position, expected.cursor_byte_position)

        masked_aliased = EncodeState()
        masked_aliased.emplace_bytes(b"\xaa", obj_used_mask=b"\x0f")
        masked_aliased.emplace_bytes(
            masked_aliased.coded_message, obj_used_mask=masked_aliased.used_mask)

        masked_expected = EncodeState()
        masked_expected.emplace_bytes(b"\xaa", obj_used_mask=b"\x0f")
        masked_expected.emplace_bytes(
            bytes(masked_expected.coded_message), obj_used_mask=bytes(masked_expected.used_mask))

        self.assertEqual(masked_aliased.coded_message, masked_expected.coded_message)
        self.assertEqual(masked_aliased.used_mask, masked_expected.used_mask)
        self.assertEqual(masked_aliased.cursor_byte_position, masked_expected.cursor_byte_position)

    def test_emplace_bytes_snapshots_mask_before_overwriting_it(self) -> None:
        state = EncodeState()
        state.emplace_bytes(b"\x0f")
        state.cursor_byte_position = 0

        with self.assertWarns(OdxWarning):
            state.emplace_bytes(b"\x05", obj_used_mask=state.coded_message)

        self.assertEqual(state.coded_message, b"\x05")
        self.assertEqual(state.used_mask, b"\xff")
        self.assertEqual(state.cursor_byte_position, 1)

    def test_decode_message_non_strict_fallback_snapshots_bytearray(self) -> None:
        from unittest.mock import patch

        from odxtools.loadfile import load_pdx_file

        odxdb = load_pdx_file("./examples/somersault.pdx")
        service = odxdb.ecus.somersault_lazy.services.tester_present

        raw = bytearray(b"\x99\x00")
        with (patch("odxtools.exceptions.strict_mode", False), warnings.catch_warnings()):
            warnings.simplefilter("ignore")
            msg = service.decode_message(raw)

        raw[:] = b"\x00\x00"
        self.assertIs(type(msg.coded_message), bytes)
        self.assertEqual(msg.coded_message, b"\x99\x00")

    def test_table_key_with_bit_position(self) -> None:
        uint4 = DataObjectProperty(
            odx_id=OdxLinkId("dop.table_key_uint4", doc_frags),
            short_name="table_key_uint4",
            diag_coded_type=StandardLengthType(base_data_type=DataType.A_UINT32, bit_length=4),
            physical_type=PhysicalType(base_data_type=DataType.A_UINT32),
            compu_method=IdenticalCompuMethod(
                category=CompuCategory.IDENTICAL,
                internal_type=DataType.A_UINT32,
                physical_type=DataType.A_UINT32))
        uint8 = DataObjectProperty(
            odx_id=OdxLinkId("dop.table_key_uint8", doc_frags),
            short_name="table_key_uint8",
            diag_coded_type=StandardLengthType(base_data_type=DataType.A_UINT32, bit_length=8),
            physical_type=PhysicalType(base_data_type=DataType.A_UINT32),
            compu_method=IdenticalCompuMethod(
                category=CompuCategory.IDENTICAL,
                internal_type=DataType.A_UINT32,
                physical_type=DataType.A_UINT32))
        table_id = OdxLinkId("table.bit_position", doc_frags)
        table = Table(
            odx_id=table_id,
            short_name="bit_position_table",
            key_dop_ref=OdxLinkRef.from_id(uint4.odx_id),
            table_rows_raw=[
                TableRow(
                    odx_id=OdxLinkId("table.bit_position.row1", doc_frags),
                    short_name="row1",
                    table_ref=OdxLinkRef.from_id(table_id),
                    key_raw="5",
                    dop_ref=OdxLinkRef.from_id(uint8.odx_id)),
            ])

        for key_first in (True, False):
            key_param = TableKeyParameter(
                odx_id=OdxLinkId(f"param.bit_pos_key_{key_first}", doc_frags),
                short_name="key",
                byte_position=0,
                bit_position=4,
                table_ref=OdxLinkRef.from_id(table_id))
            low_nibble = ValueParameter(
                short_name="low_nibble",
                byte_position=0,
                bit_position=0,
                dop_ref=OdxLinkRef.from_id(uint4.odx_id))
            data_param = TableStructParameter(
                short_name="data",
                byte_position=1,
                table_key_ref=OdxLinkRef.from_id(key_param.odx_id))
            params: list[Parameter] = ([key_param, low_nibble, data_param]
                                       if key_first else [low_nibble, key_param, data_param])
            req = Request(
                odx_id=OdxLinkId(f"req.table_key_bit_pos_{key_first}", doc_frags),
                short_name=f"req_table_key_bit_pos_{key_first}",
                parameters=NamedItemList(params))
            ecu = EcuVariant(
                diag_layer_raw=EcuVariantRaw(
                    variant_type=DiagLayerType.ECU_VARIANT,
                    odx_id=OdxLinkId(f"dl.table_key_bit_pos_{key_first}", doc_frags),
                    short_name=f"dl_table_key_bit_pos_{key_first}",
                    diag_data_dictionary_spec=DiagDataDictionarySpec(
                        data_object_props=NamedItemList([uint4, uint8]),
                        tables=NamedItemList([table])),
                    requests=NamedItemList([req])))
            odxlinks = OdxLinkDatabase()
            odxlinks.update(ecu._build_odxlinks())
            ecu._resolve_odxlinks(odxlinks)
            ecu._finalize_init(Database(), odxlinks)

            with warnings.catch_warnings():
                warnings.simplefilter("error", OdxWarning)
                encoded = req.encode(low_nibble=0xA, data=("row1", 0x42))

            self.assertEqual(encoded, b"\x5a\x42")
            decoded = req.decode(encoded)
            self.assertEqual(decoded, {"key": "row1", "low_nibble": 0xA, "data": ("row1", 0x42)})


if __name__ == "__main__":
    unittest.main()
