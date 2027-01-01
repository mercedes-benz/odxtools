# SPDX-License-Identifier: MIT
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from packaging.version import Version

import odxtools.uds as uds
from odxtools.compumethods.compucategory import CompuCategory
from odxtools.compumethods.compuinternaltophys import CompuInternalToPhys
from odxtools.compumethods.compurationalcoeffs import CompuRationalCoeffs
from odxtools.compumethods.compuscale import CompuScale
from odxtools.compumethods.identicalcompumethod import IdenticalCompuMethod
from odxtools.compumethods.linearcompumethod import LinearCompuMethod
from odxtools.createanydiagcodedtype import create_any_diag_coded_type_from_et
from odxtools.database import Database
from odxtools.dataobjectproperty import DataObjectProperty
from odxtools.decodestate import DecodeState
from odxtools.description import Description
from odxtools.diagdatadictionaryspec import DiagDataDictionarySpec
from odxtools.diaglayers.diaglayertype import DiagLayerType
from odxtools.diaglayers.ecuvariant import EcuVariant
from odxtools.diaglayers.ecuvariantraw import EcuVariantRaw
from odxtools.encodestate import EncodeState
from odxtools.encoding import Encoding
from odxtools.exceptions import DecodeError, EncodeError, OdxError, odxrequire
from odxtools.leadinglengthinfotype import LeadingLengthInfoType
from odxtools.minmaxlengthtype import MinMaxLengthType
from odxtools.nameditemlist import NamedItemList
from odxtools.odxdoccontext import OdxDocContext
from odxtools.odxlink import DocType, OdxDocFragment, OdxLinkDatabase, OdxLinkId, OdxLinkRef
from odxtools.odxtypes import DataType
from odxtools.parameters.codedconstparameter import CodedConstParameter
from odxtools.parameters.lengthkeyparameter import LengthKeyParameter
from odxtools.parameters.valueparameter import ValueParameter
from odxtools.paramlengthinfotype import ParamLengthInfoType
from odxtools.physicaltype import PhysicalType
from odxtools.request import Request
from odxtools.standardlengthtype import StandardLengthType
from odxtools.termination import Termination

doc_frags = (OdxDocFragment("UnitTest", DocType.CONTAINER),)


