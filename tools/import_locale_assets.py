#!/usr/bin/env python3
"""从 Rino GUI 发行版导入简中 / 日服图片资源，补齐 MaaPCR 已迁移模板的多语言变体。

背景
----
Rino 的 git 仓库只有繁中一套图，但 **GUI 发行版**（Rino-GUI-Vx.x.x）里多了两个
覆盖集：

    Resource/base/image/JZ/   93 张简中图（jz 前缀）
    Resource/base/image/JP/    6 张日服图（jp 前缀）

Rino 的用法很直接：同一个 ``template`` 数组里并列多语言版本，靠 MaaFramework
「任一命中即可」的多模板匹配实现跨服通用，不需要任何切换逻辑：

    "template": ["活动剧情new.png", "JZ\\\\jz活动剧情new.png", "JP\\\\jp角色剧情new.png"]

MaaPCR 沿用这个模式。

映射从哪来
----------
JZ 的文件名和繁中名不是简单前缀关系（``jz_好感度已上限`` 对应繁中
``羁绊已上限``），所以不能靠名字猜。**权威映射就在 Rino pipeline 的 template
数组里** —— 每个含 JZ/JP 的数组本身就是一组等价图。本脚本解析这些数组建立映射。

做什么
------
1. 解析 Rino pipeline，提取「繁中图 → 简中/日服图」的等价组；
2. 对 MaaPCR ``assets/resource/image/`` 里已迁移的模板，查出它原本的繁中名，
   若该名有 JZ/JP 变体就一并复制进来，命名为 ``<原名>.jz.png`` / ``.jp.png``；
3. 改写 MaaPCR 的 task JSON，把单模板引用扩成多模板数组。

用法
----
    # 预览会做什么，不改文件
    python tools/import_locale_assets.py --source <Rino-GUI 路径> --dry-run

    # 实际导入
    python tools/import_locale_assets.py --source <Rino-GUI 路径>

    # 只导图不改 JSON
    python tools/import_locale_assets.py --source <...> --no-rewrite
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE_DIR = ROOT / "assets" / "resource" / "image"
TASKS_DIR = ROOT / "assets" / "tasks"

# MaaPCR 迁移时把中文名改成了英文，这里需要反向查表。
# 由 tools/import_from_rino.py 迁移时的命名约定决定。
MAAPCR_TO_RINO = {
    # startup
    "startup/skip.png": "跳过.png",
    "startup/announce_close.png": "游戏公告.png",
    "startup/announce_page.png": "公告.png",
    "startup/home_shop.png": "商店.png",
    "startup/download_data.png": "资料下载.png",
    "startup/download_res.png": "下载资源.png",
    "startup/exit_confirm.png": "结束游戏确认.png",
    "startup/home_confirm.png": "确认主界面.png",
    "startup/clan_last_day.png": "战队竞赛最终日.png",
    "startup/clan_last_day_leave.png": "战队竞赛最终日离开.png",
    # daily
    "daily/schedule_icon.png": "行程表.png",
    "daily/schedule_run_all.png": "一键执行.png",
    "daily/schedule_nothing.png": "没有要扫荡的项目.png",
    "daily/dungeon_sweep.png": "地下城扫荡.png",
    "daily/dungeon_fail.png": "地下城失败.png",
    "daily/mana_adventure.png": "mana冒险.png",
    "daily/exp_adventure.png": "经验值冒险.png",
    "daily/mana_buy.png": "购买mana.png",
    "daily/guild_like.png": "公会点赞.png",
    "daily/schedule_claim.png": "行程表_领取奖励.png",
    "daily/gift_icon.png": "礼物.png",
    "daily/gift_claim_all.png": "礼物全部领取.png",
    "daily/gift_limit.png": "礼物持有上限.png",
    # shop
    "shop/shop_icon.png": "商店.png",
    "shop/shop_done.png": "商店已购买.png",
    "shop/shop_entered.png": "已进入商店.png",
    "shop/shop_normal.png": "一般商店.png",
    "shop/select_all.png": "全部选择.png",
    "shop/ok.png": "OK.png",
    # sweep
    "sweep/main_adventure.png": "主线冒险.png",
    "sweep/main_sweep_btn.png": "主线冒险扫荡.png",
    "sweep/main_no_stamina.png": "主线扫荡体力不足.png",
    "sweep/adventure_no_stamina.png": "冒险体力不足.png",
    "sweep/restore_attempts.png": "恢复挑战次数.png",
    "sweep/sweep_challenge_1.png": "主线扫荡进行挑战.png",
    "sweep/sweep_challenge_2.png": "主线扫荡进行挑战2.png",
    "sweep/sweep_result.png": "调查扫荡结果.png",
    "sweep/activity_content.png": "活动特别内容解放.png",
    "sweep/guild_battle_bonus.png": "工会战次数增加页面.png",
    "sweep/level_up.png": "等级提升.png",
    "sweep/level_up_ok.png": "等级提升OK.png",
    "sweep/limited_shop.png": "限定商店.png",
    # arena
    "arena/arena_battle.png": "战斗jjc.png",
    "arena/arena_entered.png": "已进入jjc.png",
    "arena/defense_result.png": "jjc防御结果.png",
    "arena/battle_start.png": "jjc战斗开始.png",
    "arena/battle_skip.png": "jjc跳过.png",
    "arena/rank.png": "jjc排名.png",
    "arena/cooldown.png": "jjc冷却中.png",
    "arena/arena_done.png": "竞技场已抵达主页.png",
    "arena/princess_arena.png": "公主jjc.png",
    # explore
    "explore/explore_label.png": "探险文字.png",
    "explore/team_returned.png": "探险已有返回的队伍.png",
    "explore/depart_again.png": "探险再次出发.png",
    "explore/memory_event.png": "探险回忆事件.png",
    "explore/all_returned.png": "探险全部返回.png",
    "explore/no_returned_team.png": "探险没有已返回的队伍.png",
    # exploreEvent
    "exploreEvent/destination.png": "冒险目的地.png",
    "exploreEvent/door.png": "探险门.png",
    "exploreEvent/door_go.png": "探险门前进.png",
    "exploreEvent/all_returned.png": "探险全部返回.png",
    "exploreEvent/door_gain.png": "探险门获得了.png",
    "exploreEvent/door_fail.png": "探险门失败.png",
    "exploreEvent/end.png": "探索结束.png",
    "exploreEvent/talk_skip.png": "探险对话事件跳过.png",
    "exploreEvent/event_70.png": "概率事件70.png",
    # temple / relic
    "temple/adventure_entry.png": "遗迹调查.png",
    "relic/adventure_entry.png": "遗迹调查.png",
    "relic/ticket_confirm.png": "扫荡券确认.png",
    "relic/restore_confirm.png": "确定要恢复吗.png",
    "relic/sweep_result.png": "调查扫荡结果.png",
    "relic/sweep_done.png": "遗迹扫荡完成.png",
    "relic/leave_btn.png": "遗迹取消.png",
    "relic/limited_shop.png": "限定商店.png",
    "relic/level_up.png": "等级提升.png",
    # dungeon
    "dungeon/main_adventure.png": "主线冒险.png",
    "dungeon/tower.png": "露娜之塔.png",
    "dungeon/tower_sweep.png": "露娜塔扫荡.png",
    # task
    "task/task_icon.png": "任务.png",
    "task/panel.png": "每日任务界面.png",
    "task/claim_all.png": "全部领取.png",
    "task/close.png": "关闭按钮.png",
    "task/all_claimed.png": "任务奖励全部领取if.png",
    # stamina
    "stamina/buy_stamina.png": "购买体力.png",
    "stamina/restore.png": "体力恢复.png",
    "stamina/confirm.png": "确定购买体力.png",
    "stamina/gem_restore.png": "宝石购买体力恢复.png",
    # guild
    "guild/guild_icon.png": "公会.png",
    "guild/like_confirm.png": "公会点赞确定.png",
    "guild/house.png": "公会小屋.png",
    "guild/house_claim_all.png": "公会小屋全部领取.png",
    "guild/house_confirm.png": "公会小屋确定领取.png",
    "guild/house_done.png": "公会小屋领取完毕.png",
    "guild/house_random.png": "公会小屋随机前往.png",
    "guild/random_confirm.png": "随机外出确认.png",
    "guild/like.png": "Like.png",
    "guild/already_like.png": "已经Like.png",
    "guild/like_reward.png": "获得Like奖励.png",
    "guild/beg.png": "装备请求.png",
    # cake
    "cake/story.png": "羁绊剧情.png",
    "cake/story_skip.png": "羁绊剧情跳过.png",
    "cake/story_leave.png": "羁绊剧情离开.png",
    "cake/max.png": "羁绊已上限.png",
    "cake/no_cake.png": "蛋糕不足.png",
    # activity
    "activity/activity.png": "活动.png",
    "activity/rerun.png": "复刻活动.png",
    "activity/story_menu.png": "剧情菜单.png",
    "activity/login_reward.png": "活动登录奖励.png",
    "activity/sweep_btn.png": "主线冒险扫荡.png",
    "activity/sweep_done.png": "活动日常扫荡完成.png",
    "activity/beat_boss.png": "击败一只活动BOSS.png",
    "activity/task_reward.png": "活动任务奖励.png",
    "activity/claim_task.png": "领取活动任务奖励.png",
    "activity/leave.png": "离开活动任务奖励.png",
    # alchemy
    "alchemy/alchemy_icon.png": "究极炼成.png",
    "alchemy/badge.png": "究极炼成叹号.png",
    "alchemy/badge2.png": "究极炼成叹号2.png",
    "alchemy/skip.png": "跳过.png",
    "alchemy/gained.png": "探险门获得了.png",
    "alchemy/perforate.png": "炼成.png",
    "alchemy/result_ok.png": "炼成结果确定.png",
    "alchemy/ok.png": "OK.png",
    "alchemy/perforate_lv3.png": "贯通3.png",
    "alchemy/locked.png": "贯通上锁.png",
    # gacha
    "gacha/menu.png": "扭蛋2.png",
    "gacha/free10.png": "免费10连抽.png",
    "gacha/ok.png": "OK.png",
    "gacha/ok3.png": "OK3.png",
    "gacha/done.png": "已抽完免费十连抽.png",
    "gacha/updated.png": "扭蛋更新了.png",
    # knight / enhance
    "knight/enhance_all.png": "公主骑士全部强化.png",
    "knight/no_material.png": "公主骑士素材不足.png",
    "enhance/all_enhance.png": "角色全部强化.png",
    "enhance/auto_select.png": "自动选择.png",
    "enhance/pick_role.png": "请选择角色.png",
    "enhance/rank_up.png": "Rank提升.png",
    "enhance/confirm.png": "强化确认.png",
    "enhance/done.png": "自动强化完成.png",
    # breeding
    "breeding/fav_role.png": "喜爱角色.png",
    "breeding/none_to_enhance.png": "没有可强化的部分.png",
    "breeding/confirm.png": "养成强化确认.png",
    "breeding/ore_cost.png": "原矿消耗.png",
    "breeding/suggest.png": "建议强化清单.png",
    "breeding/stage_page.png": "养成关卡界面.png",
    "breeding/use_ticket.png": "使用1张扫荡券.png",
    "breeding/story_unlock.png": "剧情解放.png",
    "breeding/enhance_gear.png": "强化装备.png",
    # story
    "story/role_story.png": "角色剧情.png",
    "story/role_done.png": "角色剧情已完成.png",
    "story/role_new.png": "角色剧情new.png",
    "story/extra_activity.png": "额外活动剧情.png",
    "story/tower_new.png": "露娜塔new.png",
    "story/activity_new.png": "活动剧情new.png",
    "story/main.png": "主线剧情.png",
    "story/append_download.png": "追加资料下载.png",
    "story/no_voice.png": "无配音.png",
    "story/skip_anim.png": "跳过动画.png",
    "story/skip_anim2.png": "跳过动画2.png",
    "story/skip_story.png": "跳过剧情.png",
    "story/skip_story_confirm.png": "确定跳过剧情.png",
    "story/show_speed.png": "显示速度.png",
    "story/choose_dialog.png": "选择对话框.png",
    "story/download_error.png": "下载发生错误.png",
    "story/menu.png": "剧情菜单.png",
    "story/gained_item.png": "料理获得道具.png",
    # fragments
    "fragments/shop_icon.png": "商店.png",
    "fragments/tab_dungeon.png": "地下城商店.png",
    "fragments/tab_arena.png": "竞技场商店.png",
    "fragments/tab_princess.png": "公主竞技场商店.png",
    "fragments/buy_once.png": "角色碎片一次购买.png",
    "fragments/confirm.png": "碎片购买确认0.png",
    "fragments/bought.png": "购买完成.png",
    "fragments/refresh_confirm.png": "碎片重置确认.png",
    "fragments/refresh_10.png": "用10立即更新.png",
    "fragments/refresh_50.png": "用50立即更新.png",
    "fragments/refresh_100.png": "用100立即更新.png",
    "fragments/refresh_200.png": "用200立即更新.png",
    "fragments/refresh_500.png": "用500立即更新.png",
    # common
    "common/level_up.png": "等级提升.png",
    "common/level_up_ok.png": "等级提升OK.png",
    "common/limited_shop.png": "限定商店.png",
    # tools
    "tools/battle_menu.png": "战斗页面菜单.png",
}


def normalize(ref: str) -> str:
    """把 Rino 的 'JZ\\x.png' / 'JZ//x.png' 归一成 'JZ/x.png'。"""
    return ref.replace("\\", "/").replace("//", "/")


def collect_locale_groups(pipeline_dir: Path) -> dict[str, dict[str, str]]:
    """从 Rino pipeline 提取「繁中名 -> {jz: ..., jp: ...}」映射。

    权威来源是 template 数组：含 JZ/JP 的数组本身就是一组等价图。
    """
    mapping: dict[str, dict[str, str]] = {}

    def walk(node) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "template":
                    items = value if isinstance(value, list) else [value]
                    items = [normalize(t) for t in items if isinstance(t, str)]
                    base_names = [t for t in items if "/" not in t]
                    jz = [t for t in items if t.startswith("JZ/")]
                    jp = [t for t in items if t.startswith("JP/")]
                    if base_names and (jz or jp):
                        # 组里第一个无目录名视为繁中主图
                        primary = base_names[0]
                        entry = mapping.setdefault(primary, {})
                        if jz:
                            entry["jz"] = jz[0]
                        if jp:
                            entry["jp"] = jp[0]
                walk(value)
        elif isinstance(node, list):
            for item in node:
                walk(item)

    for path in sorted(pipeline_dir.glob("*.json")):
        try:
            walk(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"  warning: cannot read {path.name}: {exc}", file=sys.stderr)
    return mapping


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Rino GUI 发行版目录（含 Resource/base）或直接指向 Resource/base",
    )
    parser.add_argument("--dry-run", action="store_true", help="只报告，不改任何文件")
    parser.add_argument("--no-rewrite", action="store_true", help="只导图，不改写 task JSON")
    args = parser.parse_args()

    base = args.source.resolve()
    if (base / "Resource" / "base").is_dir():
        base = base / "Resource" / "base"
    if not (base / "image").is_dir() or not (base / "pipeline").is_dir():
        raise SystemExit(f"找不到 image/ 和 pipeline/：{base}")

    print(f"Rino GUI source: {base}")

    # ---- 1. 建立映射 ----
    groups = collect_locale_groups(base / "pipeline")
    print(f"从 pipeline 提取到 {len(groups)} 组多语言等价图")

    # ---- 2. 给 MaaPCR 已迁移模板补变体 ----
    copied: list[tuple[str, str]] = []
    skipped_missing: list[str] = []
    no_variant: list[str] = []

    for maapcr_rel, rino_name in sorted(MAAPCR_TO_RINO.items()):
        target = IMAGE_DIR / maapcr_rel
        if not target.exists():
            skipped_missing.append(maapcr_rel)
            continue

        variants = groups.get(rino_name)
        if not variants:
            no_variant.append(maapcr_rel)
            continue

        for locale, rino_ref in sorted(variants.items()):
            src = base / "image" / rino_ref
            if not src.exists():
                print(f"  warning: {rino_ref} 不存在，跳过", file=sys.stderr)
                continue
            dst = target.with_suffix(f".{locale}.png")
            # 用正斜杠：这个字符串会写进 JSON 的 template 里，
            # 反斜杠既要转义又不跨平台。
            rel = dst.relative_to(IMAGE_DIR).as_posix()
            copied.append((maapcr_rel, rel))
            if not args.dry_run:
                shutil.copy2(src, dst)

    print(f"\n可补充变体: {len(copied)} 个")
    for orig, variant in copied[:20]:
        print(f"  {orig}  +  {variant}")
    if len(copied) > 20:
        print(f"  ... 其余 {len(copied) - 20} 个")

    if no_variant:
        print(f"\n无对应变体（Rino 也只有一套图）: {len(no_variant)} 个")
    if skipped_missing:
        print(f"\n映射表里有但 MaaPCR 未迁移: {len(skipped_missing)} 个")
        for rel in skipped_missing[:10]:
            print(f"  {rel}")

    # ---- 3. 改写 task JSON，把单模板扩成多模板 ----
    if args.no_rewrite:
        print("\n--no-rewrite: 跳过 JSON 改写")
        return

    variant_index: dict[str, list[str]] = {}
    for orig, variant in copied:
        variant_index.setdefault(orig, []).append(variant)

    rewritten = 0
    for task_path in sorted(TASKS_DIR.rglob("*.json")):
        try:
            text = task_path.read_text(encoding="utf-8")
            data = json.loads(text)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"  warning: {task_path.name}: {exc}", file=sys.stderr)
            continue

        changed = False

        def expand(node) -> None:
            nonlocal changed
            if isinstance(node, dict):
                for key, value in list(node.items()):
                    if key == "template":
                        items = value if isinstance(value, list) else [value]
                        out: list[str] = []
                        for t in items:
                            if not isinstance(t, str):
                                continue
                            out.append(t)
                            for extra in variant_index.get(t, []):
                                if extra not in items:
                                    out.append(extra)
                        if out != items:
                            node[key] = out
                            changed = True
                    else:
                        expand(value)
            elif isinstance(node, list):
                for item in node:
                    expand(item)

        expand(data)
        if changed:
            rewritten += 1
            if not args.dry_run:
                task_path.write_text(
                    json.dumps(data, ensure_ascii=False, indent=4) + "\n", encoding="utf-8"
                )

    print(f"\n需改写的 task JSON: {rewritten} 份")

    if args.dry_run:
        print("\n--dry-run: 未改动任何文件")
    else:
        print(f"\n完成。复制 {len(copied)} 张变体图，改写 {rewritten} 份 JSON")
        print("下一步：python tools/build_and_install.py ... 重新打包")


if __name__ == "__main__":
    main()
