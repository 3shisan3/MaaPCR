// Standalone checker for battle axis files.
//
// Build:
//   cl /std:c++20 /EHsc /I..\..\.. axis_check.cpp ..\axis.cpp
//   g++ -std=c++20 -I../../.. axis_check.cpp ../axis.cpp -o axis_check
//
// Usage:
//   axis_check <axis.json> [more.json ...]
//
// Exits non-zero when any file fails to parse, so it doubles as a CI gate for
// hand-written axes. Only the parser is linked — no MaaFramework, no device.
#include <iostream>
#include <string>
#include <vector>

#include "../axis.h"

namespace
{
const char* want_name(maapcr::battle::ToggleWant want)
{
    switch (want) {
    case maapcr::battle::ToggleWant::On: return "on";
    case maapcr::battle::ToggleWant::Off: return "off";
    case maapcr::battle::ToggleWant::DontCare: break;
    }
    return "any";
}

const char* trigger_name(maapcr::battle::Trigger t)
{
    switch (t) {
    case maapcr::battle::Trigger::GameTimer: return "timer";
    case maapcr::battle::Trigger::WallDelay: return "after";
    case maapcr::battle::Trigger::Condition: return "when";
    case maapcr::battle::Trigger::Immediate: break;
    }
    return "now";
}

void describe(const maapcr::battle::Axis& axis)
{
    std::cout << "  name       : " << axis.name << "\n";
    std::cout << "  resolution : " << axis.base_width << "x" << axis.base_height << "\n";
    std::cout << "  timer_roi  : [" << axis.timer_x << "," << axis.timer_y << "," << axis.timer_w << ","
              << axis.timer_h << "]\n";
    std::cout << "  units      : " << axis.units.size() << "\n";

    if (!axis.party.empty()) {
        std::cout << "  party      : " << axis.party.members.size() << " member(s), presets";
        if (axis.party.try_presets.empty()) {
            std::cout << " none";
        }
        for (const int p : axis.party.try_presets) {
            std::cout << " " << p;
        }
        std::cout << "\n";
    }

    const auto& state = axis.state;
    if (state.auto_toggle.active()) {
        std::cout << "  auto       : " << want_name(state.auto_toggle.want) << "\n";
    }
    if (state.instant.global.active()) {
        std::cout << "  instant/g  : " << want_name(state.instant.global.want) << "\n";
    }
    for (const auto& [alias, want] : state.instant.per_unit) {
        std::cout << "  instant/" << alias << "  : " << want_name(want) << "\n";
    }
    if (state.instant.has_per_unit()) {
        std::cout << "  unit_fix   : " << (state.instant.allow_unit_fix ? "allowed" : "abort on mismatch") << "\n";
    }

    std::cout << "  steps      : " << axis.steps.size() << "\n";
    for (size_t i = 0; i < axis.steps.size(); ++i) {
        const auto& step = axis.steps[i];
        std::cout << "    #" << i << " [" << trigger_name(step.trigger) << "]";
        if (step.trigger == maapcr::battle::Trigger::GameTimer) {
            std::cout << " @" << step.at_seconds / 60 << ":" << (step.at_seconds % 60 < 10 ? "0" : "")
                      << step.at_seconds % 60;
        }
        std::cout << " (" << step.x << "," << step.y << ")";
        if (!step.unit.empty()) {
            std::cout << " unit=" << step.unit;
        }
        if (step.gap_ms) {
            std::cout << " gap=" << step.gap_ms;
        }
        if (!step.note.empty()) {
            std::cout << "  # " << step.note;
        }
        std::cout << "\n";
    }
}
} // namespace

int main(int argc, char** argv)
{
    if (argc < 2) {
        std::cerr << "usage: axis_check <axis.json> [more.json ...]\n";
        return 2;
    }

    int failures = 0;
    for (int i = 1; i < argc; ++i) {
        const std::string path = argv[i];
        std::string error;
        std::cout << path << "\n";
        if (const auto axis = maapcr::battle::load_axis(path, error)) {
            std::cout << "  OK\n";
            describe(*axis);
        }
        else {
            std::cout << "  FAILED: " << error << "\n";
            ++failures;
        }
        std::cout << "\n";
    }

    std::cout << (argc - 1 - failures) << " ok, " << failures << " failed\n";
    return failures == 0 ? 0 : 1;
}