class TestLeadingLengthInfoType(unittest.TestCase):

    def test_decode_leading_length_info_type_bytefield(self) -> None:
        dct = LeadingLengthInfoType(
            base_data_type=DataType.A_BYTEFIELD,
            bit_length=6,
        )
        state = DecodeState(bytes([0x2, 0x34, 0x56]), cursor_byte_position=0)
        internal_value = dct.decode_from_pdu(state)
        self.assertEqual(internal_value, bytes([0x34, 0x56]))

        dct = LeadingLengthInfoType(
            base_data_type=DataType.A_BYTEFIELD,
            bit_length=5,
        )
        # 0xC2 = 0b11000010, with bit_position=1 and bit_length=5, the extracted bits are 00001,
        # i.e. the leading length is 1, i.e. only the byte 0x3 should be extracted.
        state = DecodeState(
            bytes([0x1, 0xC2, 0x3, 0x4]), cursor_byte_position=1, cursor_bit_position=1)
        internal_value = dct.decode_from_pdu(state)
        self.assertEqual(internal_value, bytes([0x3]))

    def test_decode_leading_length_info_type_zero_length(self) -> None:
        dct = LeadingLengthInfoType(
            base_data_type=DataType.A_BYTEFIELD,
            bit_length=8,
        )
        state = DecodeState(bytes([0x0, 0x1]), cursor_byte_position=0)
        internal_value = dct.decode_from_pdu(state)
        self.assertEqual(internal_value, b'')
        self.assertEqual(state.cursor_byte_position, 1)

    def test_encode_leading_length_info_type_bytefield(self) -> None:
        dct = LeadingLengthInfoType(
            base_data_type=DataType.A_BYTEFIELD,
            bit_length=5,
        )
        state = EncodeState(bytearray(), cursor_bit_position=3)
        dct.encode_into_pdu(bytes([0x3]), state)
        self.assertEqual(state.coded_message.hex(), "0803")

    def test_encode_leading_length_info_type_bytearray(self) -> None:
        dct = LeadingLengthInfoType(
            base_data_type=DataType.A_BYTEFIELD,
            bit_length=8,
        )
        # values of A_BYTEFIELD read from ODX files (e.g., CODED-VALUE
        # or PHYSICAL-DEFAULT-VALUE) are bytearrays
        value = DataType.A_BYTEFIELD.from_string("1234")
        self.assertIsInstance(value, bytearray)
        state = EncodeState()
        dct.encode_into_pdu(value, state)
        self.assertEqual(state.coded_message.hex(), "021234")

    def test_encode_leading_length_info_type_supports_bytes(self) -> None:
        dct = LeadingLengthInfoType(
            base_data_type=DataType.A_BYTEFIELD,
            bit_length=8,
        )

        class Payload:

            def __bytes__(self) -> bytes:
                return bytes([0x12, 0x34])

        state = EncodeState()
        dct.encode_into_pdu(Payload(), state)
        self.assertEqual(state.coded_message.hex(), "021234")

    def test_leading_length_info_type_uses_string_encoding_for_length_and_value(self) -> None:
        for base_data_type, base_type_encoding, expected in [
            (DataType.A_ASCIISTRING, None, bytes.fromhex("01e4")),
            (DataType.A_UTF8STRING, Encoding.ISO_8859_1, bytes.fromhex("01e4")),
            (DataType.A_UTF8STRING, None, bytes.fromhex("02c3a4")),
        ]:
            with self.subTest(base_data_type=base_data_type, encoding=base_type_encoding):
                dct = LeadingLengthInfoType(
                    base_data_type=base_data_type,
                    base_type_encoding=base_type_encoding,
                    bit_length=8,
                )
                state = EncodeState()
                dct.encode_into_pdu("ä", state)
                self.assertEqual(state.coded_message, expected)
                decoded = dct.decode_from_pdu(DecodeState(bytes(state.coded_message)))
                self.assertEqual(decoded, "ä")

    def test_decode_leading_length_info_type_bytefield2(self) -> None:
        dct = LeadingLengthInfoType(
            base_data_type=DataType.A_BYTEFIELD,
            bit_length=5,
        )

        state = EncodeState(
            coded_message=bytearray.fromhex("0000ff00"),
            used_mask=bytearray.fromhex("0700ffff"),
            cursor_bit_position=3)
        dct.encode_into_pdu(bytes([0xcc]), state)
        self.assertEqual(state.coded_message.hex(), "08ccff00")
        self.assertEqual(state.cursor_byte_position, 2)
        self.assertEqual(state.cursor_bit_position, 0)

    def test_decode_leading_length_info_type_unicode2string(self) -> None:
        # big endian
        dct = LeadingLengthInfoType(
            base_data_type=DataType.A_UNICODE2STRING,
            bit_length=7,
        )
        state = DecodeState(
            bytes([0x12, 0x8, 0x00, 0x61, 0x00, 0x39, 0xff, 0x00]),
            cursor_byte_position=1,
            cursor_bit_position=1)
        internal_value = dct.decode_from_pdu(state)
        self.assertEqual(internal_value, "a9")
        self.assertEqual(state.cursor_byte_position, 6)
        self.assertEqual(state.cursor_bit_position, 0)

        # little endian
        dct = LeadingLengthInfoType(
            base_data_type=DataType.A_UNICODE2STRING,
            bit_length=8,
            is_highlow_byte_order_raw=False,
        )
        state = DecodeState(
            bytes([0x12, 0x4, 0x61, 0x00, 0x39, 0x00, 0xff, 0x00]), cursor_byte_position=1)
        internal_value = dct.decode_from_pdu(state)
        self.assertEqual(internal_value, "a9")
        self.assertEqual(state.cursor_byte_position, 6)
        self.assertEqual(state.cursor_bit_position, 0)

    def test_encode_leading_length_info_type_unicode2string(self) -> None:
        dct = LeadingLengthInfoType(
            base_data_type=DataType.A_UNICODE2STRING,
            bit_length=8,
        )
        state = EncodeState(coded_message=bytearray())
        dct.encode_into_pdu("a9", state)
        self.assertEqual(state.coded_message, bytes([0x4, 0x00, 0x61, 0x00, 0x39]))

        dct = LeadingLengthInfoType(
            base_data_type=DataType.A_UNICODE2STRING,
            bit_length=8,
            is_highlow_byte_order_raw=False,
        )
        state = EncodeState(
            coded_message=bytearray(),
            cursor_byte_position=0,
            cursor_bit_position=0,
            origin_byte_position=0)
        dct.encode_into_pdu("a9", state)
        self.assertEqual(state.coded_message, bytes([0x4, 0x61, 0x00, 0x39, 0x00]))

    def test_end_to_end(self) -> None:
        # diag coded types
        diagcodedtypes = {
            "uint8":
                StandardLengthType(
                    base_data_type=DataType.A_UINT32,
                    bit_length=8,
                ),
            "certificateClient":
                LeadingLengthInfoType(
                    base_data_type=DataType.A_BYTEFIELD,
                    bit_length=8,
                ),
        }

        # computation methods
        compumethods = {
            "uint_passthrough":
                IdenticalCompuMethod(
                    category=CompuCategory.IDENTICAL,
                    internal_type=DataType.A_UINT32,
                    physical_type=DataType.A_UINT32),
            "bytes_passthrough":
                IdenticalCompuMethod(
                    category=CompuCategory.IDENTICAL,
                    internal_type=DataType.A_BYTEFIELD,
                    physical_type=DataType.A_BYTEFIELD),
        }

        # data object properties
        dops = {
            "certificateClient":
                DataObjectProperty(
                    odx_id=OdxLinkId("BV.dummy_DL.DOP.certificateClient", doc_frags),
                    short_name="certificateClient",
                    diag_coded_type=diagcodedtypes["certificateClient"],
                    physical_type=PhysicalType(base_data_type=DataType.A_BYTEFIELD),
                    compu_method=compumethods["bytes_passthrough"],
                ),
        }

        # Request
        request = Request(
            odx_id=OdxLinkId("BV.dummy_DL.RQ.sendCertificate", doc_frags),
            short_name="sendCertificate",
            parameters=NamedItemList([
                CodedConstParameter(
                    short_name="SID",
                    semantic="SERVICE-ID",
                    diag_coded_type=diagcodedtypes["uint8"],
                    byte_position=0,
                    coded_value_raw=str(uds.UDSSID.Authentication.value),
                ),
                ValueParameter(
                    short_name="certificateClient",
                    description=Description.from_string("The certificate to verify."),
                    byte_position=1,
                    # This DOP references the above parameter lengthOfCertificateClient for the bit length.
                    dop_ref=OdxLinkRef.from_id(dops["certificateClient"].odx_id),
                ),
            ]),
        )

        # Dummy diag layer to resolve references from request parameters to DOPs
        ecu_variant_raw = EcuVariantRaw(
            variant_type=DiagLayerType.ECU_VARIANT,
            odx_id=OdxLinkId("BV.dummy_DL", doc_frags),
            short_name="dummy_DL",
            diag_data_dictionary_spec=DiagDataDictionarySpec(
                data_object_props=NamedItemList(dops.values())),
            requests=NamedItemList([request]),
        )
        ecu_variant = EcuVariant(diag_layer_raw=ecu_variant_raw)
        odxlinks = OdxLinkDatabase()
        odxlinks.update(ecu_variant._build_odxlinks())
        db = Database()
        ecu_variant._resolve_odxlinks(odxlinks)
        ecu_variant._finalize_init(db, odxlinks)

        # Test decoding.
        coded_request = bytes([
            0x29,  # SID for Authentication
            0x03,  # Byte length of the certificate
            0x12,  # A very short
            0x34,  # certificate
            0x56,  # of three bytes
        ])
        self.assertEqual(
            request.decode(coded_request),
            {
                "SID": 0x29,
                "certificateClient": bytes([0x12, 0x34, 0x56])
            },
        )

        # Test encoding.
        self.assertEqual(
            request.encode(certificateClient=0x123456.to_bytes(3, "big")),
            0x2903123456.to_bytes(5, "big"),
        )


