#include "hit_reactor.h"
#include "kitchen_sink.h"
#include "player.h"
#include "stats/hit_component.h"

#include <gdextension_interface.h>
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/core/defs.hpp>
#include <godot_cpp/godot.hpp>

using namespace godot;

static void initialize_autobind_test(ModuleInitializationLevel p_level) {
	if (p_level != MODULE_INITIALIZATION_LEVEL_SCENE) {
		return;
	}
	GDREGISTER_CLASS(Player);
	GDREGISTER_CLASS(sink::KitchenSink);
	GDREGISTER_CLASS(sink::MethodsOnly);
	GDREGISTER_CLASS(HitComponent);
	GDREGISTER_CLASS(HitReactor);
	GDREGISTER_CLASS(LoudReactor);
}

static void uninitialize_autobind_test(ModuleInitializationLevel p_level) {
}

extern "C" {

GDExtensionBool GDE_EXPORT autobind_test_init(GDExtensionInterfaceGetProcAddress p_get_proc_address, GDExtensionClassLibraryPtr p_library, GDExtensionInitialization *r_initialization) {
	GDExtensionBinding::InitObject init_obj(p_get_proc_address, p_library, r_initialization);
	init_obj.register_initializer(initialize_autobind_test);
	init_obj.register_terminator(uninitialize_autobind_test);
	init_obj.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);
	return init_obj.init();
}
}
