// gdautobind: annotation macros read by the gdautobind generator.
//
// Annotated headers end their include list with their generated "<header>.gen.h",
// which sets GDAUTOBIND_FILE_ID and defines the per-class and per-property bodies
// that the macros below expand to.
#pragma once

#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/core/type_info.hpp>

#define GDAUTOBIND_CAT_IMPL(m_a, m_b, m_c, m_d) m_a##m_b##m_c##m_d
#define GDAUTOBIND_CAT(m_a, m_b, m_c, m_d) GDAUTOBIND_CAT_IMPL(m_a, m_b, m_c, m_d)

#define GDAUTOCLASS(m_class, m_inherits) \
	GDCLASS(m_class, m_inherits)          \
	GDAUTOBIND_BODY_##m_class()

// Expand to what the generator wrote for the declaration below them: property accessors,
// or a virtual's GDVIRTUAL declaration (empty for plain methods).
#define GDPROPERTY(...) GDAUTOBIND_CAT(GDAUTOBIND_, GDAUTOBIND_FILE_ID, _, __LINE__)
#define GDMETHOD(...) GDAUTOBIND_CAT(GDAUTOBIND_, GDAUTOBIND_FILE_ID, _, __LINE__)

#define GDENUM(...)
#define GDSIGNAL(...)
#define GDGROUP(...)
#define GDSUBGROUP(...)

namespace gdautobind {

template <typename T>
godot::PropertyInfo property_info(const godot::StringName &p_name) {
	godot::PropertyInfo info = godot::GetTypeInfo<T>::get_class_info();
	info.name = p_name;
	return info;
}

} // namespace gdautobind
