#pragma once

#include <string>
#include <vector>

// Minimal JSON-lite parameter extraction using std::regex.
// MaaPCR intentionally does not depend on a full JSON library.
// These helpers are shared by common Custom Action utils and PCR business actions.

namespace maapcr::param
{
// Extract the first "key": "string-value" pair.
std::string extract_string(const std::string& text, const std::string& key);

// Extract "key": bool. Returns default_value when not found.
bool extract_bool(const std::string& text, const std::string& key, bool default_value);

// Extract "key": integer. Returns default_value when not found.
int extract_int(const std::string& text, const std::string& key, int default_value);

// Extract "key": ["a", "b", ...] as a vector of strings.
std::vector<std::string> extract_string_array(const std::string& text, const std::string& key);
} // namespace maapcr::param
