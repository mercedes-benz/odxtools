# SPDX-License-Identifier: MIT
from dataclasses import dataclass
from xml.etree import ElementTree

from .element import IdentifiableElement
from .odxdoccontext import OdxDocContext
from .odxlink import OdxLinkDatabase
from .snrefcontext import SnRefContext
from .utils import dataclass_fields_asdict


@dataclass(kw_only=True)
class SpecialDataGroupCaption(IdentifiableElement):

    @staticmethod
    def from_et(et_element: ElementTree.Element,
                context: OdxDocContext) -> "SpecialDataGroupCaption":
        kwargs = dataclass_fields_asdict(IdentifiableElement.from_et(et_element, context))

        return SpecialDataGroupCaption(**kwargs)

    def _resolve_odxlinks(self, odxlinks: OdxLinkDatabase) -> None:
        pass

    def _resolve_snrefs(self, context: SnRefContext) -> None:
        pass