class TestStandardLengthType(unittest.TestCase):

    def test_decode_standard_length_type_uint(self) -> None:
        dct = StandardLengthType(
            base_data_type=DataType.A_UINT32,
            bit_length=5,
        )
        state = DecodeState(bytes([0x1, 0x72, 0x3]), cursor_byte_position=1, cursor_bit_position=1)
        internal_value = dct.decode_from_pdu(state)
        self.assertEqual(internal_value, 25)
        self.assertEqual(state.cursor_byte_position, 2)

    def test_decode_standard_length_type_uint_byteorder(self) -> None:
        dct = StandardLengthType(
            base_data_type=DataType.A_UINT32,
            bit_length=16,
            is_highlow_byte_order_raw=False,
        )
        state = DecodeState(bytes([0x1, 0x2, 0x3]), cursor_byte_position=1)
        internal_value = dct.decode_from_pdu(state)
        self.assertEqual(internal_value, 0x0302)
        self.assertEqual(state.cursor_byte_position, 3)

    def test_decode_standard_length_type_bytes(self) -> None:
        dct = StandardLengthType(
            base_data_type=DataType.A_BYTEFIELD,
            bit_length=16,
        )
        state = DecodeState(bytes([0x12, 0x34, 0x56, 0x78]), cursor_byte_position=1)
        internal_value = dct.decode_from_pdu(state)
        self.assertEqual(internal_value, bytes([0x34, 0x56]))
        self.assertEqual(state.cursor_byte_position, 3)

    def test_decode_standard_length_type_invalid_string(self) -> None:
        for base_data_type, base_type_encoding, coded_message, expected in [
            (DataType.A_UTF8STRING, None, b"AB\xff\xff", "AB\ufffd\ufffd"),
            (DataType.A_UNICODE2STRING, None, b"\x00A\xd8\x00", "A\ufffd"),
            (DataType.A_ASCIISTRING, Encoding.WINDOWS_1252, b"ABC\x81", "ABC\ufffd"),
        ]:
            with self.subTest(base_data_type=base_data_type, encoding=base_type_encoding):
                dct = StandardLengthType(
                    base_data_type=base_data_type,
                    base_type_encoding=base_type_encoding,
                    bit_length=32,
                )
                with self.assertRaises(DecodeError):
                    dct.decode_from_pdu(DecodeState(coded_message))

                # in non-strict mode, the invalid characters are replaced
                state = DecodeState(coded_message)
                with patch("odxtools.exceptions.strict_mode", False):
                    self.assertEqual(dct.decode_from_pdu(state), expected)
                self.assertEqual(state.cursor_byte_position, 4)

    def test_encode_standard_length_type_short_value(self) -> None:
        # values which are shorter than the field must not be
        # silently padded with leading zeros
        cases: list[tuple[DataType, bool, str | bytes, bytes]] = [
            (DataType.A_ASCIISTRING, True, "AB", b"AB\x00\x00"),
            (DataType.A_UTF8STRING, True, "AB", b"AB\x00\x00"),
            (DataType.A_UNICODE2STRING, True, "A", b"\x00A\x00\x00"),
            (DataType.A_UNICODE2STRING, False, "A", b"A\x00\x00\x00"),
            (DataType.A_BYTEFIELD, True, b"AB", b"AB\x00\x00"),
        ]
        for base_data_type, is_highlow, value, expected in cases:
            with self.subTest(base_data_type=base_data_type, is_highlow=is_highlow):
                dct = StandardLengthType(
                    base_data_type=base_data_type,
                    bit_length=32,
                    is_highlow_byte_order_raw=is_highlow,
                )
                self.assertRaises(EncodeError, dct.encode_into_pdu, value, EncodeState())

                # in non-strict mode, the value is padded at the end
                state = EncodeState()
                with patch("odxtools.exceptions.strict_mode", False):
                    dct.encode_into_pdu(value, state)
                self.assertEqual(bytes(state.coded_message), expected)

                # a value which fills the field is encoded as it is
                full_value = dct.decode_from_pdu(DecodeState(expected))
                state = EncodeState()
                dct.encode_into_pdu(full_value, state)
                self.assertEqual(bytes(state.coded_message), expected)

    def test_encode_standard_length_type_signed_out_of_range(self) -> None:
        for encoding, min_value, max_value in [
            (Encoding.TWOC, -128, 127),
            (Encoding.ONEC, -127, 127),
            (Encoding.SM, -127, 127),
        ]:
            with self.subTest(encoding=encoding):
                dct = StandardLengthType(
                    base_data_type=DataType.A_INT32,
                    base_type_encoding=encoding,
                    bit_length=8,
                )
                for value in [min_value, max_value]:
                    state = EncodeState()
                    dct.encode_into_pdu(value, state)
                    self.assertEqual(
                        dct.decode_from_pdu(DecodeState(bytes(state.coded_message))), value)

                # values which do not fit into the signed range must
                # not silently be encoded as some other value
                for value in [min_value - 1, max_value + 1]:
                    self.assertRaises(EncodeError, dct.encode_into_pdu, value, EncodeState())

    def test_encode_standard_length_type_signed_short_bit_lengths(self) -> None:
        # a 1-bit signed integer can hold {-1, 0} in two's complement and
        # only 0 for one's complement and sign-magnitude
        for encoding, valid, invalid in [
            (Encoding.TWOC, [-1, 0], [-2, 1]),
            (Encoding.ONEC, [0], [-1, 1]),
            (Encoding.SM, [0], [-1, 1]),
        ]:
            with self.subTest(encoding=encoding):
                dct = StandardLengthType(
                    base_data_type=DataType.A_INT32,
                    base_type_encoding=encoding,
                    bit_length=1,
                )
                for value in valid:
                    state = EncodeState()
                    dct.encode_into_pdu(value, state)
                    self.assertEqual(
                        dct.decode_from_pdu(DecodeState(bytes(state.coded_message))), value)
                for value in invalid:
                    self.assertRaises(EncodeError, dct.encode_into_pdu, value, EncodeState())

        # a signed integer cannot be encoded using zero bits
        for encoding, values in [
            (Encoding.TWOC, [-1, 0]),
            (Encoding.ONEC, [-1, 0]),
            (Encoding.SM, [0]),
        ]:
            with self.subTest(encoding=encoding, bit_length=0):
                dct = StandardLengthType(
                    base_data_type=DataType.A_INT32,
                    base_type_encoding=encoding,
                    bit_length=0,
                )
                for value in values:
                    self.assertRaises(EncodeError, dct.encode_into_pdu, value, EncodeState())

    def test_encode_standard_length_type_signed_bit_mask(self) -> None:
        # the mask is applied to the encoded bits of negative values
        for bit_mask, is_condensed, value, expected in [
            (0xFF, False, -1, b"\xff"),
            (0xFF, True, -2, b"\xfe"),
            (0xF0, False, -1, b"\xf0"),
        ]:
            with self.subTest(bit_mask=bit_mask, is_condensed=is_condensed, value=value):
                dct = StandardLengthType(
                    base_data_type=DataType.A_INT32,
                    base_type_encoding=Encoding.TWOC,
                    bit_length=8,
                    bit_mask=bit_mask,
                    is_condensed_raw=is_condensed,
                )
                state = EncodeState()
                dct.encode_into_pdu(value, state)
                self.assertEqual(bytes(state.coded_message), expected)

    def test_standard_length_type_signed_bit_mask_round_trip(self) -> None:
        # masks which cover the whole object (0xFFFF) must not change
        # anything. If the sign bit is not part of the mask, the decoded
        # value is positive.
        #
        # (encoding, bit mask, condensed, highlow, value, PDU, decoded value)
        for encoding, bit_mask, is_condensed, is_highlow, value, coded, decoded in [
            (Encoding.TWOC, 0xFFFF, False, True, -2, "fffe", -2),
            (Encoding.TWOC, 0xFFFF, True, True, -2, "fffe", -2),
            (Encoding.TWOC, 0xFFFF, False, False, -2, "feff", -2),
            (Encoding.ONEC, 0xFFFF, False, True, -2, "fffd", -2),
            (Encoding.ONEC, 0xFFFF, True, True, -2, "fffd", -2),
            (Encoding.SM, 0xFFFF, False, True, -2, "8002", -2),
            (Encoding.SM, 0xFFFF, True, True, -2, "8002", -2),
            (Encoding.SM, 0xFFFF, False, True, 2, "0002", 2),
            (Encoding.TWOC, 0xFFF0, False, True, -32, "ffe0", -32),
            (Encoding.TWOC, 0xF00F, True, True, -4081, "00ff", -4081),
            (Encoding.SM, 0x800F, False, True, -2, "8002", -2),
            (Encoding.TWOC, 0x00FF, False, True, -2, "00fe", 254),
        ]:
            with self.subTest(
                    encoding=encoding,
                    bit_mask=bit_mask,
                    is_condensed=is_condensed,
                    is_highlow=is_highlow,
                    value=value):
                dct = StandardLengthType(
                    base_data_type=DataType.A_INT32,
                    base_type_encoding=encoding,
                    bit_length=16,
                    bit_mask=bit_mask,
                    is_condensed_raw=is_condensed,
                    is_highlow_byte_order_raw=is_highlow,
                )
                state = EncodeState()
                dct.encode_into_pdu(value, state)
                self.assertEqual(state.coded_message.hex(), coded)
                self.assertEqual(
                    dct.decode_from_pdu(DecodeState(bytes(state.coded_message))), decoded)

        # condensed mask which is wider than the coded object
        dct = StandardLengthType(
            base_data_type=DataType.A_INT32, bit_length=8, bit_mask=0xF00F, is_condensed_raw=True)
        self.assertEqual(dct.decode_from_pdu(DecodeState(b"\xff")), -4081)

        # uncondensed mask which is wider than the coded object
        for encoding, coded in [(Encoding.TWOC, "fe"), (Encoding.ONEC, "fd"), (Encoding.SM, "82")]:
            with self.subTest(encoding=encoding):
                dct = StandardLengthType(
                    base_data_type=DataType.A_INT32,
                    base_type_encoding=encoding,
                    bit_length=8,
                    bit_mask=0xFFF)
                state = EncodeState()
                dct.encode_into_pdu(-2, state)
                self.assertEqual(state.coded_message.hex(), coded)
                self.assertEqual(dct.decode_from_pdu(DecodeState(bytes(state.coded_message))), -2)


