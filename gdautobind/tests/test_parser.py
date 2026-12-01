import pytest

from gdautobind.emit import emit_header, emit_source
from gdautobind.parser import parse_text
from gdautobind.tokenizer import ParseError

PRELUDE = '#include "gdautobind.hpp"\n#include "thing.gen.h"\n'


def parse(body: str, prelude: str = PRELUDE):
    return parse_text(prelude + body, "thing.h", "thing.h")


def parse_error(body: str, prelude: str = PRELUDE) -> str:
    with pytest.raises(ParseError) as info:
        parse(body, prelude)
    return str(info.value)


def test_property_defaults_and_name_stripping():
    header = parse("""
class Thing : public godot::Node {
    GDAUTOCLASS(Thing, godot::Node)
    GDPROPERTY()
    int m_health_ = 3;
};
""")
    prop = header.classes[0].properties[0]
    assert (prop.member, prop.name, prop.type) == ("m_health_", "health", "int")
    assert prop.getter_name == "get_health" and prop.setter_name == "set_health"
    assert prop.getter.access == "public" and prop.setter.access == "public"
    assert prop.restore_access == "private"


def test_property_modifiers():
    header = parse("""
struct Thing : godot::Node {
    GDAUTOCLASS(Thing, godot::Node)
protected:
    GDPROPERTY(get = private, set = my_setter, hint = range, hint_string = "0,10", usage = storage | editor, name = "hp")
    godot::Dictionary<int, int> value{};
};
""")
    prop = header.classes[0].properties[0]
    assert prop.type == "godot::Dictionary<int, int>"
    assert prop.name == "hp"
    assert prop.getter.access == "private"
    assert prop.setter.function == "my_setter"
    assert (prop.hint, prop.hint_string, prop.usage) == ("range", '"0,10"', "storage|editor")
    assert prop.restore_access == "protected"


def test_multiline_property_registers_every_line():
    header = parse("""
class Thing : public godot::Node {
    GDAUTOCLASS(Thing, godot::Node)
    GDPROPERTY(
        hint = range)
    int x;
};
""")
    assert header.classes[0].properties[0].lines == (6, 7)
    assert "#define GDAUTOBIND_thing_h_6" in emit_header(header)
    assert "#define GDAUTOBIND_thing_h_7" in emit_header(header)


def test_method_signature():
    header = parse("""
namespace a::b {
class Thing : public godot::Node {
    GDAUTOCLASS(Thing, godot::Node)
public:
    GDMETHOD()
    [[nodiscard]] virtual godot::Ref<godot::Resource> make(const godot::String &p_name, int count = (1 + 2), godot::Vector2 at = godot::Vector2(1, 2)) const noexcept final;
    GDMETHOD(name = "sum")
    static int add(int a, int b = 2) { return a + b; }
};
}
""")
    cls = header.classes[0]
    assert cls.qualified_name == "a::b::Thing"
    make, add = cls.methods
    assert make.return_type == "godot::Ref<godot::Resource>"
    assert [(p.type, p.name, p.default) for p in make.params] == [
        ("const godot::String &", "p_name", None),
        ("int", "count", "(1+2)"),
        ("godot::Vector2", "at", "godot::Vector2(1, 2)"),
    ]
    assert make.is_const and make.is_noexcept and not make.is_static
    assert add.is_static and add.bound_name == "sum"
    source = emit_source(header)
    assert "void a::b::Thing::_bind_methods()" in source
    assert 'bind_static_method(get_class_static(), ::godot::D_METHOD("sum", "a", "b"), static_cast<int (*)(int, int)>(&Thing::add), DEFVAL(2));' in source


def test_unannotated_declarations_are_skipped():
    header = parse("""
class Thing : public godot::Node {
    GDAUTOCLASS(Thing, godot::Node)
    GDVIRTUAL1(_on_thing, int)
    Thing() : a(1), b{2} {}
    struct Inner { int z; } inner;
    void helper() { if (a) { b = 3; } }
    int a, b;
public:
    GDMETHOD()
    void go();
};
""")
    assert [m.name for m in header.classes[0].methods] == ["go"]


