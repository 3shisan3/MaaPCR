#pragma once

#include <cstdint>
#include <map>
#include <optional>
#include <string>
#include <vector>

#include "party.h"

namespace maapcr::battle
{
// How a step decides when to fire.
enum class Trigger
{
    Immediate,  // run as soon as the previous step finished
    GameTimer,  // wait until the in-game countdown reaches `at_seconds`
    WallDelay,  // wait `after_ms` after the previous step
    Condition,  // wait until an image / OCR condition is met
};

enum class OnTimeout
{
    Skip,  // give up on this step, continue the axis
    Abort, // abort the whole axis
};

// Image / OCR condition for Trigger::Condition steps.
struct Condition
{
    std::vector<std::string> templates; // template paths, relative to resource/image/
    std::vector<std::string> texts;     // expected OCR text
    bool has_roi = false;
    int roi_x = 0;
    int roi_y = 0;
    int roi_w = 0;
    int roi_h = 0;
    double threshold = 0.7;
    int timeout_ms = 10000;
    OnTimeout on_timeout = OnTimeout::Skip;

    bool empty() const { return templates.empty() && texts.empty(); }
};

// One operation on the battle axis.
struct AxisStep
{
    Trigger trigger = Trigger::Immediate;

    // Trigger::GameTimer — target countdown value, in seconds remaining.
    int at_seconds = 0;

    // Trigger::WallDelay — delay relative to the previous step.
    int after_ms = 0;

    // Trigger::Condition
    Condition condition;

    // What to do once triggered.
    int x = 0; // in axis resolution
    int y = 0;
    int hold_ms = 0;
    bool has_swipe = false;
    int swipe_x = 0;
    int swipe_y = 0;

    // Forced wait after this step, used to space out taps inside one second.
    int gap_ms = 0;

    std::string note;
    std::string unit; // original unit alias, kept for logging
};

// A parsed battle axis file.
struct Axis
{
    std::string name;
    std::string author;
    int version = 2;
    std::string server;
    int base_width = 1280;
    int base_height = 720;

    // OCR region for the in-game countdown, in axis resolution.
    bool has_timer_roi = false;
    int timer_x = 1090;
    int timer_y = 20;
    int timer_w = 150;
    int timer_h = 50;

    int poll_interval_ms = 200;

    std::map<std::string, std::pair<int, int>> units;

    // Expected party composition. When non-empty the replay action verifies the
    // lineup before touching anything: an axis written for a specific party
    // silently does the wrong thing with different characters on the field.
    PartySpec party;

    // Battle-entry state the axis assumes, chiefly whether AUTO must be off.
    BattleState state;

    std::vector<AxisStep> steps; // execution order == array order

    // Highest countdown value referenced by the axis, i.e. the earliest
    // GameTimer step. 0 when the axis has no timer-driven steps.
    int first_timer_seconds() const;
};

// Parse "M:SS" / "SS" into seconds. Returns std::nullopt on malformed input.
//
// Bare digits are taken literally: "90" is 90 seconds, because this parses the
// `at` field an author typed by hand. Do NOT add positional reinterpretation
// here — the OCR path needs the opposite reading (a colon-less "130" off the
// screen means 1:30, not 130s) and handles that separately in
// battle_replay_action.cpp.
std::optional<int> parse_clock(const std::string& text);

// Parse an axis file from disk. Returns std::nullopt with `error` filled on failure.
std::optional<Axis> load_axis(const std::string& path, std::string& error);

// Parse an axis from a JSON string.
std::optional<Axis> parse_axis(const std::string& json_text, std::string& error);
} // namespace maapcr::battle