class TestParamLengthInfoType(unittest.TestCase):

    def test_decode_param_info_length_type_uint(self) -> None:
        length_key_id = OdxLinkId("param.length_key", doc_frags)
        length_key_ref = OdxLinkRef.from_id(length_key_id)
        length_key = LengthKeyParameter(
            odx_id=length_key_id,
            short_name="length_key",
            dop_ref=OdxLinkRef("DOP.uint8", doc_frags),
            byte_position=1,
        )
        dct = ParamLengthInfoType(
            base_data_type=DataType.A_UINT32,
            length_key_ref=length_key_ref,
        )
        odxlinks = OdxLinkDatabase()
        odxlinks.update({length_key_id: length_key})
        dct._resolve_odxlinks(odxlinks)
        state = DecodeState(
            coded_message=bytes([0x10, 0x12, 0x34, 0x56]),
            length_keys={length_key.short_name: 16},
            cursor_byte_position=1,
        )
        internal_value = dct.decode_from_pdu(state)
        self.assertEqual(internal_value, 0x1234)
        self.assertEqual(state.cursor_byte_position, 3)

    def test_decode_param_info_length_type_without_length_key(self) -> None:
        length_key_id = OdxLinkId("param.length_key", doc_frags)
        length_key = LengthKeyParameter(
            odx_id=length_key_id,
            short_name="length_key",
            dop_ref=OdxLinkRef("DOP.uint8", doc_frags),
            byte_position=1,
        )
        dct = ParamLengthInfoType(
            base_data_type=DataType.A_UINT32,
            length_key_ref=OdxLinkRef.from_id(length_key_id),
        )
        odxlinks = OdxLinkDatabase()
        odxlinks.update({length_key_id: length_key})
        dct._resolve_odxlinks(odxlinks)

        # the length key has not been decoded
        self.assertRaises(OdxError, dct.decode_from_pdu,
                          DecodeState(coded_message=bytes([0x10, 0x12, 0x34, 0x56])))

        # in non-strict mode, nothing is decoded
        with patch("odxtools.exceptions.strict_mode", False):
            internal_value = dct.decode_from_pdu(
                DecodeState(coded_message=bytes([0x10, 0x12, 0x34, 0x56])))
        self.assertIsNone(internal_value)

    def test_encode_param_info_length_type_uint(self) -> None:
        length_key_id = OdxLinkId("param.length_key", doc_frags)
        length_key = LengthKeyParameter(
            odx_id=length_key_id,
            short_name="length_key",
            dop_ref=OdxLinkRef("DOP.uint8", doc_frags),
            byte_position=1,
        )
        dct = ParamLengthInfoType(
            base_data_type=DataType.A_UINT32,
            length_key_ref=OdxLinkRef.from_id(length_key_id),
        )
        odxlinks = OdxLinkDatabase()
        odxlinks.update({length_key_id: length_key})
        dct._resolve_odxlinks(odxlinks)
        state = EncodeState(coded_message=bytearray([0xcc]), cursor_byte_position=2)
        dct.encode_into_pdu(0x12345, state)
        self.assertEqual(state.coded_message.hex(), "cc00012345")
        self.assertEqual(state.length_keys.get("length_key"), 24)

    def test_encode_param_info_length_type_utf8_string(self) -> None:
        length_key_id = OdxLinkId("param.length_key", doc_frags)
        length_key = LengthKeyParameter(
            odx_id=length_key_id,
            short_name="length_key",
            dop_ref=OdxLinkRef("DOP.uint8", doc_frags),
            byte_position=0,
        )
        dct = ParamLengthInfoType(
            base_data_type=DataType.A_UTF8STRING,
            length_key_ref=OdxLinkRef.from_id(length_key_id),
        )
        odxlinks = OdxLinkDatabase()
        odxlinks.update({length_key_id: length_key})
        dct._resolve_odxlinks(odxlinks)

        # the implicit length key is the number of bits of the
        # encoded string, not 8 times the number of characters
        state = EncodeState()
        dct.encode_into_pdu("Müller", state)
        self.assertEqual(state.coded_message.hex(), "4dc3bc6c6c6572")
        self.assertEqual(state.length_keys.get("length_key"), 56)

        decode_state = DecodeState(
            coded_message=bytes(state.coded_message), length_keys=dict(state.length_keys))
        self.assertEqual(dct.decode_from_pdu(decode_state), "Müller")

    def test_encode_param_info_length_type_bcd(self) -> None:
        length_key_id = OdxLinkId("param.length_key", doc_frags)
        length_key = LengthKeyParameter(
            odx_id=length_key_id,
            short_name="length_key",
            dop_ref=OdxLinkRef("DOP.uint8", doc_frags),
            byte_position=0,
        )
        odxlinks = OdxLinkDatabase()
        odxlinks.update({length_key_id: length_key})

        # the implicit length key of BCD-encoded values depends on
        # the number of decimal digits, not on the binary bit length
        for encoding, value, expected in [
            (Encoding.BCD_P, 99, "99"),
            (Encoding.BCD_P, 100, "0100"),
            (Encoding.BCD_P, 255, "0255"),
            (Encoding.BCD_P, 12345, "012345"),
            (Encoding.BCD_UP, 9, "09"),
            (Encoding.BCD_UP, 10, "0100"),
            (Encoding.BCD_UP, 123, "010203"),
        ]:
            with self.subTest(encoding=encoding, value=value):
                dct = ParamLengthInfoType(
                    base_data_type=DataType.A_UINT32,
                    base_type_encoding=encoding,
                    length_key_ref=OdxLinkRef.from_id(length_key_id),
                )
                dct._resolve_odxlinks(odxlinks)

                state = EncodeState()
                dct.encode_into_pdu(value, state)
                self.assertEqual(state.coded_message.hex(), expected)
                self.assertEqual(state.length_keys.get("length_key"), 4 * len(expected))

                decode_state = DecodeState(
                    coded_message=bytes(state.coded_message), length_keys=dict(state.length_keys))
                self.assertEqual(dct.decode_from_pdu(decode_state), value)

    def test_end_to_end(self) -> None:
        # diag coded types
        diagcodedtypes = {
            "uint8":
                StandardLengthType(
                    base_data_type=DataType.A_UINT32,
                    bit_length=8,
                ),
            "length_key_id_to_lengthOfCertificateClient":
                ParamLengthInfoType(
                    base_data_type=DataType.A_UINT32,
                    length_key_ref=OdxLinkRef("param.dummy_length_key", doc_frags),
                ),
        }

        # computation methods
        compumethods = {
            "uint_passthrough":
                IdenticalCompuMethod(
                    category=CompuCategory.IDENTICAL,
                    internal_type=DataType.A_UINT32,
                    physical_type=DataType.A_UINT32),
            "multiply_with_8":
                LinearCompuMethod(
                    category=CompuCategory.LINEAR,
                    compu_internal_to_phys=CompuInternalToPhys(compu_scales=[
                        CompuScale(
                            compu_rational_coeffs=CompuRationalCoeffs(
                                value_type=DataType.A_INT32,
                                numerators=[0, 8],
                                denominators=[1],
                            ),
                            domain_type=DataType.A_INT32,
                            range_type=DataType.A_INT32),
                    ]),
                    internal_type=DataType.A_UINT32,
                    physical_type=DataType.A_UINT32,
                ),
        }

        # data object properties
        dops = {
            "uint8_times_8":
                DataObjectProperty(
                    odx_id=OdxLinkId("BV.dummy_DL.DOP.uint8_times_8", doc_frags),
                    short_name="uint8_times_8",
                    diag_coded_type=diagcodedtypes["uint8"],
                    physical_type=PhysicalType(base_data_type=DataType.A_UINT32),
                    compu_method=compumethods["multiply_with_8"],
                ),
            "certificateClient":
                DataObjectProperty(
                    odx_id=OdxLinkId("BV.dummy_DL.DOP.certificateClient", doc_frags),
                    short_name="certificateClient",
                    diag_coded_type=diagcodedtypes["length_key_id_to_lengthOfCertificateClient"],
                    physical_type=PhysicalType(base_data_type=DataType.A_UINT32),
                    compu_method=compumethods["uint_passthrough"],
                ),
        }

        # Request using LengthKeyParameter and ParamLengthInfoType
        request = Request(
            odx_id=OdxLinkId("BV.dummy_DL.RQ.sendCertificate", doc_frags),
            short_name="sendCertificate",
            parameters=NamedItemList([
                CodedConstParameter(
                    short_name="SID",
                    semantic="SERVICE-ID",
                    diag_coded_type=diagcodedtypes["uint8"],
                    byte_position=0,
                    coded_value_raw=str(uds.UDSSID.Authentication.value),
                ),
                LengthKeyParameter(
                    short_name="lengthOfCertificateClient",
                    description=Description.from_string("Length parameter for certificateClient."),
                    # LengthKeyParams have an ID to be referenced by a ParamLengthInfoType (which is a diag coded type)
                    odx_id=OdxLinkId("param.dummy_length_key", doc_frags),
                    byte_position=1,
                    # The DOP multiplies the coded value by 8, since the length key ref expects the number of bits.
                    dop_ref=OdxLinkRef.from_id(dops["uint8_times_8"].odx_id),
                ),
                ValueParameter(
                    short_name="certificateClient",
                    description=Description.from_string("The certificate to verify."),
                    byte_position=2,
                    # This DOP references the above parameter lengthOfCertificateClient for the bit length.
                    dop_ref=OdxLinkRef.from_id(dops["certificateClient"].odx_id),
                ),
            ]),
        )

        # Dummy diag layer to resolve references from request parameters to DOPs
        ecu_variant_raw = EcuVariantRaw(
            variant_type=DiagLayerType.BASE_VARIANT,
            odx_id=OdxLinkId("BV.dummy_DL", doc_frags),
            short_name="dummy_DL",
            diag_data_dictionary_spec=DiagDataDictionarySpec(
                data_object_props=NamedItemList(dops.values())),
            requests=NamedItemList([request]),
        )
        ecu_variant = EcuVariant(diag_layer_raw=ecu_variant_raw)
        odxlinks = OdxLinkDatabase()
        odxlinks.update(ecu_variant._build_odxlinks())
        db = Database()
        ecu_variant._resolve_odxlinks(odxlinks)
        ecu_variant._finalize_init(db, odxlinks)

        # Test decoding.
        coded_request = bytes([
            0x29,  # SID for Authentication
            0x03,  # Byte length of the certificate
            0x12,  # A very short
            0x34,  # certificate
            0x56,  # of three bytes
        ])

        self.assertEqual(
            request.decode(coded_request),
            {
                "SID": 0x29,
                "lengthOfCertificateClient": 24,
                "certificateClient": 0x123456
            },
        )

        # explicit defined length key
        encoded = request.encode(lengthOfCertificateClient=24, certificateClient=0x123456)
        self.assertEqual(encoded, coded_request)

        # Automatic bit length calculation
        encoded = request.encode(certificateClient=0x123456)
        self.assertEqual(encoded, coded_request)


