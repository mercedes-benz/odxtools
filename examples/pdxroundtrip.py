#! /usr/bin/python3
#
# SPDX-License-Identifier: MIT
import argparse
import dataclasses
import io
import sys
from collections.abc import Iterator
from typing import Any

import odxtools
import odxtools.exceptions
from odxtools.database import Database
from odxtools.nameditemlist import ItemAttributeList
from odxtools.odxlink import OdxLinkRef


def database_content(db: Database) -> dict[str, Any]:
    """The parts of a database which are stored in a PDX file"""
    aux_files = {}
    for name, aux_file in db.auxiliary_files.items():
        aux_file.seek(0)
        aux_files[name] = aux_file.read()

    return {
        "short_name": db.short_name,
        "model_version": db.model_version,
        "diag_layer_containers": db.diag_layer_containers,
        "comparam_subsets": db.comparam_subsets,
        "comparam_specs": db.comparam_specs,
        "ecu_configs": db.ecu_configs,
        "vehicle_info_specs": db.vehicle_info_specs,
        "flashs": db.flashs,
        "multiple_ecu_job_specs": db.multiple_ecu_job_specs,
        "function_dictionaries": db.function_dictionaries,
        "auxiliary_files": aux_files,
    }


def diff_objects(a: Any,
                 b: Any,
                 path: str = "",
                 seen: set[tuple[int, int]] | None = None) -> Iterator[tuple[str, Any, Any]]:
    """Yield the path and both values of every difference between two objects

    Only the fields of dataclasses are considered: They represent the
    content of the file, while resolved references and other derived
    data are generally stored in ordinary attributes.
    """
    if seen is None:
        seen = set()

    if type(a) is not type(b):
        yield path, a, b
    elif dataclasses.is_dataclass(a):
        if (id(a), id(b)) in seen:
            return
        seen.add((id(a), id(b)))
        for field in dataclasses.fields(a):
            if (isinstance(a, OdxLinkRef) and field.name == "ref_docs" and
                    set(a.ref_docs) <= set(b.ref_docs)):
                # DOCREF is not written if it specifies a document
                # fragment which contains the reference.
                continue
            yield from diff_objects(
                getattr(a, field.name), getattr(b, field.name), f"{path}.{field.name}", seen)
    elif isinstance(a, ItemAttributeList):
        # match the items by name, so that a missing one does not
        # affect the comparison of its successors
        yield from diff_objects(dict(a.items()), dict(b.items()), path, seen)
    elif isinstance(a, dict):
        for key in [*a, *(k for k in b if k not in a)]:
            if key not in a or key not in b:
                yield f"{path}[{key!r}]", a.get(key), b.get(key)
            else:
                yield from diff_objects(a[key], b[key], f"{path}[{key!r}]", seen)
        order_a = [key for key in a if key in b]
        order_b = [key for key in b if key in a]
        if order_a != order_b:
            yield f"{path} (order)", order_a, order_b
    elif isinstance(a, (list, tuple)):
        for i in range(max(len(a), len(b))):
            if i >= len(a) or i >= len(b):
                yield f"{path}[{i}]", a[i] if i < len(a) else None, b[i] if i < len(b) else None
            else:
                yield from diff_objects(a[i], b[i], f"{path}[{i}]", seen)
    elif a != b and not (a != a and b != b):  # NaN is not equal to itself
        yield path, a, b


def round_trip(db: Database) -> Database:
    """Write a database to a PDX file in memory and load the result"""
    pdx_file = io.BytesIO()
    odxtools.write_pdx_file(pdx_file, db)

    result = Database()
    result.add_pdx_file(pdx_file)
    result.refresh()

    return result


def shorten(value: Any) -> str:
    text = repr(value)
    return text if len(text) <= 200 else f"{text[:200]}..."


def main() -> int:
    argparser = argparse.ArgumentParser(
        description="\n".join([
            "Load a PDX file, write it, load the result and report every",
            "difference between the two database objects.",
            "",
            "The exit code is 1 if there are differences. Data which is",
            "ignored when the input file is loaded cannot be detected.",
        ]),
        formatter_class=argparse.RawTextHelpFormatter,
    )
    argparser.add_argument("pdx_file", metavar="PDX_FILE", help="Path to the .pdx file to check")
    argparser.add_argument(
        "--no-strict", action="store_true", help="Load the PDX files in non-strict mode")
    args = argparser.parse_args()

    if args.no_strict:
        odxtools.exceptions.strict_mode = False
    db = odxtools.load_pdx_file(args.pdx_file)
    n = 0
    for path, original, reloaded in diff_objects(
            database_content(db), database_content(round_trip(db))):
        n += 1
        print(path)
        print(f"  original: {shorten(original)}")
        print(f"  reloaded: {shorten(reloaded)}")

    print(f"{n} difference(s) found in '{args.pdx_file}'")

    return 1 if n else 0


if __name__ == "__main__":
    if isinstance(sys.stdout, io.TextIOWrapper):
        # the values can contain characters which the console cannot display
        sys.stdout.reconfigure(errors="backslashreplace")
    sys.exit(main())
