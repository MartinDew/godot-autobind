#include "hit_reactor.h"

using namespace godot;

int HitReactor::_on_hit_impl(int amount, bool crit) const {
	return crit ? amount * 2 : amount;
}

String HitReactor::_describe_impl(const String &prefix) {
	return prefix + String("-native");
}

void HitReactor::_notify_impl(int code) {
	last_code = code;
}
