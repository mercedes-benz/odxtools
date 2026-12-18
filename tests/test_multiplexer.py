# SPDX-License-Identifier: MIT
import unittest
from typing import Any

from odxtools.compumethods.compucategory import CompuCategory
from odxtools.compumethods.identicalcompumethod import IdenticalCompuMethod
from odxtools.compumethods.intervaltype import IntervalType
from odxtools.compumethods.limit import Limit
from odxtools.dataobjectproperty import DataObjectProperty
from odxtools.decodestate import DecodeState
from odxtools.encodestate import EncodeState
from odxtools.exceptions import EncodeError, odxrequire
from odxtools.loadfile import load_pdx_file
from odxtools.multiplexer import Multiplexer
from odxtools.multiplexercase import MultiplexerCase
from odxtools.multiplexerdefaultcase import MultiplexerDefaultCase
from odxtools.multiplexerswitchkey import MultiplexerSwitchKey
from odxtools.nameditemlist import NamedItemList
from odxtools.odxlink import OdxLinkId, OdxLinkRef
from odxtools.odxtypes import DataType, ParameterValue
from odxtools.physicaltype import PhysicalType
from odxtools.standardlengthtype import StandardLengthType


class TestMultiplexerLimits(unittest.TestCase):

    def setUp(self) -> None:
        # keep a reference: the database only holds weak references to its objects
        self.db = db = load_pdx_file("./examples/somersault.pdx")
        dds = odxrequire(
            db.diag_layers.somersault_base_variant.diag_layer_raw.diag_data_dictionary_spec)
        # an 8 bit unsigned integer
        key_dop = dds.data_object_props.num_flips
        doc_frags = key_dop.odx_id.doc_fragments

        dds.muxs.append(
            Multiplexer(
                odx_id=OdxLinkId("somersault.MUX.limits_mux", doc_frags),
                short_name="limits_mux",
                byte_position=1,
                switch_key=MultiplexerSwitchKey(
                    byte_position=0, bit_position=None, dop_ref=OdxLinkRef.from_id(key_dop.odx_id)),
                default_case=MultiplexerDefaultCase(short_name="other"),
                cases=NamedItemList([
                    # [0, 10)
                    MultiplexerCase(
                        short_name="low",
                        lower_limit=Limit(value_raw="0", interval_type=IntervalType.CLOSED),
                        upper_limit=Limit(value_raw="10", interval_type=IntervalType.OPEN)),
                    # [10, 20]
                    MultiplexerCase(
                        short_name="mid",
                        lower_limit=Limit(value_raw="10"),
                        upper_limit=Limit(value_raw="20")),
                    # (100, infinity)
                    MultiplexerCase(
                        short_name="high",
                        lower_limit=Limit(value_raw="100", interval_type=IntervalType.OPEN),
                        upper_limit=Limit(value_raw=None, interval_type=IntervalType.INFINITE)),
                ])))
        db.refresh()
        self.mux = dds.muxs.limits_mux

    def _decode(self, key: int) -> ParameterValue:
        return self.mux.decode_from_pdu(DecodeState(coded_message=bytes([key, 0])))

    def _encode(self, value: ParameterValue) -> bytes:
        encode_state = EncodeState()
        self.mux.encode_into_pdu(value, encode_state)
        return bytes(encode_state.coded_message)

    def test_decode_respects_interval_types(self) -> None:
        self.assertEqual(self._decode(9), ("low", {}))
        # the upper limit of "low" is open, so 10 selects "mid"
        self.assertEqual(self._decode(10), ("mid", {}))
        self.assertEqual(self._decode(20), ("mid", {}))
        # the lower limit of "high" is open
        self.assertEqual(self._decode(100), ("other", {}))
        # the upper limit of "high" is infinite
        self.assertEqual(self._decode(101), ("high", {}))
        self.assertEqual(self._decode(255), ("high", {}))

    def test_encode_respects_interval_types(self) -> None:
        # key values
        self.assertEqual(self._encode((10, {})), bytes([10]))
        self.assertEqual(self._encode((200, {})), bytes([200]))
        self.assertEqual(self._encode((100, {})), bytes([100]))
        # case names: the key must select the named case
        self.assertEqual(self._encode(("low", {})), bytes([0]))
        self.assertEqual(self._encode(("mid", {})), bytes([10]))
        self.assertEqual(self._encode(("high", {})), bytes([101]))
        self.assertEqual(self._decode(101), ("high", {}))

    def test_encode_default_case(self) -> None:
        # the key of the default case must not be selected by a regular case
        values: list[Any] = [("other", {}), (None, {})]
        for value in values:
            self.assertEqual(self._decode(self._encode(value)[0]), ("other", {}))


