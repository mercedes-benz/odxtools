# SPDX-License-Identifier: MIT
import pickle
import unittest
from dataclasses import dataclass

import odxtools
import odxtools.exceptions
from odxtools.exceptions import OdxError
from odxtools.loadfile import load_pdx_file
from odxtools.nameditemlist import NamedItemList
from odxtools.odxlink import OdxLinkRef

odxdb = load_pdx_file("./examples/somersault.pdx")

# use the diag layer container's document fragments as the default for
# resolving references
container_doc_frags = odxdb.diag_layer_containers.somersault.odx_id.doc_fragments


class TestStrictMode(unittest.TestCase):

    def test_strict_mode(self) -> None:
        # by default, we must be in strict mode
        self.assertTrue(odxtools.exceptions.strict_mode)

        # in strict mode, odxraise() must raise OdxError ...
        with self.assertRaises(OdxError):
            odxtools.exceptions.odxraise()
        # ... odxassert() must raise OdxError for failed
        # assertions ...
        odxtools.exceptions.odxassert(True)  # nothing happens
        with self.assertRaises(OdxError):
            odxtools.exceptions.odxassert(False)
        # ... and odxrequire() raises OdxError if passed `None` and
        # passes through everything else.
        with self.assertRaises(OdxError):
            odxtools.exceptions.odxrequire(None)
        self.assertEqual(odxtools.exceptions.odxrequire(123), 123)

        # change to non-strict mode
        odxtools.exceptions.strict_mode = False

        # in non-strict mode none of the above functions raises anything
        odxtools.exceptions.odxraise()
        odxtools.exceptions.odxassert(True)  # nothing happens
        odxtools.exceptions.odxassert(False)
        odxtools.exceptions.odxrequire(None)
        self.assertEqual(odxtools.exceptions.odxrequire(123), 123)

        # go back to strict mode
        odxtools.exceptions.strict_mode = True


class TestDataObjectProperty(unittest.TestCase):

    def test_bit_length(self) -> None:
        self.dop = odxdb.odxlinks.resolve(
            OdxLinkRef("somersault.DOP.num_flips", container_doc_frags))
        self.assertEqual(self.dop.get_static_bit_length(), 8)

    def test_convert_physical_to_internal(self) -> None:
        self.dop = odxdb.odxlinks.resolve(OdxLinkRef("somersault.DOP.boolean", container_doc_frags))
        self.assertEqual(self.dop.compu_method.convert_physical_to_internal("false"), 0)
        self.assertEqual(self.dop.compu_method.convert_physical_to_internal("true"), 1)


class TestComposeUDS(unittest.TestCase):

    def test_encode_with_coded_const(self) -> None:
        request = odxdb.odxlinks.resolve(
            OdxLinkRef("somersault.RQ.tester_present", container_doc_frags))
        self.assertEqual(bytes(request.encode()), 0x3E00.to_bytes(2, "big"))

    def test_encode_with_texttable(self) -> None:
        request = odxdb.odxlinks.resolve(
            OdxLinkRef("somersault.RQ.set_operation_params", container_doc_frags))
        self.assertEqual(
            bytes(request.encode(**{"use_fire_ring": "true"})), 0xBD01.to_bytes(2, "big"))
        self.assertEqual(bytes(request.encode(use_fire_ring="false")), 0xBD00.to_bytes(2, "big"))

    def test_encode_response_with_matching_request_param_and_structure(self) -> None:
        request = odxdb.odxlinks.resolve(
            OdxLinkRef("somersault.RQ.do_forward_flips", container_doc_frags))
        response = odxdb.odxlinks.resolve(
            OdxLinkRef("somersault.PR.happy_forward", container_doc_frags))

        coded_request = request.encode(forward_soberness_check=0x12, num_flips=12)
        self.assertEqual(bytes(coded_request), bytes.fromhex("ba120c"))
        coded_response = response.encode(yeha_level=3, coded_request=coded_request)
        self.assertEqual(bytes(coded_response), bytes.fromhex("faba03"))

    def test_is_response_pending_accepts_bytes_and_bytearray(self) -> None:
        from odxtools.uds import is_response_pending

        self.assertTrue(is_response_pending(b"\x7f\x22\x78", request_sid=0x22))
        self.assertTrue(is_response_pending(bytearray(b"\x7f\x22\x78"), request_sid=0x22))
        self.assertFalse(is_response_pending(bytearray(b"\x7f\x22\x11"), request_sid=0x22))


@dataclass
class X:
    short_name: str
    value: int


