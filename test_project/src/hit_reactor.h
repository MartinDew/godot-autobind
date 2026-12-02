#pragma once

#include <godot_cpp/classes/node.hpp>
#include <godot_cpp/variant/string.hpp>

#include "hit_reactor.gen.h"

class HitReactor : public godot::Node {
	GDAUTOCLASS(HitReactor, godot::Node)

public:
	GDMETHOD(virtual)
	int _score(int amount, bool crit) const;

	GDMETHOD(virtual, native)
	int _on_hit(int amount, bool crit) const;

	GDMETHOD(virtual, native = exposed)
	godot::String _describe(const godot::String &prefix);

	GDMETHOD(virtual, native)
	void _notify(int code);

	GDMETHOD(virtual, required)
	void _must_handle();

	GDMETHOD()
	int apply(int amount, bool crit) const { return _on_hit(amount, crit) + _score(amount, crit); }

	GDMETHOD()
	godot::String describe_via(const godot::String &prefix) { return _describe(prefix); }

	GDMETHOD()
	void notify_via(int code) { _notify(code); }

protected:
	GDPROPERTY(set = none)
	int last_code = 0;
};

class LoudReactor : public HitReactor {
	GDAUTOCLASS(LoudReactor, HitReactor)

protected:
	int _on_hit_impl(int amount, bool crit) const override { return amount * 10; }
};
