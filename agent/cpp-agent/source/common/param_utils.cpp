#include "param_utils.h"

#include <regex>

namespace maapcr::param
{
std::string extract_string(const std::string& text, const std::string& key)
{
    const std::regex re("\"" + key + R"maa("\s*:\s*"([^"]*)")maa");
    std::smatch m;
    if (std::regex_search(text, m, re)) {
        return m[1].str();
    }
    return {};
}

bool extract_bool(const std::string& text, const std::string& key, bool default_value)
{
    const std::regex re("\"" + key + R"maa("\s*:\s*(true|false))maa");
    std::smatch m;
    if (std::regex_search(text, m, re)) {
        return m[1].str() == "true";
    }
    return default_value;
}

int extract_int(const std::string& text, const std::string& key, int default_value)
{
    const std::regex re("\"" + key + R"maa("\s*:\s*(-?\d+))maa");
    std::smatch m;
    if (std::regex_search(text, m, re)) {
        try {
            return std::stoi(m[1].str());
        } catch (...) {
            return default_value;
        }
    }
    return default_value;
}

std::vector<std::string> extract_string_array(const std::string& text, const std::string& key)
{
    std::vector<std::string> out;
    const std::regex arr_re("\"" + key + R"maa("\s*:\s*\[([^\]]*)\])maa");
    std::smatch m;
    if (!std::regex_search(text, m, arr_re)) {
        return out;
    }
    const std::string body = m[1].str();
    const std::regex item_re(R"maa("([^"]*)")maa");
    for (auto it = std::sregex_iterator(body.begin(), body.end(), item_re); it != std::sregex_iterator(); ++it) {
        out.emplace_back((*it)[1].str());
    }
    return out;
}
} // namespace maapcr::param
