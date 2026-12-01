#pragma once

#include <godot_cpp/classes/node.hpp>
#include <godot_cpp/classes/ref_counted.hpp>
#include <godot_cpp/classes/resource.hpp>
#include <godot_cpp/variant/string.hpp>
#include <godot_cpp/variant/typed_array.hpp>
#include <godot_cpp/variant/vector2.hpp>

#include "gdautobind.hpp"
#include "kitchen_sink.gen.h"

namespace sink {

class KitchenSink : public godot::RefCounted {
	GDAUTOCLASS(KitchenSink, godot::RefCounted)

public:
	GDENUM(bitfield)
	enum Flags {
		FLAG_A = 1,
		FLAG_B = 2,
		FLAG_C = 4,
	};

	GDENUM()
	enum Mode {
		MODE_IDLE,
		MODE_BUSY,
	};

	GDSIGNAL(changed)
	GDSIGNAL(renamed, const godot::String &old_name, godot::String new_name)

	GDMETHOD()
	static int add(int a, int b = 2);

	GDMETHOD()
	godot::String describe(const godot::String &prefix = godot::String("x"), godot::Vector2 at = godot::Vector2(1, 2)) const;

	GDMETHOD(name = "scaled_by")
	godot::Vector2 scale(godot::Vector2 v, float factor = 2.0f) const;

	GDMETHOD()
	Mode get_mode_twice(Mode m = MODE_BUSY) const { return m; }

	GDMETHOD()
	int count_hidden() const { return hidden_count_; }

protected:
	GDGROUP("Refs", "ref_")
	GDPROPERTY()
	godot::Ref<godot::Resource> m_ref_resource;

	GDPROPERTY()
	godot::TypedArray<godot::Node> ref_nodes;

	GDSUBGROUP("Inner", "")
	GDPROPERTY(get = protected, set = private)
	int hidden_count_ = 3;

	GDPROPERTY(get = count_hidden, set = none, name = "hidden_count_view")
	int hidden_mirror = 0;

	GDPROPERTY(
			hint = flags,
			hint_string = "A,B,C",
			usage = storage | editor)
	int flags = FLAG_A | FLAG_C;

	GDPROPERTY()
	Mode mode = MODE_IDLE;

	GDPROPERTY()
	godot::Node *target = nullptr;

	GDPROPERTY(hint = multiline_text)
	godot::String notes;

public:
	int peek_hidden_count_via_accessor() const { return get_hidden_count(); }
	void poke_hidden_count_via_accessor(int v) { set_hidden_count(v); }
};

} // namespace sink

namespace sink {

class MethodsOnly : public godot::Object {
	GDAUTOCLASS(MethodsOnly, godot::Object)

public:
	GDMETHOD()
	int twice(int v) const { return v * 2; }
};

} // namespace sink
