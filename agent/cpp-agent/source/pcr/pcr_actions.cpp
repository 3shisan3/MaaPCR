#include "pcr_actions.h"

#include <filesystem>
#include <fstream>
#include <iostream>
#include <optional>
#include <regex>
#include <sstream>
#include <string>
#include <vector>

#include "MaaFramework/MaaAPI.h"
#include "MaaFramework/Utility/MaaBuffer.h"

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

std::string read_file_text(const std::filesystem::path& path)
{
    std::ifstream ifs(path);
    if (!ifs) {
        return {};
    }
    std::ostringstream oss;
    oss << ifs.rdbuf();
    return oss.str();
}

struct StaminaReading
{
    int current = 0;
    int maximum = 0;
    std::string raw;
};

std::optional<StaminaReading> read_stamina_ocr(MaaContext* context, const std::string& node_name)
{
    if (!context || node_name.empty()) {
        return std::nullopt;
    }
    MaaTasker* tasker = MaaContextGetTasker(context);
    if (!tasker) {
        return std::nullopt;
    }
    MaaController* ctrl = MaaTaskerGetController(tasker);
    if (!ctrl) {
        return std::nullopt;
    }

    MaaImageBuffer* img = MaaImageBufferCreate();
    if (!img) {
        return std::nullopt;
    }
    const MaaBool has_img = MaaControllerCachedImage(ctrl, img);
    if (!has_img) {
        MaaImageBufferDestroy(img);
        return std::nullopt;
    }

    const MaaRecoId reco_id = MaaContextRunRecognition(context, node_name.c_str(), "{}", img);
    MaaImageBufferDestroy(img);
    if (reco_id == MaaInvalidId) {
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

    const auto best_pos = detail_str.find("\"best\"");
    const std::string slice = (best_pos != std::string::npos) ? detail_str.substr(best_pos) : detail_str;
    std::string text = param::extract_string(slice, "text");
    if (text.empty()) {
        text = param::extract_string(detail_str, "text");
    }

    std::regex frac_re(R"((\d+)\s*/\s*(\d+))");
    std::smatch m;
    if (std::regex_search(text, m, frac_re)) {
        try {
            return StaminaReading { std::stoi(m[1].str()), std::stoi(m[2].str()), text };
        } catch (...) {
            return std::nullopt;
        }
    }
    return std::nullopt;
}
} // namespace

// PCRLogin: entry hook for the startup pipeline.
// - If account_id is provided, loads config/accounts/<account_id>.json and applies
//   optional "package" override to PCRStartApp via MaaContextOverridePipeline.
MaaBool pcr_login_action(
    MaaContext* context, MaaTaskId, const char* node, const char*, const char* custom_action_param, MaaRecoId, const MaaRect*, void*)
{
    const std::string param = custom_action_param ? custom_action_param : "";
    log_head("PCRLogin", node, param);

    const std::string account_id = param::extract_string(param, "account_id");
    if (account_id.empty()) {
        std::cout << "[MaaPCR][PCRLogin] no account_id, use current session" << std::endl;
        return true;
    }

    std::cout << "[MaaPCR][PCRLogin] account_id=" << account_id << std::endl;
    const std::filesystem::path cfg_path = std::filesystem::path("config") / "accounts" / (account_id + ".json");
    const std::string cfg_text = read_file_text(cfg_path);
    if (cfg_text.empty()) {
        std::cout << "[MaaPCR][PCRLogin] account config not found: " << cfg_path.string()
                  << ", continue with defaults" << std::endl;
        return true;
    }

    const std::string pkg = param::extract_string(cfg_text, "package");
    if (!pkg.empty() && context) {
        const std::string patch = std::string(R"({"PCRStartApp":{"package":")") + pkg + R"("}})";
        const bool ok = MaaContextOverridePipeline(context, patch.c_str());
        std::cout << "[MaaPCR][PCRLogin] override PCRStartApp.package=" << pkg
                  << " applied=" << ok << std::endl;
    }
    return true;
}

// PCRDailyReward: parses the "types" array as a dispatch list and logs execution policy.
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

// PCRSweep: reads stage / times / optional min_stamina + stamina_node.
// - Rejects empty stage as a safety net.
// - When min_stamina > 0 and stamina_node can read "cur/max" from the cached frame,
//   skips sweep cleanly if cur < min_stamina.
MaaBool pcr_sweep_action(
    MaaContext* context, MaaTaskId, const char* node, const char*, const char* custom_action_param, MaaRecoId, const MaaRect*, void*)
{
    const std::string param = custom_action_param ? custom_action_param : "";
    log_head("PCRSweep", node, param);

    const std::string stage = param::extract_string(param, "stage");
    const int times = param::extract_int(param, "times", 1);
    const int min_stamina = param::extract_int(param, "min_stamina", 0);
    std::string stamina_node = param::extract_string(param, "stamina_node");
    if (stamina_node.empty()) {
        stamina_node = "PCRStaminaOCR";
    }

    std::cout << "[MaaPCR][PCRSweep] stage=\"" << stage << "\" times=" << times
              << " min_stamina=" << min_stamina << std::endl;
    if (stage.empty()) {
        std::cerr << "[MaaPCR][PCRSweep] stage is empty, skip." << std::endl;
        return false;
    }

    if (min_stamina > 0) {
        if (auto reading = read_stamina_ocr(context, stamina_node)) {
            std::cout << "[MaaPCR][PCRSweep] OCR stamina=" << reading->current << "/" << reading->maximum
                      << " (raw=\"" << reading->raw << "\")" << std::endl;
            if (reading->current < min_stamina) {
                std::cout << "[MaaPCR][PCRSweep] stamina below min_stamina (" << reading->current
                          << " < " << min_stamina << "), skip sweep." << std::endl;
                return false;
            }
        }
        else {
            std::cout << "[MaaPCR][PCRSweep] stamina OCR unavailable on current screen, continue." << std::endl;
        }
    }
    return true;
}

// PCRShopBuy: parses shop_type / auto_refresh / optional buy_items / max_price policy.
MaaBool pcr_shop_buy_action(
    MaaContext*, MaaTaskId, const char* node, const char*, const char* custom_action_param, MaaRecoId, const MaaRect*, void*)
{
    const std::string param = custom_action_param ? custom_action_param : "";
    log_head("PCRShopBuy", node, param);

    const std::string shop_type = param::extract_string(param, "shop_type");
    const bool auto_refresh = param::extract_bool(param, "auto_refresh", false);
    const int max_price = param::extract_int(param, "max_price", 0);
    const auto buy_items = param::extract_string_array(param, "buy_items");

    std::cout << "[MaaPCR][PCRShopBuy] shop_type=\"" << shop_type
              << "\" auto_refresh=" << auto_refresh
              << " max_price=" << max_price
              << " buy_items=" << buy_items.size() << std::endl;
    return true;
}
}
