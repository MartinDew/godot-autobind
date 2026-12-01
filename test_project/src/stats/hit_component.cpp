#include "stats/hit_component.h"

int HitComponent::hit(int amount) {
	hits += amount;
	return hits;
}

void HitComponent::_enter_tree() {
	hits = 1;
}
