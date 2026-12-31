# SPDX-License-Identifier: MIT

import contextlib
import io
import unittest
from argparse import Namespace
from types import ModuleType
from unittest.mock import MagicMock, patch

import odxtools.cli.compare as compare
import odxtools.cli.decode as decode
import odxtools.cli.find as find
import odxtools.cli.list as list_tool
import odxtools.cli.snoop as snoop
from odxtools.diaglayers.hierarchyelement import HierarchyElement

browse: ModuleType | None
try:
    import odxtools.cli.browse as browse
except ImportError:
    browse = None


class UtilFunctions:

    @staticmethod
    def run_list_tool(path_to_pdx_file: str = "./examples/somersault.pdx",
                      no_strict: bool = False,
                      ecu_variants: list[str] | None = None,
                      print_neg_responses: bool = False,
                      ecu_services: list[str] | None = None,
                      print_params: bool = False,
                      print_dops: bool = False,
                      print_all: bool = False,
                      dump_database: bool = False) -> None:
        list_args = Namespace(
            pdx_file=path_to_pdx_file,
            no_strict=no_strict,
            variants=ecu_variants,
            global_negative_responses=print_neg_responses,
            services=ecu_services,
            params=print_params,
            dops=print_dops,
            all=print_all,
            dump_database=dump_database)

        list_tool.run(list_args)

    @staticmethod
    def run_decode_tool(
        data: str,
        decode_data: bool = False,
        path_to_pdx_file: str = "./examples/somersault.pdx",
        ecu_variants: list[str] | None = None,
    ) -> None:
        decode_args = Namespace(
            pdx_file=path_to_pdx_file, variants=ecu_variants, data=data, decode=decode_data)

        decode.run(decode_args)

    @staticmethod
    def run_find_tool(service_names: list[str],
                      path_to_pdx_file: str = "./examples/somersault.pdx",
                      ecu_variants: list[str] | None = None,
                      allow_unknown_bit_lengths: bool = False,
                      verbose: bool = False) -> None:
        find_args = Namespace(
            pdx_file=path_to_pdx_file,
            variants=ecu_variants,
            service_names=service_names,
            relaxed_output=allow_unknown_bit_lengths,
            verbose=verbose)

        find.run(find_args)

    @staticmethod
    def run_compare_tool(path_to_pdx_file: str = "./examples/somersault.pdx",
                         no_strict: bool = False,
                         ecu_variants: list[str] | None = None,
                         database: list[str] | None = None,
                         verbose: bool = False) -> None:

        compare_args = Namespace(
            pdx_file=path_to_pdx_file,
            no_strict=no_strict,
            variants=ecu_variants,
            database=database,
            verbose=verbose)

        compare.run(compare_args)


