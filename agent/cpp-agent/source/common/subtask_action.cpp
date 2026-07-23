#include "subtask_action.h"

#include <iostream>
#include <string>
#include <vector>

#include "MaaFramework/MaaAPI.h"

#include "param_utils.h"

namespace maapcr
{
MaaBool subtask_action(
    MaaContext* context, MaaTaskId, const char*, const char*, const char* custom_action_param, MaaRecoId, const MaaRect*, void*)
{
    const std::string param = custom_action_param ? custom_action_param : "";

    const auto tasks = param::extract_string_array(param, "sub");
    const bool continue_on_failure = param::extract_bool(param, "continue", false);
    const bool strict = param::extract_bool(param, "strict", true);

    bool has_failure = false;
    for (const auto& task : tasks) {
        std::cout << "[MaaPCR][SubTask] run " << task << std::endl;
        const MaaTaskId id = MaaContextRunTask(context, task.c_str(), "{}");
        if (id == MaaInvalidId) {
            std::cerr << "[MaaPCR][SubTask] " << task << " returned MaaInvalidId" << std::endl;
            has_failure = true;
            if (!continue_on_failure) {
                break;
            }
        }
    }
    return !(has_failure && strict);
}
}
