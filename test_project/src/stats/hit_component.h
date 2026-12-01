#pragma once

#include <godot_cpp/classes/node.hpp>
#include <gdautobind.hpp>
#include <hit_component.gen.h>

using namespace godot;

class HitComponent : public Node {
	GDAUTOCLASS(HitComponent, Node);

public:
	GDMETHOD()
	int hit(int amount);

private:
	GDPROPERTY()
	int hits = 0;
};
