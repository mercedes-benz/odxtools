# SPDX-License-Identifier: MIT
import asyncio
from io import StringIO
from unittest.mock import patch

import pytest

from odxtools.isotp_state_machine import IsoTpStateMachine


@pytest.mark.parametrize("payload_length", [1, 7, 8, 10, 14, 18, 22, 30, 46, 62])
def test_single_frame_lengths(payload_length: int) -> None:
    payload = bytes(range(payload_length))
    if payload_length <= 7:
        frame = bytes([payload_length]) + payload
        frame_length = 8
    else:
        frame = bytes([0, payload_length]) + payload
        frame_length = next(n for n in [12, 16, 20, 24, 32, 48, 64] if n >= len(frame))
    frame = frame.ljust(frame_length, b"\xcc")
    decoder = IsoTpStateMachine(0x123)

    with patch.object(decoder, "on_single_frame") as single, patch.object(
            decoder, "on_telegram_complete") as complete:
        assert list(decoder.decode_rx_frame(0x123, frame)) == [(0x123, payload)]
        single.assert_called_once_with(0, payload)
        complete.assert_called_once_with(0, payload)


@pytest.mark.parametrize("frame_length", [8, 12, 16, 20, 24, 32, 48, 64])
@pytest.mark.parametrize("payload_length", [125, 4095, 4096, 65536])
def test_segmented_frame_lengths(frame_length: int, payload_length: int) -> None:
    payload = bytes(i % 256 for i in range(payload_length))
    if payload_length <= 4095:
        header = (0x1000 | payload_length).to_bytes(2, "big")
    else:
        header = b"\x10\x00" + payload_length.to_bytes(4, "big")
    first_payload_length = frame_length - len(header)
    first = header + payload[:first_payload_length]
    decoder = IsoTpStateMachine([0x123, 0x456])

    with patch.object(decoder, "on_first_frame") as on_first, patch.object(
            decoder, "on_telegram_complete") as complete, patch.object(
                decoder, "on_sequence_error") as sequence_error:
        assert list(decoder.decode_rx_frame(0x456, first)) == []
        assert decoder.telegram_data(1) == bytearray(payload[:first_payload_length])
        on_first.assert_called_once_with(1, first)
        result: list[tuple[int, bytes]] = []
        for index, offset in enumerate(range(first_payload_length, len(payload), frame_length - 1)):
            frame = bytes([0x20 | ((index + 1) % 16)]) + payload[offset:offset + frame_length - 1]
            result.extend(decoder.decode_rx_frame(0x456, frame.ljust(frame_length, b"\xcc")))
        assert result == [(0x456, payload)]
        complete.assert_called_once_with(1, payload)
        sequence_error.assert_not_called()
        assert decoder.telegram_data(0) is None
        assert decoder.telegram_data(1) is None


@pytest.mark.parametrize("format_name", ["normal", "log"])
def test_read_can_fd_single_frame(format_name: str) -> None:
    payload = bytes(range(62))
    frame = bytes([0, len(payload)]) + payload
    if format_name == "normal":
        line = "can0  123  [64] " + " ".join(f"{value:02X}" for value in frame)
    else:
        line = "(123.456) can0 123##1" + frame.hex()
    decoder = IsoTpStateMachine(0x123)

    async def read() -> list[tuple[int, bytes]]:
        return [telegram async for telegram in decoder.read_telegrams(StringIO(line + "\n"))]

    assert asyncio.run(read()) == [(0x123, payload)]


@pytest.mark.parametrize("payload_length", [1, 7])
@pytest.mark.parametrize("frame_length", [12, 64])
def test_short_payload_in_can_fd_single_frame(payload_length: int, frame_length: int) -> None:
    payload = bytes(range(payload_length))
    frame = (bytes([0, payload_length]) + payload).ljust(frame_length, b"\xcc")
    assert list(IsoTpStateMachine(0x123).decode_rx_frame(0x123, frame)) == [(0x123, payload)]


def test_classic_zero_length_single_frame_is_unchanged() -> None:
    frame = b"\x00\x03abc\xcc\xcc\xcc"
    assert list(IsoTpStateMachine(0x123).decode_rx_frame(0x123, frame)) == [(0x123, b"")]


@pytest.mark.parametrize("length", [0, 11])
def test_invalid_can_fd_single_frame_length(length: int) -> None:
    frame = bytes([0, length]) + b"\xcc" * 10
    decoder = IsoTpStateMachine(0x123)
    with patch.object(decoder, "on_protocol_error") as error:
        assert list(decoder.decode_rx_frame(0x123, frame)) == []
        error.assert_called_once_with(0, "Invalid ISO-TP single frame escape length")


