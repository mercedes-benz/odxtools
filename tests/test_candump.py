# SPDX-License-Identifier: MIT
import pytest

from odxtools.readcandump import parse_candump_line, read_candump


@pytest.mark.parametrize(
    "line",
    [
        # plain `candump`, followed by the options which modify its output
        "  can0  123   [8]  03 61 62 63 CC CC CC CC",
        "  can0  123  [08]  03 61 62 63 CC CC CC CC",  # CAN FD
        "  can0       123   [8]  03 61 62 63 CC CC CC CC",  # after a frame with a 29 bit ID
        "  can0  123   {8}  03 61 62 63 CC CC CC CC",  # -8
        "  can0  123   {B}  03 61 62 63 CC CC CC CC",  # -8
        "  can0  TX B E  123  [08]  03 61 62 63 CC CC CC CC",  # -x
        " (2026-12-29 17:57:37.123456)  can0  123   [8]  03 61 62 63 CC CC CC CC",  # -tA
        " (001.234567)  can0  RX - -  123   [8]  03 61 62 63 CC CC CC CC   '.abc....'",  # -td -x -a
        # log files (-l and -L)
        "(1767027457.123456) can0 123#03616263CCCCCCCC",
        "(1767027457.123456)  can0 123#03616263CCCCCCCC T",  # -x
        "(1767027457.123456) can0 123##503616263CCCCCCCC R",  # -x
        "(1767027457.123456) 239.74.163.2 123#03616263CCCCCCCC",
    ],
)
def test_data_frames(line: str) -> None:
    assert parse_candump_line(line) == (0x123, b"\x03abc\xcc\xcc\xcc\xcc")


@pytest.mark.parametrize(
    "line",
    [
        "  can0  123   [8]  remote request",
        "(1767027457.123456) can0 123#R",
        "(1767027457.123456) can0 123#R8 R",
    ],
)
def test_remote_requests(line: str) -> None:
    assert parse_candump_line(line) == (0x123, b"")


def test_error_frames() -> None:
    line = "  can0  2000008C   [8]  00 01 00 00 00 00 00 00   ERRORFRAME"
    assert parse_candump_line(line) == (0x2000008C, bytes([0, 1, 0, 0, 0, 0, 0, 0]))

    # python-can 4.6 drops the remaining bits
    frame = parse_candump_line("(1767027457.123456) can0 2000008C#0001000000000000")
    assert frame is not None
    assert frame[0] & 0x20000000


@pytest.mark.parametrize(
    "line",
    [
        # truncated line
        "  can0  123   [8]  03 61 62 63 CC CC CC C",
        # binary and swapped data (-i and -S)
        "  can0  123   [4]  00000011 01100001 01100010 01100011",
        "  can0  123   [4]  63`62`61`03",
        "  can0  123   [4]  01100011`01100010`01100001`00000011",
        # CAN XL
        "  can0  123 [0004] (00|81:03:00000000) 03 61 62 63",
        "(1767027457.123456) can0 00123#81:03:00000000#03616263",
        # dropped frames (-d)
        "DROPCOUNT: dropped 1 CAN frame on 'can0' socket (total drops 1)",
        # incomplete log lines
        "(1767027457.123456) can0 123",
        "(1767027457.123456) can0 123##",
        "",
    ],
)
def test_unsupported_lines(line: str) -> None:
    assert parse_candump_line(line) is None


def test_read_candump(capsys: pytest.CaptureFixture[str]) -> None:
    lines = [
        "  can0  123   {4}  03 61 62 63\n",
        "DROPCOUNT: dropped 1 CAN frame on 'can0' socket (total drops 1)\n",
        "(1767027457.123456) can0 456#0364\n",
    ]
    assert list(read_candump(lines)) == [(0x123, b"\x03abc"), (0x456, b"\x03d")]
    assert capsys.readouterr().err.count("unrecognized frame format") == 1
