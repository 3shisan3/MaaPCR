#!/usr/bin/env python3
"""重新生成 docs/LOCALE_ASSETS.md 的附录 A（模板对照表）。

为什么需要这个脚本
------------------
``tools/import_locale_assets.py`` 里的 ``MAAPCR_TO_RINO`` 字典是「MaaPCR 英文
模板名 → Rino 中文原名」的唯一权威来源。文档里的对照表是它的快照——手工维护
两份必然走偏，所以用脚本从字典生成。

新增模板并补进 ``MAAPCR_TO_RINO`` 后，跑一次本脚本即可同步文档。

用法
----
    python tools/dump_locale_mapping.py            # 就地更新文档附录
    python tools/dump_locale_mapping.py --check    # 只检查是否同步（CI 用）
    python tools/dump_locale_mapping.py --stdout   # 打印表格，不改文档
"""

from __future__ import annotations

import argparse
import collections
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE_DIR = ROOT / "assets" / "resource" / "image"
DOC = ROOT / "docs" / "LOCALE_ASSETS.md"

APPENDIX_HEADING = "## 附录 A：模板对照表"

DOMAIN_LABEL = {
    "startup": "启动 / 登录",
    "daily": "日常（行程表 + 礼物）",
    "task": "任务奖励",
    "shop": "一般商店",
    "stamina": "宝石买体力",
    "fragments": "碎片商店",
    "sweep": "主线扫荡",
    "dungeon": "露娜塔",
    "temple": "神殿",
    "relic": "遗迹",
    "arena": "竞技场",
    "explore": "探险（每日）",
    "exploreEvent": "探险事件",
    "activity": "日常活动",
    "alchemy": "究极炼成",
    "gacha": "免费扭蛋",
    "knight": "公主骑士",
    "enhance": "角色强化",
    "breeding": "角色养成",
    "cake": "喂蛋糕好感",
    "guild": "公会 / 小屋",
    "story": "剧情",
    "common": "通用",
    "tools": "小工具",
}


def load_mapping() -> dict[str, str]:
    """从 import_locale_assets.py 读取 MAAPCR_TO_RINO。"""
    path = ROOT / "tools" / "import_locale_assets.py"
    spec = importlib.util.spec_from_file_location("_ila", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.MAAPCR_TO_RINO


def variants_of(maapcr_rel: str) -> tuple[bool, str]:
    """返回 (模板是否已迁移, 变体标记)。"""
    target = IMAGE_DIR / maapcr_rel
    if not target.exists():
        return False, "—"
    marks = []
    if target.with_suffix(".jz.png").exists():
        marks.append("jz")
    if target.with_suffix(".jp.png").exists():
        marks.append("jp")
    return True, " + ".join(marks) if marks else "—"


def build_appendix(mapping: dict[str, str]) -> str:
    rows = []
    for maapcr, rino in sorted(mapping.items()):
        exists, marks = variants_of(maapcr)
        rows.append((maapcr, rino, exists, marks))

    by_domain: dict[str, list] = collections.OrderedDict()
    for row in rows:
        by_domain.setdefault(row[0].split("/")[0], []).append(row)

    n_jz = sum(1 for r in rows if "jz" in r[3])
    n_jp = sum(1 for r in rows if "jp" in r[3])
    n_none = sum(1 for r in rows if r[3] == "—")
    n_missing = sum(1 for r in rows if not r[2])

    parts = [
        APPENDIX_HEADING,
        "",
        f"{len(rows)} 条映射，覆盖 {len(by_domain)} 个功能域。"
        "「变体」列表示该模板当前已有哪些语言版本：",
        "",
        "- `jz` — 有简中变体（`<名>.jz.png`）",
        "- `jp` — 有日服变体（`<名>.jp.png`）",
        "- `—` — Rino 也只有一套图（纯图形元素，繁简通用）",
        "",
        f"统计：**{n_jz} 个有简中变体，{n_jp} 个有日服变体，{n_none} 个无变体**。",
    ]
    if n_missing:
        parts += [
            "",
            f"> ⚠ 有 **{n_missing}** 条映射指向尚未迁移的模板，表中以 **⚠ 未迁移** 标注。",
        ]
    parts += [
        "",
        "> 本附录由脚本生成，请勿手工编辑。修改 `MAAPCR_TO_RINO` 后运行：",
        ">",
        "> ```powershell",
        "> python tools\\dump_locale_mapping.py",
        "> ```",
    ]

    for domain, items in by_domain.items():
        parts += [
            "",
            f"#### `{domain}/` — {DOMAIN_LABEL.get(domain, domain)}",
            "",
            "| MaaPCR 模板 | Rino 原名 | 变体 |",
            "|---|---|---|",
        ]
        for maapcr, rino, exists, marks in items:
            name = maapcr.split("/", 1)[1]
            flag = "" if exists else " **⚠ 未迁移**"
            parts.append(f"| `{name}`{flag} | `{rino}` | {marks} |")

    return "\n".join(parts) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--check", action="store_true", help="只检查文档是否与代码同步")
    parser.add_argument("--stdout", action="store_true", help="打印表格，不改文档")
    args = parser.parse_args()

    mapping = load_mapping()
    appendix = build_appendix(mapping)

    if args.stdout:
        print(appendix)
        return

    if not DOC.exists():
        raise SystemExit(f"文档不存在：{DOC}")

    text = DOC.read_text(encoding="utf-8")
    idx = text.find(APPENDIX_HEADING)
    if idx < 0:
        raise SystemExit(f"在 {DOC.name} 里找不到「{APPENDIX_HEADING}」标题")

    updated = text[:idx] + appendix

    if args.check:
        if updated == text:
            print(f"{DOC.name} 附录与代码同步 ✓")
            return
        print(f"{DOC.name} 附录已过期，运行 python tools/dump_locale_mapping.py 更新", file=sys.stderr)
        raise SystemExit(1)

    if updated == text:
        print(f"{DOC.name} 附录无需更新")
        return

    DOC.write_text(updated, encoding="utf-8")
    print(f"已更新 {DOC.name} 附录：{len(mapping)} 条映射")


if __name__ == "__main__":
    main()
