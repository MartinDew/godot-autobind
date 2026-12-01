from __future__ import annotations

from dataclasses import dataclass, field

ACCESS_SPECIFIERS = ("public", "protected", "private")


@dataclass
class Param:
    type: str
    name: str
    default: str | None = None


@dataclass
class Accessor:
    """One side of a property: a generated function at `access`, or a user function `function`."""

    access: str | None = None
    function: str | None = None


@dataclass
class Property:
    line: int
    lines: tuple[int, ...]  # lines GDPROPERTY's __LINE__ can report
    member: str
    type: str
    name: str
    getter: Accessor
    setter: Accessor | None  # None when read-only
    hint: str | None = None
    hint_string: str | None = None
    usage: str | None = None
    restore_access: str = "private"

    @property
    def getter_name(self) -> str:
        return self.getter.function or f"get_{self.name}"

    @property
    def setter_name(self) -> str:
        if self.setter is None:
            return ""
        return self.setter.function or f"set_{self.name}"


@dataclass
class Method:
    line: int
    name: str
    bound_name: str
    return_type: str
    params: list[Param]
    is_static: bool = False
    is_const: bool = False
    is_noexcept: bool = False
    lines: tuple[int, ...] = ()  # lines GDMETHOD's __LINE__ can report
    restore_access: str = "private"
    is_virtual: bool = False
    required: bool = False
    native: str | None = None  # None, "hidden" or "exposed"

    @property
    def impl_name(self) -> str:
        return f"{self.name}_impl"


@dataclass
class Enum:
    line: int
    name: str
    values: list[str]
    bitfield: bool = False


@dataclass
class Signal:
    line: int
    name: str
    params: list[Param]


@dataclass
class Group:
    line: int
    name: str
    prefix: str
    subgroup: bool = False


@dataclass
class ClassDecl:
    line: int
    name: str
    qualified_name: str
    base: str
    properties: list[Property] = field(default_factory=list)
    methods: list[Method] = field(default_factory=list)
    enums: list[Enum] = field(default_factory=list)
    signals: list[Signal] = field(default_factory=list)
    # Properties and groups in declaration order, so groups wrap the right properties.
    property_items: list[Property | Group] = field(default_factory=list)


@dataclass
class Header:
    path: str
    rel_path: str
    file_id: str
    classes: list[ClassDecl] = field(default_factory=list)
