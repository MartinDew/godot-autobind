from __future__ import annotations

import os
import re

from .model import ACCESS_SPECIFIERS, Accessor, ClassDecl, Enum, Group, Header, Method, Param, Property, Signal
from .tokenizer import Lexed, ParseError, Token, join, tokenize

DECL_MARKERS = ("GDPROPERTY", "GDMETHOD", "GDENUM")
STANDALONE_MARKERS = ("GDSIGNAL", "GDGROUP", "GDSUBGROUP")
ALL_MARKERS = DECL_MARKERS + STANDALONE_MARKERS + ("GDAUTOCLASS",)

_BUILTIN_TYPE_WORDS = {
    "void", "bool", "char", "short", "int", "long", "float", "double", "signed", "unsigned", "auto",
    "int8_t", "int16_t", "int32_t", "int64_t", "uint8_t", "uint16_t", "uint32_t", "uint64_t", "real_t",
}
_FUNCTION_SPECIFIERS = {"virtual", "inline", "constexpr", "explicit", "_FORCE_INLINE_"}
_BODY_PRECEDERS = {")", "}", "const", "override", "final", "noexcept", "volatile"}

PROPERTY_MODIFIERS = {"get", "set", "name", "hint", "hint_string", "usage"}
METHOD_MODIFIERS = {"name", "virtual", "required", "native"}
MAX_VIRTUAL_ARGS = 12
ENUM_MODIFIERS = {"bitfield"}


def file_id_for(rel_path: str) -> str:
    return re.sub(r"\W", "_", rel_path.replace(os.sep, "/"))


def gen_header_name(rel_path: str) -> str:
    """Generated headers sit flat in the output dir, so `#include "x.gen.h"` works from any source subfolder."""
    return os.path.splitext(os.path.basename(rel_path.replace(os.sep, "/")))[0] + ".gen.h"


def duplicate_gen_names(rel_paths: list[str]) -> list[tuple[str, list[str]]]:
    by_name: dict[str, list[str]] = {}
    for rel in rel_paths:
        by_name.setdefault(gen_header_name(rel), []).append(rel.replace(os.sep, "/"))
    return [(name, paths) for name, paths in sorted(by_name.items()) if len(paths) > 1]


def parse_file(path: str, root: str) -> Header:
    with open(path, encoding="utf-8-sig") as f:
        text = f.read()
    rel = os.path.relpath(path, root)
    return parse_text(text, path, rel)


def parse_text(text: str, path: str, rel_path: str) -> Header:
    header = Header(path=path, rel_path=rel_path.replace(os.sep, "/"), file_id=file_id_for(rel_path))
    parser = _Parser(tokenize(text, path), path, header)
    parser.parse()
    return header


