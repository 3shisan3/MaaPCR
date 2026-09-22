#!/usr/bin/env python3
"""对比 MaaPCR 现有资源与 Rino_PCRautomation 上游资源，找出待补齐的差集。

Rino 上游改版为 WPF 工程后，资源布局从 ``assets/resource`` 迁到了
``Resource/base``，interface.json 也从 ``assets/`` 移到仓库根目录。
本脚本同时兼容新旧两种布局，用于回答两个问题：

1. **节点差集**：Rino 有、MaaPCR 没有（或内容不一致）的 pipeline 节点；
2. **模板差集**：Rino 有、MaaPCR 没有的图片模板（按文件名 + 内容 hash 比对）。

用法::

    python tools/diff_against_rino.py
    python tools/diff_against_rino.py --source ..\\Rino_PCRautomation
    python tools/diff_against_rino.py --all-nodes   # 同时打印两边全部节点
    python tools/diff_against_rino.py --only images # 只比对图片
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = ROOT.parent / "Rino_PCRautomation"

MAAPCR_PIPELINE_DIRS = [
    ROOT / "assets" / "tasks",
    ROOT / "assets" / "resource" / "pipeline",
]
MAAPCR_IMAGE_DIR = ROOT / "assets" / "resource" / "image"


def resolve_rino_dirs(source: Path) -> tuple[Path, Path, Path]:
    """返回 (pipeline_dir, image_dir, interface_path)，兼容新旧两种布局。"""
    new_base = source / "Resource" / "base"
    if new_base.exists():
        pipeline = new_base / "pipeline"
        image = new_base / "image"
    else:
        pipeline = source / "assets" / "resource" / "pipeline"
        image = source / "assets" / "resource" / "image"
    interface = source / "interface.json"
    if not interface.exists():
        interface = source / "assets" / "interface.json"
    return pipeline, image, interface


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return {}


def load_nodes(json_dirs: list[Path]) -> dict[str, tuple[str, dict]]:
    """收集目录下所有 pipeline 文件的节点，返回 {节点名: (来源文件, 节点体)}。"""
    nodes: dict[str, tuple[str, dict]] = {}
    for d in json_dirs:
        if not d.exists():
            continue
        for p in sorted(d.rglob("*.json")):
            data = read_json(p)
            if not isinstance(data, dict):
                continue
            for name, node in data.items():
                if isinstance(node, dict) and ("recognition" in node or "action" in node):
                    rel = str(p.relative_to(ROOT)) if str(p).startswith(str(ROOT)) else p.name
                    nodes[name] = (rel, node)
    return nodes


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def collect_images(image_dir: Path) -> dict[str, tuple[str, str]]:
    """返回 {相对路径: (绝对路径, sha256)}。"""
    out: dict[str, tuple[str, str]] = {}
    if not image_dir.exists():
        return out
    for p in sorted(image_dir.rglob("*.png")):
        out[str(p.relative_to(image_dir)).replace("\\", "/")] = (str(p), file_hash(p))
    return out


def diff_nodes(rino: dict, mine: dict) -> dict:
    """按节点名比对，返回结果 dict。"""
    missing = sorted(set(rino) - set(mine))
    extra = sorted(set(mine) - set(rino))
    changed = []
    for name in sorted(set(rino) & set(mine)):
        if json.dumps(rino[name][1], sort_keys=True, ensure_ascii=False) != \
           json.dumps(mine[name][1], sort_keys=True, ensure_ascii=False):
            changed.append(name)
    return {"missing": missing, "extra": extra, "changed": changed}


def diff_images(rino: dict, mine: dict) -> dict:
    """先按相对路径比对，再按内容 hash 找改名/移动。"""
    missing_path = sorted(set(rino) - set(mine))
    rino_by_hash = {v[1]: k for k, v in rino.items()}
    mine_by_hash = {v[1]: k for k, v in mine.items()}
    renamed = sorted(set(rino_by_hash) - set(mine_by_hash))
    return {"missing_path": missing_path, "missing_content": renamed}


def referenced_images(pipeline_dir: Path) -> dict[str, set[str]]:
    """返回 {pipeline 文件名: 该文件引用的模板图相对路径集合}。"""
    out: dict[str, set[str]] = {}
    for p in sorted(pipeline_dir.glob("*.json")):
        data = read_json(p)
        if not isinstance(data, dict):
            continue
        refs: set[str] = set()
        for node in data.values():
            if not isinstance(node, dict):
                continue
            for key in ("template", "templates"):
                val = node.get(key)
                if isinstance(val, str):
                    refs.add(val.replace("\\", "/"))
                elif isinstance(val, list):
                    refs.update(str(v).replace("\\", "/") for v in val)
        out[p.name] = refs
    return out


def coverage_report(rino_pipeline: Path, rino_images: dict, mine_images: dict) -> None:
    """按 pipeline 文件统计它引用的模板图在 MaaPCR 里的命中率。"""
    mine_hashes = {v[1] for v in mine_images.values()}
    rino_base = rino_pipeline.parent / ".." / "image"
    rows = []
    for name, refs in referenced_images(rino_pipeline).items():
        hit = 0
        total = 0
        miss: list[str] = []
        for ref in sorted(refs):
            key = ref if not ref.lower().endswith(".png") else ref
            info = rino_images.get(key)
            if info is None:
                continue
            total += 1
            if info[1] in mine_hashes:
                hit += 1
            else:
                miss.append(key)
        if total:
            rows.append((name, hit, total, miss))
    print("每个 Rino pipeline 文件的模板图覆盖情况（按内容 hash 判定）:")
    for name, hit, total, miss in sorted(rows, key=lambda r: r[1] / r[2]):
        pct = hit / total * 100
        flag = "OK  " if pct >= 80 else ("PART" if pct >= 40 else "MISS")
        print(f"  [{flag}] {name:<36} {hit:>3}/{total:<3} ({pct:5.1f}%)")
        if miss:
            print(f"          missing: {', '.join(sorted(miss)[:12])}"
                  + (" ..." if len(miss) > 12 else ""))
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE, help="Rino 本地目录")
    parser.add_argument("--only", choices=["nodes", "images", "tasks", "coverage"], help="只比对某一类")
    parser.add_argument("--all-nodes", action="store_true", help="打印两边全部节点列表")
    args = parser.parse_args()

    source = args.source.resolve()
    if not source.exists():
        raise SystemExit(f"Rino source not found: {source}")

    rino_pipeline, rino_image, rino_interface = resolve_rino_dirs(source)
    print(f"Rino source    : {source}")
    print(f"  pipeline dir : {rino_pipeline}")
    print(f"  image dir    : {rino_image}")
    print(f"  interface    : {rino_interface}")
    print(f"MaaPCR pipeline: {[str(d.relative_to(ROOT)) for d in MAAPCR_PIPELINE_DIRS]}")
    print()

    rino_nodes = load_nodes([rino_pipeline])
    mine_nodes = load_nodes(MAAPCR_PIPELINE_DIRS)
    print(f"nodes: Rino={len(rino_nodes)}  MaaPCR={len(mine_nodes)}")

    if args.only in (None, "nodes"):
        res = diff_nodes(rino_nodes, mine_nodes)
        print(f"  [missing] MaaPCR 未覆盖的 Rino 节点: {len(res['missing'])}")
        for n in res["missing"]:
            print(f"    - {n}   ({rino_nodes[n][0]})")
        print(f"  [changed] 同名但定义不同: {len(res['changed'])}")
        for n in res["changed"]:
            print(f"    - {n}   (rino={rino_nodes[n][0]} / maapcr={mine_nodes[n][0]})")
        print(f"  [extra] MaaPCR 独有节点: {len(res['extra'])}")
        if args.all_nodes:
            for n in res["extra"]:
                print(f"    + {n}   ({mine_nodes[n][0]})")
        print()

    if args.only == "coverage":
        coverage_report(rino_pipeline, collect_images(rino_image), collect_images(MAAPCR_IMAGE_DIR))
        return

    if args.only in (None, "images"):
        ri = collect_images(rino_image)
        mi = collect_images(MAAPCR_IMAGE_DIR)
        print(f"images: Rino={len(ri)}  MaaPCR={len(mi)}")
        res = diff_images(ri, mi)
        print(f"  [missing_path] 路径缺失: {len(res['missing_path'])}")
        for n in res["missing_path"]:
            print(f"    - {n}")
        print(f"  [missing_content] 内容未包含（改名/新增）: {len(res['missing_content'])}")
        for h in res["missing_content"]:
            print(f"    - rino: {rino_by_hash_name(ri, h)}")
        print()

    if args.only in (None, "tasks") and rino_interface.exists():
        data = read_json(rino_interface)
        tasks = data.get("task") or []
        print(f"rino interface tasks: {len(tasks)}")
        for t in tasks:
            if isinstance(t, dict):
                opts = ",".join(t.get("option") or []) or "-"
                print(f"  {t.get('name', ''):<28} entry={t.get('entry', '')}  option={opts}")


def rino_by_hash_name(ri: dict, h: str) -> str:
    for name, (_p, hh) in ri.items():
        if hh == h:
            return name
    return h[:12]


if __name__ == "__main__":
    main()