@pytest.mark.parametrize("frame", [
    b"\x10",
    b"\x10\x07abcdef",
    b"\x10\x0aabcdefghij",
    b"\x10\x00\x00\x01\x00",
    b"\x10\x00\x00\x01\x00\x00\x00",
    b"\x10\x00\x00\x00\x00\x00\x00\x00",
    b"\x10\x00\x00\x00\x0f\xff\x00\x00",
])
def test_invalid_first_frame_does_not_start_reassembly(frame: bytes) -> None:
    decoder = IsoTpStateMachine(0x123)
    with patch.object(decoder,
                      "on_protocol_error") as error, patch.object(decoder,
                                                                  "on_first_frame") as first:
        assert list(decoder.decode_rx_frame(0x123, frame)) == []
        error.assert_called_once()
        first.assert_not_called()
    assert decoder.telegram_data(0) is None


@pytest.mark.parametrize("with_first_frame", [False, True])
def test_sequence_errors_call_both_callbacks(with_first_frame: bool) -> None:
    decoder = IsoTpStateMachine(0x123)
    if with_first_frame:
        assert list(decoder.decode_rx_frame(0x123, b"\x10\x08abcdef")) == []
    with patch.object(decoder, "on_protocol_error") as protocol_error, patch.object(
            decoder, "on_sequence_error") as sequence_error:
        assert list(decoder.decode_rx_frame(0x123, b"\x22gh")) == []
        sequence_error.assert_called_once_with(0, 1, 2)
        protocol_error.assert_called_once()
    assert decoder.telegram_data(0) is None


def test_completed_segmented_telegram_clears_state_and_rejects_trailing_cf() -> None:
    decoder = IsoTpStateMachine(0x123)
    assert list(decoder.decode_rx_frame(0x123, b"\x10\x08abcdef")) == []
    assert list(decoder.decode_rx_frame(0x123, b"\x21gh\xcc\xcc\xcc\xcc\xcc\xcc")) == [
        (0x123, b"abcdefgh")
    ]
    assert decoder.telegram_data(0) is None

    with patch.object(decoder, "on_protocol_error") as protocol_error, patch.object(
            decoder, "on_sequence_error") as sequence_error, patch.object(
                decoder, "on_consecutive_frame") as consecutive, patch.object(
                    decoder, "on_telegram_complete") as complete:
        assert list(decoder.decode_rx_frame(0x123, b"\x22ijklmnop")) == []
        sequence_error.assert_called_once_with(0, 1, 2)
        protocol_error.assert_called_once_with(0, "Consecutive frame received before first frame")
        consecutive.assert_not_called()
        complete.assert_not_called()

    # A subsequent segmented telegram on the same CAN ID decodes normally.
    assert list(decoder.decode_rx_frame(0x123, b"\x10\x08123456")) == []
    assert list(decoder.decode_rx_frame(0x123, b"\x2178\xcc\xcc\xcc\xcc\xcc\xcc")) == [
        (0x123, b"12345678")
    ]


def test_single_frame_aborts_in_progress_reassembly() -> None:
    decoder = IsoTpStateMachine(0x123)
    assert list(decoder.decode_rx_frame(0x123, b"\x10\x0dabcdef")) == []
    assert decoder.telegram_data(0) == bytearray(b"abcdef")

    # An invalid single frame is ignored without aborting the active transfer.
    with patch.object(decoder, "on_protocol_error") as protocol_error:
        assert list(decoder.decode_rx_frame(0x123, b"\x081234567")) == []
        protocol_error.assert_called_once_with(0, "Invalid ISO-TP single frame length")
    assert decoder.telegram_data(0) == bytearray(b"abcdef")

    # A valid single frame terminates the active segmented reception.
    assert list(decoder.decode_rx_frame(0x123, b"\x02xy\xcc\xcc\xcc\xcc\xcc")) == [(0x123, b"xy")]
    assert decoder.telegram_data(0) is None

    with patch.object(decoder, "on_protocol_error") as protocol_error:
        assert list(decoder.decode_rx_frame(0x123, b"\x21ghijklm")) == []
        protocol_error.assert_called_once_with(0, "Consecutive frame received before first frame")


def test_sequence_error_aborts_reassembly_across_sequence_rollover() -> None:
    decoder = IsoTpStateMachine(0x123)
    assert list(decoder.decode_rx_frame(0x123, b"\x10\x0dabcdef")) == []

    # Drop SN=1 and send SN=2..15, 0, 1; wrapped SN=1 must not splice onto the aborted first frame.
    for sn in [*range(2, 16), 0, 1]:
        frame = bytes([0x20 | sn]) + b"1234567"
        assert list(decoder.decode_rx_frame(0x123, frame)) == []
    assert decoder.telegram_data(0) is None