class _Parser:
    def __init__(self, lexed: Lexed, path: str, header: Header):
        self.toks = lexed.tokens
        self.directives = lexed.directives
        self.path = path
        self.header = header
        self.pos = 0

    # --- token helpers -------------------------------------------------------

    def error(self, line: int, message: str) -> ParseError:
        return ParseError(self.path, line, message)

    def peek(self, k: int = 0) -> Token | None:
        i = self.pos + k
        return self.toks[i] if i < len(self.toks) else None

    def peek_is(self, text: str, k: int = 0) -> bool:
        t = self.peek(k)
        return t is not None and t.is_(text)

    def next(self) -> Token:
        t = self.peek()
        if t is None:
            last = self.toks[-1].line if self.toks else 1
            raise self.error(last, "unexpected end of file")
        self.pos += 1
        return t

    def expect(self, text: str) -> Token:
        t = self.next()
        if not t.is_(text):
            raise self.error(t.line, f"expected '{text}', found '{t.text}'")
        return t

    def skip_balanced(self, open_: str, close: str) -> list[Token]:
        """Consume a balanced group starting at `open_`; return the tokens inside it."""
        start = self.expect(open_)
        depth = 1
        inner: list[Token] = []
        while True:
            t = self.peek()
            if t is None:
                raise self.error(start.line, f"unbalanced '{open_}'")
            self.pos += 1
            if t.is_(open_):
                depth += 1
            elif t.is_(close):
                depth -= 1
                if depth == 0:
                    return inner
            inner.append(t)

    def at_access_label(self) -> bool:
        t = self.peek()
        return t is not None and t.text in ACCESS_SPECIFIERS and self.peek_is(":", 1)

    def skip_statement(self) -> None:
        """Skip one declaration or statement, stopping early before an annotation marker."""
        depth = 0
        consumed = False
        prev: Token | None = None
        while True:
            t = self.peek()
            if t is None:
                return
            if depth == 0:
                if consumed and t.kind == "ident" and t.text in ALL_MARKERS:
                    return
                if consumed and self.at_access_label():
                    return
                if consumed and (t.is_("class") or t.is_("struct")) and prev is not None and not prev.is_("enum") \
                        and self.class_definition_ahead():
                    return
                if t.is_("}"):
                    return
                if t.is_(";"):
                    self.pos += 1
                    return
                if t.is_("{"):
                    self.skip_balanced("{", "}")
                    if self.peek_is(";"):
                        self.pos += 1
                        return
                    if prev is not None and prev.text in _BODY_PRECEDERS:
                        return
                    prev = t
                    consumed = True
                    continue
            if t.text in ("(", "[") and t.kind == "punct":
                depth += 1
            elif t.text in (")", "]") and t.kind == "punct":
                depth -= 1
            elif t.is_("{"):
                depth += 1
            elif t.is_("}"):
                depth -= 1
            self.pos += 1
            prev = t
            consumed = True

    # --- scopes --------------------------------------------------------------

    def parse(self) -> None:
        self.claimed_autoclass_lines: set[int] = set()
        self.expanding_lines: set[int] = set()
        self.parse_scope("", closing=False)
        for t in self.toks:
            if t.kind == "ident" and t.text == "GDAUTOCLASS" and t.line not in self.claimed_autoclass_lines:
                raise self.error(t.line, "GDAUTOCLASS is not inside a class definition the generator could read "
                                         "(a macro call missing its ';' before the class can cause this)")
        if self.header.classes:
            self.check_gen_include()

    def parse_scope(self, qual: str, closing: bool) -> None:
        while True:
            t = self.peek()
            if t is None:
                if closing:
                    raise self.error(self.toks[-1].line, "missing '}' at end of namespace")
                return
            if t.is_("}"):
                if not closing:
                    raise self.error(t.line, "unexpected '}'")
                self.pos += 1
                return
            if t.is_("inline") and self.peek_is("namespace", 1):
                self.pos += 1
                continue
            if t.is_("namespace"):
                self.parse_namespace(qual)
            elif (t.is_("class") or t.is_("struct")) and self.class_definition_ahead():
                self.parse_class(qual)
            elif t.kind == "ident" and t.text in ALL_MARKERS:
                raise self.error(t.line, f"{t.text} must be inside a class body")
            elif t.is_(";"):
                self.pos += 1
            else:
                self.skip_statement()

    def parse_namespace(self, qual: str) -> None:
        self.expect("namespace")
        parts: list[str] = []
        while self.peek() is not None and not self.peek_is("{") and not self.peek_is("=") and not self.peek_is(";"):
            t = self.next()
            if t.kind == "ident":
                parts.append(t.text)
        if not self.peek_is("{"):
            self.skip_statement()
            return
        self.next()
        inner = "::".join(p for p in [qual, *parts] if p)
        self.parse_scope(inner, closing=True)

    def class_head(self) -> tuple[int, int] | None:
        """For `class [attrs/export macros] Name [final] [: bases] {`, the offsets of Name and `{`.

        Export macros and `name(...)` groups such as __declspec(dllexport) or alignas(16) are skipped;
        the class name is the last plain identifier before `final`, `:` or `{`.
        """
        i = 1
        name: int | None = None
        while True:
            t = self.peek(i)
            if t is None:
                return None
            if t.is_("["):
                i = self.skip_ahead(i, "[", "]")
            elif t.kind == "ident" and self.peek_is("(", i + 1):
                i = self.skip_ahead(i + 1, "(", ")")
            elif t.is_("final"):
                i += 1
            elif t.kind == "ident":
                name = i
                i += 1
                if self.peek_is("::", i):
                    i += 1
            elif t.is_("{"):
                return (name, i) if name is not None else None
            elif t.is_(":"):
                while True:
                    i += 1
                    t = self.peek(i)
                    if t is None or t.is_(";"):
                        return None
                    if t.is_("{"):
                        return (name, i) if name is not None else None
            else:
                return None

    def skip_ahead(self, i: int, open_: str, close: str) -> int:
        """Offset just past the balanced group whose opener is at offset `i`."""
        depth = 0
        while True:
            t = self.peek(i)
            if t is None:
                return i
            if t.is_(open_):
                depth += 1
            elif t.is_(close):
                depth -= 1
                if depth == 0:
                    return i + 1
            i += 1

    def class_definition_ahead(self) -> bool:
        return self.class_head() is not None

    def parse_class(self, qual: str) -> None:
        name_offset, brace_offset = self.class_head()
        kind = self.peek().text
        name_tok = self.peek(name_offset)
        self.pos += brace_offset
        name = name_tok.text
        qualified = f"{qual}::{name}" if qual else name
        self.expect("{")
        access = "private" if kind == "class" else "public"
        decl: ClassDecl | None = None
        method_names: set[str] = set()
        property_names: set[str] = set()

        while True:
            t = self.peek()
            if t is None:
                raise self.error(name_tok.line, f"missing '}}' for class {name}")
            if t.is_("}"):
                self.pos += 1
                self.skip_statement()
                break
            if self.at_access_label():
                access = self.next().text
                self.next()
                continue
            if (t.is_("class") or t.is_("struct")) and self.class_definition_ahead():
                self.parse_class(qualified)
                continue
            if t.kind == "ident" and t.text in ALL_MARKERS:
                if t.text == "GDAUTOCLASS":
                    if decl is not None:
                        raise self.error(t.line, f"GDAUTOCLASS appears twice in {name}")
                    decl = self.parse_autoclass(name, qualified)
                    access = "private"
                    continue
                if decl is None:
                    raise self.error(t.line, f"{t.text} used in {name}, which has no GDAUTOCLASS")
                self.parse_marker(decl, access, method_names, property_names)
                continue
            if t.is_(";"):
                self.pos += 1
                continue
            self.skip_statement()

        if decl is not None:
            for cls in self.header.classes:
                if cls.name == decl.name:
                    raise self.error(decl.line, f"two GDAUTOCLASS classes named {decl.name} in one header")
            enum_names = {e.name for e in decl.enums}
            for method in decl.methods:
                if not method.is_virtual:
                    continue
                for type_ in [method.return_type] + [p.type for p in method.params]:
                    bare = type_.replace("const ", "").replace("&", "").strip()
                    if bare in enum_names:
                        raise self.error(method.line, f"virtual {method.name}() uses {bare}; GDENUM casts live in the "
                                                      ".gen.cpp but virtual helpers compile in every includer, so use int")
            for prop in decl.properties:
                for side, acc in (("get", prop.getter), ("set", prop.setter)):
                    if acc is not None and acc.function is None and acc.access is not None:
                        generated = prop.getter_name if side == "get" else prop.setter_name
                        if generated in method_names:
                            raise self.error(prop.line, f"generated {generated}() clashes with a GDMETHOD of the same name")
            self.header.classes.append(decl)

    def parse_autoclass(self, name: str, qualified: str) -> ClassDecl:
        tok = self.next()
        self.claimed_autoclass_lines.add(tok.line)
        args = split_top_level(self.skip_balanced("(", ")"))
        if len(args) != 2 or not args[0]:
            raise self.error(tok.line, "GDAUTOCLASS takes (Class, Base)")
        if join(args[0]) != name:
            raise self.error(tok.line, f"GDAUTOCLASS names '{join(args[0])}' but the class is '{name}'")
        if self.peek_is(";"):
            self.next()
        return ClassDecl(line=tok.line, name=name, qualified_name=qualified, base=join(args[1]))

    # --- markers -------------------------------------------------------------

    def parse_marker(self, decl: ClassDecl, access: str, method_names: set[str], property_names: set[str]) -> None:
        marker = self.next()
        open_line = self.peek().line if self.peek() else marker.line
        args = self.skip_balanced("(", ")")
        close_line = self.toks[self.pos - 1].line
        kind = marker.text

        if kind in STANDALONE_MARKERS:
            if self.peek_is(";"):
                self.next()
            if kind == "GDSIGNAL":
                decl.signals.append(self.make_signal(marker, args))
            else:
                decl.property_items.append(self.make_group(marker, args))
            return

        mods = self.parse_modifiers(marker, args)
        if self.peek_is(";"):
            self.next()
        lines = tuple(sorted({marker.line, open_line, close_line}))
        if kind in ("GDPROPERTY", "GDMETHOD"):
            for line in lines:
                if line in self.expanding_lines:
                    raise self.error(marker.line, "GDPROPERTY/GDMETHOD markers must be on separate lines")
            self.expanding_lines.update(lines)
        if kind == "GDPROPERTY":
            prop = self.parse_property(marker, mods, access, lines)
            if prop.name in property_names:
                raise self.error(marker.line, f"property '{prop.name}' is declared twice")
            property_names.add(prop.name)
            decl.properties.append(prop)
            decl.property_items.append(prop)
        elif kind == "GDMETHOD":
            method = self.parse_method(marker, mods, access, lines)
            if method.bound_name in method_names:
                raise self.error(marker.line, f"method '{method.bound_name}' is bound twice (overloads need name = \"...\")")
            method_names.add(method.bound_name)
            decl.methods.append(method)
        elif kind == "GDENUM":
            decl.enums.append(self.parse_enum(marker, mods))

    def parse_modifiers(self, marker: Token, args: list[Token]) -> dict[str, tuple[list[Token], int]]:
        allowed = {"GDPROPERTY": PROPERTY_MODIFIERS, "GDMETHOD": METHOD_MODIFIERS, "GDENUM": ENUM_MODIFIERS}[marker.text]
        mods: dict[str, tuple[list[Token], int]] = {}
        for part in split_top_level(args):
            if not part:
                continue
            key = part[0]
            if key.kind != "ident":
                raise self.error(key.line, f"{marker.text}: expected a modifier name, found '{key.text}'")
            if key.text not in allowed:
                raise self.error(key.line, f"{marker.text}: unknown modifier '{key.text}' (allowed: {', '.join(sorted(allowed))})")
            if key.text in mods:
                raise self.error(key.line, f"{marker.text}: modifier '{key.text}' given twice")
            if len(part) == 1:
                value: list[Token] = []
            elif part[1].is_("=") and len(part) > 2:
                value = part[2:]
            else:
                raise self.error(key.line, f"{marker.text}: expected '{key.text} = value'")
            mods[key.text] = (value, key.line)
        return mods

    def mod_ident(self, marker: Token, mods, key: str) -> str | None:
        if key not in mods:
            return None
        value, line = mods[key]
        if len(value) != 1 or value[0].kind != "ident":
            raise self.error(line, f"{marker.text}: '{key}' takes a single identifier")
        return value[0].text

    def mod_string(self, marker: Token, mods, key: str) -> str | None:
        if key not in mods:
            return None
        value, line = mods[key]
        if len(value) == 1 and value[0].kind == "ident" and key == "name":
            return value[0].text
        if not value or any(v.kind != "string" for v in value):
            raise self.error(line, f"{marker.text}: '{key}' takes a string literal")
        return "".join(v.text[1:-1] for v in value)

    # --- declarations --------------------------------------------------------

    def read_declaration(self, marker: Token) -> list[Token]:
        """Tokens of the declaration after a marker, up to `;` or a function body."""
        out: list[Token] = []
        depth = 0
        self.last_declaration_had_body = False
        while True:
            t = self.peek()
            if t is None or (depth == 0 and t.is_("}")):
                raise self.error(marker.line, f"{marker.text} must be followed by a declaration")
            if depth == 0 and t.is_(";"):
                self.pos += 1
                return out
            if depth == 0 and t.is_("{") and out and out[-1].text in _BODY_PRECEDERS - {"}"}:
                self.last_declaration_had_body = True
                self.skip_balanced("{", "}")
                if self.peek_is(";"):
                    self.pos += 1
                return out
            if t.kind == "ident" and t.text in ALL_MARKERS and depth == 0:
                raise self.error(t.line, f"{marker.text} must be followed by a declaration, found {t.text}")
            if t.kind == "punct" and t.text in "([{":
                depth += 1
            elif t.kind == "punct" and t.text in ")]}":
                depth -= 1
            out.append(t)
            self.pos += 1

    def parse_property(self, marker: Token, mods, access: str, lines: tuple[int, ...]) -> Property:
        toks = self.read_declaration(marker)
        declarator = cut_initializer(toks)
        if any(t.is_(",") for t in top_level(declarator, angle_until_assign=True)):
            raise self.error(marker.line, "GDPROPERTY applies to one member; declare it on its own line")
        if any(t.is_("(") for t in top_level(declarator, angle_until_assign=True)):
            raise self.error(marker.line, "GDPROPERTY must annotate a member variable (use GDMETHOD for functions)")
        for word in ("static", "constexpr", "const"):
            if any(t.is_(word) for t in top_level(declarator, angle_until_assign=True)):
                raise self.error(marker.line, f"GDPROPERTY cannot annotate a {word} member")
        if any(t.is_("[") or t.is_(":") for t in top_level(declarator, angle_until_assign=True)):
            raise self.error(marker.line, "GDPROPERTY does not support arrays or bit-fields")
        declarator = [t for t in declarator if not t.is_("mutable")]
        if len(declarator) < 2 or declarator[-1].kind != "ident":
            raise self.error(marker.line, "could not read the member's type and name")
        member = declarator[-1].text
        type_ = join(declarator[:-1])

        name = self.mod_string(marker, mods, "name") or property_name(member)
        getter = self.make_accessor(marker, mods, "get", allow_none=False)
        setter = self.make_accessor(marker, mods, "set", allow_none=True)
        hint = self.mod_ident(marker, mods, "hint")
        hint_string = None
        if "hint_string" in mods:
            value, line = mods["hint_string"]
            if not value or any(v.kind != "string" for v in value):
                raise self.error(line, "GDPROPERTY: 'hint_string' takes a string literal")
            hint_string = " ".join(v.text for v in value)
        usage = None
        if "usage" in mods:
            value, line = mods["usage"]
            flags = [v.text for v in value if not v.is_("|")]
            if not flags or any(v.kind != "ident" for v in value if not v.is_("|")):
                raise self.error(line, "GDPROPERTY: 'usage' takes flags separated by '|'")
            usage = "|".join(flags)
        return Property(
            line=marker.line, lines=lines, member=member, type=type_, name=name,
            getter=getter, setter=setter, hint=hint, hint_string=hint_string, usage=usage,
            restore_access=access,
        )

    def make_accessor(self, marker: Token, mods, key: str, allow_none: bool) -> Accessor | None:
        value = self.mod_ident(marker, mods, key)
        if value is None:
            return Accessor(access="public")
        if value in ACCESS_SPECIFIERS:
            return Accessor(access=value)
        if value == "none":
            if not allow_none:
                raise self.error(mods[key][1], "GDPROPERTY: Godot requires a getter, so 'get = none' is not allowed")
            return None
        return Accessor(function=value)

    def parse_method(self, marker: Token, mods, access: str, lines: tuple[int, ...]) -> Method:
        toks = self.read_declaration(marker)
        had_body = self.last_declaration_had_body
        toks = strip_attributes(toks)
        paren = None
        angle = 0
        for i, t in enumerate(toks):
            if t.is_("<"):
                angle += 1
            elif t.is_(">"):
                angle -= 1
            elif t.is_("(") and angle == 0:
                paren = i
                break
        if paren is None or paren == 0:
            raise self.error(marker.line, "GDMETHOD must annotate a member function declaration")
        name_tok = toks[paren - 1]
        if name_tok.kind != "ident" or name_tok.text == "operator" or (paren >= 2 and toks[paren - 2].text in ("operator", "~")):
            raise self.error(marker.line, "GDMETHOD cannot annotate operators, constructors or destructors")
        prefix = toks[: paren - 1]
        if any(t.is_("template") for t in prefix):
            raise self.error(marker.line, "GDMETHOD cannot annotate a template function")
        is_static = any(t.is_("static") for t in prefix)
        ret = [t for t in prefix if not t.is_("static") and t.text not in _FUNCTION_SPECIFIERS]
        if not ret:
            raise self.error(marker.line, "GDMETHOD cannot annotate constructors")

        depth = 0
        close = None
        for i in range(paren, len(toks)):
            if toks[i].is_("("):
                depth += 1
            elif toks[i].is_(")"):
                depth -= 1
                if depth == 0:
                    close = i
                    break
        if close is None:
            raise self.error(marker.line, "unbalanced parentheses in GDMETHOD declaration")
        params = self.split_params(marker, toks[paren + 1 : close], allow_defaults=True, what=f"{name_tok.text}()")

        is_const = False
        is_noexcept = False
        rest = toks[close + 1 :]
        i = 0
        while i < len(rest):
            t = rest[i]
            if t.is_("const"):
                is_const = True
            elif t.is_("noexcept"):
                is_noexcept = True
                if i + 1 < len(rest) and rest[i + 1].is_("("):
                    raise self.error(t.line, "conditional noexcept is not supported on GDMETHOD")
            elif t.is_("override"):
                raise self.error(t.line, f"{name_tok.text}() overrides a virtual; godot-cpp already dispatches "
                                         "engine virtuals through GDCLASS, so it must not also be bound with GDMETHOD")
            elif t.is_("final"):
                pass
            elif t.is_("=") and i + 1 < len(rest) and rest[i + 1].text in ("0", "default"):
                i += 1
            else:
                raise self.error(t.line, f"GDMETHOD does not support '{t.text}' after the parameter list")
            i += 1

        bound = self.mod_string(marker, mods, "name") or name_tok.text
        method = Method(
            line=marker.line, name=name_tok.text, bound_name=bound, return_type=join(ret), params=params,
            is_static=is_static, is_const=is_const, is_noexcept=is_noexcept, lines=lines, restore_access=access,
        )
        self.apply_virtual_modifiers(marker, mods, method, had_body)
        return method

    def apply_virtual_modifiers(self, marker: Token, mods, method: Method, had_body: bool) -> None:
        for flag in ("virtual", "required"):
            if flag in mods and mods[flag][0]:
                raise self.error(mods[flag][1], f"GDMETHOD: '{flag}' takes no value")
        native = None
        if "native" in mods:
            value, line = mods["native"]
            if not value:
                native = "hidden"
            elif len(value) == 1 and value[0].is_("exposed"):
                native = "exposed"
            else:
                raise self.error(line, "GDMETHOD: 'native' takes no value or 'native = exposed'")
        if "virtual" not in mods:
            for key in ("required", "native"):
                if key in mods:
                    raise self.error(mods[key][1], f"GDMETHOD: '{key}' only applies to 'virtual' methods")
            return

        what = f"virtual {method.name}()"
        if "required" in mods and native is not None:
            raise self.error(marker.line, f"{what} cannot be both 'required' and 'native'")
        if method.is_static:
            raise self.error(marker.line, f"{what} cannot be static")
        if "name" in mods:
            raise self.error(mods["name"][1], f"{what} is bound under its C++ name; 'name' is not supported")
        if had_body:
            hint = f"put the base behaviour in {method.impl_name}() with 'native'" if native is None else \
                f"put the base behaviour in {method.impl_name}()"
            raise self.error(marker.line, f"{what} must not have a body: the generator defines it ({hint})")
        if len(method.params) > MAX_VIRTUAL_ARGS:
            raise self.error(marker.line, f"{what} has more than {MAX_VIRTUAL_ARGS} parameters, godot-cpp's limit")
        if "&" in method.return_type:
            raise self.error(marker.line, f"{what} must return by value: script results are converted from a Variant")
        for type_ in [method.return_type] + [p.type for p in method.params]:
            # The preprocessor splits macro arguments on every comma outside parentheses, templates included.
            if any(t.is_(",") for t in top_level(tokenize(type_, self.path).tokens)):
                raise self.error(marker.line, f"{what}: '{type_}' contains a comma; use a typedef for it")
        method.is_virtual = True
        method.required = "required" in mods
        method.native = native

    def split_params(self, marker: Token, toks: list[Token], allow_defaults: bool, what: str) -> list[Param]:
        if not toks or (len(toks) == 1 and toks[0].is_("void")):
            return []
        params: list[Param] = []
        for index, part in enumerate(split_top_level(toks, angle_until_assign=True), start=1):
            if not part:
                raise self.error(marker.line, f"empty parameter in {what}")
            decl = part
            default = None
            eq = find_top_level_assign(part)
            if eq is not None:
                decl, default_toks = part[:eq], part[eq + 1 :]
                if not allow_defaults:
                    raise self.error(part[0].line, f"default values are not allowed in {what}")
                default = join(default_toks)
            if any(t.is_(".") for t in decl):
                raise self.error(part[0].line, f"variadic parameters are not supported in {what}")
            last = decl[-1]
            if len(decl) < 2 or last.kind != "ident" or last.text in _BUILTIN_TYPE_WORDS:
                raise self.error(part[0].line, f"parameter {index} of {what} needs a name (it becomes the Godot argument name)")
            params.append(Param(type=join(decl[:-1]), name=last.text, default=default))
        return params

    def parse_enum(self, marker: Token, mods) -> Enum:
        bitfield = "bitfield" in mods
        if bitfield and mods["bitfield"][0]:
            raise self.error(mods["bitfield"][1], "GDENUM: 'bitfield' takes no value")
        start = self.peek()
        if start is None or not start.is_("enum"):
            raise self.error(marker.line, "GDENUM must annotate an enum")
        self.next()
        if self.peek_is("class") or self.peek_is("struct"):
            raise self.error(self.peek().line, "GDENUM needs an unscoped enum: godot-cpp cannot convert enum class values to Variant")
        name_tok = self.next()
        if name_tok.kind != "ident":
            raise self.error(name_tok.line, "GDENUM requires a named enum")
        while not self.peek_is("{"):
            t = self.next()
            if t.is_(";"):
                raise self.error(t.line, "GDENUM requires the enum's definition, not a forward declaration")
        body = self.skip_balanced("{", "}")
        if not self.peek_is(";"):
            raise self.error(name_tok.line, "expected ';' after the enum")
        self.next()
        values: list[str] = []
        for part in split_top_level(body):
            part = strip_attributes(part)
            if not part:
                continue
            if part[0].kind != "ident":
                raise self.error(part[0].line, "could not read enumerator")
            values.append(part[0].text)
        if not values:
            raise self.error(name_tok.line, f"enum {name_tok.text} has no values")
        return Enum(line=marker.line, name=name_tok.text, values=values, bitfield=bitfield)

    def make_signal(self, marker: Token, args: list[Token]) -> Signal:
        if not args or args[0].kind != "ident":
            raise self.error(marker.line, "GDSIGNAL takes (name, Type arg, ...)")
        name = args[0].text
        rest = args[1:]
        if rest:
            if not rest[0].is_(","):
                raise self.error(marker.line, "GDSIGNAL takes (name, Type arg, ...)")
            rest = rest[1:]
        params = self.split_params(marker, rest, allow_defaults=False, what=f"signal {name}")
        return Signal(line=marker.line, name=name, params=params)

    def make_group(self, marker: Token, args: list[Token]) -> Group:
        parts = split_top_level(args)
        if not 1 <= len(parts) <= 2 or any(len(p) != 1 or p[0].kind != "string" for p in parts):
            raise self.error(marker.line, f"{marker.text} takes (\"Name\") or (\"Name\", \"prefix\")")
        prefix = parts[1][0].text if len(parts) == 2 else '""'
        return Group(line=marker.line, name=parts[0][0].text, prefix=prefix, subgroup=marker.text == "GDSUBGROUP")

    # --- include check -------------------------------------------------------

    def check_gen_include(self) -> None:
        expected = gen_header_name(self.header.rel_path)
        includes = [(line, d) for line, d in self.directives if re.match(r"#\s*include\b", d)]
        first_class = self.header.classes[0].line
        found = [(line, d) for line, d in includes if re.search(r'["<]' + re.escape(expected) + r'[">]', d)]
        if not found:
            prefixed = [line for line, d in includes if re.search(r'["<][^">]*/' + re.escape(expected) + r'[">]', d)]
            if prefixed:
                raise self.error(prefixed[0], f'include it as "{expected}" without a folder: generated headers are written flat into the output dir')
            raise self.error(first_class, f'missing #include "{expected}" (it must be the last include)')
        line, _ = found[0]
        later = [l for l, _ in includes if l > line and l < first_class]
        if later:
            raise self.error(line, f'"{expected}" must be the last #include before the class')


