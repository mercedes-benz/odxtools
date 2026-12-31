#! /usr/bin/python3
#
# SPDX-License-Identifier: MIT
import asyncio
import re
import sys
from collections.abc import AsyncGenerator, Iterable
from enum import IntEnum
from io import TextIOBase
from typing import TextIO

import can
from typing_extensions import override

from .odxtypes import ByteSequence


class IsoTp(IntEnum):
    # Frame types
    FRAME_TYPE_SINGLE = 0
    FRAME_TYPE_FIRST = 1
    FRAME_TYPE_CONSECUTIVE = 2
    FRAME_TYPE_FLOW_CONTROL = 3

    # Flow control flag values
    FLOW_CONTROL_CONTINUE = 0
    FLOW_CONTROL_WAIT = 1
    FLOW_CONTROL_ABORT = 2


def _get_address_prefixes(ext_addrs: int | list[int | None] | None,
                          num_telegrams: int) -> list[bytes]:
    """Return the bytes which precede the ISO-TP data in the CAN frames of each telegram index"""
    if ext_addrs is None:
        return [b""] * num_telegrams
    if isinstance(ext_addrs, int):
        ext_addrs = [ext_addrs]

    assert len(ext_addrs) == num_telegrams
    return [b"" if x is None else bytes([x]) for x in ext_addrs]