class TestNamedItemList(unittest.TestCase):

    def test_in_place_addition(self) -> None:
        foo = NamedItemList([X("hello", 0)])
        original = foo

        foo += [X("world", 1), X("hello", 2)]

        self.assertIs(foo, original)
        self.assertEqual(list(foo), [X("hello", 0), X("world", 1), X("hello", 2)])
        self.assertEqual(foo.hello, X("hello", 0))
        self.assertEqual(foo.world, X("world", 1))
        self.assertEqual(foo["hello_2"], X("hello", 2))
        self.assertEqual(list(foo.keys()), ["hello", "world", "hello_2"])

    def test_in_place_addition_from_generator(self) -> None:
        foo = NamedItemList([X("hello", 0)])

        foo += (X(name, value) for value, name in enumerate(["world", "sort"], start=1))

        self.assertEqual(foo.world, X("world", 1))
        self.assertEqual(foo["sort_2"], X("sort", 2))
        self.assertEqual(list(foo.values()), list(foo))

    def test_in_place_addition_to_self(self) -> None:
        foo = NamedItemList([X("hello", 0), X("world", 1)])
        original_items = list(foo)

        foo += foo

        self.assertEqual(list(foo), original_items * 2)
        self.assertEqual(list(foo.keys()), ["hello", "world", "hello_2", "world_2"])
        self.assertEqual(foo.hello_2, X("hello", 0))
        self.assertEqual(foo.world_2, X("world", 1))

    def test_in_place_addition_empty(self) -> None:
        foo = NamedItemList([X("hello", 0)])
        original = foo

        foo += []

        self.assertIs(foo, original)
        self.assertEqual(list(foo), [X("hello", 0)])
        self.assertEqual(foo.hello, X("hello", 0))
        self.assertEqual(list(foo.keys()), ["hello"])

    def test_NamedItemList(self) -> None:
        foo = NamedItemList([X("hello", 0), X("world", 1)])

        pickled_foo = pickle.dumps(foo)
        unpickled_foo = pickle.loads(pickled_foo)

        # Test with the original object
        self._test_NamedItemList_functionality(foo)
        # Test with the pickled object
        self._test_NamedItemList_functionality(unpickled_foo)

    def _test_NamedItemList_functionality(self, foo: NamedItemList[X]) -> None:
        self.assertEqual(foo.hello, X("hello", 0))
        self.assertEqual(foo[0], X("hello", 0))
        self.assertEqual(foo[1], X("world", 1))
        self.assertEqual(foo[:1], [X("hello", 0)])
        self.assertEqual(foo[-1:], [X("world", 1)])
        with self.assertRaises(IndexError):
            foo[2]
        self.assertEqual(foo["hello"], X("hello", 0))
        self.assertEqual(foo["world"], X("world", 1))
        self.assertEqual(foo.hello, X("hello", 0))
        self.assertEqual(foo.world, X("world", 1))

        foo.append(X("hello", 2))
        self.assertEqual(foo[2], X("hello", 2))
        self.assertEqual(foo["hello"], X("hello", 0))
        self.assertEqual(foo["hello_2"], X("hello", 2))
        self.assertEqual(foo.hello, X("hello", 0))
        self.assertEqual(foo.hello_2, X("hello", 2))

        # try to append an item that cannot be mapped to a name
        with self.assertRaises(OdxError):
            foo.append((0, 3))  # type: ignore[arg-type]

        # add a keyword identifier
        foo.append(X("as", 3))
        self.assertEqual(foo[3], X("as", 3))
        self.assertEqual(foo["_as"], X("as", 3))
        self.assertEqual(foo._as, X("as", 3))

        # add an object whose name conflicts with a method of the class
        foo.append(X("sort", 4))
        self.assertEqual(foo[4], X("sort", 4))
        self.assertEqual(foo["sort_2"], X("sort", 4))
        self.assertEqual(foo.sort_2, X("sort", 4))

        # test the get() function
        self.assertEqual(foo.get(0), X("hello", 0))
        self.assertEqual(foo.get(1234), None)
        self.assertEqual(foo.get(1234, X("foo", 5678)), X("foo", 5678))

        self.assertEqual(foo.get("hello"), X("hello", 0))
        self.assertEqual(foo.get("dunno"), None)
        self.assertEqual(foo.get("dunno", X("woho!", 0)), X("woho!", 0))

        # ensure that we can iterate over NamedItemList objects
        for x in foo:
            self.assertTrue(x in foo)

        # make sure that the keys(), values() and items() exist
        self.assertEqual(set(foo.keys()), {"hello", "world", "hello_2", "_as", "sort_2"})
        self.assertEqual(len(foo.items()), len(foo))
        self.assertEqual(len(foo.values()), len(foo))

        # ensure that mypy accepts NamedItemList objects where List
        # objects are expected
        def bar(x: list[X]) -> None:
            pass

        bar(foo)

    def test_remove_equal_item_preserves_remaining_alias(self) -> None:
        first = X("duplicate", 1)
        second = X("duplicate", 1)
        foo = NamedItemList([first, second])

        foo.remove(X("duplicate", 1))

        self.assertEqual(len(foo), 1)
        self.assertIs(foo[0], second)
        self.assertIs(foo["duplicate_2"], second)
        self.assertEqual(list(foo.keys()), ["duplicate_2"])

    def test_pop_equal_last_item_preserves_remaining_alias(self) -> None:
        first = X("duplicate", 1)
        second = X("duplicate", 1)
        foo = NamedItemList([first, second])

        self.assertIs(foo.pop(), second)

        self.assertEqual(len(foo), 1)
        self.assertIs(foo[0], first)
        self.assertIs(foo.duplicate, first)
        self.assertEqual(list(foo.keys()), ["duplicate"])

    def test_pop_equal_first_item_preserves_remaining_alias(self) -> None:
        first = X("duplicate", 1)
        second = X("duplicate", 1)
        foo = NamedItemList([first, second])

        self.assertIs(foo.pop(0), first)

        self.assertEqual(len(foo), 1)
        self.assertIs(foo[0], second)
        self.assertIs(foo.duplicate_2, second)
        self.assertEqual(list(foo.keys()), ["duplicate_2"])

    def test_pop_repeated_instance_preserves_primary_alias(self) -> None:
        item = X("duplicate", 1)
        foo = NamedItemList([item, item])

        self.assertIs(foo.pop(), item)

        self.assertEqual(len(foo), 1)
        self.assertIs(foo.duplicate, item)
        self.assertEqual(list(foo.keys()), ["duplicate"])
        self.assertEqual(list(foo.values()), [item])

    def test_remove_missing_item_preserves_aliases(self) -> None:
        item = X("present", 1)
        foo = NamedItemList([item])

        with self.assertRaises(ValueError):
            foo.remove(X("missing", 2))

        self.assertEqual(len(foo), 1)
        self.assertIs(foo[0], item)
        self.assertIs(foo.present, item)
        self.assertEqual(list(foo.keys()), ["present"])

    def test_pop_invalid_index_preserves_aliases(self) -> None:
        item = X("present", 1)
        foo = NamedItemList([item])

        with self.assertRaises(IndexError):
            foo.pop(3)

        self.assertEqual(len(foo), 1)
        self.assertIs(foo[0], item)
        self.assertIs(foo.present, item)
        self.assertEqual(list(foo.keys()), ["present"])

    def test_del_item_removes_alias(self) -> None:
        hello = X("hello", 0)
        world = X("world", 1)
        foo = NamedItemList([hello, world])

        del foo[0]

        self.assertEqual(list(foo), [world])
        self.assertEqual(list(foo.keys()), ["world"])
        self.assertIsNone(foo.get("hello"))
        with self.assertRaises(AttributeError):
            _ = foo.hello
        self.assertEqual(foo, NamedItemList([world]))

    def test_del_slice_removes_aliases(self) -> None:
        foo = NamedItemList([X("a", 0), X("b", 1), X("c", 2), X("a", 3)])

        del foo[::2]

        self.assertEqual(list(foo), [X("b", 1), X("a", 3)])
        self.assertEqual(list(foo.keys()), ["b", "a_2"])
        self.assertEqual(foo.a_2, X("a", 3))

    def test_del_invalid_index_preserves_aliases(self) -> None:
        item = X("present", 1)
        foo = NamedItemList([item])

        with self.assertRaises(IndexError):
            del foo[3]

        self.assertEqual(list(foo.keys()), ["present"])

    def test_set_item_replaces_alias(self) -> None:
        hello = X("hello", 0)
        world = X("world", 1)
        foo = NamedItemList([hello, world])

        foo[0] = X("sort", 2)

        self.assertEqual(list(foo), [X("sort", 2), world])
        self.assertEqual(list(foo.keys()), ["world", "sort_2"])
        self.assertEqual(foo.sort_2, X("sort", 2))
        self.assertIsNone(foo.get("hello"))

        # replacing an item by one with the same name reuses the name
        foo[1] = X("world", 3)
        self.assertEqual(foo.world, X("world", 3))
        self.assertEqual(list(foo.values()), [X("sort", 2), X("world", 3)])

    def test_set_slice_replaces_aliases(self) -> None:
        foo = NamedItemList([X("a", 0), X("b", 1), X("c", 2)])

        foo[1:] = [X("d", 3)]

        self.assertEqual(list(foo), [X("a", 0), X("d", 3)])
        self.assertEqual(list(foo.keys()), ["a", "d"])

        foo[:] = foo
        self.assertEqual(list(foo), [X("a", 0), X("d", 3)])
        self.assertEqual(list(foo.keys()), ["a", "d"])

    def test_set_invalid_item_preserves_aliases(self) -> None:
        item = X("present", 1)
        foo = NamedItemList([item])

        with self.assertRaises(IndexError):
            foo[3] = X("other", 2)
        with self.assertRaises(ValueError):
            foo[::2] = [X("other", 2), X("more", 3)]
        with self.assertRaises(OdxError):
            foo[0] = None  # type: ignore[call-overload]

        self.assertEqual(list(foo), [item])
        self.assertEqual(list(foo.keys()), ["present"])

    def test_set_unnameable_item_preserves_list(self) -> None:
        item = X("present", 1)
        foo = NamedItemList([item])

        with self.assertRaises(OdxError):
            foo[0] = X("", 2)
        with self.assertRaises(OdxError):
            foo[:] = [X("other", 3), X("", 4)]

        self.assertEqual(list(foo), [item])
        self.assertEqual(list(foo.keys()), ["present"])

    def test_insert_none_is_rejected(self) -> None:
        item = X("present", 1)
        foo = NamedItemList([item])

        with self.assertRaises(OdxError):
            foo.insert(0, None)  # type: ignore[arg-type]

        self.assertEqual(list(foo), [item])

    def test_imul_updates_aliases(self) -> None:
        item = X("a", 0)
        foo = NamedItemList([item])

        foo *= 2
        self.assertEqual(list(foo), [item, item])
        self.assertEqual(list(foo.keys()), ["a", "a_2"])

        foo *= 0
        self.assertEqual(list(foo), [])
        self.assertEqual(list(foo.keys()), [])