# --- token list utilities ----------------------------------------------------


def top_level(toks: list[Token], angle_until_assign: bool = False) -> list[Token]:
    """Tokens outside brackets, keeping the outermost brackets themselves."""
    depth = 0
    angle = 0
    seen_assign = False
    out = []
    for t in toks:
        if t.kind == "punct":
            if t.text in "([{":
                if depth == 0 and angle == 0:
                    out.append(t)
                depth += 1
                continue
            if t.text in ")]}":
                depth -= 1
                if depth == 0 and angle == 0:
                    out.append(t)
                continue
            if angle_until_assign and not seen_assign and depth == 0:
                if t.text == "<":
                    angle += 1
                    continue
                if t.text == ">":
                    angle -= 1
                    continue
            if depth == 0 and angle == 0 and t.text == "=":
                seen_assign = True
        if depth == 0 and angle == 0:
            out.append(t)
    return out


def split_top_level(toks: list[Token], angle_until_assign: bool = False) -> list[list[Token]]:
    """Split on commas outside brackets; template angles count only before a default `=`."""
    parts: list[list[Token]] = [[]]
    depth = 0
    angle = 0
    seen_assign = False
    for t in toks:
        if t.kind == "punct":
            if t.text in "([{":
                depth += 1
            elif t.text in ")]}":
                depth -= 1
            elif angle_until_assign and not seen_assign and t.text == "<":
                angle += 1
            elif angle_until_assign and not seen_assign and t.text == ">":
                angle -= 1
            elif depth == 0 and angle == 0 and t.text == "=":
                seen_assign = True
            elif depth == 0 and angle == 0 and t.text == ",":
                parts.append([])
                seen_assign = False
                continue
        parts[-1].append(t)
    if len(parts) == 1 and not parts[0]:
        return []
    return parts


