#!/usr/bin/env python3
"""一次性全功能画面探测与安全任务回归脚本（单次运行，避免重复交互）。

输出：
  - 各主界面 1280x720 截图（主页 / 冒险 / 强化 / 扭蛋 / 主菜单 / 探险 / 商店等）
  - 各页面完整 OCR 与对应入口节点 TemplateMatch 分数
  - 安全日常任务（FreeGacha / PrincessArena / Relic / Temple / ExploreEvent）端到端实测结果
  - 汇总 JSON 报告 summary.json
"""

from __future__ import annotations

import argparse
import ctypes
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_task  # noqa: E402


def click_xy(session: run_task.MaaSession, x: int, y: int, wait_s: float = 2.5) -> None:
    session.fw.MaaControllerPostClick.argtypes = [ctypes.c_void_p, ctypes.c_int32, ctypes.c_int32]
    session.fw.MaaControllerPostClick.restype = ctypes.c_int64
    cid = session.fw.MaaControllerPostClick(session.ctrl, x, y)
    session.fw.MaaControllerWait(session.ctrl, cid)
    time.sleep(wait_s)


def capture_and_probe(
    session: run_task.MaaSession,
    out_dir: Path,
    tag: str,
    probe_nodes: list[str],
) -> dict:
    png_path = out_dir / f"{tag}.png"
    session.screencap(png_path)
    ocr = session.run_ocr()
    texts = [
        {"box": it.get("box"), "score": round(it.get("score", 0.0), 3), "text": it.get("text", "")}
        for it in ocr.get("detail", {}).get("all", [])
        if it.get("text")
    ]
    probes: dict[str, dict] = {}
    for n in probe_nodes:
        r = session.probe_node(n)
        best = r.get("detail", {}).get("best") if isinstance(r.get("detail"), dict) else None
        probes[n] = {
            "hit": bool(r.get("hit")),
            "box": r.get("box"),
            "score": round(best.get("score", 0.0), 4) if isinstance(best, dict) and "score" in best else None,
            "text": best.get("text") if isinstance(best, dict) and "text" in best else None,
        }
        status = "HIT " if probes[n]["hit"] else "MISS"
        print(f"  [{status}] {n:34s} score={probes[n]['score']} box={probes[n]['box']}", flush=True)
    return {"tag": tag, "screenshot": str(png_path), "ocr": texts, "probes": probes}


def reset_tasker(session: run_task.MaaSession) -> None:
    if session.tasker:
        session.fw.MaaTaskerDestroy(session.tasker)
    session.tasker = session.fw.MaaTaskerCreate()
    session.fw.MaaTaskerBindResource(session.tasker, session.res)
    session.fw.MaaTaskerBindController(session.tasker, session.ctrl)
    if session._sink_cb:
        session.fw.MaaTaskerAddContextSink(session.tasker, session._sink_cb, None)


