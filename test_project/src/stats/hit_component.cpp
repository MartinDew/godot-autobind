#include "stats/hit_component.h"

int HitComponent::hit(int amount) {
	hits += amount;
	return hits;
}
