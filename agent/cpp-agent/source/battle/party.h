#pragma once

#include <map>
#include <string>
#include <vector>

namespace maapcr::battle
{
// One character the axis relies on being in the party.
//
// PCR sorts the on-field lineup by character attributes, so the slot order is
// determined by *which* characters are in the party — not something the axis
// gets to choose. That means verification only needs to answer "are these
// characters on the field?", and the axis' unit indices follow automatically.
struct PartyMember
{
    std::vector<std::string> templates; // acceptable portraits, relative to resource/image/
    std::string name;                   // human-readable, for logs
};

// Expected party.
struct PartySpec
{
    // Region covering the on-field portraits, in axis resolution. Members are
    // searched anywhere inside it — no per-slot subdivision, because the axis
    // does not care where a character sits, only that they are present.
    bool has_roi = false;
    int roi_x = 0;
    int roi_y = 0;
    int roi_w = 0;
    int roi_h = 0;

    double threshold = 0.75;

    std::vector<PartyMember> members;

    // Formation preset slots to try when the party does not match.
    // Empty means "verify only, never switch".
    std::vector<int> try_presets;

    // Abort when no preset yields the expected party. Defaults to true: replaying
    // an axis with the wrong party is worse than not replaying it at all.
    bool abort_on_mismatch = true;

    bool empty() const { return members.empty(); }
};

enum class ToggleWant
{
    DontCare,
    Off,
    On,
};

// A battle-screen toggle read by background colour.
//
// PCR paints both round buttons on the right edge the same way: blue fill when
// engaged, white fill when idle. The text label is drawn in both states, so the
// label can only confirm the button is where we think it is — the fill colour is
// what actually distinguishes on from off.
//
// Labels are matched with OCR against several spellings (国服「自动」/
// 台服「自動」/ some builds "AUTO") so one axis works across servers without
// maintaining a per-server image set.
struct Toggle
{
    ToggleWant want = ToggleWant::DontCare;

    bool has_roi = false;
    int roi_x = 0;
    int roi_y = 0;
    int roi_w = 0;
    int roi_h = 0;

    std::vector<std::string> labels;

    // HSV range of the engaged (blue) fill, and how many pixels must fall inside.
    std::vector<int> on_lower;
    std::vector<int> on_upper;
    int on_count = 500;

    bool active() const { return want != ToggleWant::DontCare; }
};

// Per-character instant-UB ("立即发动") expectations.
//
// Instant-UB is a *per-character* setting; the global button is the AND of all
// five. A character with instant-UB engaged fires their UB by themselves, so an
// axis step that taps them is either a no-op or misfires the next one. That makes
// the per-character state part of an axis' contract, not a cosmetic detail —
// checking only the global button would miss a single flipped character.
struct InstantUbSpec
{
    // The global button. Verified and, when it alone can satisfy the axis,
    // tapped once to set every character at the same time.
    Toggle global;

    // Expected state per unit alias, matching Axis::units keys.
    std::map<std::string, ToggleWant> per_unit;

    // The bubble above a character indicates their instant-UB is engaged. Its
    // region is expressed as an offset from that unit's tap point, so one pair of
    // numbers covers all five characters.
    bool has_bubble_geometry = false;
    int bubble_dx = 0;
    int bubble_dy = 0;
    int bubble_w = 0;
    int bubble_h = 0;

    // Bubble text, matched with OCR. Same cross-server list idea as Toggle.
    std::vector<std::string> bubble_labels;

    // Tapping a character mid-battle fires their UB when it is ready, so
    // per-character correction is opt-in. Off by default: report and abort.
    bool allow_unit_fix = false;

    bool has_per_unit() const { return !per_unit.empty(); }
    bool active() const { return global.active() || has_per_unit(); }
};

// Battle-entry state the axis assumes.
//
// The battle screen has two independent round buttons on the right edge:
//   - 立即发动 (instant UB): whether tapping a character fires their UB now.
//   - 自动 (auto): whether the game picks and fires skills on its own.
// A hand-written axis taps skills itself, so 自动 competes with it for the same
// buttons, and instant-UB changes what each of the axis' taps means.
struct BattleState
{
    Toggle auto_toggle;
    InstantUbSpec instant;

    bool empty() const { return !auto_toggle.active() && !instant.active(); }
};
} // namespace maapcr::battle
