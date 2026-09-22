#!/usr/bin/env python3
"""从 Rino_PCRautomation 项目导入资源作为 MaaPCR 的迁移参考。

上游仓库：https://github.com/miaoyu2233/Rino_PCRautomation

Rino_PCRautomation 是一份成熟的 PCR MaaFramework 实现（Python Agent），
提供了 314+ 图片模板 和 46 份 pipeline JSON，覆盖 PCR 绝大多数日常玩法：
启动、行程表、竞技场、公主竞技场、扫荡、露娜塔、地下城、探险、公会之家、
巡游、支线活动、当期活动、剧情、商店买碎片等。

MaaPCR 主运行时是 C++ Agent，不会直接复用 Rino 的 Python custom_action。
但 Rino 的 **图片模板** 和 **pipeline 结构** 都是可以直接借鉴的：
截图基准同为 1280x720、identifier 都是 MaaFramework Pipeline v2。

本脚本把 Rino 的 assets 拷贝到 MaaPCR 的 **参考目录**：

    assets/resource-rino-ref/image
    assets/resource-rino-ref/pipeline
    assets/resource-rino-ref/model     (可选)

之后再把需要的模板/节点手工迁到 assets/resource 下并转换成 MaaPCR 命名。
默认 **不会覆盖** MaaPCR 已有资源，也不会自动加入 interface.json 的 import 列表，
避免影响主运行时。

使用前请先在本地克隆 Rino 仓库（默认脚本会在 MaaPCR 的上级目录寻找同名文件夹）::

    git clone https://github.com/miaoyu2233/Rino_PCRautomation.git ../Rino_PCRautomation

然后运行::

    python tools/import_from_rino.py
    python tools/import_from_rino.py --source ..\\Rino_PCRautomation
    python tools/import_from_rino.py --clean       # 先清空参考目录再导入
    python tools/import_from_rino.py --list        # 只列出 Rino 的任务清单
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT.parent / "Rino_PCRautomation"
REF_DIR = ROOT / "assets" / "resource-rino-ref"


def resolve_rino_dirs(source: Path) -> tuple[Path, Path, Path]:
    """返回 (pipeline_dir, image_dir, interface_path)。

    Rino 上游改版为 WFP 工程后，资源从 ``assets/resource`` 迁到 ``Resource/base``，
    interface.json 从 ``assets/`` 移到仓库根目录，这里同时兼容新旧布局。
    """
    new_base = source / "Resource" / "base"
    if new_base.exists():
        pipeline = new_base / "pipeline"
        image = new_base / "image"
        interface = source / "interface.json"
    else:
        pipeline = source / "assets" / "resource" / "pipeline"
        image = source / "assets" / "resource" / "image"
        interface = source / "assets" / "interface.json"
    return pipeline, image, interface


def copy_tree(src: Path, dst: Path, *, clean: bool) -> int:
    """复制目录树，返回复制的文件数。"""
    if not src.exists():
        print(f"  skip (not found): {src}")
        return 0
    if clean and dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True, exist_ok=True)
    count = 0
    for path in src.rglob("*"):
        if path.is_dir():
            continue
        rel = path.relative_to(src)
        target = dst / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        count += 1
    return count


def summarize_pipelines(pipeline_dir: Path) -> list[dict]:
    """扫描 Rino pipeline 目录，抽出 entry 节点 → 任务索引。"""
    if not pipeline_dir.exists():
        return []
    summary: list[dict] = []
    for json_path in sorted(pipeline_dir.glob("*.json")):
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            summary.append({"file": json_path.name, "error": str(exc)})
            continue
        if not isinstance(data, dict):
            continue
        nodes = [
            name for name, node in data.items()
            if isinstance(node, dict) and ("recognition" in node or "action" in node)
        ]
        summary.append({
            "file": json_path.name,
            "node_count": len(nodes),
            "sample_nodes": nodes[:3],
        })
    return summary


def read_rino_interface(source: Path) -> list[dict]:
    """读取 Rino interface.json 的 task 列表。"""
    _pipeline, _image, interface_path = resolve_rino_dirs(source)
    if not interface_path.exists():
        return []
    try:
        data = json.loads(interface_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return []
    tasks = data.get("task") or []
    return [
        {"name": t.get("name", ""), "entry": t.get("entry", ""), "options": t.get("option", [])}
        for t in tasks
        if isinstance(t, dict)
    ]


def write_manifest(source: Path, dst: Path, imported: dict[str, int]) -> None:
    pipeline_dir, _image_dir, _iface = resolve_rino_dirs(source)
    manifest = {
        "source": str(source),
        "imported": imported,
        "rino_tasks": read_rino_interface(source),
        "pipelines": summarize_pipelines(pipeline_dir),
        "note": (
            "This directory is a READ-ONLY reference imported from Rino_PCRautomation. "
            "MaaPCR does not load it at runtime. Migrate assets you need into "
            "assets/resource/ with MaaPCR naming conventions."
        ),
    }
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE,
                        help="Rino_PCRautomation 本地克隆目录，默认 ../Rino_PCRautomation "
                             "(https://github.com/miaoyu2233/Rino_PCRautomation)")
    parser.add_argument("--dest", type=Path, default=REF_DIR,
                        help="MaaPCR 参考目录，默认 assets/resource-rino-ref")
    parser.add_argument("--clean", action="store_true", help="导入前清空目标目录")
    parser.add_argument("--list", action="store_true", help="只列出 Rino 的任务清单，不复制文件")
    args = parser.parse_args()

    source = args.source.resolve()
    dest = args.dest.resolve()

    if not source.exists():
        raise SystemExit(f"Rino source not found: {source}")

    if args.list:
        for task in read_rino_interface(source):
            opts = " / ".join(task["options"]) if task["options"] else "-"
            print(f"  {task['name']:<36} entry={task['entry']:<20} option={opts}")
        return

    print(f"Rino source: {source}")
    print(f"Reference dir: {dest}")

    pipeline_dir, image_dir, _iface = resolve_rino_dirs(source)
    sub_dirs = {"image": image_dir, "pipeline": pipeline_dir, "model": pipeline_dir.parent / "model"}

    imported = {}
    for name, src_sub in sub_dirs.items():
        dst_sub = dest / name
        n = copy_tree(src_sub, dst_sub, clean=args.clean)
        imported[name] = n
        print(f"  {name}: {n} files")

    write_manifest(source, dest, imported)
    print(f"Manifest written: {dest / 'MANIFEST.json'}")
    print(
        "Done. This directory is NOT loaded by MaaPCR at runtime; "
        "hand-migrate what you need into assets/resource/."
    )


if __name__ == "__main__":
    main()
