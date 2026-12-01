#include "player.h"

using namespace godot;

int Player::damage(int amount, bool crit) {
	const int dealt = crit ? amount * 2 : amount;
	health = health > dealt ? health - dealt : 0;
	if (health == 0) {
		emit_signal("died", -1);
	}
	return health;
}

void Player::set_speed_clamped(float p_speed) {
	speed = p_speed < 0.0f ? 0.0f : (p_speed > 10.0f ? 10.0f : p_speed);
}
