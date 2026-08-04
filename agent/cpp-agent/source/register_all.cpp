#include "register_all.h"

#include "MaaAgentServer/MaaAgentServerAPI.h"

#include "battle/battle_replay_action.h"
#include "common/expression_recognition.h"
#include "common/log_action.h"
#include "common/pipeline_override_action.h"
#include "common/subtask_action.h"
#include "pcr/pcr_actions.h"

namespace maapcr
{
void register_all()
{
    MaaAgentServerRegisterCustomAction("Log", log_action, nullptr);
    MaaAgentServerRegisterCustomAction("SubTask", subtask_action, nullptr);
    MaaAgentServerRegisterCustomAction("PipelineOverride", pipeline_override_action, nullptr);
    MaaAgentServerRegisterCustomRecognition("Expression", expression_recognition, nullptr);

    MaaAgentServerRegisterCustomAction("PCRLogin", pcr_login_action, nullptr);
    MaaAgentServerRegisterCustomAction("PCRDailyReward", pcr_daily_reward_action, nullptr);
    MaaAgentServerRegisterCustomAction("PCRSweep", pcr_sweep_action, nullptr);
    MaaAgentServerRegisterCustomAction("PCRShopBuy", pcr_shop_buy_action, nullptr);

    MaaAgentServerRegisterCustomAction("PCRBattleReplay", pcr_battle_replay_action, nullptr);
}
}