class TestMultiplexerDefaultCaseKey(unittest.TestCase):

    def _encode_default_case(self, cases: list[tuple[str | None, IntervalType, str | None,
                                                     IntervalType]], data_type: DataType) -> bytes:
        """Encode the default case of a multiplexer with an 8 bit switch key

        Each case is specified as (lower, lower_type, upper, upper_type).
        """
        self.db = db = load_pdx_file("./examples/somersault.pdx")
        dds = odxrequire(
            db.diag_layers.somersault_base_variant.diag_layer_raw.diag_data_dictionary_spec)
        doc_frags = dds.data_object_props.num_flips.odx_id.doc_fragments
        key_dop = DataObjectProperty(
            odx_id=OdxLinkId("somersault.DOP.default_key", doc_frags),
            short_name="default_key",
            diag_coded_type=StandardLengthType(base_data_type=data_type, bit_length=8),
            physical_type=PhysicalType(base_data_type=data_type),
            compu_method=IdenticalCompuMethod(
                category=CompuCategory.IDENTICAL, internal_type=data_type, physical_type=data_type))
        dds.data_object_props.append(key_dop)
        dds.muxs.append(
            Multiplexer(
                odx_id=OdxLinkId("somersault.MUX.default_key_mux", doc_frags),
                short_name="default_key_mux",
                byte_position=1,
                switch_key=MultiplexerSwitchKey(
                    byte_position=0, bit_position=None, dop_ref=OdxLinkRef.from_id(key_dop.odx_id)),
                default_case=MultiplexerDefaultCase(short_name="other"),
                cases=NamedItemList([
                    MultiplexerCase(
                        short_name=f"case_{i}",
                        lower_limit=Limit(value_raw=lower, interval_type=lower_type),
                        upper_limit=Limit(value_raw=upper, interval_type=upper_type))
                    for i, (lower, lower_type, upper, upper_type) in enumerate(cases)
                ])))
        db.refresh()
        mux = dds.muxs.default_key_mux

        encode_state = EncodeState()
        mux.encode_into_pdu(("other", {}), encode_state)
        coded_message = bytes(encode_state.coded_message)
        # the encoded key must not select a regular case
        self.assertEqual(
            mux.decode_from_pdu(DecodeState(coded_message=coded_message + b"\0")), ("other", {}))
        return coded_message

    def test_zero_is_free(self) -> None:
        coded_message = self._encode_default_case([
            ("1", IntervalType.CLOSED, "10", IntervalType.CLOSED)
        ], DataType.A_UINT32)
        self.assertEqual(coded_message, bytes([0]))

    def test_all_keys_covered(self) -> None:
        with self.assertRaises(EncodeError):
            self._encode_default_case([("0", IntervalType.CLOSED, "255", IntervalType.CLOSED)],
                                      DataType.A_UINT32)

    def test_case_at_maximum_key(self) -> None:
        # 256 cannot be encoded using 8 bits, but 11..254 are free
        coded_message = self._encode_default_case([
            ("255", IntervalType.CLOSED, "255", IntervalType.CLOSED),
            ("0", IntervalType.CLOSED, "10", IntervalType.CLOSED),
        ], DataType.A_UINT32)
        self.assertEqual(coded_message, bytes([11]))

    def test_only_open_boundary_is_free(self) -> None:
        # [0, 10) and (10, infinity)
        coded_message = self._encode_default_case([
            ("0", IntervalType.CLOSED, "10", IntervalType.OPEN),
            ("10", IntervalType.OPEN, None, IntervalType.INFINITE),
        ], DataType.A_UINT32)
        self.assertEqual(coded_message, bytes([10]))

    def test_only_negative_keys_are_free(self) -> None:
        # 8 bit signed key: 0..127 are covered, -1 is encoded as 0xff
        coded_message = self._encode_default_case([
            ("0", IntervalType.CLOSED, "127", IntervalType.CLOSED)
        ], DataType.A_INT32)
        self.assertEqual(coded_message, bytes([0xff]))


if __name__ == "__main__":
    unittest.main()