@pytest.mark.parametrize("frame,expected_error", [
    (b"", "Empty CAN frame"),
    (b"\x04ab", "Invalid ISO-TP single frame length"),
    (b"\x08abcdefg", "Invalid ISO-TP single frame length"),
    (b"\x0fabcdefg", "Invalid ISO-TP single frame length"),
    (b"\x21", "ISO-TP consecutive frame has fewer than two bytes"),
])
def test_empty_and_truncated_frames_report_protocol_error(frame: bytes,
                                                          expected_error: str) -> None:
    decoder = IsoTpStateMachine(0x123)
    with patch.object(decoder, "on_protocol_error") as error, patch.object(
            decoder, "on_telegram_complete") as complete:
        assert list(decoder.decode_rx_frame(0x123, frame)) == []
        error.assert_called_once_with(0, expected_error)
        complete.assert_not_called()


@pytest.mark.parametrize(
    "empty_line",
    [
        "can0  123  [0]",
        "(123.456) can0 123#",
        "(123.456) can0 123##1",
    ],
)
def test_read_telegrams_handles_empty_candump_frames(empty_line: str) -> None:
    lines = f"{empty_line}\n(123.457) can0 123#03616263\n"
    decoder = IsoTpStateMachine(0x123)

    async def read() -> list[tuple[int, bytes]]:
        return [telegram async for telegram in decoder.read_telegrams(StringIO(lines))]

    with patch.object(decoder, "on_protocol_error") as error:
        assert asyncio.run(read()) == [(0x123, b"abc")]
        error.assert_called_once_with(0, "Empty CAN frame")


def read_candump_output(output: str) -> list[tuple[int, bytes]]:

    async def read() -> list[tuple[int, bytes]]:
        decoder = IsoTpStateMachine(0x123)
        return [telegram async for telegram in decoder.read_telegrams(StringIO(output))]

    return asyncio.run(read())


@pytest.mark.parametrize(
    "line",
    [
        # plain `candump`, followed by the options which modify its output
        "  can0  123   [8]  03 61 62 63 CC CC CC CC",
        "  can0  123  [08]  03 61 62 63 CC CC CC CC",  # CAN FD
        "  can0       123   [8]  03 61 62 63 CC CC CC CC",  # after a frame with a 29 bit ID
        "  can0  123   {4}  03 61 62 63",  # -8
        "  can0  123   {B}  03 61 62 63 CC CC CC CC",  # -8
        "  can0  TX B E  123  [12]  03 61 62 63 CC CC CC CC CC CC CC CC",  # -x
        " (2026-12-29 17:57:37.123456)  can0  123   [8]  03 61 62 63 CC CC CC CC",  # -tA
        " (001.234567)  can0  RX - -  123   [8]  03 61 62 63 CC CC CC CC   '.abc....'",  # -td -x -a
        # log files (-l and -L)
        "(1767027457.123456) can0 123#03616263CCCCCCCC",
        "(1767027457.123456)  can0 123#03616263CCCCCCCC_B T",  # -x
        "(1767027457.123456) can0 123##503616263CCCCCCCCCCCCCCCC R",  # -x
        "(1767027457.123456) 239.74.163.2 123#03616263CCCCCCCC",
    ],
)
def test_candump_formats(line: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert read_candump_output(line + "\n") == [(0x123, b"abc")]
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(
    "line",
    [
        "  can0  123   [8]  remote request",
        "(1767027457.123456) can0 123#R",
        "(1767027457.123456) can0 123#R8_F R",
        "  can0  2000008C   [8]  00 01 00 00 00 00 00 00   ERRORFRAME",
        "(1767027457.123456) can0 2000008C#0001000000000000",
    ],
)
def test_candump_frames_without_payload(line: str, capsys: pytest.CaptureFixture[str]) -> None:
    assert read_candump_output(line + "\n") == []
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(
    "line",
    [
        # truncated lines
        "  can0  123   [8]  03 61 62 63 CC CC CC C",
        "(1767027457.123456) can0 123#03616263C",
        # binary and swapped data (-i and -S)
        "  can0  123   [4]  00000011 01100001 01100010 01100011",
        "  can0  123   [4]  63`62`61`03",
        "  can0  123   [4]  01100011`01100010`01100001`00000011",
        # CAN XL
        "  can0  123 [0004] (00|81:03:00000000) 03 61 62 63",
        "(1767027457.123456) can0 00123#81:03:00000000#03616263",
        # dropped frames (-d)
        "DROPCOUNT: dropped 1 CAN frame on 'can0' socket (total drops 1)",
    ],
)
def test_unsupported_candump_lines(line: str, capsys: pytest.CaptureFixture[str]) -> None:
    valid_line = "(1767027457.123456) can0 123#03616263"

    # the lines before and after the unsupported one must not be affected
    output = f"{valid_line}\n{line}\n{valid_line}\n"
    assert read_candump_output(output) == [(0x123, b"abc")] * 2
    assert capsys.readouterr().err.count("unrecognized frame format") == 1
