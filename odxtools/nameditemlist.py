# SPDX-License-Identifier: MIT
import abc
import typing
from collections.abc import Collection, Iterable
from keyword import iskeyword
from typing import Any, SupportsIndex, TypeVar, overload, runtime_checkable

from typing_extensions import Self

from .exceptions import odxraise


@runtime_checkable
class OdxNamed(typing.Protocol):

    @property
    def short_name(self) -> str:
        ...


T = TypeVar("T")
TNamed = TypeVar("TNamed", bound=OdxNamed)


class ItemAttributeList(list[T]):
    """A list that provides direct access to its items as named attributes.

    This is a hybrid between a list and a user-defined object: One can
    iterate over all items of the list as usual, but items can also be
    accessed via `named_list.itemname`, where the 'itemname' is
    specified via an item -> string mapping function that is passed to
    the constructor.

    If an item name is not unique, `_<num>` will be appended to
    avoid naming collisions. The user is responsible that the strings
    returned by the item-to-name function are valid identifiers in Python.
    """

    def __init__(self, input_list: Iterable[T] | None = None) -> None:
        self._item_dict: dict[str, T] = {}

        if input_list is not None:
            for item in input_list:
                self.append(item)

    @abc.abstractmethod
    def _get_item_key(self, item: T) -> str:
        pass

    def append(self, item: T) -> None:
        """
        Append a new item to the list and make it accessible as a
        member attribute.

        \return The name under which item is accessible
        """

        if item is None:
            odxraise(f"Tried to add a None object to ItemAttributeList")
            return

        self._add_attribute_item(item)

        super().append(item)

    def _add_attribute_item(self, item: T) -> None:
        item_name = self._get_item_key(item)
        if item_name is None:
            return

        # eliminate conflicts between the name of the new item and
        # existing attributes of the ItemAttributeList object
        i = 1
        tmp = item_name
        while True:
            if not hasattr(self, tmp):
                break

            i += 1
            if item_name.endswith("_"):
                # if the item name already ends with an underscore,
                # there's no need to add a second one...
                tmp = f"{item_name}{i}"
            else:
                tmp = f"{item_name}_{i}"

        item_name = tmp

        self._item_dict[item_name] = item

    def insert(self, index: SupportsIndex, obj: T) -> None:
        if obj is None:
            odxraise(f"Tried to add a None object to ItemAttributeList")
            return

        self._add_attribute_item(obj)

        list.insert(self, index, obj)

    def remove(self, obj: T) -> None:
        self.pop(self.index(obj))

    def _remove_attribute_item(self, item: T) -> None:
        # Remove only the actual object's alias. For repeated instances,
        # keep the earlier aliases and remove the most recently added one.
        for key, value in reversed(self._item_dict.items()):
            if value is item:
                del self._item_dict[key]
                break

    def pop(self, index: SupportsIndex = -1) -> T:
        result = list.pop(self, index)
        self._remove_attribute_item(result)
        return result

    def __delitem__(self, key: SupportsIndex | slice) -> None:
        if isinstance(key, slice):
            removed = list.__getitem__(self, key)
        else:
            removed = [list.__getitem__(self, key)]

        list.__delitem__(self, key)

        for item in removed:
            self._remove_attribute_item(item)

    @overload
    def __setitem__(self, key: SupportsIndex, value: T) -> None:
        ...

    @overload
    def __setitem__(self, key: slice, value: Iterable[T]) -> None:
        ...

    def __setitem__(self, key: SupportsIndex | slice, value: T | Iterable[T]) -> None:
        if isinstance(key, slice):
            new_items = list(value)  # type: ignore[arg-type]
            old_items = list.__getitem__(self, key)
        else:
            new_items = [value]  # type: ignore[list-item]
            old_items = [list.__getitem__(self, key)]

        if any(item is None for item in new_items):
            odxraise(f"Tried to add a None object to ItemAttributeList")
            return

        # reject unnameable items before the list or the aliases change
        for item in new_items:
            self._get_item_key(item)

        # let the list validate the index (and the length of extended
        # slices) before any alias is touched
        if isinstance(key, slice):
            list.__setitem__(self, key, new_items)
        else:
            list.__setitem__(self, key, new_items[0])

        for item in old_items:
            self._remove_attribute_item(item)
        for item in new_items:
            self._add_attribute_item(item)

    def extend(self, items: Iterable[T]) -> None:
        if items is self:
            # Appending while iterating over self would otherwise never finish.
            items = list(items)
        for item in items:
            self.append(item)

    # Like list.__iadd__, accept any iterable, unlike list.__add__.
    # mypy compares this with list.__add__ and reports override/misc, even
    # though the signature matches list.__iadd__ (also suppressed in typeshed).
    def __iadd__(self, items: Iterable[T]) -> Self:  # type: ignore[override,misc]
        self.extend(items)
        return self

    def __imul__(self, n: SupportsIndex) -> Self:
        count = n.__index__()
        if count <= 0:
            self.clear()
        else:
            self.extend(list(self) * (count - 1))
        return self

    def clear(self) -> None:
        super().clear()

        self._item_dict = {}

    def copy(self) -> "ItemAttributeList[T]":
        result = self.__class__()
        for item in self:
            list.append(result, item)
        result._item_dict = self._item_dict.copy()
        return result

    def keys(self) -> Collection[str]:
        return self._item_dict.keys()

    def values(self) -> Collection[T]:
        return self._item_dict.values()

    def items(self) -> Collection[tuple[str, T]]:
        return self._item_dict.items()

    def __dir__(self) -> dict[str, Any]:
        result = dict(self.__dict__)
        result.update(self._item_dict)
        return result

    @overload
    def __getitem__(self, key: SupportsIndex) -> T:
        ...

    @overload
    def __getitem__(self, key: str) -> T:
        ...

    @overload
    def __getitem__(self, key: slice) -> list[T]:
        ...

    def __getitem__(  # pyright: ignore[reportIncompatibleMethodOverride]
            self, key: SupportsIndex | str | slice) -> T | list[T]:
        if isinstance(key, (SupportsIndex, slice)):
            return super().__getitem__(key)
        else:
            return self._item_dict[key]

    def __getattr__(self, key: str) -> T:
        if key not in self._item_dict:
            raise AttributeError(f"ItemAttributeList does not contain an item named '{key}'")

        return self._item_dict[key]

    def get(self, key: int | str, default: T | None = None) -> T | None:
        if isinstance(key, int):
            if 0 <= key and key < len(self):
                return super().__getitem__(key)
            return default
        else:
            return self._item_dict.get(key, default)

    def __eq__(self, other: object) -> bool:
        """
        Item lists are equal if the underlying lists are equal.
        """
        if not isinstance(other, type(self)) or not isinstance(self, type(other)):
            return False
        else:
            return self._item_dict == other._item_dict

    def __str__(self) -> str:
        return f"[{', '.join( [self._get_item_key(x) for x in self])}]"

    def __repr__(self) -> str:
        return f"{type(self).__name__}([{', '.join([repr(x) for x in self])}])"

    def __copy__(self) -> Any:
        return self.__class__(self)

    def __reduce__(self) -> tuple[Any, ...]:
        """Support for Python's pickle protocol.

        This method ensures that the object can be reconstructed with its current state,
        using its class and the list of items it contains.
        It returns a tuple containing the reconstruction function (the class)
        and its arguments necessary to recreate the object.

        """
        return self.__class__, (list(self),)


class NamedItemList(ItemAttributeList[T]):

    def _get_item_key(self, item: T) -> str:
        """Transform an object's `short_name` attribute into a valid
        Python identifier

        Although short names are almost identical to valid Python
        identifiers, their first character is allowed to be a number or
        they may be Python keywords. This method prepends an underscore to
        such short names.

        """

        if (sn := getattr(item, "short_name", None)) is None:
            odxraise(f"Object does not exhibit a .short_name attribute")
            return
        elif not isinstance(sn, str):
            odxraise(f".short_name is not a string. (is: '{sn}')")
            return
        elif not sn:
            odxraise(f".short_name is the empty string")
            return

        # make sure that the name of the item in question is not a Python
        # keyword (this would lead to syntax errors) and that it does not
        # start with a digit
        if sn[0].isdigit() or iskeyword(sn):
            return f"_{sn}"

        return sn