class TestMinMaxLengthType(unittest.TestCase):

    def test_decode_min_max_length_type_bytes(self) -> None:
        dct = MinMaxLengthType(
            base_data_type=DataType.A_BYTEFIELD,
            min_length=1,
            max_length=4,
            termination=Termination.HEX_FF,
        )
        state = DecodeState(bytes([0x12, 0xFF, 0x34, 0x56, 0xFF]), cursor_byte_position=1)
        internal_value = dct.decode_from_pdu(state)
        self.assertEqual(internal_value, bytes([0xFF, 0x34, 0x56]))
        self.assertEqual(state.cursor_byte_position, 5)

    def test_decode_min_max_length_type_too_short_pdu(self) -> None:
        """If the PDU ends before min length is reached, an error must be raised."""
        dct = MinMaxLengthType(
            base_data_type=DataType.A_BYTEFIELD,
            min_length=2,
            max_length=4,
            termination=Termination.HEX_FF,
        )
        state = DecodeState(bytes([0x12, 0xFF]), cursor_byte_position=1)
        self.assertRaises(DecodeError, dct.decode_from_pdu, state)

    def test_decode_min_max_length_type_end_of_pdu(self) -> None:
        """If the PDU ends before max length is reached, the extracted value ends at the end of the PDU."""
        for termination in [Termination.END_OF_PDU, Termination.HEX_FF, Termination.ZERO]:
            dct = MinMaxLengthType(
                base_data_type=DataType.A_BYTEFIELD,
                min_length=2,
                max_length=5,
                termination=termination,
            )
            state = DecodeState(bytes([0x12, 0x34, 0x56, 0x78, 0x9A]), cursor_byte_position=1)
            internal_value = dct.decode_from_pdu(state)
            self.assertEqual(internal_value, bytes([0x34, 0x56, 0x78, 0x9A]))
            self.assertEqual(state.cursor_byte_position, 5)

    def test_decode_min_max_length_type_max_length(self) -> None:
        """If the max length is smaller than the end of PDU, the extracted value ends after max length."""
        for termination in [Termination.END_OF_PDU, Termination.HEX_FF, Termination.ZERO]:
            dct = MinMaxLengthType(
                base_data_type=DataType.A_BYTEFIELD,
                min_length=2,
                max_length=3,
                termination=termination,
            )
            state = DecodeState(bytes([0x12, 0x34, 0x56, 0x78, 0x9A]), cursor_byte_position=1)
            internal_value = dct.decode_from_pdu(state)
            self.assertEqual(internal_value, bytes([0x34, 0x56, 0x78]))
            self.assertEqual(state.cursor_byte_position, 4)

    def test_encode_min_max_length_type_hex_ff(self) -> None:
        dct = MinMaxLengthType(
            base_data_type=DataType.A_BYTEFIELD,
            min_length=1,
            max_length=4,
            termination=Termination.HEX_FF,
        )
        state = EncodeState(is_end_of_pdu=False)
        dct.encode_into_pdu(bytes([0x34, 0x56]), state)
        self.assertEqual(state.coded_message, bytes([0x34, 0x56, 0xFF]))

    def test_encode_min_max_length_type_zero(self) -> None:
        dct = MinMaxLengthType(
            base_data_type=DataType.A_UTF8STRING,
            min_length=2,
            max_length=4,
            termination=Termination.ZERO,
        )
        state = EncodeState(is_end_of_pdu=False)
        dct.encode_into_pdu("Hi", state)
        self.assertEqual(state.coded_message, bytes([0x48, 0x69, 0x0]))

    def test_encode_min_max_length_type_end_of_pdu(self) -> None:
        """If the parameter is at the end of the PDU, no termination char is added."""
        for termination in [Termination.END_OF_PDU, Termination.HEX_FF, Termination.ZERO]:
            dct = MinMaxLengthType(
                base_data_type=DataType.A_BYTEFIELD,
                min_length=2,
                max_length=5,
                termination=termination,
            )
            state = EncodeState(coded_message=bytearray(), is_end_of_pdu=True)
            dct.encode_into_pdu(bytes([0x34, 0x56, 0x78, 0x9A]), state)
            self.assertEqual(state.coded_message.hex(), "3456789a")

            if termination == Termination.END_OF_PDU:
                state = EncodeState(coded_message=bytearray(), is_end_of_pdu=False)
                self.assertRaises(OdxError, dct.encode_into_pdu, bytes([0x34, 0x56, 0x78, 0x9A]),
                                  state)
            else:
                state = EncodeState(coded_message=bytearray(), is_end_of_pdu=False)
                dct.encode_into_pdu(bytes([0x34, 0x56, 0x78, 0x9A]), state)
                self.assertTrue(state.coded_message.hex().startswith("3456789a"))

    def test_encode_min_max_length_type_min_length(self) -> None:
        """If the internal value is smaller than min length, an EncodeError must be raised."""
        for termination in [Termination.END_OF_PDU, Termination.HEX_FF, Termination.ZERO]:
            dct = MinMaxLengthType(
                base_data_type=DataType.A_BYTEFIELD,
                min_length=2,
                max_length=3,
                termination=termination,
            )
            state = EncodeState(is_end_of_pdu=True)
            dct.encode_into_pdu(bytes([0x34, 0x56]), state)
            self.assertTrue(state.coded_message.hex().startswith("3456"))
            self.assertRaises(
                EncodeError,
                dct.encode_into_pdu,
                bytes([0x34]),
                state,
            )

    def test_encode_min_max_length_type_max_length(self) -> None:
        """If the internal value is larger than max length, an EncodeError must be raised."""
        for termination in [Termination.END_OF_PDU, Termination.HEX_FF, Termination.ZERO]:
            dct = MinMaxLengthType(
                base_data_type=DataType.A_BYTEFIELD,
                min_length=2,
                max_length=3,
                termination=termination,
            )
            state = EncodeState(is_end_of_pdu=True)
            dct.encode_into_pdu(bytes([0x34, 0x56, 0x78]), state)
            self.assertEqual(state.coded_message, bytes([0x34, 0x56, 0x78]))
            self.assertRaises(
                EncodeError,
                dct.encode_into_pdu,
                bytes([0x34, 0x56, 0x78, 0x9A]),
                state,
            )

    def test_encode_min_max_length_type_contains_termination(self) -> None:
        """Values which would be cut off by the receiver cannot be encoded."""
        invalid_values: list[tuple[DataType, Termination, str | bytes]] = [
            (DataType.A_BYTEFIELD, Termination.HEX_FF, bytes([0x12, 0xFF, 0x34])),
            (DataType.A_BYTEFIELD, Termination.HEX_FF, bytes([0x12, 0x34, 0xFF])),
            (DataType.A_BYTEFIELD, Termination.ZERO, bytes([0x12, 0x00, 0x34])),
            (DataType.A_ASCIISTRING, Termination.HEX_FF, "A\xffB"),
            (DataType.A_UTF8STRING, Termination.ZERO, "A\0B"),
            (DataType.A_UNICODE2STRING, Termination.ZERO, "A\0B"),
            (DataType.A_UNICODE2STRING, Termination.HEX_FF, "A\uffffB"),
        ]
        for base_data_type, termination, value in invalid_values:
            for is_end_of_pdu in (False, True):
                with self.subTest(
                        base_data_type=base_data_type,
                        termination=termination,
                        value=value,
                        is_end_of_pdu=is_end_of_pdu):
                    dct = MinMaxLengthType(
                        base_data_type=base_data_type,
                        min_length=0,
                        termination=termination,
                    )
                    with self.assertRaises(EncodeError):
                        dct.encode_into_pdu(value, EncodeState(is_end_of_pdu=is_end_of_pdu))

        # in non-strict mode, there is a warning but the value is
        # encoded regardless
        dct = MinMaxLengthType(
            base_data_type=DataType.A_BYTEFIELD,
            min_length=0,
            termination=Termination.HEX_FF,
        )
        state = EncodeState(is_end_of_pdu=False)
        with patch("odxtools.exceptions.strict_mode", False):
            with self.assertLogs("odxtools", "WARNING"):
                dct.encode_into_pdu(bytes([0x12, 0xFF, 0x34]), state)
        self.assertEqual(state.coded_message.hex(), "12ff34ff")

    def test_encode_min_max_length_type_termination_without_effect(self) -> None:
        """Values may contain the termination where the receiver does not look for it."""
        valid_values: list[tuple[str, DataType, Termination, int, str | bytes]] = [
            ("minimum length", DataType.A_BYTEFIELD, Termination.HEX_FF, 2, b"\xff\xff\x34"),
            ("minimum length", DataType.A_UTF8STRING, Termination.ZERO, 1, "\0A"),
            ("alignment", DataType.A_UNICODE2STRING, Termination.ZERO, 0, "\u0100\u0041"),
            ("single byte", DataType.A_UNICODE2STRING, Termination.HEX_FF, 0, "\u12ff\u3456"),
            ("end of PDU", DataType.A_BYTEFIELD, Termination.END_OF_PDU, 0, b"\x00\xff\x34"),
        ]
        for reason, base_data_type, termination, min_length, value in valid_values:
            with self.subTest(reason=reason, base_data_type=base_data_type):
                dct = MinMaxLengthType(
                    base_data_type=base_data_type,
                    min_length=min_length,
                    termination=termination,
                )
                encode_state = EncodeState(is_end_of_pdu=(termination == Termination.END_OF_PDU))
                dct.encode_into_pdu(value, encode_state)
                decode_state = DecodeState(bytes(encode_state.coded_message))
                self.assertEqual(dct.decode_from_pdu(decode_state), value)

    def test_end_to_end(self) -> None:
        # diag coded types
        diagcodedtypes = {
            "uint8":
                StandardLengthType(
                    base_data_type=DataType.A_UINT32,
                    bit_length=8,
                ),
            "certificateClient":
                MinMaxLengthType(
                    base_data_type=DataType.A_BYTEFIELD,
                    min_length=2,
                    max_length=10,
                    termination=Termination.ZERO,
                ),
        }

        # computation methods
        compumethods = {
            "uint_passthrough":
                IdenticalCompuMethod(
                    category=CompuCategory.IDENTICAL,
                    internal_type=DataType.A_UINT32,
                    physical_type=DataType.A_UINT32),
            "bytes_passthrough":
                IdenticalCompuMethod(
                    category=CompuCategory.IDENTICAL,
                    internal_type=DataType.A_BYTEFIELD,
                    physical_type=DataType.A_BYTEFIELD),
        }

        # data object properties
        dops = {
            "certificateClient":
                DataObjectProperty(
                    odx_id=OdxLinkId("BV.dummy_DL.DOP.certificateClient", doc_frags),
                    short_name="certificateClient",
                    diag_coded_type=diagcodedtypes["certificateClient"],
                    physical_type=PhysicalType(base_data_type=DataType.A_BYTEFIELD),
                    compu_method=compumethods["bytes_passthrough"],
                ),
        }

        # Request
        request = Request(
            odx_id=OdxLinkId("BV.dummy_DL.RQ.sendCertificate", doc_frags),
            short_name="sendCertificate",
            parameters=NamedItemList([
                CodedConstParameter(
                    short_name="SID",
                    semantic="SERVICE-ID",
                    diag_coded_type=diagcodedtypes["uint8"],
                    byte_position=0,
                    coded_value_raw=str(uds.UDSSID.Authentication.value),
                ),
                ValueParameter(
                    short_name="certificateClient",
                    description=Description.from_string("The certificate to verify."),
                    byte_position=1,
                    # This DOP references the above parameter lengthOfCertificateClient for the bit length.
                    dop_ref=OdxLinkRef.from_id(dops["certificateClient"].odx_id),
                ),
                CodedConstParameter(
                    short_name="dummy",
                    diag_coded_type=diagcodedtypes["uint8"],
                    coded_value_raw=str(0x99),
                ),
            ]),
        )

        # Dummy diag layer to resolve references from request parameters to DOPs
        ecu_variant_raw = EcuVariantRaw(
            variant_type=DiagLayerType.BASE_VARIANT,
            odx_id=OdxLinkId("BV.dummy_DL", doc_frags),
            short_name="dummy_DL",
            diag_data_dictionary_spec=DiagDataDictionarySpec(
                data_object_props=NamedItemList(dops.values())),
            requests=NamedItemList([request]),
        )
        ecu_variant = EcuVariant(diag_layer_raw=ecu_variant_raw)
        odxlinks = OdxLinkDatabase()
        odxlinks.update(ecu_variant._build_odxlinks())
        db = Database()
        ecu_variant._resolve_odxlinks(odxlinks)
        ecu_variant._finalize_init(db, odxlinks)

        # Test decoding.
        coded_request = bytes([
            0x29,  # SID for Authentication
            0x12,  # A very short
            0x34,  # certificate
            0x56,  # of three bytes
            0x00,  # end of min-max length
            0x99,
        ])
        self.assertEqual(
            request.decode(coded_request),
            {
                "SID": 0x29,
                "certificateClient": bytes([0x12, 0x34, 0x56]),
                "dummy": 0x99
            },
        )

        # Test encoding.
        self.assertEqual(
            request.encode(certificateClient=0x123456.to_bytes(3, "big")), coded_request)

    def test_read_odx(self) -> None:
        expected = MinMaxLengthType(
            base_data_type=DataType.A_ASCIISTRING,
            base_type_encoding=Encoding.ISO_8859_1,
            min_length=8,
            max_length=16,
            termination=Termination.ZERO,
        )

        # diag-coded-type requires xsi namespace
        diagcodedtype_odx = f"""
        <ODX xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
            <DIAG-CODED-TYPE BASE-TYPE-ENCODING="{expected.base_type_encoding and expected.base_type_encoding.value}" BASE-DATA-TYPE="{expected.base_data_type.value}" TERMINATION="{expected.termination.value}" xsi:type="MIN-MAX-LENGTH-TYPE">
                <MIN-LENGTH>{expected.min_length}</MIN-LENGTH>
                <MAX-LENGTH>{expected.max_length}</MAX-LENGTH>
            </DIAG-CODED-TYPE>
        </ODX>
        """

        odx_element = ElementTree.fromstring(diagcodedtype_odx)
        diag_coded_type_element = odxrequire(odx_element.find("DIAG-CODED-TYPE"))

        actual = create_any_diag_coded_type_from_et(diag_coded_type_element,
                                                    OdxDocContext(Version("2.2.0"), doc_frags))

        self.assertIsInstance(actual, MinMaxLengthType)
        assert isinstance(actual, MinMaxLengthType)
        assert isinstance(expected, MinMaxLengthType)
        self.assertEqual(actual.base_data_type, expected.base_data_type)
        self.assertEqual(actual.base_type_encoding, expected.base_type_encoding)
        self.assertEqual(actual.min_length, expected.min_length)
        self.assertEqual(actual.max_length, expected.max_length)
        self.assertEqual(actual.termination, expected.termination)
        self.assertEqual(actual.is_highlow_byte_order, expected.is_highlow_byte_order)


if __name__ == "__main__":
    unittest.main()
