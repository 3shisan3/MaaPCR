#include "subtask_action.h"

#include <iostream>
#include <regex>
#include <string>
#include <vector>

#include "MaaFramework/MaaAPI.h"

namespace maapcr
{
static std::vector<std::string> parse_subtasks(const char* param)
{
    std::vector<std::string> tasks;
    if (!param) {
        return tasks;
    }
    std::string text = param;
    std::regex string_re(R"maa("([A-Za-z0-9_\-]+)")maa");
    bool in_sub = text.find("\"sub\"") != std::string::npos;
    if (!in_sub) {
        return tasks;
    }
    for (auto it = std::sregex_iterator(text.begin(), text.end(), string_re); it != std::sregex_iterator(); ++it) {
        const auto value = (*it)[1].str();
        if (value != "sub" && value != "continue" && value != "strict") {
            tasks.emplace_back(value);
        }
    }
    return tasks;
}

static bool parse_bool(const std::string& text, const std::string& key, bool default_value)
{
    const auto pos = text.find("\"" + key + "\"");
    if (pos == std::string::npos) {
        return default_value;
    }
    const auto true_pos = text.find("true", pos);
    const auto false_pos = text.find("false", pos);
    if (true_pos != std::string::npos && (false_pos == std::string::npos || true_pos < false_pos)) {
        return true;
    }
    if (false_pos != std::string::npos) {
        return false;
    }
    return default_value;
}

MaaBool subtask_action(
    MaaContext* context, MaaTaskId, const char*, const char*, const char* custom_action_param, MaaRecoId, const MaaRect*, void*)
{
    const std::string param = custom_action_param ? custom_action_param : "";
    const auto tasks = parse_subtasks(custom_action_param);
    const bool continue_on_failure = parse_bool(param, "continue", false);
    const bool strict = parse_bool(param, "strict", true);

    bool has_failure = false;
    for (const auto& task : tasks) {
        std::cout << "[MaaPCR][SubTask] run " << task << std::endl;
        const MaaTaskId id = MaaContextRunTask(context, task.c_str(), "{}");
        if (id == MaaInvalidId) {
            has_failure = true;
            if (!continue_on_failure) {
                break;
            }
        }
    }
    return !(has_failure && strict);
}
}
