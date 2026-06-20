#pragma once

#include "MaaFramework/MaaDef.h"

namespace maapcr
{
MaaBool pcr_login_action(MaaContext*, MaaTaskId, const char*, const char*, const char*, MaaRecoId, const MaaRect*, void*);
MaaBool pcr_daily_reward_action(MaaContext*, MaaTaskId, const char*, const char*, const char*, MaaRecoId, const MaaRect*, void*);
MaaBool pcr_sweep_action(MaaContext*, MaaTaskId, const char*, const char*, const char*, MaaRecoId, const MaaRect*, void*);
MaaBool pcr_shop_buy_action(MaaContext*, MaaTaskId, const char*, const char*, const char*, MaaRecoId, const MaaRect*, void*);
}
