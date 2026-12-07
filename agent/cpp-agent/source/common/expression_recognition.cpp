#include "expression_recognition.h"

#include <cctype>
#include <iostream>
#include <optional>
#include <regex>
#include <sstream>
#include <string>
#include <vector>

#include "MaaFramework/MaaAPI.h"
#include "MaaFramework/Utility/MaaBuffer.h"

#include "param_utils.h"

namespace maapcr
{
namespace
{
std::string trim(const std::string& s)
{
    size_t b = 0;
    while (b < s.size() && std::isspace(static_cast<unsigned char>(s[b]))) {
        ++b;
    }
    size_t e = s.size();
    while (e > b && std::isspace(static_cast<unsigned char>(s[e - 1]))) {
        --e;
    }
    return s.substr(b, e - b);
}

// Parse an integer from OCR text like "960/419", "893,376,828", "Lv.361".
// If want_max is true and text contains '/', returns the number after '/'.
std::optional<int64_t> parse_number_from_text(const std::string& raw, bool want_max)
{
    std::string cleaned;
    cleaned.reserve(raw.size());
    for (char c : raw) {
        if (c != ',' && c != ' ') {
            cleaned.push_back(c);
        }
    }

    std::string target = cleaned;
    const auto slash = cleaned.find('/');
    if (slash != std::string::npos) {
        target = want_max ? cleaned.substr(slash + 1) : cleaned.substr(0, slash);
    }

    std::regex num_re(R"((-?\d+))");
    std::smatch m;
    if (!std::regex_search(target, m, num_re)) {
        return std::nullopt;
    }
    try {
        return std::stoll(m[1].str());
    } catch (...) {
        return std::nullopt;
    }
}

// Extract recognized text from MaaFramework OCR detail JSON (prefers "best", falls back to first "text").
std::string extract_ocr_text(const std::string& detail_json)
{
    const auto best_pos = detail_json.find("\"best\"");
    const std::string slice = (best_pos != std::string::npos) ? detail_json.substr(best_pos) : detail_json;
    const std::string best_text = param::extract_string(slice, "text");
    if (!best_text.empty()) {
        return best_text;
    }
    return param::extract_string(detail_json, "text");
}

std::optional<int64_t> resolve_node_number(
    MaaContext* context, const MaaImageBuffer* image, const std::string& placeholder, std::string& out_raw_text)
{
    if (!context || !image) {
        return std::nullopt;
    }
    bool want_max = false;
    std::string node_name = placeholder;
    constexpr const char* kMaxSuffix = ".max";
    if (node_name.size() > 4 && node_name.compare(node_name.size() - 4, 4, kMaxSuffix) == 0) {
        want_max = true;
        node_name.erase(node_name.size() - 4);
    }

    const MaaRecoId reco_id = MaaContextRunRecognition(context, node_name.c_str(), "{}", image);
    if (reco_id == MaaInvalidId) {
        return std::nullopt;
    }

    MaaTasker* tasker = MaaContextGetTasker(context);
    if (!tasker) {
        return std::nullopt;
    }

    MaaStringBuffer* rn = MaaStringBufferCreate();
    MaaStringBuffer* alg = MaaStringBufferCreate();
    MaaStringBuffer* detail = MaaStringBufferCreate();
    MaaBool hit = false;
    MaaRect box {};
    const MaaBool ok = MaaTaskerGetRecognitionDetail(tasker, reco_id, rn, alg, &hit, &box, detail, nullptr, nullptr);
    const std::string detail_str = (ok && detail) ? std::string(MaaStringBufferGet(detail)) : "";
    MaaStringBufferDestroy(rn);
    MaaStringBufferDestroy(alg);
    MaaStringBufferDestroy(detail);

    if (!ok || !hit || detail_str.empty()) {
        return std::nullopt;
    }

    out_raw_text = extract_ocr_text(detail_str);
    return parse_number_from_text(out_raw_text, want_max);
}

// Evaluate simple integer +/- expression like "960 - 12" or "-5".
std::optional<int64_t> eval_arith(const std::string& expr)
{
    std::string s = trim(expr);
    if (s.empty()) {
        return std::nullopt;
    }
    size_t i = 0;
    auto parse_term = [&]() -> std::optional<int64_t> {
        while (i < s.size() && std::isspace(static_cast<unsigned char>(s[i]))) ++i;
        int64_t sign = 1;
        if (i < s.size() && (s[i] == '+' || s[i] == '-')) {
            if (s[i] == '-') sign = -1;
            ++i;
        }
        while (i < s.size() && std::isspace(static_cast<unsigned char>(s[i]))) ++i;
        size_t start = i;
        while (i < s.size() && std::isdigit(static_cast<unsigned char>(s[i]))) ++i;
        if (start == i) return std::nullopt;
        try {
            return sign * std::stoll(s.substr(start, i - start));
        } catch (...) {
            return std::nullopt;
        }
    };

    auto acc = parse_term();
    if (!acc) return std::nullopt;

    while (i < s.size()) {
        while (i < s.size() && std::isspace(static_cast<unsigned char>(s[i]))) ++i;
        if (i >= s.size()) break;
        char op = s[i++];
        if (op != '+' && op != '-') return std::nullopt;
        auto rhs = parse_term();
        if (!rhs) return std::nullopt;
        *acc = (op == '+') ? (*acc + *rhs) : (*acc - *rhs);
    }
    return acc;
}

bool eval_single_comparison(const std::string& clause)
{
    std::regex cmp_re(R"(^\s*(.+?)\s*(>=|<=|==|!=|>|<)\s*(.+?)\s*$)");
    std::smatch m;
    if (!std::regex_match(clause, m, cmp_re)) {
        return false;
    }
    const auto lhs = eval_arith(m[1].str());
    const auto rhs = eval_arith(m[3].str());
    if (!lhs || !rhs) {
        return false;
    }
    const auto op = m[2].str();
    if (op == ">=") return *lhs >= *rhs;
    if (op == "<=") return *lhs <= *rhs;
    if (op == ">") return *lhs > *rhs;
    if (op == "<") return *lhs < *rhs;
    if (op == "==") return *lhs == *rhs;
    if (op == "!=") return *lhs != *rhs;
    return false;
}

std::vector<std::string> split_by(const std::string& s, const std::string& delim)
{
    std::vector<std::string> parts;
    size_t pos = 0;
    while (true) {
        const auto next = s.find(delim, pos);
        if (next == std::string::npos) {
            parts.push_back(s.substr(pos));
            break;
        }
        parts.push_back(s.substr(pos, next - pos));
        pos = next + delim.size();
    }
    return parts;
}

bool eval_boolean_expression(const std::string& expr)
{
    for (const auto& or_branch : split_by(expr, "||")) {
        bool and_ok = true;
        for (const auto& and_clause : split_by(or_branch, "&&")) {
            if (!eval_single_comparison(and_clause)) {
                and_ok = false;
                break;
            }
        }
        if (and_ok) {
            return true;
        }
    }
    return false;
}

std::string json_escape(const std::string& s)
{
    std::string out;
    out.reserve(s.size() + 8);
    for (char c : s) {
        if (c == '"' || c == '\\') {
            out.push_back('\\');
        }
        out.push_back(c);
    }
    return out;
}

std::string extract_expression(const char* param)
{
    if (!param) {
        return {};
    }
    const std::string text = param;
    const std::string extracted = param::extract_string(text, "expression");
    return extracted.empty() ? text : extracted;
}
} // namespace

MaaBool expression_recognition(
    MaaContext* context, MaaTaskId, const char*, const char*, const char* custom_recognition_param,
    const MaaImageBuffer* image, const MaaRect* roi, void*, MaaRect* out_box, MaaStringBuffer* out_detail)
{
    const auto expression = extract_expression(custom_recognition_param);
    std::string resolved;
    bool resolve_failed = false;

    std::regex ph_re(R"(\{([A-Za-z0-9_.-]+)\})");
    size_t last = 0;
    for (auto it = std::sregex_iterator(expression.begin(), expression.end(), ph_re);
         it != std::sregex_iterator(); ++it) {
        const auto& m = *it;
        resolved.append(expression, last, static_cast<size_t>(m.position()) - last);
        const std::string ph = m[1].str();
        std::string raw_text;
        const auto val = resolve_node_number(context, image, ph, raw_text);
        if (!val) {
            std::cout << "[MaaPCR][Expression] failed to resolve {" << ph << "}" << std::endl;
            resolve_failed = true;
            break;
        }
        std::cout << "[MaaPCR][Expression] {" << ph << "} = " << *val
                  << " (raw=\"" << raw_text << "\")" << std::endl;
        resolved.append(std::to_string(*val));
        last = static_cast<size_t>(m.position() + m.length());
    }
    if (!resolve_failed) {
        resolved.append(expression, last, std::string::npos);
    }

    const bool matched = !resolve_failed && eval_boolean_expression(resolved);
    if (roi && out_box) {
        *out_box = *roi;
    }
    if (out_detail) {
        std::ostringstream oss;
        oss << R"({"expression":")" << json_escape(expression)
            << R"(","resolved":")" << json_escape(resolved)
            << R"(","matched":)" << (matched ? "true" : "false") << "}";
        MaaStringBufferSet(out_detail, oss.str().c_str());
    }
    std::cout << "[MaaPCR][Expression] \"" << expression << "\" -> \"" << resolved
              << "\" => " << (matched ? "true" : "false") << std::endl;
    return matched;
}
}
