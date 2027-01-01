# SPDX-License-Identifier: MIT
from dataclasses import dataclass, field
from typing import Any, cast
from xml.etree import ElementTree

from .audience import Audience
from .diagcomm import DiagComm
from .diaglayers.diaglayer import DiagLayer
from .direction import Direction
from .ecumem import EcuMem
from .element import NamedElement
from .exceptions import odxraise, odxrequire
from .flashclass import FlashClass
from .nameditemlist import NamedItemList
from .odxdoccontext import OdxDocContext
from .odxlink import OdxLinkDatabase, OdxLinkId, OdxLinkRef, resolve_snref
from .ownident import OwnIdent
from .session import Session
from .snrefcontext import SnRefContext
from .specialdatagroup import SpecialDataGroup
from .utils import dataclass_fields_asdict


@dataclass(kw_only=True)
class SessionDesc(NamedElement):
    partnumber: str | None = None
    priority: int | None = None
    session_snref: str
    diag_comm_snref: str | None = None
    flash_class_refs: list[OdxLinkRef] = field(default_factory=list)
    sdgs: list[SpecialDataGroup] = field(default_factory=list)
    audience: Audience | None = None
    own_ident: OwnIdent | None = None
    oid: str | None = None
    direction: Direction

    @property
    def session(self) -> Session:
        return self._session

    @property
    def flash_classes(self) -> NamedItemList[FlashClass]:
        return self._flash_classes

    def get_diag_comm(self, diag_layer: DiagLayer) -> DiagComm | None:
        if self.diag_comm_snref is None:
            return None

        return resolve_snref(self.diag_comm_snref, diag_layer.diag_comms, DiagComm)

    @staticmethod
    def from_et(et_element: ElementTree.Element, context: OdxDocContext) -> "SessionDesc":

        kwargs = dataclass_fields_asdict(NamedElement.from_et(et_element, context))

        partnumber = et_element.findtext("PARTNUMBER")
        priority = None
        if (priority_str := et_element.findtext("PRIORITY")) is not None:
            try:
                priority = int(priority_str)
            except Exception as e:
                odxraise(f"Cannot parse PRIORITY: {e}")
        session_snref = cast(str, None)
        if (session_snref_elem := odxrequire(et_element.find("SESSION-SNREF"))) is not None:
            session_snref = odxrequire(session_snref_elem.attrib.get("SHORT-NAME"))
        diag_comm_snref = None
        if (diag_comm_snref_elem := et_element.find("DIAG-COMM-SNREF")) is not None:
            diag_comm_snref = odxrequire(diag_comm_snref_elem.attrib.get("SHORT-NAME"))
        flash_class_refs = [
            OdxLinkRef.from_et(el, context)
            for el in et_element.iterfind("FLASH-CLASS-REFS/FLASH-CLASS-REF")
        ]
        sdgs = [SpecialDataGroup.from_et(sdge, context) for sdge in et_element.iterfind("SDGS/SDG")]
        audience = None
        if (audience_elem := et_element.find("AUDIENCE")) is not None:
            audience = Audience.from_et(audience_elem, context)
        own_ident = None
        if (own_ident_elem := et_element.find("OWN-IDENT")) is not None:
            own_ident = OwnIdent.from_et(own_ident_elem, context)
        direction_str = odxrequire(et_element.attrib.get("DIRECTION"))
        try:
            direction = Direction(direction_str)
        except ValueError:
            odxraise(f"Encountered unknown DIRECTION '{direction_str}'")
            direction = cast(Direction, None)
        oid = et_element.attrib.get("OID")

        return SessionDesc(
            partnumber=partnumber,
            priority=priority,
            session_snref=session_snref,
            diag_comm_snref=diag_comm_snref,
            flash_class_refs=flash_class_refs,
            sdgs=sdgs,
            audience=audience,
            own_ident=own_ident,
            direction=direction,
            oid=oid,
            **kwargs)

    def _build_odxlinks(self) -> dict[OdxLinkId, Any]:
        odxlinks: dict[OdxLinkId, Any] = {}

        if self.own_ident is not None:
            odxlinks.update(self.own_ident._build_odxlinks())

        return odxlinks

    def _resolve_odxlinks(self, odxlinks: OdxLinkDatabase) -> None:
        self._flash_classes = NamedItemList(
            [odxlinks.resolve(ref, FlashClass) for ref in self.flash_class_refs])

    def _resolve_snrefs(self, context: SnRefContext) -> None:
        # in non-strict mode, the ECU-MEM may be missing or of incorrect type
        sessions = context.ecu_mem.mem.sessions if isinstance(context.ecu_mem, EcuMem) else []
        self._session = resolve_snref(
            self.session_snref, sessions, Session, use_weakrefs=context.use_weakrefs)

        # diag_comm_snref cannot be uniquely resolved ahead of time as
        # it depends on the diag layer which is used; call
        # get_diag_comm(diag_layer) once the active layer is known.
