# gdautobind

Unreal-style annotations for [godot-cpp](https://github.com/godotengine/godot-cpp). Mark members in the class body and a generator writes `_bind_methods()` and the accessors.

```cpp
#include <godot_cpp/classes/node.hpp>

#include "player.gen.h" // generated; must be the last #include (it pulls in gdautobind.hpp)

class Player : public godot::Node {
	GDAUTOCLASS(Player, godot::Node) // GDCLASS + the _bind_methods declaration

public:
	GDENUM()
	enum Team { TEAM_RED, TEAM_BLUE };

	GDSIGNAL(died, int killer_id)

	GDMETHOD()
	int damage(int amount, bool crit = false);

private:
	GDGROUP("Stats")
	GDPROPERTY(hint = range, hint_string = "0,100,1")
	int health = 100; // public get_health() / set_health() are generated here

	GDPROPERTY(set = set_speed_clamped)
	float speed = 5.0f;

	GDPROPERTY(set = none)
	Team team = TEAM_RED; // read-only
};
```

For every header containing `GDAUTOCLASS`, the generator writes `gen/<header>.gen.h` and `gen/<header>.gen.cpp`. Output is flat: `src/stats/hit_component.h` produces `gen/hit_component.gen.h`, so the include is always the bare name. Two annotated headers with the same file name in different folders are rejected. Compile the `.gen.cpp` files with the rest of the extension. Registering classes in `register_types.cpp` is still done by hand (`GDREGISTER_CLASS`).

## Markers

| Marker | Goes before | Modifiers |
| --- | --- | --- |
| `GDAUTOCLASS(Class, Base)` | top of the class body, replacing `GDCLASS` | – |
| `GDPROPERTY(...)` | a member variable | `get`, `set`, `name`, `hint`, `hint_string`, `usage` |
| `GDMETHOD(...)` | a member function (static ok) | `name = "bound_name"`, `virtual`, `native`, `required` |
| `GDENUM(...)` | an unscoped `enum` | `bitfield` |
| `GDSIGNAL(name, Type arg, ...)` | anywhere in the class | – |
| `GDGROUP("Name"[, "prefix"])`, `GDSUBGROUP(...)` | the properties they group | – |

`GDPROPERTY` modifiers:

- **Accessors.** `get` / `set` each take one of the following:
  - `public` (the default), `protected` or `private`: a `get_<name>` / `set_<name>` is generated with that access.
  - Any other identifier: that existing member function is bound instead.
  - `none` (`set` only): the property is read-only.
- **Name.** The property name is the member name with a leading `m_` and a trailing `_` stripped. `name = "x"` overrides it.
- **Hints.** `hint = range` means `PROPERTY_HINT_RANGE`; full constant names also work. `usage = storage | editor` replaces the default usage flags.
- **Inferred info.** The type, the `Ref<T>` / `TypedArray<T>` / `Object*` hints and the enum class names come from godot-cpp's `GetTypeInfo<T>::get_class_info()`.

`GDMETHOD` argument names and C++ default arguments become the `D_METHOD` names and `DEFVAL`s. Overloads need distinct `name`s.

## Script-overridable virtuals

`GDMETHOD(virtual)` declares a method that GDScript (or C#) can override. Declare it like a normal method, but don't define it: the generator does.

```cpp
GDMETHOD(virtual)                    // no script override: returns a default value (0, "", null...)
int _score(int amount, bool crit) const;

GDMETHOD(virtual, native)            // no script override: calls _on_hit_impl, which you write
int _on_hit(int amount, bool crit) const;

GDMETHOD(virtual, native = exposed)  // also binds _describe_impl so scripts can call the base
godot::String _describe(const godot::String &prefix);

GDMETHOD(virtual, required)          // scripts must implement it; Godot flags the class otherwise
void _must_handle();
```

```cpp
int HitReactor::_on_hit_impl(int amount, bool crit) const { // base behaviour for `native`
	return crit ? amount * 2 : amount;
}
```

Call the virtual like any C++ method (`_on_hit(3, true)`). It runs, in order of preference:
1. the script override;
2. the most-derived C++ `_on_hit_impl`, which C++ subclasses change with a plain `override` (no marker);
3. a default-constructed value.

`GDVIRTUAL_IS_OVERRIDDEN(_on_hit)` still tells you whether a script overrides it. With `native = exposed`, a script override can extend the base:

```gdscript
func _describe(prefix: String) -> String:
	return _describe_impl(prefix) + "!"
```

The generator expands `GDMETHOD(virtual)` to godot-cpp's matching `GDVIRTUAL*` macro and includes `godot_cpp/core/gdvirtual.gen.inc` for you. Virtuals must:
- return by value;
- not be `static` or renamed;
- not take or return this class's `GDENUM`s (use `int`; the cast only exists in the `.gen.cpp`);
- have at most 12 parameters, with no commas in a type (use a typedef for `HashMap<K, V>`);
- not be marked both `required` and `native`.

## Rules and limits

- The `.gen.h` must be the **last** `#include` in the header. It sets `GDAUTOBIND_FILE_ID`, which `GDPROPERTY` and `GDMETHOD` combine with `__LINE__` to find what was generated for them. Put each on its own line. The same mechanism as Unreal's `CURRENT_FILE_ID` lets accessors use nested types declared earlier in the class.
- The `VARIANT_ENUM_CAST` / `VARIANT_BITFIELD_CAST` for each `GDENUM` is emitted into the `.gen.cpp`. If another translation unit passes the enum through a Variant, declare the cast there yourself.
- A trailing `;` after any marker is optional (`GDMETHOD();` and `GDMETHOD()` are the same).
- Don't put `GDMETHOD` on `override`s of engine virtuals such as `_enter_tree` or `_process`. godot-cpp already calls them through `GDCLASS`, and the generator rejects it. `GDMETHOD(virtual)` is for declaring your own script-overridable virtuals.
- Headers may be saved with a UTF-8 BOM and Windows line endings.
- Not supported:
  - `enum class` (godot-cpp can't convert scoped enums to Variant)
  - templates
  - vararg methods
  - braced default arguments (write `T()`)
- Invalid annotations fail generation with `file:line: message`. They are never silently skipped; that includes a `GDAUTOCLASS` the parser could not attach to a class, so a `.gen.h` is never written without its class body.

## Build integration (SCons)

```python
env = SConscript("godot-cpp/SConstruct", {"api_version": "4.7"})
SConscript("path/to/gdautobind/scons.py", exports="env")
sources = Glob("src/*.cpp") + env.GDAutobind("src", "gen")
```

The second argument is where generated files go. It can be any relative (to the SConstruct) or absolute path, e.g. `env.GDAutobind("src", "build/generated")`; the directory is created as needed. The compiled `.gen.os` objects land next to the generated sources.

`GDAutobind` adds the output directory, `src/` and `gdautobind/include` to `CPPPATH`, and regenerates when an annotated header or the generator changes. Outputs are only rewritten when their content changes.

Manual use: `PYTHONPATH=gdautobind python -m gdautobind --root src --out gen src/player.h`. `--out` sets the output directory; add it to your include paths.

## Tests

```sh
python -m venv .venv && .venv/bin/pip install scons pytest
git submodule update --init
GODOT=/path/to/godot-4.7+ test_project/run_tests.sh
```

`run_tests.sh` runs the following, in order:

1. The generator unit and golden tests (`UPDATE_GOLDEN=1` refreshes the golden files).
2. The test extension build against godot-cpp master.
3. A check that private generated accessors really are private.
4. `test_project/demo/test_autobind.gd` in a headless Godot, which checks ClassDB metadata and real calls.

## License

MIT, see [LICENSE](LICENSE).
