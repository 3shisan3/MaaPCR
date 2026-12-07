#!/usr/bin/env python3
"""一次性自检：JSON 解析、模板图存在、next 引用、interface 任务入口与 option。"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
errs: list[str] = []
nodes: dict[str, str] = {}
files = list((ASSETS / "tasks").rglob("*.json")) + list((ASSETS / "resource" / "pipeline").rglob("*.json"))

for p in files:
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception as exc:  # noqa: BLE001
        errs.append(f"PARSE {p}: {exc}")
        continue
    if not isinstance(d, dict):
        continue
    for name, node in d.items():
        if isinstance(node, dict) and ("recognition" in node or "action" in node):
            if name in nodes:
                errs.append(f"DUP NODE {name}: {nodes[name]} / {p}")
            nodes[name] = str(p)
            t = node.get("template")
            tl = [t] if isinstance(t, str) else (t if isinstance(t, list) else [])
            for ref in tl:
                if not (ASSETS / "resource" / "image" / ref).exists():
                    errs.append(f"MISSING IMG {ref} (node {name})")
                elif ref.endswith(".png") and ".jz." not in ref and ".jp." not in ref:
                    jz_ref = ref[:-4] + ".jz.png"
                    if (ASSETS / "resource" / "image" / jz_ref).exists() and jz_ref not in tl:
                        errs.append(f"MISSING JZ REF {jz_ref} in {p.name}:{name}")
            for coord_key in ("target", "begin", "end"):
                cv = node.get(coord_key)
                if isinstance(cv, list) and len(cv) == 4 and all(isinstance(n, (int, float)) for n in cv):
                    if cv[2] == 0 and cv[3] == 0 and (cv[0] > 0 or cv[1] > 0):
                        errs.append(f"ZERO-SIZE {coord_key} {cv} in {p.name}:{name} (use [x, y, 1, 1] for MaaFramework v5)")

for p in files:
    try:
        d = json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:  # noqa: BLE001
        continue
    for name, node in d.items():
        if not (isinstance(node, dict) and ("recognition" in node or "action" in node)):
            continue
        for key in ("next", "on_error", "interrupt"):
            for ref in node.get(key) or []:
                target_ref = str(ref)
                while target_ref.startswith("[") and "]" in target_ref:
                    target_ref = target_ref.split("]", 1)[1]
                if target_ref not in nodes:
                    errs.append(f"DANGLING {p.name}: {name}.{key} -> {ref}")

iface = json.loads((ASSETS / "interface.json").read_text(encoding="utf-8-sig"))
all_tasks = list(iface.get("task", []))
all_options = dict(iface.get("option", {}))
for imp_rel in iface.get("import", []):
    imp_path = ASSETS / imp_rel
    if not imp_path.exists():
        errs.append(f"IFACE import missing: {imp_rel}")
        continue
    imp_data = json.loads(imp_path.read_text(encoding="utf-8-sig"))
    all_tasks.extend(imp_data.get("task", []))
    all_options.update(imp_data.get("option", {}))

seen_task_names: set[str] = set()
for task in all_tasks:
    tname = task.get("name", "")
    if tname in seen_task_names:
        errs.append(f"IFACE duplicate task: {tname}")
    seen_task_names.add(tname)
    if task.get("entry") not in nodes:
        errs.append(f"IFACE entry missing: {tname} -> {task.get('entry')}")
    for opt in task.get("option", []):
        if opt not in all_options:
            errs.append(f"IFACE option missing: {tname} -> {opt}")

ocr_dir = ASSETS / "resource" / "model" / "ocr"
for req_ocr in ("det.onnx", "rec.onnx", "keys.txt"):
    if not (ocr_dir / req_ocr).exists():
        errs.append(f"MISSING OCR MODEL: resource/model/ocr/{req_ocr}")

print(f"files={len(files)} nodes={len(nodes)} tasks={len(all_tasks)} errors={len(errs)}")
for e in errs[:60]:
    print(" ", e)
sys.exit(1 if errs else 0)