class IsoTpStateMachine:
    can_normal_frame_re = re.compile(
        "([a-zA-Z0-9_-]*) *([0-9A-Fa-f ]*) *\\[[0-9]+\\] *([ 0-9A-Fa-f]*)")
    can_log_frame_re = re.compile("\\([0-9.]*\\) *([a-zA-Z0-9_-]*) ([0-9A-Fa-f]+)#([0-9A-Fa-f]*)$")
    can_fd_log_frame_re = re.compile(
        "\\([0-9.]*\\) *([a-zA-Z0-9_-]*) ([0-9A-Fa-f]+)##[0-9A-Fa-f]([0-9A-Fa-f]*)$")

    def __init__(self,
                 can_rx_ids: int | list[int],
                 rx_ext_addrs: int | list[int | None] | None = None):
        """
        :param can_rx_ids: The CAN IDs to be received
        :param rx_ext_addrs: The address byte of each CAN ID if extended
                             (or mixed) addressing is used, `None` for
                             normal addressing. Frames with a different
                             address byte are ignored. The same CAN ID can
                             be specified multiple times with different
                             address bytes, the first matching entry is
                             used. The address byte is not part of the data
                             passed to the callback methods.
        """
        if isinstance(can_rx_ids, int):
            can_rx_ids = [can_rx_ids]

        self._can_rx_ids = can_rx_ids
        assert isinstance(self._can_rx_ids, list)
        self._rx_address_prefixes = _get_address_prefixes(rx_ext_addrs, len(can_rx_ids))

        self._telegram_specified_len = [0] * len(can_rx_ids)
        self._telegram_data: list[bytearray | None] = [None] * len(can_rx_ids)
        self._telegram_last_rx_fragment_idx = [0] * len(can_rx_ids)

    def _reset_telegram(self, telegram_idx: int) -> None:
        self._telegram_specified_len[telegram_idx] = 0
        self._telegram_data[telegram_idx] = None
        self._telegram_last_rx_fragment_idx[telegram_idx] = 0

    def decode_rx_frame(self, rx_id: int, data: ByteSequence) -> Iterable[tuple[int, bytes]]:
        """Handle the ISO-TP state transitions caused by a CAN frame.

        E.g., add some data to a telegram, etc. Returns a generator of
        (receive_id, payload_data) tuples.

        Supports CAN FD single frame escape lengths and the 32-bit first
        frame length encoding, in addition to the classical CAN encodings.
        """
        for telegram_idx, prefix in enumerate(self._rx_address_prefixes):
            if rx_id == self._can_rx_ids[telegram_idx] and bytes(data[:len(prefix)]) == prefix:
                break
        else:
            return  # unknown CAN ID or address

        frame_len = len(data)
        data = data[len(prefix):]

        if len(data) == 0:
            self.on_protocol_error(telegram_idx, "Empty CAN frame")
            return

        # decode the isotp segment
        frame_type = data[0] >> 4
        assert isinstance(frame_type, int)

        telegram_len = None
        if frame_type == IsoTp.FRAME_TYPE_SINGLE:
            telegram_len = data[0] & 0x0F
            payload_offset = 1
            if telegram_len == 0 and frame_len > 8:
                # Single frames with more than eight data bytes use a second length byte.
                telegram_len = data[1]
                payload_offset = 2
                if telegram_len == 0 or telegram_len > len(data) - payload_offset:
                    self.on_protocol_error(telegram_idx,
                                           "Invalid ISO-TP single frame escape length")
                    return
            elif telegram_len > len(data) - payload_offset:
                self.on_protocol_error(telegram_idx, "Invalid ISO-TP single frame length")
                return

            # ISO 15765-2:2016 Table 19: a valid single frame terminates any
            # segmented reception currently in progress on the same CAN ID.
            self._reset_telegram(telegram_idx)

            payload = data[payload_offset:payload_offset + telegram_len]
            self.on_single_frame(telegram_idx, payload)
            self.on_telegram_complete(telegram_idx, payload)

            yield (rx_id, bytes(payload))

        elif frame_type == IsoTp.FRAME_TYPE_FIRST:
            if frame_len < 8:
                self.on_protocol_error(telegram_idx,
                                       "ISO-TP first frame has fewer than eight bytes")
                return
            telegram_len = ((data[0] & 0x0F) << 8) | data[1]
            payload_offset = 2
            if telegram_len == 0:
                # Lengths above 4095 use four additional bytes, MSB first.
                telegram_len = int.from_bytes(data[2:6], "big")
                if telegram_len <= 4095:
                    self.on_protocol_error(telegram_idx, "Invalid ISO-TP first frame escape length")
                    return
                payload_offset = 6

            # ISO 15765-2:2016 Table 14. The address byte of extended
            # addressing reduces the minimum by one.
            minimum_length = len(data) if frame_len == 8 else len(data) - 1
            if telegram_len < minimum_length:
                self.on_protocol_error(telegram_idx, "ISO-TP first frame length below minimum")
                return

            self._telegram_specified_len[telegram_idx] = telegram_len
            self._telegram_data[telegram_idx] = bytearray(data[payload_offset:])
            self._telegram_last_rx_fragment_idx[telegram_idx] = 0

            self.on_first_frame(telegram_idx, data)

        elif frame_type == IsoTp.FRAME_TYPE_CONSECUTIVE:
            if len(data) < 2:
                self.on_protocol_error(telegram_idx,
                                       "ISO-TP consecutive frame has fewer than two bytes")
                return

            rx_segment_idx = data[0] & 0x0F

            expected_segment_idx = (self._telegram_last_rx_fragment_idx[telegram_idx] + 1) % 16
            telegram_data = self._telegram_data[telegram_idx]
            if telegram_data is None:
                # consecutive frame received before first frame
                self.on_sequence_error(telegram_idx, expected_segment_idx, rx_segment_idx)
                self.on_protocol_error(telegram_idx,
                                       "Consecutive frame received before first frame")
                return

            if expected_segment_idx != rx_segment_idx:
                # ISO 15765-2:2016 section 9.6.4.2: abort segmented reception
                # when a consecutive frame carries an unexpected sequence number.
                self._reset_telegram(telegram_idx)
                self.on_sequence_error(telegram_idx, expected_segment_idx, rx_segment_idx)
                self.on_protocol_error(
                    telegram_idx,
                    f"Expected sequence index {expected_segment_idx}, got {rx_segment_idx}")
                return

            self._telegram_last_rx_fragment_idx[telegram_idx] = rx_segment_idx
            telegram_data += data[1:]

            n = self._telegram_specified_len[telegram_idx]
            if len(telegram_data) > n:
                # CAN frames can include padding, i.e. the length
                # of the telegram payload is not necessarily a
                # multiple of the segment payloads
                telegram_data = telegram_data[:n]

            self.on_consecutive_frame(telegram_idx, rx_segment_idx, data[1:])

            if len(telegram_data) == n:
                self._reset_telegram(telegram_idx)
                self.on_telegram_complete(telegram_idx, telegram_data)
                yield (rx_id, bytes(telegram_data))

        elif frame_type == IsoTp.FRAME_TYPE_FLOW_CONTROL:
            flow_control_flag = data[0] & 0x0F

            self.on_flow_control_frame(telegram_idx, flow_control_flag)
        else:
            self.on_frame_type_error(telegram_idx, frame_type)

    async def read_telegrams(self,
                             bus: can.BusABC | TextIO) -> AsyncGenerator[tuple[int, bytes], None]:
        """This is equivalent to the :py:meth:`file.readlines()` method, but
        it yields ISO-TP telegrams instead of lines.

        The yielded telegrams are (can_id, payload_data) tuples.

        :param bus: Input file or socket of CAN bus to read the CAN frames
        """

        if isinstance(bus, can.BusABC):
            # create an "on receive" event for the CAN bus
            rx_event = asyncio.Event()
            loop = asyncio.get_running_loop()
            loop.add_reader(bus, rx_event.set)

            while True:
                await rx_event.wait()

                msg = bus.recv()
                if msg is None:
                    continue
                for tmp in self.decode_rx_frame(msg.arbitration_id, msg.data):
                    yield tmp
        else:
            assert isinstance(bus, TextIOBase)
            # input is a file
            while bus:
                cur_line = bus.readline()
                if cur_line == "":
                    return

                if m := self.can_normal_frame_re.match(cur_line.strip()):
                    # frame_interface = m.group(1)
                    frame_id = int(m.group(2), 16)

                    frame_data_formatted = m.group(3).strip()
                    frame_data = bytearray([int(x, 16) for x in frame_data_formatted.split()])

                    for tmp in self.decode_rx_frame(frame_id, frame_data):
                        yield tmp

                elif (m := self.can_log_frame_re.match(
                        cur_line.strip())) or (m := self.can_fd_log_frame_re.match(
                            cur_line.strip())):
                    # frame_interface = m.group(2)
                    frame_id = int(m.group(2), 16)

                    frame_data_formatted = m.group(3).strip()
                    frame_data_list = [
                        frame_data_formatted[i:i + 2]
                        for i in range(0, len(frame_data_formatted), 2)
                    ]
                    frame_data = bytearray([int(x, 16) for x in frame_data_list])

                    for tmp in self.decode_rx_frame(frame_id, frame_data):
                        yield tmp

                else:
                    print(
                        f"Warning: unrecognized frame format: '{cur_line.strip()}'",
                        file=sys.stderr)

    def can_rx_id(self, telegram_idx: int) -> int:
        """Given a Telegram index, returns the CAN ID for receiving data.

        :raises IndexError: The telegram index is invalid.
        """
        return self._can_rx_ids[telegram_idx]

    def telegram_data(self, telegram_idx: int) -> bytearray | None:
        """Given a Telegram index, returns the data received for this telegram
        so far.

        :raises IndexError: The telegram index is invalid.
        """
        return self._telegram_data[telegram_idx]

    ##############
    # Callbacks
    ##############
    def on_single_frame(self, telegram_idx: int, frame_payload: ByteSequence) -> None:
        """Callback method for when an ISO-TP message of type "single frame" has been received"""
        pass

    def on_first_frame(self, telegram_idx: int, frame_payload: ByteSequence) -> None:
        """Callback method for when an ISO-TP message of type "first frame" has been received"""
        pass

    def on_consecutive_frame(self, telegram_idx: int, segment_idx: int,
                             frame_payload: ByteSequence) -> None:
        """Callback method for when an ISO-TP message of type "consecutive frame" has been received"""
        pass

    def on_flow_control_frame(self, telegram_idx: int, flow_control_flag: int) -> None:
        """Method called when an ISO-TP message of type "flow control frame" has been received"""
        pass

    def on_sequence_error(self, telegram_idx: int, expected_idx: int, rx_idx: int) -> None:
        """Method called when a frame with an unexpected sequence index has been received"""
        pass

    def on_protocol_error(self, telegram_idx: int, message: str) -> None:
        """Called when an invalid ISO-TP frame is ignored."""
        pass

    def on_frame_type_error(self, telegram_idx: int, frame_type: int) -> None:
        """Method called when a frame exhibiting an unknown frame type has been received"""
        pass

    def on_telegram_complete(self, telegram_idx: int, telegram_payload: ByteSequence) -> None:
        """Method called when an ISO-TP telegram has been fully received"""
        pass


