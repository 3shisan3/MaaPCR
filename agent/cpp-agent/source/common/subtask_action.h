#pragma once

#include "MaaFramework/MaaDef.h"

namespace maapcr
{
MaaBool subtask_action(
    MaaContext* context,
    MaaTaskId task_id,
    const char* node_name,
    const char* custom_action_name,
    const char* custom_action_param,
    MaaRecoId reco_id,
    const MaaRect* box,
    void* trans_arg);
}
