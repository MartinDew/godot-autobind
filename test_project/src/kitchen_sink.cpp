#include "kitchen_sink.h"

using namespace godot;

namespace sink {

int KitchenSink::add(int a, int b) {
	return a + b;
}

String KitchenSink::describe(const String &prefix, Vector2 at) const {
	return prefix + String(":") + String::num(at.x) + String(",") + String::num(at.y);
}

Vector2 KitchenSink::scale(Vector2 v, float factor) const {
	return v * factor;
}

} // namespace sink
