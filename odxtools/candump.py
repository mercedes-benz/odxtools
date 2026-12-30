# SPDX-License-Identifier: MIT
import re
import sys
from collections.abc import Iterable, Iterator
from io import StringIO

import can

# the regular expression is based on the one used by the log reader of
# cantools:
# https://github.com/cantools/cantools/blob/master/src/cantools/logreader.py

# human readable format, e.g.,
#   can0  123   [3]  11 22 33
#   (0.123456)  can0  RX - -  123   [3]  11 22 33   '."3'
# anything that follows the data is ignored
_normal_frame_re = re.compile(
    r"(?:\([^)]*\)\s*)?"  # time stamp (`-t`)
    r"\S+\s+"  # interface
    r"(?:[RT]X [B-] [E-]\s+)?"  # direction and CAN FD flags (`-x`)
    r"(?P<can_id>[0-9A-Fa-f]+)\s*"
    r"(?:\[(?P<length>[0-9]{1,2})\]|\{(?P<raw_dlc>[0-9A-F])\})\s*"  # raw DLC: `-8`
    # `\b` prevents binary data (`-i`) from being read as hexadecimal bytes
    r"(?:remote request|(?P<data>(?:[0-9A-Fa-f]{2}\b *)*))")


def parse_candump_line(line: str) -> tuple[int, bytes] | None:
    """Extract the CAN ID and the data of a frame from a line printed by `candump`.

    The data of remote requests is empty. If the line cannot be
    interpreted, `None` is returned.
    """
    if m := _normal_frame_re.match(line.strip()):
        if m["data"] is None:
            return int(m["can_id"], 16), b""

        data = bytes.fromhex(m["data"])
        # raw DLCs larger than 8 also represent eight bytes
        length = int(m["length"]) if m["length"] else min(int(m["raw_dlc"], 16), 8)

        # reject truncated lines as well as data that is not given as
        # plain hexadecimal bytes (`-i` and `-S`)
        if len(data) == length:
            return int(m["can_id"], 16), data

        return None

    # log file format (`-l` and `-L`), e.g.,
    #   (0.123456) can0 123#112233
    # the reader stops at the first line which it cannot interpret, so
    # each line is passed separately
    try:
        msg = next(iter(can.CanutilsLogReader(StringIO(line))))
    except (IndexError, StopIteration, ValueError):
        return None

    # python-can removes the error flag from the CAN ID
    can_id = msg.arbitration_id | (0x20000000 if msg.is_error_frame else 0)
    return can_id, bytes(msg.data)


def read_candump(lines: Iterable[str]) -> Iterator[tuple[int, bytes]]:
    """Yield the CAN ID and the data of each frame in the output of `candump`.

    Lines that cannot be interpreted are skipped with a warning.
    """
    for line in lines:
        frame = parse_candump_line(line)
        if frame is None:
            print(f"Warning: unrecognized frame format: '{line.strip()}'", file=sys.stderr)
        else:
            yield frame
