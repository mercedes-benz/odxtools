# SPDX-License-Identifier: MIT
from dataclasses import dataclass
from typing import Any
from xml.etree import ElementTree

from .basicstructure import BasicStructure
from .diagcomm import DiagComm
from .diaglayers.diaglayer import DiagLayer
from .diagservice import DiagService
from .exceptions import odxraise, odxrequire
from .odxdoccontext import OdxDocContext
from .odxlink import OdxLinkDatabase, OdxLinkId, resolve_snref
from .outputparam import OutputParam
from .parameters.parameter import Parameter
from .singleecujob import SingleEcuJob
from .snrefcontext import SnRefContext


@dataclass(kw_only=True)
class IdentDesc:
    diag_comm_snref: str
    ident_if_snref: str

    # exactly one of the two attributes below must be defined
    out_param_if_snref: str | None = None
    out_param_if_snpathref: str | None = None

    @staticmethod
    def from_et(et_element: ElementTree.Element, context: OdxDocContext) -> "IdentDesc":
        diag_comm_snref = odxrequire(
            odxrequire(et_element.find("DIAG-COMM-SNREF")).attrib.get("SHORT-NAME"))
        ident_if_snref = odxrequire(
            odxrequire(et_element.find("IDENT-IF-SNREF")).attrib.get("SHORT-NAME"))
        out_param_if_snref = None
        if (out_param_if_snref_elem := et_element.find("OUT-PARAM-IF-SNREF")) is not None:
            out_param_if_snref = odxrequire(out_param_if_snref_elem.attrib.get("SHORT-NAME"))

        out_param_if_snpathref = None
        if (out_param_if_snpathref_elem := et_element.find("OUT-PARAM-IF-SNPATHREF")) is not None:
            out_param_if_snpathref = odxrequire(
                out_param_if_snpathref_elem.attrib.get("SHORT-NAME-PATH"))

        return IdentDesc(
            diag_comm_snref=diag_comm_snref,
            ident_if_snref=ident_if_snref,
            out_param_if_snref=out_param_if_snref,
            out_param_if_snpathref=out_param_if_snpathref,
        )

    def _build_odxlinks(self) -> dict[OdxLinkId, Any]:
        odxlinks: dict[OdxLinkId, Any] = {}

        return odxlinks

    def _resolve_odxlinks(self, odxlinks: OdxLinkDatabase) -> None:
        pass

    def _resolve_snrefs(self, context: SnRefContext) -> None:
        """Leave SNREFs unresolved until a DiagLayer is known.

        diag_comm_snref and out_param_if_sn(path)ref cannot be uniquely
        resolved ahead of time because an ECU-MEM-CONNECTOR can apply
        to multiple diagnostic layers; call get_diag_comm(diag_layer)
        or get_out_param_if(diag_layer) once the active layer is known.
        ident_if_snref is also left unresolved here because an ECU-MEM
        contains separate SESSION and DATABLOCK containers that may each
        define EXPECTED-IDENT or OWN-IDENT entries with the same short name.
        """

    def get_diag_comm(self, diag_layer: DiagLayer) -> DiagComm:
        return resolve_snref(self.diag_comm_snref, diag_layer.diag_comms, DiagComm)

    def get_out_param_if(self, diag_layer: DiagLayer) -> Parameter | OutputParam | None:
        if self.out_param_if_snref is not None:
            path_chunks = [self.out_param_if_snref]
        elif self.out_param_if_snpathref is not None:
            path_chunks = self.out_param_if_snpathref.split(".")
        else:
            odxraise(f"IDENT-DESC for DIAG-COMM '{self.diag_comm_snref}' specifies "
                     f"neither OUT-PARAM-IF-SNREF nor OUT-PARAM-IF-SNPATHREF")
            return None

        diag_comm = self.get_diag_comm(diag_layer)
        params: list[Parameter] | list[OutputParam]
        if isinstance(diag_comm, DiagService):
            if not diag_comm.positive_responses:
                odxraise(f"DIAG-SERVICE '{diag_comm.short_name}' has no positive responses")
                return None
            params = list(diag_comm.positive_responses[0].parameters)
        elif isinstance(diag_comm, SingleEcuJob):
            params = list(diag_comm.output_params)
        else:
            odxraise(f"IDENT-DESC references unsupported DIAG-COMM type {type(diag_comm).__name__}")
            return None

        for idx, chunk in enumerate(path_chunks):
            param = resolve_snref(chunk, params)
            if idx == len(path_chunks) - 1:
                if not isinstance(param, (Parameter, OutputParam)):
                    odxraise(f"Reference '{chunk}' points to a {type(param).__name__} "
                             f"object while expecting Parameter or OutputParam")
                    return None
                return param

            dop = getattr(param, "dop", None)
            if not isinstance(dop, BasicStructure):
                odxraise(f"Expected parameter '{chunk}' to have a BasicStructure DOP "
                         f"when resolving '{self.out_param_if_snpathref}', "
                         f"got {type(dop).__name__}")
                return None
            params = list(dop.parameters)

        odxraise(f"Could not resolve OUT-PARAM-IF path '{self.out_param_if_snpathref}'")
        return None