def ensure_home(session: run_task.MaaSession) -> bool:
    for _ in range(3):
        r = session.probe_node("PCRHomeGuard")
        if r.get("hit"):
            return True
        click_xy(session, 92, 680, 2.5)
    return bool(session.probe_node("PCRHomeGuard").get("hit"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", type=Path, default=run_task.DEFAULT_INSTALL)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--skip-tasks", action="store_true")
    parser.add_argument("--verify-round2", action="store_true", help="二轮回归：验证 FreeGacha/ExploreEvent + 探测特别关卡/深域/美食嘉年华")
    args = parser.parse_args()

    out_dir = args.out.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    install_dir = args.install.resolve()
    tasks = run_task.load_interface_tasks(install_dir)

    report: dict = {"pages": {}, "tasks": {}}
    session = run_task.MaaSession(install_dir, None, None, run_task.ROOT / "logs" / "smoke-probe")
    try:
        session.start(with_agent=True, save_draw=False)

        if args.verify_round2:
            ensure_home(session)

            print("\n=== [R2-1] 回归验证 FreeGacha (应秒认已经完成抽取并返回主页) ===", flush=True)
            t0 = time.monotonic()
            st = session.run_task("PCRFreeGachaMain", timeout_sec=30.0)
            if st != run_task.MAA_STATUS_SUCCEEDED:
                reset_tasker(session)
            dt = round(time.monotonic() - t0, 1)
            on_home = bool(session.probe_node("PCRHomeGuard").get("hit"))
            report["tasks"]["FreeGacha"] = {
                "status": {3000: "SUCCEEDED", 4000: "FAILED"}.get(st, str(st)),
                "elapsed_s": dt,
                "returned_home": on_home,
            }
            print(f"  => FreeGacha: {report['tasks']['FreeGacha']}", flush=True)
            ensure_home(session)

            print("\n=== [R2-3] 探测冒险 -> 特别关卡 & 新入口探针 ===", flush=True)
            click_xy(session, 720, 684, 3.0)
            report["pages"]["adventure_r2"] = capture_and_probe(
                session,
                out_dir,
                "r2_adventure",
                ["PCRRelicEnterFromAdventure", "PCRTempleEnterFromAdventure", "PCRActivityEnter"],
            )
            click_xy(session, 985, 190, 3.0)
            report["pages"]["special_stages"] = capture_and_probe(
                session, out_dir, "07_special_stages", ["PCRDungeonEnterTower"]
            )
            ensure_home(session)

            print("\n=== [R2-4] 探测冒险 -> 深域关卡 ===", flush=True)
            click_xy(session, 720, 684, 2.5)
            click_xy(session, 985, 375, 3.0)
            report["pages"]["deep_zone"] = capture_and_probe(session, out_dir, "08_deep_zone", [])
            ensure_home(session)

            print("\n=== [R2-5] 探测主页 -> 美食嘉年华 ===", flush=True)
            click_xy(session, 725, 575, 3.0)
            report["pages"]["gourmet_carnival"] = capture_and_probe(session, out_dir, "09_gourmet_carnival", [])
            ensure_home(session)

            print("\n=== [R2-6] 回归验证 StartGame + C++ Expression OCR ===", flush=True)
            st1 = session.run_task("PCRStartGameMain", timeout_sec=20.0)
            st2 = session.run_task("PCRStaminaEnough", timeout_sec=10.0)
            report["tasks"]["StartGame"] = {"status": {3000: "SUCCEEDED", 4000: "FAILED"}.get(st1, str(st1))}
            report["tasks"]["PCRStaminaEnough"] = {"status": {3000: "SUCCEEDED", 4000: "FAILED"}.get(st2, str(st2))}

            summary_path = out_dir / "summary_r2.json"
            summary_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"\n[DONE] 二轮报告已保存: {summary_path}", flush=True)
            return 0

        # 1. Home page
        print("\n=== [1/6] 探测主页 (Home) ===", flush=True)
        ensure_home(session)
        report["pages"]["home"] = capture_and_probe(
            session,
            out_dir,
            "01_home",
            [
                "PCRHomeGuard",
                "PCRStaminaOCR",
                "PCRScheduleOpenIcon",
                "PCRTaskOpenIcon",
                "PCRGiftClickIcon",
                "PCRShopEnter",
                "PCRAlchemyDailyEnter",
                "PCRGuildHouseEnter",
                "PCRGachaMenu",
                "PCRGachaMenuOCR",
            ],
        )

        # 2. Adventure page
        print("\n=== [2/6] 探测冒险页 (Adventure) ===", flush=True)
        click_xy(session, 720, 684, 3.0)
        report["pages"]["adventure"] = capture_and_probe(
            session,
            out_dir,
            "02_adventure",
            [
                "PCRSweepSelectMainAdventure",
                "PCRExploreEnter",
                "PCRArenaStart",
                "PCRPrincessArenaPick",
                "PCRRelicEnterFromAdventure",
                "PCRTempleEnterFromAdventure",
                "PCRDungeonPickMainAdventure",
                "PCRDungeonEnterTower",
                "PCRActivityEnter",
                "PCRCruiseStart",
            ],
        )

        # 3. Enhance page (强化 -> 公主骑士 / 角色强化 / 深域等)
        print("\n=== [3/6] 探测强化页 (Enhance) ===", flush=True)
        click_xy(session, 405, 684, 3.0)
        report["pages"]["enhance"] = capture_and_probe(
            session,
            out_dir,
            "03_enhance",
            [
                "PCRKnightEnhanceAll",
                "PCRKnightNoMaterial",
            ],
        )

        # 4. Character page (角色 -> 全部强化 / 角色养成)
        print("\n=== [4/6] 探测角色页 (Character) ===", flush=True)
        click_xy(session, 255, 684, 3.0)
        report["pages"]["character"] = capture_and_probe(
            session,
            out_dir,
            "04_character",
            [
                "PCREnhanceAllButton",
            ],
        )

        # 5. Gacha page (扭蛋)
        print("\n=== [5/6] 探测扭蛋页 (Gacha) ===", flush=True)
        click_xy(session, 1020, 684, 3.5)
        report["pages"]["gacha"] = capture_and_probe(
            session,
            out_dir,
            "05_gacha",
            [
                "PCRGachaNormalTab",
                "PCRGachaStartFree10",
                "PCRGachaStartFree10OCR",
                "PCRGachaAllDone",
            ],
        )

        # 6. Main Menu page (主菜单 -> 行会 / 好友 / 等)
        print("\n=== [6/6] 探测主菜单页 (MainMenu) ===", flush=True)
        click_xy(session, 1165, 684, 3.0)
        report["pages"]["menu"] = capture_and_probe(
            session,
            out_dir,
            "06_menu",
            [],
        )

        ensure_home(session)

        # 7. Run safe untested daily tasks end-to-end
        if not args.skip_tasks:
            safe_tasks = [
                ("FreeGacha", 45.0),
                ("PrincessArena", 90.0),
                ("Relic", 60.0),
                ("Temple", 60.0),
                ("ExploreEvent", 45.0),
            ]
            for tname, tmo in safe_tasks:
                print(f"\n=== [TASK] 实测 {tname} (timeout={tmo}s) ===", flush=True)
                ensure_home(session)
                entry = tasks[tname]["entry"]
                t0 = time.monotonic()
                st = session.run_task(entry, timeout_sec=tmo)
                if st != run_task.MAA_STATUS_SUCCEEDED:
                    reset_tasker(session)
                dt = round(time.monotonic() - t0, 1)
                after_png = out_dir / f"after_{tname}.png"
                session.screencap(after_png)
                on_home = bool(session.probe_node("PCRHomeGuard").get("hit"))
                report["tasks"][tname] = {
                    "entry": entry,
                    "status": {3000: "SUCCEEDED", 4000: "FAILED"}.get(st, str(st)),
                    "elapsed_s": dt,
                    "returned_home": on_home,
                    "after_screenshot": str(after_png),
                }
                print(f"  => {tname}: {report['tasks'][tname]['status']} ({dt}s, home={on_home})", flush=True)
                if not on_home:
                    ensure_home(session)

        summary_path = out_dir / "summary.json"
        summary_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\n[DONE] 报告已保存: {summary_path}", flush=True)
        return 0
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
