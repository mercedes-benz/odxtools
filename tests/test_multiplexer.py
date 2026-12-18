# SPDX-License-Identifier: MIT
import unittest
from typing import Any

from odxtools.compumethods.intervaltype import IntervalType
from odxtools.compumethods.limit import Limit
from odxtools.decodestate import DecodeState
from odxtools.encodestate import EncodeState
from odxtools.exceptions import odxrequire
from odxtools.loadfile import load_pdx_file
from odxtools.multiplexer import Multiplexer
from odxtools.multiplexercase import MultiplexerCase
from odxtools.multiplexerdefaultcase import MultiplexerDefaultCase
from odxtools.multiplexerswitchkey import MultiplexerSwitchKey
from odxtools.nameditemlist import NamedItemList
from odxtools.odxlink import OdxLinkId, OdxLinkRef
from odxtools.odxtypes import ParameterValue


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


if __name__ == "__main__":
    unittest.main()