class TestCommandLineTools(unittest.TestCase):

    def test_list_tool(self) -> None:

        UtilFunctions.run_list_tool()
        UtilFunctions.run_list_tool(no_strict=True)
        UtilFunctions.run_list_tool(ecu_variants=["somersault"])
        UtilFunctions.run_list_tool(print_neg_responses=True)
        UtilFunctions.run_list_tool(print_params=True)
        UtilFunctions.run_list_tool(print_dops=True)
        UtilFunctions.run_list_tool(print_all=True)
        UtilFunctions.run_list_tool(dump_database=True)
        UtilFunctions.run_list_tool(ecu_services=["session_start"])

    def test_decode_tool(self) -> None:

        UtilFunctions.run_decode_tool(data="3E00")
        UtilFunctions.run_decode_tool(data="3e00")
        UtilFunctions.run_decode_tool(data="3E 00", decode_data=True)
        UtilFunctions.run_decode_tool(data="3E 00", ecu_variants=["somersault_lazy"])
        UtilFunctions.run_decode_tool(data="3E 00")

    def test_decode_hex_to_binary(self) -> None:
        for data in ("3E 00", "3E00", "0x3E 0x00", "0x3E00", "0X3e 0X00", "3e,00", "3E:00", "3E-00",
                     " 3E 00 "):
            self.assertEqual(decode.hex_to_binary(data), bytes([0x3E, 0x00]), data)

        for data in ("0x3 0x0", "10x200", "0x", "0x 3E", "3G 0Z", "garbage", "3 E 00", ",,,", ":::",
                     "---"):
            with self.assertRaises(ValueError, msg=data):
                decode.hex_to_binary(data)

    def test_find_tool(self) -> None:
        UtilFunctions.run_find_tool(service_names=["headstand"])
        UtilFunctions.run_find_tool(service_names=["headstand"], allow_unknown_bit_lengths=True)
        UtilFunctions.run_find_tool(
            service_names=["headstand"], allow_unknown_bit_lengths=True, verbose=True)

    def test_find_tool_overlapping_service_names(self) -> None:
        # "session_start" matches both search terms, but each ECU
        # ought to be listed only once
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            UtilFunctions.run_find_tool(service_names=["session_start", "session"])

        lines = output.getvalue().splitlines()
        # one heading for session_start and one for session_stop
        self.assertEqual(lines.count("somersault_lazy, somersault_assiduous"), 2)
        self.assertNotIn("somersault_lazy, somersault_lazy", output.getvalue())

    def test_compare_tool(self) -> None:

        UtilFunctions.run_compare_tool()
        UtilFunctions.run_compare_tool(database=["./examples/somersault_modified.pdx"])
        UtilFunctions.run_compare_tool(no_strict=True)
        UtilFunctions.run_compare_tool(
            database=["./examples/somersault_modified.pdx"], verbose=True)
        UtilFunctions.run_compare_tool(
            database=["./examples/somersault_modified.pdx"], ecu_variants=["somersault_lazy"])
        UtilFunctions.run_compare_tool(ecu_variants=[
            "somersault_lazy", "somersault_assiduous", "somersault_young", "somersault_old"
        ])
        UtilFunctions.run_compare_tool(ecu_variants=["somersault_lazy", "somersault_assiduous"])

    @unittest.skipIf(browse is None, "importing the browse tool failed")
    # browse is an interactive tool, so we need to mock a few
    # functions to make PyInquirer reliably bail out
    @patch("sys.stdout.isatty", return_value=False)
    def test_browse_tool(self, pi_prompt: MagicMock) -> None:
        assert browse is not None
        browse_args = Namespace(pdx_file="./examples/somersault.pdx")
        with self.assertRaises(SystemError):
            # browse can only be run interactively
            browse.run(browse_args)

    def test_cli_bytearray_helpers(self) -> None:
        self.assertEqual(decode.get_display_value(bytearray(b"\x01\x02")), "01 02")

        from odxtools.loadfile import load_pdx_file

        odxdb = load_pdx_file("./examples/somersault.pdx")
        decode.print_summary(odxdb, data=bytearray(b"\x3e\x00"), decode=True)

    def test_snoop_handle_telegram_snapshots_bytearray_request(self) -> None:
        from odxtools.loadfile import load_pdx_file

        odxdb = load_pdx_file("./examples/somersault.pdx")
        buf = io.StringIO()
        with (patch.object(snoop, "odx_diag_layer",
                           odxdb.ecus[0]), patch.object(snoop, "last_request", None),
              patch.object(snoop, "ecu_tx_id", 2), contextlib.redirect_stdout(buf)):
            request_buf = bytearray(b"\x3e\x00")
            snoop.handle_telegram(1, request_buf)
            request_buf[:] = b"\x00\x00"

            self.assertIs(type(snoop.last_request), bytes)
            self.assertEqual(snoop.last_request, b"\x3e\x00")

            snoop.handle_telegram(2, bytearray(b"\x7e\x00"))

        output = buf.getvalue()
        self.assertIn("positive response tester_present", output)
        self.assertNotIn("unrecognized response", output)

    def test_snoop_without_can_ids(self) -> None:
        # e.g., an ECU which is only reachable via DoIP does not
        # specify any CAN IDs
        snoop_args = Namespace(
            pdx_file="./examples/somersault.pdx",
            variant="somersault_lazy",
            protocol=None,
            rx=None,
            tx=None,
            active=False,
            channel=None)
        candump = io.StringIO("  vcan0  07B   [8]  02 3E 00 AA AA AA AA AA\n")
        buf = io.StringIO()
        with (patch("sys.stdin", candump), contextlib.redirect_stdout(buf),
              patch.object(HierarchyElement, "get_can_receive_id", return_value=None),
              patch.object(HierarchyElement, "get_can_send_id", return_value=None),
              patch.multiple(
                  snoop, odx_diag_layer=None, last_request=None, ecu_rx_id=None, ecu_tx_id=None)):
            with self.assertRaises(SystemExit):
                snoop.run(snoop_args)
            self.assertIn("Could not determine a CAN receive ID.", buf.getvalue())

            # the active mode needs a send ID, the passive one does not
            snoop_args.rx = "0x7b"
            snoop_args.active = True
            with self.assertRaises(SystemExit):
                snoop.run(snoop_args)
            self.assertIn("Could not determine a CAN send ID.", buf.getvalue())

            snoop_args.active = False
            snoop.run(snoop_args)
            self.assertIn("request tester_present", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
