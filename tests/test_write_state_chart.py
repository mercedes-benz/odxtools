# SPDX-License-Identifier: MIT
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from odxtools.database import Database
from odxtools.externalaccessmethod import ExternalAccessMethod
from odxtools.loadfile import load_pdx_file
from odxtools.nameditemlist import NamedItemList
from odxtools.odxlink import OdxLinkId
from odxtools.state import State
from odxtools.statechart import StateChart
from odxtools.statetransition import StateTransition
from odxtools.writepdxfile import write_pdx_file


class TestWriteStateChart(unittest.TestCase):

    def test_write_state_transition_external_access_method(self) -> None:
        # use a private copy of the database because it gets modified
        db = load_pdx_file("./examples/somersault.pdx")
        dlr = db.diag_layers.somersault_base_variant.diag_layer_raw
        doc_frags = dlr.odx_id.doc_fragments

        def odx_id(local_id: str) -> OdxLinkId:
            return OdxLinkId(f"somersault.SC.{local_id}", doc_frags)

        dlr.state_charts.append(
            StateChart(
                short_name="flip_chart",
                odx_id=odx_id("flip_chart"),
                semantic="SESSION",
                start_state_snref="standing",
                states=NamedItemList([
                    State(short_name="standing", odx_id=odx_id("standing")),
                    State(short_name="flipping", odx_id=odx_id("flipping")),
                ]),
                state_transitions=[
                    StateTransition(
                        short_name="take_off",
                        odx_id=odx_id("take_off"),
                        source_snref="standing",
                        target_snref="flipping",
                        external_access_method=ExternalAccessMethod(
                            short_name="trampoline",
                            odx_id=odx_id("take_off.trampoline"),
                            method="jump & flip")),
                    StateTransition(
                        short_name="land",
                        odx_id=odx_id("land"),
                        source_snref="flipping",
                        target_snref="standing"),
                ]))

        with TemporaryDirectory() as tmp_dir:
            pdx_path = Path(tmp_dir) / "out.pdx"
            write_pdx_file(str(pdx_path), db)
            pdx_data = BytesIO(pdx_path.read_bytes())

        # load the written file from memory: a loaded database keeps
        # the auxiliary files of its PDX archive open
        db2 = Database()
        db2.add_pdx_file(pdx_data)
        db2.refresh()

        chart2 = db2.diag_layers.somersault_base_variant.diag_layer_raw.state_charts.flip_chart
        take_off, land = chart2.state_transitions

        eam = take_off.external_access_method
        assert eam is not None
        self.assertEqual(eam.short_name, "trampoline")
        self.assertEqual(eam.odx_id.local_id, "somersault.SC.take_off.trampoline")
        self.assertEqual(eam.method, "jump & flip")
        self.assertEqual(take_off.target_state.short_name, "flipping")
        self.assertIsNone(land.external_access_method)


if __name__ == "__main__":
    unittest.main()
