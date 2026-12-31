# SPDX-License-Identifier: MIT
from unittest.mock import Mock

import can
import pytest

from odxtools.isotp_state_machine import IsoTpActiveDecoder


@pytest.mark.parametrize("consecutive_frames", [254, 255, 256, 510, 511, 585])
@pytest.mark.parametrize("padding_size", [0, 8])
def test_flow_control_block_boundaries(consecutive_frames: int, padding_size: int) -> None:
    # A full first frame carries six bytes; each consecutive frame carries seven.
    payload_length = min(4095, 6 + 7 * consecutive_frames)
    payload = bytes(i % 256 for i in range(payload_length))
    bus = Mock(spec=can.BusABC)
    decoder = IsoTpActiveDecoder(bus, [0x123], [0x456], padding_size=padding_size)
    first = (0x1000 | len(payload)).to_bytes(2, "big") + payload[:6]
    assert list(decoder.decode_rx_frame(0x123, first)) == []
    assert bus.send.call_count == 1
    flow_control_at = [0]
    result: list[tuple[int, bytes]] = []
    for index, offset in enumerate(range(6, len(payload), 7), start=1):
        frame = bytes([0x20 | (index % 16)]) + payload[offset:offset + 7]
        previous_count = bus.send.call_count
        result.extend(decoder.decode_rx_frame(0x123, frame.ljust(8, b"\xaa")))
        if bus.send.call_count != previous_count:
            flow_control_at.append(index)

    # The sender waits after each advertised 255-CF block, unless already finished.
    assert flow_control_at == [0, *range(255, consecutive_frames, 255)]
    assert result == [(0x123, payload)]
    for call in bus.send.call_args_list:
        message = call.args[0]
        assert message.arbitration_id == 0x456
        assert not message.is_extended_id
        assert message.data == bytearray(b"\x30\xff\x00".ljust(padding_size, b"\xaa"))


def test_single_frame_needs_no_flow_control() -> None:
    bus = Mock(spec=can.BusABC)
    decoder = IsoTpActiveDecoder(bus, [0x123], [0x456])
    assert list(decoder.decode_rx_frame(0x123, b"\x03abc")) == [(0x123, b"abc")]
    bus.send.assert_not_called()


def test_sequence_error_at_block_boundary_does_not_send_flow_control() -> None:
    payload = bytes(i % 256 for i in range(6 + 7 * 260))
    bus = Mock(spec=can.BusABC)
    decoder = IsoTpActiveDecoder(bus, [0x123], [0x456])
    first = (0x1000 | len(payload)).to_bytes(2, "big") + payload[:6]
    assert list(decoder.decode_rx_frame(0x123, first)) == []
    assert bus.send.call_count == 1

    # Receive 254 valid consecutive frames, right before the 255-frame block boundary.
    for index in range(1, 255):
        offset = 6 + (index - 1) * 7
        frame = bytes([0x20 | (index % 16)]) + payload[offset:offset + 7]
        assert list(decoder.decode_rx_frame(0x123, frame)) == []
    assert bus.send.call_count == 1

    # Frame 255 arrives with the wrong sequence number: abort without sending Continue To Send.
    wrong_sn = (255 + 1) % 16
    assert list(decoder.decode_rx_frame(0x123, bytes([0x20 | wrong_sn]) + b"1234567")) == []
    assert bus.send.call_count == 1
    assert decoder.telegram_data(0) is None


def test_completed_or_interrupted_transfer_resets_active_flow_control_state() -> None:
    bus = Mock(spec=can.BusABC)
    decoder = IsoTpActiveDecoder(bus, [0x123], [0x456])

    # Complete a short transfer and verify a trailing CF is rejected cleanly.
    assert list(decoder.decode_rx_frame(0x123, b"\x10\x08abcdef")) == []
    assert bus.send.call_count == 1
    assert list(decoder.decode_rx_frame(0x123,
                                        b"\x21gh\xaa\xaa\xaa\xaa\xaa")) == [(0x123, b"abcdefgh")]
    assert list(decoder.decode_rx_frame(0x123, b"\x22ijklmnop")) == []
    assert bus.send.call_count == 1

    # Start another segmented transfer, interrupt it with a single frame, then verify
    # a subsequent 256-CF transfer still sends Continue To Send at frame 255.
    assert list(decoder.decode_rx_frame(0x123, b"\x10\x14abcdef")) == []
    assert bus.send.call_count == 2
    assert list(decoder.decode_rx_frame(0x123, b"\x21ghijklm")) == []
    assert list(decoder.decode_rx_frame(0x123, b"\x02ok")) == [(0x123, b"ok")]
    assert decoder.telegram_data(0) is None
    assert bus.send.call_count == 2

    payload = bytes(i % 256 for i in range(6 + 7 * 256))
    first = (0x1000 | len(payload)).to_bytes(2, "big") + payload[:6]
    assert list(decoder.decode_rx_frame(0x123, first)) == []
    assert bus.send.call_count == 3
    flow_control_at: list[int] = []
    result: list[tuple[int, bytes]] = []
    for index, offset in enumerate(range(6, len(payload), 7), start=1):
        frame = bytes([0x20 | (index % 16)]) + payload[offset:offset + 7]
        before = bus.send.call_count
        result.extend(decoder.decode_rx_frame(0x123, frame.ljust(8, b"\xaa")))
        if bus.send.call_count != before:
            flow_control_at.append(index)
    assert flow_control_at == [255]
    assert result == [(0x123, payload)]


@pytest.mark.parametrize("padding_size", [0, 8])
def test_extended_addressing_flow_control(padding_size: int) -> None:
    payload = bytes(i % 256 for i in range(5 + 6 * 256))
    bus = Mock(spec=can.BusABC)
    decoder = IsoTpActiveDecoder(
        bus, [0x612], [0x6F1], padding_size=padding_size, rx_ext_addrs=[0xF1], tx_ext_addrs=[0x12])
    first = b"\xf1" + (0x1000 | len(payload)).to_bytes(2, "big") + payload[:5]
    result = list(decoder.decode_rx_frame(0x612, first))
    for index, offset in enumerate(range(5, len(payload), 6), start=1):
        frame = bytes([0xF1, 0x20 | (index % 16)]) + payload[offset:offset + 6]
        result.extend(decoder.decode_rx_frame(0x612, frame))
    assert result == [(0x612, payload)]

    # one flow control frame after the first frame and one after 255 consecutive frames
    assert bus.send.call_count == 2
    for call in bus.send.call_args_list:
        message = call.args[0]
        assert message.arbitration_id == 0x6F1
        assert message.data == bytearray(b"\x12\x30\xff\x00".ljust(padding_size, b"\xaa"))