class TestNavigation(unittest.TestCase):

    def test_find_ecu_by_name(self) -> None:
        with self.assertRaises(KeyError):
            odxdb.ecus["somersault_crazy"]
        with self.assertRaises(IndexError):
            odxdb.ecus[len(odxdb.ecus) + 10]

        ecu = odxdb.ecus.get("somersault_crazy")
        self.assertEqual(ecu, None)

        ecu = odxdb.ecus.get(len(odxdb.ecus) + 10)
        self.assertEqual(ecu, None)

        # make sure that NamedItemLists support slicing
        ecus = odxdb.ecus[-2:]
        self.assertEqual(len(ecus), 2)
        self.assertEqual(ecus[0].odx_id.local_id, "somersault_lazy")
        self.assertEqual(ecus[1].odx_id.local_id, "somersault_assiduous")

        ecu = odxdb.ecus["somersault_lazy"]
        self.assertEqual(ecu.odx_id.local_id, "somersault_lazy")

        ecu = odxdb.ecus[0]
        self.assertEqual(ecu.odx_id.local_id, "somersault_lazy")

    def test_find_service_by_name(self) -> None:
        ecu = odxdb.ecus["somersault_lazy"]

        service_names = [s.short_name for s in ecu.services]
        self.assertIn("session_start", service_names)
        self.assertIn("session_stop", service_names)
        self.assertIn("tester_present", service_names)
        self.assertIn("do_forward_flips", service_names)
        self.assertNotIn("do_backward_flips", service_names)
        self.assertIn("report_status", service_names)

        service = ecu.services.session_start
        self.assertEqual(service.odx_id.local_id, "somersault.service.session_start")
        self.assertEqual(service.semantic, "SESSION")

    def test_udsbinner(self) -> None:
        ecu = odxdb.ecus.somersault_lazy

        service_groups = ecu.service_groups

        self.assertEqual(len(service_groups._service_groups), 5)
        self.assertEqual([s.short_name for s in service_groups[0x10]],
                         ["session_start", "session_stop"])
        self.assertEqual(service_groups[0x10].session_start.short_name, "session_start")
        self.assertEqual([s.short_name for s in service_groups[0xba]], ["do_forward_flips"])
        self.assertTrue(0x10 in service_groups)
        self.assertTrue(0x42 not in service_groups)
        self.assertEqual(service_groups[0x42], NamedItemList())


if __name__ == "__main__":
    unittest.main()
