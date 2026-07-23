#include "pcr_actions.h"

#include <iostream>
#include <string>
#include <vector>

#include "../common/param_utils.h"

namespace maapcr
{
namespace
{
void log_head(const char* action_name, const char* node, const std::string& param)
{
    std::cout << "[MaaPCR][" << action_name << "] node=" << (node ? node : "")
              << " param=" << (param.empty() ? "{}" : param) << std::endl;
}
} // namespace

// PCRLogin: entry hook for the startup pipeline.
// - Reads optional account_id (empty means: keep current session).
// - Does not drive the pipeline itself; subsequent "next" nodes take over.
// - Returns true so the pipeline continues.
MaaBool pcr_login_action(
    MaaContext*, MaaTaskId, const char* node, const char*, const char* custom_action_param, MaaRecoId, const MaaRect*, void*)
{
    const std::string param = custom_action_param ? custom_action_param : "";
    log_head("PCRLogin", node, param);

    const std::string account_id = param::extract_string(param, "account_id");
    if (!account_id.empty()) {
        std::cout << "[MaaPCR][PCRLogin] account_id=" << account_id << std::endl;
        // TODO: load config/accounts/<account_id>.json and inject pipeline overrides.
    }
    else {
        std::cout << "[MaaPCR][PCRLogin] no account_id, use current session" << std::endl;
    }
    return true;
}

// PCRDailyReward: parses the "types" array as a dispatch list.
// - Defaults to types = ["schedule", "gift"].
// - Only handles parameter parsing and logging; actual flow lives in the pipeline
//   (next / SubTask composition).
MaaBool pcr_daily_reward_action(
    MaaContext*, MaaTaskId, const char* node, const char*, const char* custom_action_param, MaaRecoId, const MaaRect*, void*)
{
    const std::string param = custom_action_param ? custom_action_param : "";
    log_head("PCRDailyReward", node, param);

    auto types = param::extract_string_array(param, "types");
    if (types.empty()) {
        types = { "schedule", "gift" };
    }
    const int max_attempts = param::extract_int(param, "max_attempts", 3);

    std::cout << "[MaaPCR][PCRDailyReward] max_attempts=" << max_attempts << " types=[";
    for (size_t i = 0; i < types.size(); ++i) {
        std::cout << types[i];
        if (i + 1 < types.size()) std::cout << ",";
    }
    std::cout << "]" << std::endl;

    return true;
}

// PCRSweep: reads stage / times. Currently only serves as entry hook.
// - stage = "preset" runs the main-quest sweep preset pipeline (`Combat.json`);
// - other stage names are accepted, pipeline drives the actual flow;
// - empty stage is rejected (safety net).
// Future: hook stamina OCR + Expression evaluator ({StaminaOCR} >= 12) here.
MaaBool pcr_sweep_action(
    MaaContext*, MaaTaskId, const char* node, const char*, const char* custom_action_param, MaaRecoId, const MaaRect*, void*)
{
    const std::string param = custom_action_param ? custom_action_param : "";
    log_head("PCRSweep", node, param);

    const std::string stage = param::extract_string(param, "stage");
    const int times = param::extract_int(param, "times", 1);

    std::cout << "[MaaPCR][PCRSweep] stage=\"" << stage << "\" times=" << times << std::endl;
    if (stage.empty()) {
        std::cerr << "[MaaPCR][PCRSweep] stage is empty, skip." << std::endl;
        return false;
    }
    return true;
}

// PCRShopBuy: reads shop_type / auto_refresh. Placeholder until OCR-based
// product / price recognition is implemented.
MaaBool pcr_shop_buy_action(
    MaaContext*, MaaTaskId, const char* node, const char*, const char* custom_action_param, MaaRecoId, const MaaRect*, void*)
{
    const std::string param = custom_action_param ? custom_action_param : "";
    log_head("PCRShopBuy", node, param);

    const std::string shop_type = param::extract_string(param, "shop_type");
    const bool auto_refresh = param::extract_bool(param, "auto_refresh", false);

    std::cout << "[MaaPCR][PCRShopBuy] shop_type=\"" << shop_type << "\" auto_refresh=" << auto_refresh << std::endl;
    return true;
}
}
