#include "pipeline_override_action.h"

#include <iostream>

#include "MaaFramework/MaaAPI.h"

namespace maapcr
{
MaaBool pipeline_override_action(
    MaaContext* context, MaaTaskId, const char*, const char*, const char* custom_action_param, MaaRecoId, const MaaRect*, void*)
{
    if (!custom_action_param || !*custom_action_param) {
        std::cout << "[MaaPCR][PipelineOverride] empty patch" << std::endl;
        return true;
    }
    const bool ok = MaaContextOverridePipeline(context, custom_action_param);
    std::cout << "[MaaPCR][PipelineOverride] applied=" << ok << std::endl;
    return ok;
}
}