class IsoTpActiveDecoder(IsoTpStateMachine):
    """This class is equivalent to IsoTpStateMachine, but it sends out
    ISO-TP flow control messages (acknowledgements) to allow
    receiving ISO-TP messages actively instead of just snooping in on
    other people's conversations."""

    def __init__(self,
                 can_bus: can.BusABC,
                 can_rx_ids: list[int],
                 can_tx_ids: list[int],
                 padding_size: int = 0,
                 padding_value: int = 0xAA,
                 is_extended_id: bool = False,
                 rx_ext_addrs: int | list[int | None] | None = None,
                 tx_ext_addrs: int | list[int | None] | None = None):
        """
        :param rx_ext_addrs: The address bytes of the received frames, see
                             :py:class:`IsoTpStateMachine`
        :param tx_ext_addrs: The address bytes of the flow control frames
                             sent to each CAN ID, `None` for normal
                             addressing. With extended or mixed addressing,
                             both arguments are usually required.
        """
        self._can_bus = can_bus
        self._is_extended_id = is_extended_id

        if isinstance(can_tx_ids, int):
            can_tx_ids = [can_tx_ids]

        self._can_tx_ids = can_tx_ids
        self._padding_size = padding_size
        self._padding_value = padding_value

        super().__init__(can_rx_ids, rx_ext_addrs)

        assert len(self._can_rx_ids) == len(self._can_tx_ids)
        assert set(self._can_rx_ids).isdisjoint(set(self._can_tx_ids))  # correct?
        self._tx_address_prefixes = _get_address_prefixes(tx_ext_addrs, len(self._can_tx_ids))

        self._block_size: list[int | None] = [None] * len(self._can_rx_ids)
        self._frames_received: list[int | None] = [None] * len(self._can_rx_ids)

    @override
    def _reset_telegram(self, telegram_idx: int) -> None:
        super()._reset_telegram(telegram_idx)
        self._block_size[telegram_idx] = None
        self._frames_received[telegram_idx] = None

    def can_tx_id(self, telegram_idx: int) -> int:
        """Given a Telegram index, returns the CAN ID for sending data.

        :raises TypeError: No transmission IDs specified (e.g.,
                           because we are passively decoding)
        :raises IndexError: The telegram index is invalid.
        """
        return self._can_tx_ids[telegram_idx]

    def on_single_frame(self, telegram_idx: int, frame_payload: ByteSequence) -> None:
        # single frames are not acknowledged by flow control
        self._block_size[telegram_idx] = None
        self._frames_received[telegram_idx] = None

        super().on_single_frame(telegram_idx, frame_payload)

    def on_first_frame(self, telegram_idx: int, frame_payload: ByteSequence) -> None:
        # send ACK
        # rx_id = self.can_rx_id(telegram_idx)
        tx_id = self.can_tx_id(telegram_idx)
        block_size = 0xFF  # default value, can be overwritten later
        min_separation_time = 0  # ms
        fc_payload = bytes([(IsoTp.FRAME_TYPE_FLOW_CONTROL << 4) | IsoTp.FLOW_CONTROL_CONTINUE,
                            block_size, min_separation_time])

        self._send_can_message(tx_id, self._tx_address_prefixes[telegram_idx] + fc_payload)

        self._block_size[telegram_idx] = block_size
        # Only consecutive frames count towards the advertised block size.
        self._frames_received[telegram_idx] = 0

        super().on_first_frame(telegram_idx, frame_payload)

    def on_consecutive_frame(self, telegram_idx: int, segment_idx: int,
                             frame_payload: ByteSequence) -> None:
        num_received = self._frames_received[telegram_idx]
        if num_received is None:
            # consecutive frame received before a first frame.
            # TODO (?): throw an exception
            return
        num_received += 1
        self._frames_received[telegram_idx] = num_received

        # A block size of zero lets the sender continue without further flow control.
        # With a positive block size, the sender pauses after that many consecutive
        # frames. Send Continue To Send at that boundary if more data is needed.
        block_size = self._block_size[telegram_idx]
        telegram_data = self._telegram_data[telegram_idx]
        if (block_size is not None and block_size > 0 and num_received >= block_size and
                telegram_data is not None and
                len(telegram_data) < self._telegram_specified_len[telegram_idx]):
            # rx_id = self.can_rx_id(telegram_idx)
            tx_id = self.can_tx_id(telegram_idx)
            min_separation_time = 0  # ms
            fc_payload = bytes([(IsoTp.FRAME_TYPE_FLOW_CONTROL << 4) | IsoTp.FLOW_CONTROL_CONTINUE,
                                block_size, min_separation_time])
            self._send_can_message(tx_id, self._tx_address_prefixes[telegram_idx] + fc_payload)

            self._frames_received[telegram_idx] = 0

        super().on_consecutive_frame(telegram_idx, segment_idx, frame_payload)

    def _send_can_message(self, can_tx_id: int, payload: bytes) -> None:
        if len(payload) < self._padding_size:
            payload = bytes(payload) + bytes([self._padding_value] *
                                             (self._padding_size - len(payload)))

        msg = can.Message(
            arbitration_id=can_tx_id, data=payload, is_extended_id=self._is_extended_id)

        self._can_bus.send(msg)