def test_enum_signal_and_groups_keep_order():
    header = parse("""
class Thing : public godot::Node {
    GDAUTOCLASS(Thing, godot::Node)
public:
    GDENUM(bitfield)
    enum Flags { A = 1, B = 1 << 1, };
    GDSIGNAL(hit, int amount, const godot::String &by);
    GDGROUP("Stats", "stat_")
    GDPROPERTY()
    int stat_a;
    GDSUBGROUP("Inner")
    GDPROPERTY()
    int stat_b;
};
""")
    cls = header.classes[0]
    assert cls.enums[0].values == ["A", "B"] and cls.enums[0].bitfield
    assert [(p.type, p.name) for p in cls.signals[0].params] == [
        ("int", "amount"),
        ("const godot::String &", "by"),
    ]
    kinds = [type(i).__name__ for i in cls.property_items]
    assert kinds == ["Group", "Property", "Group", "Property"]
    source = emit_source(header)
    assert "VARIANT_BITFIELD_CAST(Thing::Flags)" in source
    assert 'property_info<godot::String>("by")' in source
    assert source.index("add_property_group") < source.index('"stat_a"') < source.index("add_property_subgroup")


@pytest.mark.parametrize(
    "body, message",
    [
        ("GDMETHOD()\nvoid f(int);", "thing.h:6: parameter 1 of f() needs a name"),
        ("GDMETHOD()\nvoid f(const godot::String &);", "parameter 1 of f() needs a name"),
        ("GDPROPERTY()\nint a, b;", "declare it on its own line"),
        ("GDPROPERTY()\nstatic int a;", "cannot annotate a static member"),
        ("GDPROPERTY(get = none)\nint a;", "'get = none' is not allowed"),
        ("GDPROPERTY(color = red)\nint a;", "unknown modifier 'color'"),
        ("GDENUM()\nenum class E { A };", "unscoped enum"),
        ("GDMETHOD()\ntemplate <typename T> void f(T v);", "template function"),
        ("GDMETHOD()\nint x;", "must annotate a member function"),
        ("GDPROPERTY()\nint get_x() const;", "must annotate a member variable"),
        ("GDMETHOD()\nvoid f(int a = {});", "braced list"),
        ("GDPROPERTY()\nint x;\nGDMETHOD()\nint get_x();", "clashes with a GDMETHOD"),
        ("GDMETHOD()\nvoid f(int a);\nGDMETHOD()\nvoid f(float a);", "bound twice"),
    ],
)
def test_errors(body, message):
    src = "class Thing : public godot::Node {\n    GDAUTOCLASS(Thing, godot::Node)\n    " + body + "\n};\n"
    with pytest.raises(ParseError) as info:
        header = parse(src)
        emit_source(header)
    assert message in str(info.value)


def test_marker_outside_autoclass():
    assert "has no GDAUTOCLASS" in parse_error("class Thing { GDPROPERTY() int x; };")


def test_missing_gen_include():
    err = parse_error("class Thing : public godot::Node { GDAUTOCLASS(Thing, godot::Node) };", prelude="")
    assert 'missing #include "thing.gen.h"' in err


def test_gen_include_must_be_last():
    err = parse_error(
        "class Thing : public godot::Node { GDAUTOCLASS(Thing, godot::Node) };",
        prelude='#include "thing.gen.h"\n#include <vector>\n',
    )
    assert "must be the last #include" in err


def test_autoclass_name_mismatch():
    assert "but the class is 'Thing'" in parse_error("class Thing : public godot::Node { GDAUTOCLASS(Other, godot::Node) };")


