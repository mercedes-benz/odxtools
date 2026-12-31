# SPDX-License-Identifier: MIT
import io
import unittest
from contextlib import redirect_stdout
from dataclasses import dataclass
from typing import Any
from unittest.mock import patch

from examples.pdxroundtrip import diff_objects, main
from odxtools.nameditemlist import NamedItemList
from odxtools.odxlink import DocType, OdxDocFragment, OdxLinkRef
from odxtools.statetransitionref import StateTransitionRef


@dataclass
class Node:
    short_name: str
    value: Any = None


class TestPdxRoundTrip(unittest.TestCase):

    def _run_main(self) -> tuple[int, str]:
        stdout = io.StringIO()
        with patch("sys.argv", ["pdxroundtrip.py", "./examples/somersault.pdx"]), \
             redirect_stdout(stdout):
            exit_code = main()
        return exit_code, stdout.getvalue()

    def test_somersault_is_preserved(self) -> None:
        exit_code, output = self._run_main()
        self.assertEqual(output, "0 difference(s) found in './examples/somersault.pdx'\n")
        self.assertEqual(exit_code, 0)

    def test_lost_attributes_are_reported(self) -> None:
        # a writer which forgets all boolean XML attributes
        with patch("odxtools.writepdxfile.make_bool_xml_attrib", return_value=""):
            exit_code, output = self._run_main()
        self.assertEqual(exit_code, 1)
        self.assertIn(".is_development_raw\n  original: False\n  reloaded: None\n", output)

    def test_diff_named_items(self) -> None:
        x, y, z = Node("x", 1), Node("y", 2), Node("z", 3)

        # a missing item does not affect the ones after it
        self.assertEqual(
            list(diff_objects(NamedItemList([x, y, z]), NamedItemList([y, z]))),
            [("['x']", x, None)])
        self.assertEqual(
            list(diff_objects(NamedItemList([x, y]), NamedItemList([y, x]))),
            [(" (order)", ["x", "y"], ["y", "x"])])

    def test_diff_values(self) -> None:
        self.assertEqual(list(diff_objects([1, 2], [1])), [("[1]", 2, None)])
        self.assertEqual(list(diff_objects(Node("x", 1), Node("x", 1.0))), [(".value", 1, 1.0)])
        self.assertEqual(list(diff_objects(float("nan"), float("nan"))), [])

    def test_diff_cyclic_objects(self) -> None:
        a, b = Node("x"), Node("x")
        a.value, b.value = [a, 1], [b, 2]
        self.assertEqual(list(diff_objects(a, b)), [(".value[1]", 1, 2)])

    def test_diff_references(self) -> None:
        container = OdxDocFragment("container", DocType.CONTAINER)
        layer = OdxDocFragment("layer", DocType.LAYER)
        other = OdxDocFragment("other", DocType.LAYER)

        # a redundant DOCREF is not written
        explicit = OdxLinkRef("id", (container,))
        implicit = OdxLinkRef("id", (container, layer))
        self.assertEqual(list(diff_objects(explicit, implicit)), [])

        self.assertNotEqual(list(diff_objects(OdxLinkRef("id", (other,)), implicit)), [])
        self.assertNotEqual(list(diff_objects(OdxLinkRef("id2", (container,)), implicit)), [])

        # references can exhibit additional content
        conditional = StateTransitionRef("id", (container,), value="1", in_param_if_snref="param")
        unconditional = StateTransitionRef("id", (container, layer))
        self.assertEqual(
            list(diff_objects(conditional, unconditional)), [(".value", "1", None),
                                                             (".in_param_if_snref", "param", None)])


if __name__ == "__main__":
    unittest.main()
