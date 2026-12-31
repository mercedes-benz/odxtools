# SPDX-License-Identifier: MIT
from dataclasses import dataclass
from typing import cast
from xml.etree import ElementTree

from typing_extensions import override

from ..dataobjectproperty import DataObjectProperty
from ..decodestate import DecodeState
from ..encodestate import EncodeState
from ..exceptions import DecodeError, EncodeError, OdxError, odxraise, odxrequire
from ..odxdoccontext import OdxDocContext
from ..odxlink import OdxLinkDatabase
from ..odxtypes import ParameterValue
from ..snrefcontext import SnRefContext
from ..utils import dataclass_fields_asdict
from .parameter import ParameterType
from .parameterwithdop import ParameterWithDOP


@dataclass(kw_only=True)
class PhysicalConstantParameter(ParameterWithDOP):
    physical_constant_value_raw: str

    @property
    @override
    def parameter_type(self) -> ParameterType:
        return "PHYS-CONST"

    @property
    @override
    def is_required(self) -> bool:
        return False

    @property
    @override
    def is_settable(self) -> bool:
        return False

    @property
    def physical_constant_value(self) -> ParameterValue:
        return self._physical_constant_value

    @staticmethod
    @override
    def from_et(et_element: ElementTree.Element,
                context: OdxDocContext) -> "PhysicalConstantParameter":

        kwargs = dataclass_fields_asdict(ParameterWithDOP.from_et(et_element, context))

        physical_constant_value_raw = odxrequire(et_element.findtext("PHYS-CONSTANT-VALUE"))

        return PhysicalConstantParameter(
            physical_constant_value_raw=physical_constant_value_raw, **kwargs)

    @override
    def _resolve_odxlinks(self, odxlinks: OdxLinkDatabase) -> None:
        super()._resolve_odxlinks(odxlinks)

    @override
    def _resolve_snrefs(self, context: SnRefContext) -> None:
        self._physical_constant_value: ParameterValue

        super()._resolve_snrefs(context)

        dop = odxrequire(self.dop)
        if not isinstance(dop, DataObjectProperty):
            odxraise(f"PHYS-CONST parameter '{self.short_name}' references "
                     f"{self.dop_info}, but a simple DOP is required")
            self._physical_constant_value = cast(ParameterValue, None)
            return

        base_data_type = dop.physical_type.base_data_type
        self._physical_constant_value = base_data_type.from_string(self.physical_constant_value_raw)

    @override
    def _encode_positioned_into_pdu(self, physical_value: ParameterValue | None,
                                    encode_state: EncodeState) -> None:
        if physical_value is not None and physical_value != self.physical_constant_value:
            odxraise(
                f"Value for constant parameter `{self.short_name}` name can "
                f"only be specified as {self.physical_constant_value!r} (is: {physical_value!r})",
                EncodeError)

        if self.dop is None:
            # in non-strict mode, the DOP-REF might not be resolvable
            return

        self.dop.encode_into_pdu(self.physical_constant_value, encode_state)

    @override
    def _decode_positioned_from_pdu(self, decode_state: DecodeState) -> ParameterValue:
        # Decode value
        phys_val = super()._decode_positioned_from_pdu(decode_state)

        if phys_val != self.physical_constant_value and \
           self.__is_decoded_constant_value(phys_val):
            # the coded value is the one of the constant, the
            # physical values only differ due to rounding
            phys_val = self.physical_constant_value

        # Check if decoded value matches expected value
        if phys_val != self.physical_constant_value:
            odxraise(
                f"Physical constant parameter does not match! "
                f"The parameter {self.short_name} expected physical value "
                f"{self.physical_constant_value!r} but got {phys_val!r} "
                f"at byte position {decode_state.cursor_byte_position} "
                f"in coded message {decode_state.coded_message.hex()}.", DecodeError)

        return phys_val

    def __is_decoded_constant_value(self, phys_val: ParameterValue) -> bool:
        """Returns True iff a decoded float is what the encoded
        constant decodes to

        Physical values are computed from the internal ones using
        floating point arithmetic, so they may differ from the
        constant although the coded value is the one of the
        constant: e.g., with a factor of 0.1, 0.3 is encoded as 3,
        which is decoded as 0.1*3 = 0.30000000000000004.
        """
        if not isinstance(phys_val, float) or self.dop is None:
            return False

        try:
            encode_state = EncodeState()
            self.dop.encode_into_pdu(self.physical_constant_value, encode_state)
            decode_state = DecodeState(coded_message=encode_state.coded_message)
            return self.dop.decode_from_pdu(decode_state) == phys_val
        except OdxError:
            return False
