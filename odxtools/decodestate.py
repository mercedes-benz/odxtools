# SPDX-License-Identifier: MIT
import struct
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from . import exceptions
from .encoding import Encoding, get_string_encoding
from .exceptions import DecodeError, odxassert, odxraise
from .odxtypes import AtomicOdxType, ByteSequence, DataType, ParameterValue

if TYPE_CHECKING:
    from .parameters.parameter import Parameter
    from .tablerow import TableRow


@dataclass
class DecodeState:
    """Utility class to be used while decoding a message."""

    #: bytes to be decoded
    coded_message: ByteSequence

    #: Absolute position of the origin
    #:
    #: i.e., the absolute byte position to which all relative positions
    #: refer to, e.g. the position of the first byte of a structure.
    origin_byte_position: int = 0

    #: Absolute position of the next undecoded byte to be considered
    #:
    #: (if not explicitly specified by the object to be decoded.)
    cursor_byte_position: int = 0

    #: the bit position [0, 7] where the object to be extracted begins
    #:
    #: If bit position is undefined (`None`), the object to be extracted
    #: starts at bit 0.
    cursor_bit_position: int = 0

    #: values of the length key parameters decoded so far
    length_keys: dict[str, int] = field(default_factory=dict)

    #: values of the table key parameters decoded so far
    table_keys: dict[str, "TableRow"] = field(default_factory=dict)

    #: Short names of the length keys defined by the objects which are
    #: currently being decoded
    open_length_keys: frozenset[str] = frozenset()

    #: Short names of the table keys defined by the objects which are
    #: currently being decoded
    open_table_keys: frozenset[str] = frozenset()

    #: List of parameters that have been decoded so far. The journal
    #: is used by some types of parameters which depend on the values of
    #: other parameters; i.e., environment data description parameters
    journal: list[tuple["Parameter", ParameterValue | None]] = field(default_factory=list)

    def extract_atomic_value(
        self,
        *,
        bit_length: int,
        base_data_type: DataType,
        base_type_encoding: Encoding | None,
        is_highlow_byte_order: bool,
    ) -> AtomicOdxType:
        """Extract an internal value from a blob of raw bytes.

        :return: Tuple with the internal value of the object and the
                 byte position of the first undecoded byte after the
                 extracted object.
        """
        # If the bit length is zero, return "empty" values of each type
        if bit_length == 0:
            return base_data_type.python_type()

        if base_data_type == DataType.A_FLOAT32 and bit_length != 32:
            odxraise("The bit length of FLOAT32 values must be 32 bits")
            bit_length = 32
        elif base_data_type == DataType.A_FLOAT64 and bit_length != 64:
            odxraise("The bit length of FLOAT64 values must be 64 bits")
            bit_length = 64

        byte_length = (bit_length + self.cursor_bit_position + 7) // 8
        if self.cursor_byte_position + byte_length > len(self.coded_message):
            odxraise(
                f"Expected at message size of at least {self.cursor_byte_position + byte_length}"
                f" bytes (is {len(self.coded_message)} bytes).", DecodeError)
            return None
        extracted_bytes = self.coded_message[self.cursor_byte_position:self.cursor_byte_position +
                                             byte_length]

        # Apply byteorder for numerical objects. Note that doing this
        # here might lead to garbage data being included in the result
        # if the data to be extracted is not byte-aligned and crosses
        # byte boundaries, but it is what the specification says.
        if not is_highlow_byte_order and base_data_type in [
                DataType.A_INT32,
                DataType.A_UINT32,
                DataType.A_FLOAT32,
                DataType.A_FLOAT64,
        ]:
            extracted_bytes = extracted_bytes[::-1]

        # Deal with the bit position. Note that we have already dealt
        # with the byte order above (as described by the ODX standard
        # in section 7.3.6.3), so we always extract big endian
        # integers here
        tmp = int.from_bytes(extracted_bytes, "big")
        tmp >>= self.cursor_bit_position
        raw_value = tmp & ((1 << bit_length) - 1)

        if base_data_type == DataType.A_FLOAT32:
            if bit_length != 32:
                odxraise("The bit length of A_FLOAT32 values must be 32 bits", DecodeError)
                self.cursor_byte_position += (bit_length + 7) // 8
                self.cursor_bit_position = 0
                return None

            raw_value = struct.unpack(">f", raw_value.to_bytes(4, "big"))[0]
        elif base_data_type == DataType.A_FLOAT64:
            if bit_length != 64:
                odxraise("The bit length of A_FLOAT64 values must be 64 bits", DecodeError)
                self.cursor_byte_position += (bit_length + 7) // 8
                self.cursor_bit_position = 0
                return None

            raw_value = struct.unpack(">d", raw_value.to_bytes(8, "big"))[0]
        elif base_data_type == DataType.A_BYTEFIELD:
            byte_len = (bit_length + 7) // 8
            raw_bytes = raw_value.to_bytes(byte_len, "big")
        elif base_data_type in (DataType.A_ASCIISTRING, DataType.A_UTF8STRING,
                                DataType.A_UNICODE2STRING):
            byte_len = (bit_length + 7) // 8
            raw_bytes = raw_value.to_bytes(byte_len, "big")

        internal_value: AtomicOdxType

        # Deal with raw byte fields, ...
        if base_data_type == DataType.A_BYTEFIELD:
            odxassert(
                base_type_encoding in (None, Encoding.NONE, Encoding.BCD_P, Encoding.BCD_UP),
                f"Illegal encoding '{base_type_encoding}' for A_BYTEFIELD")

            # note that we do not ensure that BCD-encoded byte fields
            # only represent "legal" values
            internal_value = raw_bytes

        # ... string types, ...
        elif base_data_type in (DataType.A_UTF8STRING, DataType.A_ASCIISTRING,
                                DataType.A_UNICODE2STRING):
            str_encoding = get_string_encoding(base_data_type, base_type_encoding,
                                               is_highlow_byte_order)
            if str_encoding is not None:
                if not isinstance(raw_bytes, (bytes, bytearray)):
                    odxraise(f"Expected bytes for string decoding, got {type(raw_bytes).__name__}")
                text_errors = "strict" if exceptions.strict_mode else "replace"
                try:
                    internal_value = raw_bytes.decode(str_encoding, errors=text_errors)
                except UnicodeDecodeError:
                    odxraise(f"0x{raw_bytes.hex()} is not a valid {str_encoding} string",
                             DecodeError)
            else:
                internal_value = "ERROR"

        # ... signed integers, ...
        elif base_data_type == DataType.A_INT32:
            if not isinstance(raw_value, int):
                odxraise(f"Expected integer raw value for A_INT32, got {type(raw_value).__name__}")
            if base_type_encoding == Encoding.ONEC:
                # one-complement
                sign_bit = 1 << (bit_length - 1)
                if raw_value < sign_bit:
                    internal_value = raw_value
                else:
                    # Python defines the bitwise inversion of a
                    # positive integer value x as ~x = -(x + 1).
                    internal_value = -((1 << bit_length) - raw_value - 1)
            elif base_type_encoding in (None, Encoding.TWOC):
                # two-complement
                sign_bit = 1 << (bit_length - 1)
                if raw_value < sign_bit:
                    internal_value = raw_value
                else:
                    internal_value = -((1 << bit_length) - raw_value)
            elif base_type_encoding == Encoding.SM:
                # sign-magnitude
                sign_bit = 1 << (bit_length - 1)
                if raw_value < sign_bit:
                    internal_value = raw_value
                else:
                    internal_value = -(raw_value - sign_bit)
            else:
                odxraise(f"Illegal encoding ({base_type_encoding}) specified for "
                         f"{base_data_type.value}")

                if base_type_encoding == Encoding.BCD_P:
                    internal_value = self.__decode_bcd_p(raw_value)
                elif base_type_encoding == Encoding.BCD_UP:
                    internal_value = self.__decode_bcd_up(raw_value)
                else:
                    internal_value = raw_value
        # ... unsigned integers, ...
        elif base_data_type == DataType.A_UINT32:
            if not isinstance(raw_value, int):
                odxraise(f"Expected integer raw value for A_UINT32, got {type(raw_value).__name__}")
            if base_type_encoding == Encoding.BCD_P:
                internal_value = self.__decode_bcd_p(raw_value)
            elif base_type_encoding == Encoding.BCD_UP:
                internal_value = self.__decode_bcd_up(raw_value)
            # no encoding
            elif base_type_encoding in (None, Encoding.NONE):
                internal_value = raw_value

            else:
                odxraise(f"Illegal encoding ({base_type_encoding}) specified for "
                         f"{base_data_type.value}")

                internal_value = raw_value

        # ... and others (floating point values)
        else:
            odxassert(base_data_type in (DataType.A_FLOAT32, DataType.A_FLOAT64))
            odxassert(
                base_type_encoding in (None, Encoding.NONE),
                f"Specified illegal encoding '{base_type_encoding}' for float object")
            internal_value = float(raw_value)

        self.cursor_byte_position += byte_length
        self.cursor_bit_position = 0

        return internal_value

    @staticmethod
    def __decode_bcd_p(value: int) -> int:
        # packed BCD
        result = 0
        factor = 1
        raw_value = value
        while value > 0:
            if (value & 0xf) > 9:
                odxraise(f"0x{raw_value:x} is not a valid packed BCD value", DecodeError)
            result += (value & 0xf) * factor
            factor *= 10
            value >>= 4

        return result

    @staticmethod
    def __decode_bcd_up(value: int) -> int:
        # unpacked BCD
        result = 0
        factor = 1
        raw_value = value
        while value > 0:
            if (value & 0xf) > 9:
                odxraise(f"0x{raw_value:x} is not a valid unpacked BCD value", DecodeError)
            result += (value & 0xf) * factor
            factor *= 10
            value >>= 8

        return result
