# SPDX-License-Identifier: MIT
from dataclasses import dataclass, field
from typing import Any
from xml.etree import ElementTree

from typing_extensions import override

from .complexdop import ComplexDop
from .compumethods.intervaltype import IntervalType
from .decodestate import DecodeState
from .encodestate import EncodeState
from .exceptions import DecodeError, EncodeError, OdxError, odxassert, odxraise, odxrequire
from .multiplexercase import MultiplexerCase
from .multiplexerdefaultcase import MultiplexerDefaultCase
from .multiplexerswitchkey import MultiplexerSwitchKey
from .nameditemlist import NamedItemList
from .odxdoccontext import OdxDocContext
from .odxlink import OdxLinkDatabase, OdxLinkId
from .odxtypes import AtomicOdxType, ParameterValue, odxstr_to_bool
from .snrefcontext import SnRefContext
from .utils import dataclass_fields_asdict


@dataclass(kw_only=True)
class Multiplexer(ComplexDop):
    """This class represents a Multiplexer (MUX)

    Multiplexers are used to interpret data stream depending on the
    value of a switch-key (similar to switch-case statements in
    programming languages like C or Java).
    """

    byte_position: int
    switch_key: MultiplexerSwitchKey
    default_case: MultiplexerDefaultCase | None = None
    cases: NamedItemList[MultiplexerCase] = field(default_factory=NamedItemList)
    is_visible_raw: bool | None = None

    @property
    def is_visible(self) -> bool:
        return self.is_visible_raw is True

    @staticmethod
    @override
    def from_et(et_element: ElementTree.Element, context: OdxDocContext) -> "Multiplexer":
        """Reads a Multiplexer from Diag Layer."""
        kwargs = dataclass_fields_asdict(ComplexDop.from_et(et_element, context))

        byte_position = int(et_element.findtext("BYTE-POSITION", "0"))
        switch_key = MultiplexerSwitchKey.from_et(
            odxrequire(et_element.find("SWITCH-KEY")), context)

        default_case = None
        if (dc_elem := et_element.find("DEFAULT-CASE")) is not None:
            default_case = MultiplexerDefaultCase.from_et(dc_elem, context)

        cases = NamedItemList(
            [MultiplexerCase.from_et(el, context) for el in et_element.iterfind("CASES/CASE")])

        is_visible_raw = odxstr_to_bool(et_element.get("IS-VISIBLE"))

        return Multiplexer(
            byte_position=byte_position,
            switch_key=switch_key,
            default_case=default_case,
            cases=cases,
            is_visible_raw=is_visible_raw,
            **kwargs)

    @override
    def _build_odxlinks(self) -> dict[OdxLinkId, Any]:
        odxlinks = super()._build_odxlinks()

        odxlinks.update(self.switch_key._build_odxlinks())
        if self.default_case is not None:
            odxlinks.update(self.default_case._build_odxlinks())

        return odxlinks

    @override
    def _resolve_odxlinks(self, odxlinks: OdxLinkDatabase) -> None:
        super()._resolve_odxlinks(odxlinks)

        self.switch_key._resolve_odxlinks(odxlinks)
        if self.default_case is not None:
            self.default_case._resolve_odxlinks(odxlinks)

        for mux_case in self.cases:
            dop = self.switch_key.dop
            if dop is None:
                # the DOP can be None in non-strict mode
                continue
            mux_case._mux_case_resolve_odxlinks(
                odxlinks, key_physical_type=dop.physical_type.base_data_type)

    @override
    def _resolve_snrefs(self, context: SnRefContext) -> None:
        super()._resolve_snrefs(context)

        self.switch_key._resolve_snrefs(context)
        if self.default_case is not None:
            self.default_case._resolve_snrefs(context)

        for mux_case in self.cases:
            mux_case._resolve_snrefs(context)

    def _get_case_key(self, case: MultiplexerCase) -> AtomicOdxType:
        """Return a value of the switch key which selects a given case

        This takes the interval types of the case's limits into
        account, i.e., for an open lower limit, the value of the limit
        itself does not select the case.
        """
        candidates: list[AtomicOdxType] = []
        lower_value = case.lower_limit.value
        upper_value = case.upper_limit.value
        if lower_value is not None:
            candidates.append(lower_value)
            if isinstance(lower_value, int):
                candidates.append(lower_value + 1)
        if upper_value is not None:
            candidates.append(upper_value)
            if isinstance(upper_value, int):
                candidates.append(upper_value - 1)
        if not candidates:
            # both limits are infinite
            candidates.append(0)

        for candidate in candidates:
            if case.applies(candidate):
                return candidate

        odxraise(
            f"No value of the switch key selects case '{case.short_name}' "
            f"of multiplexer '{self.short_name}'", EncodeError)
        return candidates[0]

    def _get_default_case_key(self) -> AtomicOdxType:
        """Return a value of the switch key which selects the default case

        In ODX, the default case does not specify a value for the
        switch key. At the same time, a valid key must be encoded into
        the PDU. Thus, this returns a value that can be encoded by the
        DOP of the switch key and that is not selected by any of the
        regular cases.
        """
        candidates = {0}
        for case in self.cases:
            for limit in (case.lower_limit, case.upper_limit):
                if limit.interval_type != IntervalType.INFINITE and isinstance(limit.value, int):
                    candidates.update((limit.value - 1, limit.value, limit.value + 1))

        # prefer small non-negative keys because the switch key is
        # usually unsigned
        for candidate in sorted(candidates, key=lambda x: (x < 0, abs(x))):
            if any(case.applies(candidate) for case in self.cases):
                continue

            # check that the key can be encoded, i.e., that it is
            # compatible with the bit length, signedness and compu
            # method of the switch key's DOP
            try:
                self.switch_key.dop.encode_into_pdu(candidate, EncodeState())
            except OdxError:
                continue

            return candidate

        odxraise(
            f"No value of the switch key selects the default case "
            f"of multiplexer '{self.short_name}'", EncodeError)
        return 0

    @override
    def encode_into_pdu(self, physical_value: ParameterValue, encode_state: EncodeState) -> None:

        if encode_state.cursor_bit_position != 0:
            raise EncodeError(f"Multiplexer parameters must be aligned, i.e. bit_position=0, but "
                              f"{self.short_name} was passed the bit position "
                              f"{encode_state.cursor_bit_position}")

        orig_origin = encode_state.origin_byte_position
        encode_state.origin_byte_position = encode_state.cursor_byte_position

        if isinstance(physical_value, (list, tuple)) and len(physical_value) == 2:
            case_spec, case_value = physical_value
        elif isinstance(physical_value, dict) and len(physical_value) == 1:
            case_spec, case_value = next(iter(physical_value.items()))
        else:
            raise EncodeError(
                f"Values of multiplexer parameters must be defined as a "
                f"(case_name, content_value) tuple instead of as '{physical_value!r}'")

        mux_case: MultiplexerCase | MultiplexerDefaultCase
        applicable_cases: list[MultiplexerCase | MultiplexerDefaultCase]

        if isinstance(case_spec, str):
            applicable_cases = [x for x in self.cases if x.short_name == case_spec]
            if not applicable_cases and self.default_case:
                applicable_cases.append(self.default_case)
            if len(applicable_cases) == 0:
                raise EncodeError(
                    f"Multiplexer {self.short_name} does not know any case called {case_spec}")

            odxassert(len(applicable_cases) == 1)
            mux_case = applicable_cases[0]
            if isinstance(mux_case, MultiplexerCase):
                key_value = self._get_case_key(mux_case)
            else:
                key_value = self._get_default_case_key()
        elif isinstance(case_spec, int):
            applicable_cases = []
            for x in self.cases:
                if x.applies(case_spec):
                    applicable_cases.append(x)

            if len(applicable_cases) == 0:
                if self.default_case is None:
                    raise EncodeError(
                        f"Multiplexer {self.short_name} does not know any case called {case_spec}")
                mux_case = self.default_case
                key_value = case_spec
            else:
                mux_case = applicable_cases[0]
                key_value = case_spec
        elif isinstance(case_spec, MultiplexerCase):
            mux_case = case_spec
            key_value = self._get_case_key(mux_case)
        elif case_spec is None:
            if self.default_case is None:
                raise EncodeError(f"Multiplexer {self.short_name} does not define a default case")
            mux_case = self.default_case
            key_value = self._get_default_case_key()
        else:
            raise EncodeError(f"Illegal case specification '{case_spec}' for "
                              f"multiplexer {self.short_name}")

        # the byte position of the switch key is relative to
        # the multiplexer's position
        encode_state.cursor_byte_position = encode_state.origin_byte_position + self.switch_key.byte_position
        encode_state.cursor_bit_position = self.switch_key.bit_position or 0
        self.switch_key.dop.encode_into_pdu(physical_value=key_value, encode_state=encode_state)
        encode_state.cursor_bit_position = 0

        if mux_case.structure is not None:
            # the byte position of the content is specified by the
            # BYTE-POSITION attribute of the multiplexer
            encode_state.cursor_byte_position = encode_state.origin_byte_position + self.byte_position
            mux_case.structure.encode_into_pdu(physical_value=case_value, encode_state=encode_state)

        encode_state.origin_byte_position = orig_origin

    @override
    def decode_from_pdu(self, decode_state: DecodeState) -> ParameterValue:
        orig_origin = decode_state.origin_byte_position
        decode_state.origin_byte_position = decode_state.cursor_byte_position

        # Decode the switch key. Its BYTE-POSITION is relative to the
        # that of the multiplexer.
        if self.switch_key.byte_position is not None:
            decode_state.cursor_byte_position = decode_state.origin_byte_position + self.switch_key.byte_position
        decode_state.cursor_bit_position = self.switch_key.bit_position or 0
        key_value = self.switch_key.dop.decode_from_pdu(decode_state)
        decode_state.cursor_bit_position = 0

        if not isinstance(key_value, int):
            odxraise(f"Multiplexer keys must be integers (is '{type(key_value).__name__}'"
                     f" for multiplexer '{self.short_name}')")

        # "If a matching CASE is found, the referenced STRUCTURE is
        # analyzed at the BYTE-POSITION (child element of MUX)
        # relatively to the byte position of the MUX."
        decode_state.cursor_byte_position = decode_state.origin_byte_position + self.byte_position

        applicable_case: MultiplexerCase | MultiplexerDefaultCase | None = None
        for mux_case in self.cases:
            if mux_case.applies(key_value):
                applicable_case = mux_case
                break

        if applicable_case is None:
            applicable_case = self.default_case

        if applicable_case is None:
            odxraise(
                f"Cannot find an applicable case for value {key_value} in "
                f"multiplexer {self.short_name}", DecodeError)
            decode_state.origin_byte_position = orig_origin
            return (None, None)

        if applicable_case.structure is not None:
            case_value = applicable_case.structure.decode_from_pdu(decode_state)
        else:
            case_value = {}

        result = (applicable_case.short_name, case_value)

        decode_state.origin_byte_position = orig_origin

        return result

    @override
    def get_static_bit_length(self) -> int | None:
        """
        Returns the static bit length of the multiplexer structure, if determinable.

        If all cases (including the default, if present) have the same static bit length,
        the codec length is considered static and is returned.
        Otherwise, returns None to indicate that the size is dynamic.
        """
        reference_case: MultiplexerCase | MultiplexerDefaultCase
        if self.default_case is not None:
            reference_case = self.default_case
        elif self.cases:
            reference_case = self.cases[0]
        else:
            return None

        case_bit_length: int | None
        if reference_case.structure is None:
            case_bit_length = 0
        else:
            case_bit_length = reference_case.structure.get_static_bit_length()
        if case_bit_length is None:
            return None
        case_size: int | None
        for mux_case in self.cases:
            if mux_case.structure is None:
                case_size = 0
            else:
                case_size = mux_case.structure.get_static_bit_length()
            if case_size != case_bit_length:
                return None  # Found a case with a different or unknown size

        switch_key_size = self.switch_key.dop.get_static_bit_length()
        if switch_key_size is None:
            return None

        return max(
            switch_key_size + self.switch_key.byte_position * 8 +
            (self.switch_key.bit_position or 0), case_bit_length + self.byte_position * 8)
