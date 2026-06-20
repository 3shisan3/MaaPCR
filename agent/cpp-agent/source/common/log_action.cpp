#include "log_action.h"

#include <iostream>
#include <string>

namespace maapcr
{
MaaBool log_action(
    MaaContext*, MaaTaskId, const char* node_name, const char*, const char* custom_action_param, MaaRecoId, const MaaRect*, void*)
{
    std::cout << "[MaaPCR][Log] node=" << (node_name ? node_name : "")
              << " param=" << (custom_action_param ? custom_action_param : "") << std::endl;
    return true;
}
}
