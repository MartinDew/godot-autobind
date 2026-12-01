#pragma once

#include <godot_cpp/classes/node.hpp>

#include "gdautobind.hpp"
#include "player.gen.h"

class Player : public godot::Node {
	GDAUTOCLASS(Player, godot::Node)

public:
	GDENUM()
	enum Team {
		TEAM_RED,
		TEAM_BLUE,
	};

	GDSIGNAL(died, int killer_id)

	GDMETHOD()
	int damage(int amount, bool crit = false);

	void set_speed_clamped(float p_speed);

private:
	GDGROUP("Stats")
	GDPROPERTY(hint = range, hint_string = "0,100,1")
	int health = 100;

	GDPROPERTY(get = public, set = set_speed_clamped)
	float speed = 5.0f;

	GDPROPERTY(set = none)
	Team team = TEAM_RED;
};
