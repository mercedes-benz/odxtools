# SPDX-License-Identifier: MIT
import argparse
import re

from ..database import Database
from ..diagservice import DiagService
from ..exceptions import odxraise
from ..odxtypes import ByteSequence, ParameterValue
from ..singleecujob import SingleEcuJob
from . import _parser_utils
from ._parser_utils import SubparsersList

# name of the tool
_odxtools_tool_name_ = "decode"


def get_display_value(v: ParameterValue) -> str:
    if isinstance(v, (bytes, bytearray)):
        return v.hex(" ")
    elif isinstance(v, int):
        return f"{v} (0x{v:x})"
    else:
        return str(v)


def print_summary(
    odxdb: Database,
    ecu_variants: list[str] | None = None,
    data: ByteSequence = b'',
    decode: bool = False,
) -> None:
    ecu_names = ecu_variants if ecu_variants else [ecu.short_name for ecu in odxdb.ecus]
    service_db: dict[str, DiagService] = {}
    service_ecus: dict[str, list[str]] = {}
    for ecu_name in ecu_names:
        ecu = odxdb.ecus.get(ecu_name)
        if not ecu:
            print(f"The ECU variant '{ecu_name}' could not be found!")
            continue
        if data:
            found_services = ecu._find_services_for_uds(data)
            for found_service in found_services:
                ecu_names = service_ecus.get(found_service.short_name, [])
                ecu_names.append(ecu_name)
                service_ecus[found_service.short_name] = ecu_names
                service_db[found_service.short_name] = found_service

    print(f"Binary data: {data.hex(' ')}")
    for service_name, ecu_names in service_ecus.items():
        service = service_db[service_name]
        if isinstance(service, DiagService):
            print(
                f"Decoded by service '{service.short_name}' (decoding ECUs: {', '.join(ecu_names)})"
            )
        elif isinstance(service, SingleEcuJob):
            print(
                f"Decoded by single ECU job '{service.short_name}' (decoding ECUs: {', '.join(ecu_names)})"
            )
        else:
            print(f"Decoded by unknown diagnostic communication: '{service.short_name}' "
                  f"(decoding ECUs: {', '.join(ecu_names)})")

        if decode:
            if data is None:
                odxraise("Data is required for decoding")

            decoded = service.decode_message(data)
            print(f"Decoded data:")
            for param_name, param_value in decoded.param_dict.items():
                print(f"  {param_name}={get_display_value(param_value)}")


def add_subparser(subparsers: SubparsersList) -> None:
    parser = subparsers.add_parser(
        "decode",
        description="\n".join([
            "Decode request by hex-data",
            "",
            "Examples:",
            "  For displaying the service associated with the request 10 01 & decoding it:",
            "    odxtools decode ./path/to/database.pdx -D -d '10 01'",
            "  For displaying the service associated with the request 10 01, without decoding it:",
            "    odxtools decode ./path/to/database.pdx -d '10 01'",
            "  For more information use:",
            "    odxtools decode -h",
        ]),
        help="Find & print service by hex-data. Can also decode the hex-data to its named parameters.",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    _parser_utils.add_pdx_argument(parser)

    parser.add_argument(
        "-v",
        "--variants",
        nargs=1,
        metavar="VARIANT",
        required=False,
        help="Specifies which ECU variants should be included.",
        default="all",
    )

    parser.add_argument(
        "-d",
        "--data",
        metavar="DATA",
        required=True,
        help="Specify data of hex request",
    )

    parser.add_argument(
        "-D",
        "--decode",
        action="store_true",
        required=False,
        help="Decode the given hex data",
    )


def hex_to_binary(data_str: str) -> bytes:
    """Convert hex bytes like "3E 00", "0x3E 0x00" or "01,02" to bytes

    Values may be separated by whitespace, commas, colons or dashes and may
    start with "0x". Anything else is an error instead of being dropped.
    """
    result = bytearray()
    for token in re.split(r"[\s,:-]+", data_str.strip()):
        if not token:
            continue
        if token[:2] in ("0x", "0X"):
            token = token[2:]
            if not token:
                raise ValueError(f"Empty hex value in '{data_str}'")
        result += bytes.fromhex(token)

    if data_str.strip() and not result:
        raise ValueError(f"No hex values found in '{data_str}'")

    return bytes(result)


def run(args: argparse.Namespace) -> None:
    data = hex_to_binary(args.data)
    odxdb = _parser_utils.load_file(args)
    variants = args.variants

    print_summary(
        odxdb,
        ecu_variants=None if variants == "all" else variants,
        data=data,
        decode=args.decode,
    )
