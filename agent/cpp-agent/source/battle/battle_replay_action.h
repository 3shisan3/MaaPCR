#pragma once

#include "MaaFramework/MaaDef.h"

namespace maapcr
{
// PCRBattleReplay: replay a recorded battle axis (手操轴).
//
// Time base is the in-game countdown timer, read via OCR. That keeps the axis in
// sync with the game even when the emulator stutters — a wall clock would drift
// away, while the game timer slows down together with the game.
//
// custom_action_param:
// {
//   "axis":        "config/battle/example.json",   // path, relative to cwd or install root
//   "axis_inline": { ... },                        // or inline axis object (wins over "axis")
//   "timer_roi":   [1090, 20, 150, 50],            // override axis.timer_roi
//   "poll_interval": 200,                          // override axis.poll_interval
//   "dry_run":     false                           // walk the axis without touching the device
// }
MaaBool pcr_battle_replay_action(
    MaaContext*, MaaTaskId, const char*, const char*, const char*, MaaRecoId, const MaaRect*, void*);
}
