#!/usr/bin/env bash
# Usage: GODOT=/path/to/godot ./run_tests.sh   (GODOT unset skips the in-engine checks)
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(dirname "$here")"
py="${PYTHON:-$repo/.venv/bin/python}"

echo "== generator tests"
"$py" -m pytest -q "$repo/gdautobind/tests"

echo "== build"
(cd "$here" && "$py" -m SCons -j"$(nproc)")

echo "== private accessors stay private"
probe="$(mktemp --suffix=.cpp)"
trap 'rm -f "$probe"' EXIT
printf '#include "kitchen_sink.h"\nvoid f(sink::KitchenSink &k) { k.set_hidden_count(1); }\n' > "$probe"
if "${CXX:-g++}" -std=c++17 -fsyntax-only -I"$here/src" -I"$here/gen" -I"$repo/gdautobind/include" \
	-I"$here/godot-cpp/include" -I"$here/godot-cpp/gen/include" -I"$here/godot-cpp/gdextension" "$probe" 2>/dev/null; then
	echo "calling a private generated setter compiled" >&2
	exit 1
fi
echo "ok"

if [[ -z "${GODOT:-}" ]]; then
	echo "== GODOT not set; skipping in-engine checks"
	exit 0
fi
echo "== in-engine checks"
# Godot 4.7 aborts in --import/--quit on the first scan that finds a GDExtension; --quit-after avoids it.
"$GODOT" --headless --editor --path "$here/demo" --quit-after 120 >/dev/null 2>&1
"$GODOT" --headless --path "$here/demo" -s res://test_autobind.gd
