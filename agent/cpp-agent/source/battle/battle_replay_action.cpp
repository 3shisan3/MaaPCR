#include "battle_replay_action.h"

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <iostream>
#include <optional>
#include <sstream>
#include <string>
#include <thread>

#include "MaaFramework/MaaAPI.h"
#include "MaaFramework/Utility/MaaBuffer.h"

#include "../common/param_utils.h"
#include "axis.h"

namespace maapcr
{
namespace
{
using Clock = std::chrono::steady_clock;
using battle::Axis;
using battle::AxisStep;
using battle::Condition;
using battle::OnTimeout;
using battle::Trigger;

void sleep_ms(int ms)
{
    if (ms > 0) {
        std::this_thread::sleep_for(std::chrono::milliseconds(ms));
    }
}

// Extract a nested JSON object without a full JSON library: find the key, then
// take the balanced { ... } that follows.
std::string extract_object(const std::string& text, const std::string& key)
{
    const std::string needle = "\"" + key + "\"";
    const auto key_pos = text.find(needle);
    if (key_pos == std::string::npos) {
        return {};
    }
    const auto colon = text.find(':', key_pos + needle.size());
    if (colon == std::string::npos) {
        return {};
    }
    const auto open = text.find('{', colon);
    if (open == std::string::npos) {
        return {};
    }

    int depth = 0;
    bool in_string = false;
    for (size_t i = open; i < text.size(); ++i) {
        const char c = text[i];
        if (in_string) {
            if (c == '\\') {
                ++i;
            }
            else if (c == '"') {
                in_string = false;
            }
            continue;
        }
        if (c == '"') {
            in_string = true;
        }
        else if (c == '{') {
            ++depth;
        }
        else if (c == '}') {
            if (--depth == 0) {
                return text.substr(open, i - open + 1);
            }
        }
    }
    return {};
}

// ---------------------------------------------------------------------------
// Device / coordinate helpers
// ---------------------------------------------------------------------------
struct Scaler
{
    double sx = 1.0;
    double sy = 1.0;

