# SPDX-License-Identifier: MIT
import math
from dataclasses import dataclass, field
from typing import cast
from xml.etree import ElementTree

from ..exceptions import odxassert, odxrequire
from ..odxdoccontext import OdxDocContext
from ..odxtypes import DataType


@dataclass(kw_only=True)
class CompuRationalCoeffs:
    value_type: DataType

    numerators: list[int | float] = field(default_factory=list)
    denominators: list[int | float] = field(default_factory=list)

    @staticmethod
    def coeffs_from_et(et_element: ElementTree.Element, context: OdxDocContext, *,
                       value_type: DataType) -> "CompuRationalCoeffs":
        odxassert(
            value_type
            in (DataType.A_UINT32, DataType.A_INT32, DataType.A_FLOAT32, DataType.A_FLOAT64),
            "Rational coefficients must be of numeric type.")

        def parse_coeff(raw_value: str) -> int | float:
            """Convert the text of a V tag to a number

            `value_type` is the type of the function's result. The
            coefficients may be fractional even if that result is
            rounded to an integer. Everything else is handled by
            `value_type.from_string()`.
            """
            try:
                coeff = float(raw_value)
                if math.isfinite(coeff) and not coeff.is_integer():
                    return coeff
            except ValueError:
                # float() does not accept hexadecimal integers like
                # "0x10", but from_string() does for integer types
                pass

            return cast(int | float, value_type.from_string(raw_value))

        numerators = [
            parse_coeff(odxrequire(elem.text)) for elem in et_element.iterfind("COMPU-NUMERATOR/V")
        ]
        denominators = [
            parse_coeff(odxrequire(elem.text))
            for elem in et_element.iterfind("COMPU-DENOMINATOR/V")
        ]

        return CompuRationalCoeffs(
            value_type=value_type, numerators=numerators, denominators=denominators)