def test_subfolder_header_generates_flat_paths(tmp_path):
    from gdautobind.__main__ import generate

    src = tmp_path / "src"
    (src / "stats").mkdir(parents=True)
    header = src / "stats" / "hit.h"
    header.write_text(
        "#include <hit.gen.h>\nclass Hit : public godot::Node {\n    GDAUTOCLASS(Hit, godot::Node)\n};\n"
    )
    out = tmp_path / "gen"
    generate(str(header), str(src), str(out))
    assert sorted(p.name for p in out.iterdir()) == ["hit.gen.cpp", "hit.gen.h"]
    assert '#include "stats/hit.h"' in (out / "hit.gen.cpp").read_text()
    assert "#define GDAUTOBIND_FILE_ID stats_hit_h" in (out / "hit.gen.h").read_text()


def test_folder_prefixed_gen_include_is_rejected():
    with pytest.raises(ParseError) as info:
        parse_text(
            '#include "stats/hit.gen.h"\nclass Hit : public godot::Node { GDAUTOCLASS(Hit, godot::Node) };\n',
            "src/stats/hit.h",
            "stats/hit.h",
        )
    assert 'stats/hit.h:1: include it as "hit.gen.h" without a folder' in str(info.value)


def test_duplicate_header_names_are_rejected(tmp_path, capsys):
    from gdautobind.__main__ import main

    for folder in ("a", "b"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "same.h").write_text("int x;\n")
    code = main(["--root", str(tmp_path), "--out", str(tmp_path / "gen"), str(tmp_path / "a/same.h"), str(tmp_path / "b/same.h")])
    assert code == 1
    assert "a/same.h and b/same.h would both generate same.gen.h" in capsys.readouterr().err


def test_class_after_macro_call_without_semicolon_is_found():
    header = parse("""
VARIANT_ENUM_CAST(Something)
class Thing : public godot::Node {
    GDAUTOCLASS(Thing, godot::Node);
};
""")
    assert [c.name for c in header.classes] == ["Thing"]
    assert "#define GDAUTOBIND_BODY_Thing()" in emit_header(header)


def test_empty_class_still_gets_its_body():
    header = parse("class Thing : public godot::Node {\n    GDAUTOCLASS(Thing, godot::Node)\n};\n")
    assert "#define GDAUTOBIND_BODY_Thing()" in emit_header(header)
    assert "void Thing::_bind_methods() {" in emit_source(header)


def test_unreadable_autoclass_is_an_error():
    assert "thing.h:4: GDAUTOCLASS is not inside a class definition" in parse_error(
        "void f() {\n    GDAUTOCLASS(Thing, godot::Node)\n}\n"
    )


def test_gen_header_includes_the_macro_header():
    header = parse("class Thing : public godot::Node {\n    GDAUTOCLASS(Thing, godot::Node)\n};\n")
    assert "#include <gdautobind.hpp>" in emit_header(header)


@pytest.mark.parametrize(
    "head",
    [
        "class MYEXT_API Thing : public godot::Node {",
        "class __declspec(dllexport) Thing : public godot::Node {",
        'class __attribute__((visibility("default"))) Thing : public godot::Node {',
        "class alignas(16) Thing : public godot::Node {",
        "class [[nodiscard]] MYEXT_API Thing final : public godot::Node {",
        "class Thing : public Component<Thing, int>, public IThing\r\n{",
    ],
)
def test_class_heads_with_export_macros(head):
    header = parse(head + "\n    GDAUTOCLASS(Thing, godot::Node);\n};\n")
    assert [c.name for c in header.classes] == ["Thing"]


