extends SceneTree

var failures := 0


func check(cond: bool, what: String) -> void:
	if cond:
		print("  ok   ", what)
	else:
		failures += 1
		printerr("  FAIL ", what)


func prop(cls: StringName, name: String) -> Dictionary:
	for p in ClassDB.class_get_property_list(cls, true):
		if p.name == name:
			return p
	return {}


func prop_names(cls: StringName) -> Array:
	return ClassDB.class_get_property_list(cls, true).map(func(p): return p.name)


func _init() -> void:
	for cls in [&"Player", &"KitchenSink", &"MethodsOnly"]:
		check(ClassDB.class_exists(cls), "%s is registered" % cls)

	print("Player")
	var health := prop(&"Player", "health")
	check(health.get("type") == TYPE_INT, "health is int")
	check(health.get("hint") == PROPERTY_HINT_RANGE and health.get("hint_string") == "0,100,1", "health range hint")
	check(ClassDB.class_get_property_setter(&"Player", &"speed") == &"set_speed_clamped", "speed uses the user setter")
	check(ClassDB.class_get_property_setter(&"Player", &"team") == &"", "team is read-only")
	check(prop(&"Player", "team").get("class_name") == &"Player.Team", "team carries its enum class_name")
	check(prop_names(&"Player").slice(0, 4) == ["Stats", "health", "speed", "team"], "group precedes its properties")
	check(ClassDB.class_get_integer_constant(&"Player", &"TEAM_BLUE") == 1, "TEAM_BLUE constant")
	check(ClassDB.class_get_integer_constant_enum(&"Player", &"TEAM_BLUE") == &"Team", "TEAM_BLUE belongs to Team")
	check(ClassDB.class_has_signal(&"Player", &"died"), "died signal")
	var died_args: Array = ClassDB.class_get_signal(&"Player", &"died").args
	check(died_args.size() == 1 and died_args[0].name == "killer_id" and died_args[0].type == TYPE_INT, "died(killer_id: int)")

	var player: Node = ClassDB.instantiate(&"Player")
	check(player.get("health") == 100, "health default")
	check(player.damage(30) == 70, "damage() uses default crit=false")
	check(player.damage(10, true) == 50, "damage(crit=true)")
	player.set("speed", 50.0)
	check(is_equal_approx(player.get("speed"), 10.0), "speed setter clamps")
	var received := []
	player.died.connect(func(killer_id): received.append(killer_id))
	player.damage(100)
	check(received == [-1], "died emitted")
	player.free()

	print("KitchenSink")
	var res := prop(&"KitchenSink", "ref_resource")
	check(res.get("type") == TYPE_OBJECT and res.get("hint") == PROPERTY_HINT_RESOURCE_TYPE and res.get("hint_string") == "Resource", "Ref<Resource> hint")
	var nodes := prop(&"KitchenSink", "ref_nodes")
	check(nodes.get("type") == TYPE_ARRAY and nodes.get("hint") == PROPERTY_HINT_ARRAY_TYPE and nodes.get("hint_string") == "Node", "TypedArray<Node> hint")
	check(prop_names(&"KitchenSink").slice(0, 7) == ["Refs", "ref_resource", "ref_nodes", "Inner", "hidden_count", "hidden_count_view", "flags"], "group/subgroup order")
	var flags := prop(&"KitchenSink", "flags")
	check(flags.get("hint") == PROPERTY_HINT_FLAGS and flags.get("usage") == PROPERTY_USAGE_STORAGE | PROPERTY_USAGE_EDITOR, "flags hint + usage")
	check(prop(&"KitchenSink", "notes").get("hint") == PROPERTY_HINT_MULTILINE_TEXT, "notes multiline hint")
	check(ClassDB.class_get_property_getter(&"KitchenSink", &"hidden_count_view") == &"count_hidden", "user getter bound")
	check(ClassDB.class_get_integer_constant(&"KitchenSink", &"FLAG_C") == 4, "FLAG_C constant")
	check(ClassDB.is_class_enum_bitfield(&"KitchenSink", &"Flags"), "Flags is a bitfield")
	check(ClassDB.class_has_method(&"KitchenSink", &"scaled_by") and not ClassDB.class_has_method(&"KitchenSink", &"scale"), "renamed method")
	check(ClassDB.class_has_signal(&"KitchenSink", &"changed") and ClassDB.class_has_signal(&"KitchenSink", &"renamed"), "signals")

	var sink: RefCounted = ClassDB.instantiate(&"KitchenSink")
	check(ClassDB.class_call_static(&"KitchenSink", &"add", 1) == 3, "static add() default")
	check(sink.describe() == "x:1.0,2.0", "describe() defaults")
	check(sink.describe("p", Vector2(3, 4)) == "p:3.0,4.0", "describe() args")
	check(sink.scaled_by(Vector2(1, 1)) == Vector2(2, 2), "scaled_by() default")
	check(sink.get_mode_twice() == 1, "enum default arg")
	check(sink.get("hidden_count") == 3, "protected getter reachable via property")
	sink.set("hidden_count", 9)
	check(sink.get("hidden_count_view") == 9, "private setter reachable via property")
	sink.set("mode", 1)
	check(sink.get("mode") == 1, "enum property round-trip")
	var node := Node.new()
	sink.set("target", node)
	check(sink.get("target") == node, "Node* property round-trip")
	node.free()

	var only: Object = ClassDB.instantiate(&"MethodsOnly")
	check(only.twice(21) == 42, "methods-only class")
	only.free()

	print("HitReactor (GDMETHOD(virtual))")
	var flags_by_name := {}
	for m in ClassDB.class_get_method_list(&"HitReactor", true):
		flags_by_name[m.name] = m
	check(flags_by_name.get("_on_hit", {}).get("flags", 0) == METHOD_FLAG_VIRTUAL | METHOD_FLAG_CONST, "const virtual registered")
	check(flags_by_name.get("_on_hit", {}).get("args", []).map(func(a): return a.name) == ["amount", "crit"], "virtual argument names")
	check(flags_by_name.get("_must_handle", {}).get("flags", 0) & METHOD_FLAG_VIRTUAL_REQUIRED != 0, "required virtual flagged")
	check(ClassDB.class_has_method(&"HitReactor", &"_describe_impl") and not ClassDB.class_has_method(&"HitReactor", &"_on_hit_impl"), "only native = exposed binds the base")

	var reactor: Node = ClassDB.instantiate(&"HitReactor")
	check(reactor.apply(3, false) == 3 and reactor.apply(3, true) == 6, "native base runs without a script; plain virtual returns 0")
	check(reactor.describe_via("p") == "p-native", "exposed native base")
	reactor.notify_via(7)
	check(reactor.get("last_code") == 7, "void native base runs")
	var script := GDScript.new()
	script.source_code = """extends HitReactor
func _on_hit(amount: int, crit: bool) -> int:
	return 100
func _score(amount: int, crit: bool) -> int:
	return 5
func _describe(prefix: String) -> String:
	return _describe_impl(prefix) + "+script"
func _notify(code: int) -> void:
	pass
"""
	check(script.reload() == OK, "override script compiles")
	reactor.set_script(script)
	check(reactor.apply(3, false) == 105, "script overrides win over the native base")
	check(reactor.describe_via("p") == "p-native+script", "script calls the exposed native base")
	reactor.notify_via(9)
	check(reactor.get("last_code") == 7, "void override replaces the native base")
	reactor.free()
	var loud: Node = ClassDB.instantiate(&"LoudReactor")
	check(loud.apply(3, true) == 30, "C++ subclass overrides the native base")
	loud.free()

	print("HitComponent (header in a subfolder)")
	var hit: Node = ClassDB.instantiate(&"HitComponent")
	check(hit.hit(2) == 2 and hit.hit(3) == 5 and hit.get("hits") == 5, "subfolder class methods and property")
	hit.free()


# The root only joins the tree once the first frame runs, so tree-dependent checks wait for it.
func _initialize() -> void:
	var hit: Node = ClassDB.instantiate(&"HitComponent")
	root.add_child(hit)
	await process_frame
	check(hit.get("hits") == 1, "unbound _enter_tree override still runs")
	hit.queue_free()

	if failures:
		printerr("%d check(s) failed" % failures)
	else:
		print("all checks passed")
	quit(1 if failures else 0)