    int32_t x(int v) const { return static_cast<int32_t>(v * sx + 0.5); }
    int32_t y(int v) const { return static_cast<int32_t>(v * sy + 0.5); }
};

Scaler make_scaler(MaaController* controller, const Axis& axis)
{
    Scaler s;
    if (!controller) {
        return s;
    }
    int32_t w = 0;
    int32_t h = 0;
    if (MaaControllerGetResolution(controller, &w, &h) && w > 0 && h > 0) {
        s.sx = static_cast<double>(w) / axis.base_width;
        s.sy = static_cast<double>(h) / axis.base_height;
        if (w != axis.base_width || h != axis.base_height) {
            std::cout << "[MaaPCR][PCRBattleReplay] scaling " << axis.base_width << "x" << axis.base_height << " -> " << w
                      << "x" << h << std::endl;
        }
    }
    return s;
}

// ---------------------------------------------------------------------------
// Recognition helpers
// ---------------------------------------------------------------------------

// RAII wrappers so early returns cannot leak MaaFramework buffers.
struct ImageBufferGuard
{
    MaaImageBuffer* handle = MaaImageBufferCreate();
    ~ImageBufferGuard() { MaaImageBufferDestroy(handle); }
};

struct StringBufferGuard
{
    MaaStringBuffer* handle = MaaStringBufferCreate();
    ~StringBufferGuard() { MaaStringBufferDestroy(handle); }
};

std::string join_quoted(const std::vector<std::string>& items)
{
    std::ostringstream os;
    os << '[';
    for (size_t i = 0; i < items.size(); ++i) {
        os << '"' << items[i] << '"';
        if (i + 1 < items.size()) {
            os << ',';
        }
    }
    os << ']';
    return os.str();
}

std::string roi_json(const Scaler& scaler, int x, int y, int w, int h)
{
    std::ostringstream os;
    os << '[' << scaler.x(x) << ',' << scaler.y(y) << ',' << scaler.x(w) << ',' << scaler.y(h) << ']';
    return os.str();
}

// Take a fresh screenshot into `image`. Returns false when the controller failed.
bool capture(MaaController* controller, MaaImageBuffer* image)
{
    if (!controller) {
        return false;
    }
    const MaaCtrlId id = MaaControllerPostScreencap(controller);
    if (MaaControllerWait(controller, id) != MaaStatus_Succeeded) {
        return false;
    }
    return MaaControllerCachedImage(controller, image);
}

// Run a recognition and report whether it hit.
bool recognize_hit(MaaContext* context, MaaTasker* tasker, const char* type, const std::string& param, const MaaImageBuffer* image)
{
    const MaaRecoId reco = MaaContextRunRecognitionDirect(context, type, param.c_str(), image);
    if (reco == MaaInvalidId) {
        return false;
    }
    MaaBool hit = false;
    if (!MaaTaskerGetRecognitionDetail(tasker, reco, nullptr, nullptr, &hit, nullptr, nullptr, nullptr, nullptr)) {
        return false;
    }
    return hit != 0;
}

// Read the in-game countdown via OCR. Returns seconds remaining, or nullopt when
// the timer could not be read (between-phase animations, obstructions, ...).
std::optional<int> read_countdown(
    MaaContext* context,
    MaaTasker* tasker,
    MaaController* controller,
    const Axis& axis,
    const Scaler& scaler,
    MaaImageBuffer* image)
{
    if (!capture(controller, image)) {
        return std::nullopt;
    }

    std::ostringstream param;
    param << R"maa({"roi":)maa" << roi_json(scaler, axis.timer_x, axis.timer_y, axis.timer_w, axis.timer_h) << "}";

    const MaaRecoId reco = MaaContextRunRecognitionDirect(context, "OCR", param.str().c_str(), image);
    if (reco == MaaInvalidId) {
        return std::nullopt;
    }

    StringBufferGuard detail;
    MaaBool hit = false;
    if (!MaaTaskerGetRecognitionDetail(tasker, reco, nullptr, nullptr, &hit, nullptr, detail.handle, nullptr, nullptr) || !hit) {
        return std::nullopt;
    }

    const char* raw = MaaStringBufferGet(detail.handle);
    if (!raw) {
        return std::nullopt;
    }

    // The OCR detail JSON carries recognized text in "text" fields. Scan every
    // occurrence and take the first that parses as a clock — the ROI is narrow
    // enough that this is the countdown.
    const std::string text = raw;
    size_t pos = 0;
    const std::string needle = "\"text\":";
    while ((pos = text.find(needle, pos)) != std::string::npos) {
        pos = text.find('"', pos + needle.size());
        if (pos == std::string::npos) {
            break;
        }
        const size_t end = text.find('"', pos + 1);
        if (end == std::string::npos) {
            break;
        }
        std::string candidate = text.substr(pos + 1, end - pos - 1);
        pos = end + 1;

        // OCR often reads the separator as '.', ';' or a space; normalise it and
        // drop anything that is not a digit or separator.
        std::string cleaned;
        for (const char c : candidate) {
            if (std::isdigit(static_cast<unsigned char>(c))) {
                cleaned.push_back(c);
            }
            else if (c == ':' || c == '.' || c == ';' || c == ',' || c == '\'') {
                cleaned.push_back(':');
            }
        }
        if (cleaned.empty()) {
            continue;
        }
        if (const auto seconds = battle::parse_clock(cleaned)) {
            return seconds;
        }

        // No separator: OCR dropped the colon. Interpret the digits positionally
        // — "130" is 1:30, not 130 seconds. Treating it as raw seconds would read
        // 1:30 as 2:10, and since the trigger is "countdown <= target", every
        // later step would wait forever instead of firing.
        if (cleaned.find(':') == std::string::npos) {
            try {
                if (cleaned.size() == 3 || cleaned.size() == 4) {
                    // MSS / MMSS
                    const int minutes = std::stoi(cleaned.substr(0, cleaned.size() - 2));
                    const int secs = std::stoi(cleaned.substr(cleaned.size() - 2));
                    if (minutes >= 0 && minutes <= 9 && secs >= 0 && secs <= 59) {
                        return minutes * 60 + secs;
                    }
                }
                else if (cleaned.size() <= 2) {
                    // Under a minute the game shows only seconds.
                    const int secs = std::stoi(cleaned);
                    if (secs >= 0 && secs <= 59) {
                        return secs;
                    }
                }
            }
            catch (...) {
            }
        }
    }
    return std::nullopt;
}

// Check whether a step's image/OCR condition currently holds.
bool condition_met(
    MaaContext* context,
    MaaTasker* tasker,
    MaaController* controller,
    const Condition& cond,
    const Axis& axis,
    const Scaler& scaler,
    MaaImageBuffer* image)
{
    if (!capture(controller, image)) {
        return false;
    }

    const std::string roi = cond.has_roi
        ? roi_json(scaler, cond.roi_x, cond.roi_y, cond.roi_w, cond.roi_h)
        : std::string();

    if (!cond.templates.empty()) {
        std::ostringstream param;
        param << R"maa({"template":)maa" << join_quoted(cond.templates) << R"maa(,"threshold":)maa" << cond.threshold;
        if (!roi.empty()) {
            param << R"maa(,"roi":)maa" << roi;
        }
        param << "}";
        if (recognize_hit(context, tasker, "TemplateMatch", param.str(), image)) {
            return true;
        }
    }

    if (!cond.texts.empty()) {
        std::ostringstream param;
        param << R"maa({"expected":)maa" << join_quoted(cond.texts);
        if (!roi.empty()) {
            param << R"maa(,"roi":)maa" << roi;
        }
        param << "}";
        if (recognize_hit(context, tasker, "OCR", param.str(), image)) {
            return true;
        }
    }

    (void)axis;
    return false;
}

// ---------------------------------------------------------------------------
// Party verification
// ---------------------------------------------------------------------------

// Verify every expected character is on the field.
//
// Slot positions are not checked on purpose: PCR orders the lineup by character
// attributes, so the set of characters fully determines the slot order. Checking
// "who is present" is both sufficient and immune to us mis-modelling that order.
bool verify_party(
    MaaContext* context,
    MaaTasker* tasker,
    MaaController* controller,
    const Axis& axis,
    const Scaler& scaler,
    MaaImageBuffer* image,
    std::vector<std::string>& missing)
{
    missing.clear();
    if (!capture(controller, image)) {
        missing.emplace_back("screencap failed");
        return false;
    }

    const std::string roi = roi_json(scaler, axis.party.roi_x, axis.party.roi_y, axis.party.roi_w, axis.party.roi_h);

    for (const auto& member : axis.party.members) {
        std::ostringstream param;
        param << R"maa({"template":)maa" << join_quoted(member.templates) << R"maa(,"threshold":)maa"
              << axis.party.threshold << R"maa(,"roi":)maa" << roi << "}";

        if (!recognize_hit(context, tasker, "TemplateMatch", param.str(), image)) {
            missing.push_back(member.name.empty() ? member.templates.front() : member.name);
        }
    }
    return missing.empty();
}

// Click a formation preset button. Preset slots sit in a row above the party;
// coordinates follow the layout Rino uses on the 1280x720 baseline.
void click_preset(MaaController* controller, int preset, const Scaler& scaler)
{
    static constexpr int kPresetX[5] = { 172, 355, 546, 744, 906 };
    static constexpr int kPresetY = 118;
    const int index = std::clamp(preset, 1, 5) - 1;
    MaaControllerPostClick(controller, scaler.x(kPresetX[index]), scaler.y(kPresetY));
}

// ---------------------------------------------------------------------------
// Battle-entry state
// ---------------------------------------------------------------------------

std::string join_ints(const std::vector<int>& values)
{
    std::ostringstream os;
    os << '[';
    for (size_t i = 0; i < values.size(); ++i) {
        os << values[i];
        if (i + 1 < values.size()) {
            os << ',';
        }
    }
    os << ']';
    return os.str();
}

// Is the toggle currently engaged?
//
// Detected by fill colour, not by the label: PCR draws the label in both states
// and paints the button blue when engaged, white when idle. method 4 is HSV range
// matching.
bool toggle_is_on(
    MaaContext* context,
    MaaTasker* tasker,
    MaaController* controller,
    const battle::Toggle& toggle,
    const Scaler& scaler,
    MaaImageBuffer* image)
{
    if (!capture(controller, image)) {
        return false;
    }
    std::ostringstream param;
    param << R"maa({"lower":)maa" << join_ints(toggle.on_lower) << R"maa(,"upper":)maa" << join_ints(toggle.on_upper)
          << R"maa(,"count":)maa" << toggle.on_count << R"maa(,"method":4,"roi":)maa"
          << roi_json(scaler, toggle.roi_x, toggle.roi_y, toggle.roi_w, toggle.roi_h) << "}";
    return recognize_hit(context, tasker, "ColorMatch", param.str(), image);
}

// Confirm the toggle is actually on screen, so a mis-standardised ROI does not
// silently pass as "already in the right state".
bool toggle_label_present(
    MaaContext* context,
    MaaTasker* tasker,
    MaaController* controller,
    const battle::Toggle& toggle,
    const Scaler& scaler,
    MaaImageBuffer* image)
{
    if (toggle.labels.empty()) {
        return true; // caller opted out of the sanity check
    }
    if (!capture(controller, image)) {
        return false;
    }
    std::ostringstream param;
    param << R"maa({"expected":)maa" << join_quoted(toggle.labels) << R"maa(,"roi":)maa"
          << roi_json(scaler, toggle.roi_x, toggle.roi_y, toggle.roi_w, toggle.roi_h) << "}";
    return recognize_hit(context, tasker, "OCR", param.str(), image);
}

// Bring one toggle into the state the axis assumes.
bool enforce_toggle(
    MaaContext* context,
    MaaTasker* tasker,
    MaaController* controller,
    const battle::Toggle& toggle,
    const Scaler& scaler,
    MaaImageBuffer* image,
    const char* what)
{
    if (!toggle.active()) {
        return true;
    }

    if (!toggle_label_present(context, tasker, controller, toggle, scaler, image)) {
        std::cerr << "[MaaPCR][PCRBattleReplay] " << what << ": label not found in roi; check the roi and the "
                  << "\"label\" spellings for this server" << std::endl;
        return false;
    }

    const bool want_on = (toggle.want == battle::ToggleWant::On);
    const int32_t tap_x = scaler.x(toggle.roi_x + toggle.roi_w / 2);
    const int32_t tap_y = scaler.y(toggle.roi_y + toggle.roi_h / 2);

    // Two passes: read, tap if wrong, read again to confirm the tap landed.
    for (int attempt = 0; attempt < 2; ++attempt) {
        const bool is_on = toggle_is_on(context, tasker, controller, toggle, scaler, image);
        if (is_on == want_on) {
            std::cout << "[MaaPCR][PCRBattleReplay] " << what << " is " << (is_on ? "on (blue)" : "off (white)")
                      << " as required" << std::endl;
            return true;
        }
        if (attempt == 0) {
            std::cout << "[MaaPCR][PCRBattleReplay] " << what << " is " << (is_on ? "on" : "off") << ", axis wants "
                      << (want_on ? "on" : "off") << "; tapping" << std::endl;
            MaaControllerPostClick(controller, tap_x, tap_y);
            sleep_ms(600);
        }
    }

    std::cerr << "[MaaPCR][PCRBattleReplay] " << what << ": failed to switch " << (want_on ? "on" : "off")
              << "; check roi / on_lower / on_upper / on_count" << std::endl;
    return false;
}

// Does this character have the instant-UB bubble above them?
//
// The bubble sits at a fixed offset from the unit's tap point, so one geometry
// covers all five characters.
bool unit_bubble_present(
    MaaContext* context,
    MaaTasker* tasker,
    MaaController* controller,
    const battle::InstantUbSpec& instant,
    int unit_x,
    int unit_y,
    const Scaler& scaler,
    MaaImageBuffer* image)
{
    if (!capture(controller, image)) {
        return false;
    }
    const int bx = unit_x + instant.bubble_dx;
    const int by = unit_y + instant.bubble_dy;

    std::ostringstream param;
    param << R"maa({"expected":)maa" << join_quoted(instant.bubble_labels) << R"maa(,"roi":)maa"
          << roi_json(scaler, bx, by, instant.bubble_w, instant.bubble_h) << "}";
    return recognize_hit(context, tasker, "OCR", param.str(), image);
}

// Bring instant-UB into the state the axis assumes.
//
// Instant-UB is per character; the global button is the AND of all five. Tapping
// the global button sets every character at once, so it is the cheap path when
// the axis wants a uniform state. A mixed expectation has to be reached by
// tapping individual characters — and that fires a ready UB, so it is opt-in.
bool enforce_instant_ub(
    MaaContext* context,
    MaaTasker* tasker,
    MaaController* controller,
    const battle::InstantUbSpec& instant,
    const std::map<std::string, std::pair<int, int>>& units,
    const Scaler& scaler,
    MaaImageBuffer* image)
{
    if (!instant.active()) {
        return true;
    }

    // Uniform expectation: one tap on the global button settles all five.
    if (instant.global.active() && !instant.has_per_unit()) {
        return enforce_toggle(context, tasker, controller, instant.global, scaler, image, "立即发动(全局)");
    }

    // Mixed expectation: read every character's bubble and report the diff.
    std::vector<std::string> wrong;
    for (const auto& [alias, want] : instant.per_unit) {
        const auto it = units.find(alias);
        if (it == units.end()) {
            continue; // validated at load time
        }
        const bool is_on =
            unit_bubble_present(context, tasker, controller, instant, it->second.first, it->second.second, scaler, image);
        const bool want_on = (want == battle::ToggleWant::On);
        std::cout << "[MaaPCR][PCRBattleReplay] 立即发动 unit " << alias << ": " << (is_on ? "on" : "off")
                  << " (axis wants " << (want_on ? "on" : "off") << ")" << std::endl;
        if (is_on != want_on) {
            wrong.push_back(alias);
        }
    }

    if (wrong.empty()) {
        std::cout << "[MaaPCR][PCRBattleReplay] 立即发动 per-unit state matches" << std::endl;
        return true;
    }

    if (!instant.allow_unit_fix) {
        std::cerr << "[MaaPCR][PCRBattleReplay] 立即发动 mismatch on unit(s):";
        for (const auto& alias : wrong) {
            std::cerr << " " << alias;
        }
        std::cerr << std::endl;
        std::cerr << "[MaaPCR][PCRBattleReplay] aborting: fixing this taps characters, which fires a ready UB. "
                  << "Set the state by hand, or opt in with \"allow_unit_fix\": true" << std::endl;
        return false;
    }

    // Opt-in correction. Tapping a character toggles their instant-UB, but also
    // fires their UB if it happens to be charged — hence the warning.
    std::cout << "[MaaPCR][PCRBattleReplay] allow_unit_fix is on, tapping " << wrong.size()
              << " character(s); a charged UB may fire as a side effect" << std::endl;
    for (const auto& alias : wrong) {
        const auto it = units.find(alias);
        if (it == units.end()) {
            continue;
        }
        MaaControllerPostClick(controller, scaler.x(it->second.first), scaler.y(it->second.second));
        sleep_ms(400);
    }

    // Re-read to confirm.
    for (const auto& alias : wrong) {
        const auto it = units.find(alias);
        if (it == units.end()) {
            continue;
        }
        const bool is_on =
            unit_bubble_present(context, tasker, controller, instant, it->second.first, it->second.second, scaler, image);
        const bool want_on = (instant.per_unit.at(alias) == battle::ToggleWant::On);
        if (is_on != want_on) {
            std::cerr << "[MaaPCR][PCRBattleReplay] 立即发动 unit " << alias << " still wrong after tapping"
                      << std::endl;
            return false;
        }
    }
    std::cout << "[MaaPCR][PCRBattleReplay] 立即发动 per-unit state corrected" << std::endl;
    return true;
}

// Bring the battle screen into the state the axis assumes.
//
// Instant-UB first: settling it may tap characters, and doing that while 自动 is
// still engaged would race the game's own skill usage.
bool enforce_state(
    MaaContext* context,
    MaaTasker* tasker,
    MaaController* controller,
    const battle::BattleState& state,
    const std::map<std::string, std::pair<int, int>>& units,
    const Scaler& scaler,
    MaaImageBuffer* image)
{
    if (!enforce_toggle(context, tasker, controller, state.auto_toggle, scaler, image, "自动")) {
        return false;
    }
    return enforce_instant_ub(context, tasker, controller, state.instant, units, scaler, image);
}

// ---------------------------------------------------------------------------
// Timing helpers
// ---------------------------------------------------------------------------
std::string format_clock(int seconds)
{
    char buf[16] = {};
    std::snprintf(buf, sizeof(buf), "%d:%02d", seconds / 60, seconds % 60);
    return buf;
}

const char* trigger_name(Trigger t)
{
    switch (t) {
    case Trigger::GameTimer: return "timer";
    case Trigger::WallDelay: return "after";
    case Trigger::Condition: return "when";
    case Trigger::Immediate: break;
    }
    return "now";
}

// Perform the tap / hold / swipe of a step.
void execute_step(MaaController* controller, const AxisStep& step, const Scaler& scaler, bool dry_run, std::ostream& log)
{
    const int32_t x = scaler.x(step.x);
    const int32_t y = scaler.y(step.y);

    if (step.has_swipe) {
        const int duration = step.hold_ms > 0 ? step.hold_ms : 200;
        log << "swipe (" << x << "," << y << ") -> (" << scaler.x(step.swipe_x) << "," << scaler.y(step.swipe_y) << ") "
            << duration << "ms";
        if (!dry_run) {
            MaaControllerPostSwipe(controller, x, y, scaler.x(step.swipe_x), scaler.y(step.swipe_y), duration);
        }
        return;
    }

    if (step.hold_ms > 0) {
        log << "hold (" << x << "," << y << ") " << step.hold_ms << "ms";
        if (!dry_run) {
            // Contact 0 = first finger for the ADB controller.
            MaaControllerPostTouchDown(controller, 0, x, y, 100);
            sleep_ms(step.hold_ms);
            MaaControllerPostTouchUp(controller, 0);
        }
        return;
    }

    log << "click (" << x << "," << y << ")";
    if (!dry_run) {
        MaaControllerPostClick(controller, x, y);
    }
}
} // namespace

MaaBool pcr_battle_replay_action(
    MaaContext* context, MaaTaskId, const char* node, const char*, const char* custom_action_param, MaaRecoId, const MaaRect*, void*)
{
    const std::string param = custom_action_param ? custom_action_param : "";
    std::cout << "[MaaPCR][PCRBattleReplay] node=" << (node ? node : "") << std::endl;

    // ---- 1. Load the axis -------------------------------------------------
    Axis axis;
    std::string error;

    if (const std::string inline_axis = extract_object(param, "axis_inline"); !inline_axis.empty()) {
        auto parsed = battle::parse_axis(inline_axis, error);
        if (!parsed) {
            std::cerr << "[MaaPCR][PCRBattleReplay] inline axis parse failed: " << error << std::endl;
            return false;
        }
        axis = *parsed;
    }
    else {
        const std::string axis_path = param::extract_string(param, "axis");
        if (axis_path.empty()) {
            std::cerr << "[MaaPCR][PCRBattleReplay] neither \"axis\" nor \"axis_inline\" provided" << std::endl;
            return false;
        }
        auto parsed = battle::load_axis(axis_path, error);
        if (!parsed) {
            std::cerr << "[MaaPCR][PCRBattleReplay] " << error << std::endl;
            return false;
        }
        axis = *parsed;
    }

    if (const int poll = param::extract_int(param, "poll_interval", 0); poll > 0) {
        axis.poll_interval_ms = std::max(50, poll);
    }
    const bool dry_run = param::extract_bool(param, "dry_run", false);

    std::cout << "[MaaPCR][PCRBattleReplay] axis=\"" << axis.name << "\" author=\"" << axis.author << "\" steps="
              << axis.steps.size() << " poll=" << axis.poll_interval_ms << "ms"
              << " timer_roi=[" << axis.timer_x << "," << axis.timer_y << "," << axis.timer_w << "," << axis.timer_h << "]"
              << (dry_run ? " [DRY RUN]" : "") << std::endl;

    // ---- 2. Resolve tasker / controller ----------------------------------
    MaaTasker* tasker = MaaContextGetTasker(context);
    MaaController* controller = tasker ? MaaTaskerGetController(tasker) : nullptr;
    if (!controller && !dry_run) {
        std::cerr << "[MaaPCR][PCRBattleReplay] no controller available" << std::endl;
        return false;
    }

    const Scaler scaler = make_scaler(controller, axis);
    ImageBufferGuard frame;

    // ---- 3. Dry run: just describe the axis ------------------------------
    if (dry_run) {
        if (!axis.party.empty()) {
            std::cout << "[MaaPCR][PCRBattleReplay] party check: " << axis.party.members.size()
                      << " member(s), threshold " << axis.party.threshold << ", roi [" << axis.party.roi_x << ","
                      << axis.party.roi_y << "," << axis.party.roi_w << "," << axis.party.roi_h << "]" << std::endl;
            for (const auto& member : axis.party.members) {
                std::cout << "[MaaPCR][PCRBattleReplay]   expects";
                for (const auto& t : member.templates) {
                    std::cout << " " << t;
                }
                if (!member.name.empty()) {
                    std::cout << "  # " << member.name;
                }
                std::cout << std::endl;
            }
            if (!axis.party.try_presets.empty()) {
                std::cout << "[MaaPCR][PCRBattleReplay]   will try presets:";
                for (const int p : axis.party.try_presets) {
                    std::cout << " " << p;
                }
                std::cout << std::endl;
            }
            std::cout << "[MaaPCR][PCRBattleReplay]   on mismatch: "
                      << (axis.party.abort_on_mismatch ? "abort" : "continue anyway") << std::endl;
        }

        if (!axis.state.empty()) {
            const auto describe = [](const battle::Toggle& t, const char* what) {
                if (!t.active()) {
                    return;
                }
                std::cout << "[MaaPCR][PCRBattleReplay] state check: " << what << " must be "
                          << (t.want == battle::ToggleWant::On ? "on (blue)" : "off (white)") << ", roi [" << t.roi_x
                          << "," << t.roi_y << "," << t.roi_w << "," << t.roi_h << "], tap at ("
                          << t.roi_x + t.roi_w / 2 << "," << t.roi_y + t.roi_h / 2 << ")" << std::endl;
            };
            describe(axis.state.auto_toggle, "自动");

            const auto& instant = axis.state.instant;
            if (instant.global.active() && !instant.has_per_unit()) {
                describe(instant.global, "立即发动(全局)");
            }
            for (const auto& [alias, want] : instant.per_unit) {
                const auto it = axis.units.find(alias);
                if (it == axis.units.end()) {
                    continue;
                }
                const int bx = it->second.first + instant.bubble_dx;
                const int by = it->second.second + instant.bubble_dy;
                std::cout << "[MaaPCR][PCRBattleReplay] state check: 立即发动 unit " << alias << " must be "
                          << (want == battle::ToggleWant::On ? "on" : "off") << ", bubble roi [" << bx << "," << by
                          << "," << instant.bubble_w << "," << instant.bubble_h << "]" << std::endl;
            }
            if (instant.has_per_unit()) {
                std::cout << "[MaaPCR][PCRBattleReplay]   on mismatch: "
                          << (instant.allow_unit_fix ? "tap the character (may fire a charged UB)" : "abort")
                          << std::endl;
            }
        }

        for (size_t i = 0; i < axis.steps.size(); ++i) {
            const AxisStep& step = axis.steps[i];
            std::ostringstream line;
            line << "[MaaPCR][PCRBattleReplay] #" << i << " [" << trigger_name(step.trigger) << "] ";
            switch (step.trigger) {
            case Trigger::GameTimer:
                line << "wait countdown " << format_clock(step.at_seconds) << " -> ";
                break;
            case Trigger::WallDelay:
                line << "wait " << step.after_ms << "ms -> ";
                break;
            case Trigger::Condition:
                line << "wait condition (timeout " << step.condition.timeout_ms << "ms, "
                     << (step.condition.on_timeout == OnTimeout::Abort ? "abort" : "skip") << ") -> ";
                break;
            case Trigger::Immediate:
                line << "immediately -> ";
                break;
            }
            execute_step(controller, step, scaler, true, line);
            if (step.gap_ms > 0) {
                line << " +gap " << step.gap_ms << "ms";
            }
            if (!step.unit.empty()) {
                line << "  unit=" << step.unit;
            }
            if (!step.note.empty()) {
                line << "  # " << step.note;
            }
            std::cout << line.str() << std::endl;
        }
        std::cout << "[MaaPCR][PCRBattleReplay] dry run complete: " << axis.steps.size() << " steps" << std::endl;
        return true;
    }

    // ---- 4. Party verification -------------------------------------------
    // An axis written for a specific party silently does the wrong thing with
    // other characters on the field, so this runs before anything is tapped.
    if (!axis.party.empty()) {
        std::vector<std::string> missing;
        bool matched = false;

        // Try the current lineup first; if that fails and presets are configured,
        // cycle through the listed preset slots.
        const size_t attempts = axis.party.try_presets.size() + 1;
        for (size_t attempt = 0; attempt < attempts; ++attempt) {
            if (attempt > 0) {
                const int preset = axis.party.try_presets[attempt - 1];
                std::cout << "[MaaPCR][PCRBattleReplay] party mismatch, trying preset " << preset << std::endl;
                click_preset(controller, preset, scaler);
                sleep_ms(2000); // let the formation UI settle
            }
            if (verify_party(context, tasker, controller, axis, scaler, frame.handle, missing)) {
                matched = true;
                if (attempt > 0) {
                    std::cout << "[MaaPCR][PCRBattleReplay] preset " << axis.party.try_presets[attempt - 1]
                              << " has the expected party" << std::endl;
                }
                break;
            }
        }

        if (matched) {
            std::cout << "[MaaPCR][PCRBattleReplay] party check passed (" << axis.party.members.size()
                      << " member(s) found)" << std::endl;
        }
        else {
            std::cerr << "[MaaPCR][PCRBattleReplay] party check failed, missing:";
            for (const auto& m : missing) {
                std::cerr << " [" << m << "]";
            }
            std::cerr << std::endl;
            if (axis.party.abort_on_mismatch) {
                std::cerr << "[MaaPCR][PCRBattleReplay] aborting: the axis expects a specific party" << std::endl;
                return false;
            }
            std::cout << "[MaaPCR][PCRBattleReplay] abort_on_mismatch is false, replaying anyway" << std::endl;
        }
    }

    // ---- 5. Battle-entry state -------------------------------------------
    if (!enforce_state(context, tasker, controller, axis.state, axis.units, scaler, frame.handle)) {
        return false;
    }

    // ---- 6. Replay --------------------------------------------------------
    size_t executed = 0;
    size_t skipped = 0;

    for (size_t i = 0; i < axis.steps.size(); ++i) {
        const AxisStep& step = axis.steps[i];

        switch (step.trigger) {
        case Trigger::Immediate:
            break;

        case Trigger::WallDelay:
            sleep_ms(step.after_ms);
            break;

        case Trigger::GameTimer: {
            // Poll the in-game countdown until it reaches the requested value.
            // The countdown decreases, so "<= target" is the trigger. A missing
            // reading (animation, obstruction) simply retries.
            bool fired = false;
            int last_seen = -1;
            const auto deadline = Clock::now() + std::chrono::minutes(5);
            while (Clock::now() < deadline) {
                if (const auto now_seconds = read_countdown(context, tasker, controller, axis, scaler, frame.handle)) {
                    last_seen = *now_seconds;
                    if (*now_seconds <= step.at_seconds) {
                        fired = true;
                        break;
                    }
                }
                sleep_ms(axis.poll_interval_ms);
            }
            if (!fired) {
                std::cerr << "[MaaPCR][PCRBattleReplay] #" << i << " timed out waiting for countdown "
                          << format_clock(step.at_seconds) << " (last seen "
                          << (last_seen >= 0 ? format_clock(last_seen) : std::string("n/a")) << ")" << std::endl;
                ++skipped;
                continue;
            }
            break;
        }

        case Trigger::Condition: {
            bool met = false;
            const auto deadline = Clock::now() + std::chrono::milliseconds(step.condition.timeout_ms);
            while (Clock::now() < deadline) {
                if (condition_met(context, tasker, controller, step.condition, axis, scaler, frame.handle)) {
                    met = true;
                    break;
                }
                sleep_ms(axis.poll_interval_ms);
            }
            if (!met) {
                if (step.condition.on_timeout == OnTimeout::Abort) {
                    std::cerr << "[MaaPCR][PCRBattleReplay] #" << i << " condition timed out, aborting axis" << std::endl;
                    return false;
                }
                std::cout << "[MaaPCR][PCRBattleReplay] #" << i << " condition timed out, skipping" << std::endl;
                ++skipped;
                continue;
            }
            break;
        }
        }

        std::ostringstream line;
        line << "[MaaPCR][PCRBattleReplay] #" << i << " [" << trigger_name(step.trigger) << "] ";
        if (step.trigger == Trigger::GameTimer) {
            line << "@" << format_clock(step.at_seconds) << " ";
        }
        execute_step(controller, step, scaler, false, line);
        if (!step.unit.empty()) {
            line << "  unit=" << step.unit;
        }
        if (!step.note.empty()) {
            line << "  # " << step.note;
        }
        std::cout << line.str() << std::endl;
        ++executed;

        sleep_ms(step.gap_ms);
    }

    std::cout << "[MaaPCR][PCRBattleReplay] done: " << executed << " executed, " << skipped << " skipped, of "
              << axis.steps.size() << " steps" << std::endl;

    // Skipped steps are an expected outcome for optional conditions, so the
    // action only fails when nothing at all ran.
    return executed > 0;
}
}
