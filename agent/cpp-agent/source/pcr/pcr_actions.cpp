#include "pcr_actions.h"

#include <iostream>

namespace maapcr
{
MaaBool pcr_login_action(MaaContext*, MaaTaskId, const char* node, const char*, const char* param, MaaRecoId, const MaaRect*, void*)
{
    std::cout << "[MaaPCR][PCRLogin] node=" << (node ? node : "") << " param=" << (param ? param : "") << std::endl;
    return true;
}

MaaBool pcr_daily_reward_action(MaaContext*, MaaTaskId, const char* node, const char*, const char* param, MaaRecoId, const MaaRect*, void*)
{
    std::cout << "[MaaPCR][PCRDailyReward] node=" << (node ? node : "") << " param=" << (param ? param : "") << std::endl;
    return true;
}

MaaBool pcr_sweep_action(MaaContext*, MaaTaskId, const char* node, const char*, const char* param, MaaRecoId, const MaaRect*, void*)
{
    std::cout << "[MaaPCR][PCRSweep] node=" << (node ? node : "") << " param=" << (param ? param : "") << std::endl;
    return true;
}

MaaBool pcr_shop_buy_action(MaaContext*, MaaTaskId, const char* node, const char*, const char* param, MaaRecoId, const MaaRect*, void*)
{
    std::cout << "[MaaPCR][PCRShopBuy] node=" << (node ? node : "") << " param=" << (param ? param : "") << std::endl;
    return true;
}
}
