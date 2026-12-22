# SPDX-License-Identifier: MIT
from dataclasses import dataclass
from xml.etree import ElementTree

from .element import IdentifiableElement
from .identvalue import IdentValue
from .odxdoccontext import OdxDocContext
from .odxlink import OdxLinkDatabase
from .snrefcontext import SnRefContext
from .utils import dataclass_fields_asdict


@dataclass(kw_only=True)
class ExpectedIdent(IdentifiableElement):
    """
    Corresponds to EXPECTED-IDENT.
    """

    ident_values: list[IdentValue]

    @staticmethod
    def from_et(et_element: ElementTree.Element, context: OdxDocContext) -> "ExpectedIdent":
        kwargs = dataclass_fields_asdict(IdentifiableElement.from_et(et_element, context))

        ident_values = [
            IdentValue.from_et(ive, context)
            for ive in et_element.iterfind("IDENT-VALUES/IDENT-VALUE")
        ]

        return ExpectedIdent(ident_values=ident_values, **kwargs)

    def _resolve_odxlinks(self, odxlinks: OdxLinkDatabase) -> None:
        pass

    def _resolve_snrefs(self, context: SnRefContext) -> None:
        pass
