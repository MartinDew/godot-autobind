#pragma once

#include <godot_cpp/classes/node.hpp>
#include <hit_component.gen.h>

using namespace godot;

#if defined(_WIN32)
#define AUTOBIND_TEST_API __declspec(dllexport)
#else
#define AUTOBIND_TEST_API __attribute__((visibility("default")))
#endif

class AUTOBIND_TEST_API HitComponent : public Node {
	GDAUTOCLASS(HitComponent, Node);

public:
	GDMETHOD();
	int hit(int amount);

	void _enter_tree() override;

private:
	GDPROPERTY();
	int hits = 0;
};