def test_users_hit_component_header_with_bom_and_semicolons(tmp_path):
    from gdautobind.__main__ import generate

    src = tmp_path / "src"
    (src / "stats").mkdir(parents=True)
    header = src / "stats" / "hit_component.h"
    text = """#pragma once
#include <godot_cpp/classes/node.hpp>

#include <hit_component.gen.h>

namespace godot {

class HitComponent : public Node {
        GDAUTOCLASS(HitComponent, Node);

public:
        GDMETHOD();
        void hit(int amount);
        GDPROPERTY();
        int hits = 0;
        void _enter_tree() override;
};

} //namespace godot
"""
    header.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode())
    out = tmp_path / "gen"
    generate(str(header), str(src), str(out))
    gen_h = (out / "hit_component.gen.h").read_text()
    assert "#define GDAUTOBIND_BODY_HitComponent()" in gen_h
    assert "#define GDAUTOBIND_stats_hit_component_h_14" in gen_h
    assert 'D_METHOD("hit", "amount")' in (out / "hit_component.gen.cpp").read_text()


def test_override_is_not_bindable():
    err = parse_error("""
class Thing : public godot::Node {
    GDAUTOCLASS(Thing, godot::Node)
    GDMETHOD()
    void _enter_tree() override;
};
""")
    assert "_enter_tree() overrides a virtual" in err


VIRTUAL_CLASS = "class Thing : public godot::Node {\n    GDAUTOCLASS(Thing, godot::Node)\n%s\n};\n"


def test_virtual_modifiers():
    header = parse(VIRTUAL_CLASS % """
    GDMETHOD(virtual)
    int _a(int x) const;
    GDMETHOD(virtual, native = exposed)
    godot::String _b(const godot::String &s);
    GDMETHOD(virtual, required)
    void _c();
""")
    a, b, c = header.classes[0].methods
    assert (a.is_virtual, a.native, a.required) == (True, None, False)
    assert (b.native, c.required) == ("exposed", True)
    gen_h = emit_header(header)
    assert "GDVIRTUAL1RC(int, _a, int)" in gen_h
    assert "GDVIRTUAL1R(godot::String, _b, const godot::String &)" in gen_h
    assert "virtual godot::String _b_impl(const godot::String &s);" in gen_h
    assert "GDVIRTUAL0_REQUIRED(_c)" in gen_h
    assert "#include <godot_cpp/core/gdvirtual.gen.inc>" in gen_h
    source = emit_source(header)
    assert 'add_virtual_method(get_class_static(), _gdvirtual__a_get_method_info(), ::godot::snarray("x"));' in source
    assert 'D_METHOD("_b_impl", "s")' in source
    assert "auto Thing::_a(int x) const -> int {" in source
    assert "return _b_impl(s);" in source


def test_plain_methods_need_no_virtual_include():
    header = parse(VIRTUAL_CLASS % "    GDMETHOD()\n    void f();")
    assert "gdvirtual.gen.inc" not in emit_header(header)
    assert "#define GDAUTOBIND_thing_h_5" in emit_header(header)


@pytest.mark.parametrize(
    "body, message",
    [
        ("GDMETHOD(virtual)\nint _a(int x) { return x; }", "must not have a body"),
        ("GDMETHOD(virtual)\nstatic int _a(int x);", "cannot be static"),
        ("GDMETHOD(virtual, name = \"b\")\nint _a(int x);", "'name' is not supported"),
        ("GDMETHOD(virtual, required, native)\nint _a(int x);", "both 'required' and 'native'"),
        ("GDMETHOD(native)\nint _a(int x);", "'native' only applies to 'virtual'"),
        ("GDMETHOD(virtual, native = loud)\nint _a(int x);", "'native = exposed'"),
        ("GDMETHOD(virtual)\nconst godot::String &_a();", "must return by value"),
        ("GDMETHOD(virtual)\nvoid _a(godot::HashMap<int, int> m);", "contains a comma"),
        ("GDENUM()\nenum E { A };\nGDMETHOD(virtual)\nvoid _a(E e);", "uses E"),
        ("GDMETHOD() void f(); GDPROPERTY() int x;", "on separate lines"),
    ],
)
def test_virtual_errors(body, message):
    with pytest.raises(ParseError) as info:
        emit_source(parse(VIRTUAL_CLASS % body))
    assert message in str(info.value)
