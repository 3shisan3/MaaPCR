#include "expression_recognition.h"

#include <iostream>
#include <regex>
#include <string>

#include "MaaFramework/MaaAPI.h"
#include "MaaFramework/Utility/MaaBuffer.h"

namespace maapcr
{
static bool parse_simple_expression(const std::string& expression)
{
    std::regex cmp_re(R"(^\s*(-?\d+)\s*(>=|<=|==|!=|>|<)\s*(-?\d+)\s*$)");
    std::smatch m;
    if (!std::regex_match(expression, m, cmp_re)) {
        return false;
    }
    const int lhs = std::stoi(m[1].str());
    const auto op = m[2].str();
    const int rhs = std::stoi(m[3].str());
    if (op == ">=") return lhs >= rhs;
    if (op == "<=") return lhs <= rhs;
    if (op == ">") return lhs > rhs;
    if (op == "<") return lhs < rhs;
    if (op == "==") return lhs == rhs;
    if (op == "!=") return lhs != rhs;
    return false;
}

static std::string extract_expression(const char* param)
{
    if (!param) {
        return {};
    }
    std::string text = param;
    std::regex expr_re(R"maa("expression"\s*:\s*"([^"]+)")maa");
    std::smatch m;
    if (std::regex_search(text, m, expr_re)) {
        return m[1].str();
    }
    return text;
}

MaaBool expression_recognition(
    MaaContext*, MaaTaskId, const char*, const char*, const char* custom_recognition_param,
    const MaaImageBuffer*, const MaaRect* roi, void*, MaaRect* out_box, MaaStringBuffer* out_detail)
{
    const auto expression = extract_expression(custom_recognition_param);
    const bool matched = parse_simple_expression(expression);
    if (roi && out_box) {
        *out_box = *roi;
    }
    if (out_detail) {
        const std::string detail = std::string(R"({"expression":")") + expression + R"(","matched":)" + (matched ? "true" : "false") + "}";
        MaaStringBufferSet(out_detail, detail.c_str());
    }
    std::cout << "[MaaPCR][Expression] " << expression << " => " << matched << std::endl;
    return matched;
}
}