def find_top_level_assign(toks: list[Token]) -> int | None:
    depth = 0
    angle = 0
    for i, t in enumerate(toks):
        if t.kind != "punct":
            continue
        if t.text in "([{":
            depth += 1
        elif t.text in ")]}":
            depth -= 1
        elif t.text == "<":
            angle += 1
        elif t.text == ">":
            angle -= 1
        elif t.text == "=" and depth == 0 and angle == 0:
            return i
    return None


def cut_initializer(toks: list[Token]) -> list[Token]:
    """The declarator part of `T name = x;` / `T name{x};`."""
    eq = find_top_level_assign(toks)
    if eq is not None:
        toks = toks[:eq]
    angle = 0
    for i, t in enumerate(toks):
        if t.is_("<"):
            angle += 1
        elif t.is_(">"):
            angle -= 1
        elif t.is_("{") and angle == 0:
            return toks[:i]
    return toks


def strip_attributes(toks: list[Token]) -> list[Token]:
    out: list[Token] = []
    i = 0
    while i < len(toks):
        if toks[i].is_("[") and i + 1 < len(toks) and toks[i + 1].is_("["):
            depth = 0
            while i < len(toks):
                if toks[i].is_("["):
                    depth += 1
                elif toks[i].is_("]"):
                    depth -= 1
                    if depth == 0:
                        break
                i += 1
            i += 1
            continue
        out.append(toks[i])
        i += 1
    return out


def property_name(member: str) -> str:
    name = member
    if name.startswith("m_") and len(name) > 2:
        name = name[2:]
    name = name.rstrip("_") or member
    return name
