#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED = [
    "CMakeLists.txt",
    "agent/cpp-agent/CMakeLists.txt",
    "agent/cpp-agent/source/main.cpp",
    "agent/cpp-agent/source/register_all.cpp",
    "agent/cpp-agent/source/common/log_action.cpp",
    "agent/cpp-agent/source/common/subtask_action.cpp",
    "agent/cpp-agent/source/common/pipeline_override_action.cpp",
    "agent/cpp-agent/source/common/expression_recognition.cpp",
    "agent/cpp-agent/source/pcr/pcr_actions.cpp",
    "agent/python-tools/maapcr_tools/config.py",
    "assets/interface.json",
    "assets/resource/pipeline/Common.json",
    "assets/tasks/Startup.json",
    "assets/tasks/DailyReward.json",
    "assets/tasks/Combat.json",
    "assets/tasks/Shop.json",
    "assets/tasks/preset/DailyFull.json",
    "tools/build_and_install.py",
    "tools/init_submodules.ps1",
    "third_party/MXU/package.json",
]


def main() -> int:
    missing = [p for p in REQUIRED if not (ROOT / p).exists()]
    print(f"MaaPCR root: {ROOT}")
    if missing:
        print("Missing files:")
        for p in missing:
            print("  -", p)
        return 1
    print(f"Required files: {len(REQUIRED)} ok")

    json_files = list((ROOT / "assets").rglob("*.json")) + list((ROOT / "config").rglob("*.json"))
    errors = []
    for p in json_files:
        try:
            json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            errors.append((p, e))
    if errors:
        print("JSON errors:")
        for p, e in errors:
            print("  -", p.relative_to(ROOT), e)
        return 1
    print(f"JSON files: {len(json_files)} ok")

    maafw = ROOT / "third_party" / "MaaFramework"
    if maafw.exists() and (maafw / "CMakeLists.txt").exists():
        print("MaaFramework submodule: ok")
    else:
        print("MaaFramework submodule: missing; run tools/init_submodules.ps1")

    mxu = ROOT / "third_party" / "MXU"
    if mxu.exists() and (mxu / "package.json").exists():
        print("MXU submodule: ok")
    else:
        print("MXU submodule: missing; run tools/init_submodules.ps1")

    deps = ROOT / "deps"
    if (deps / "bin").exists() and (deps / "share" / "MaaAgentBinary").exists():
        print("MaaFramework deps runtime: ok")
    else:
        print("MaaFramework deps runtime: not found; pass --maafw-install or populate deps/")

    print("Verification complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
