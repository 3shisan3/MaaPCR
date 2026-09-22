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
                if not str(ref).startswith("[") and ref not in nodes:
                    errs.append(f"DANGLING {p.name}: {name}.{key} -> {ref}")

iface = json.loads((ASSETS / "interface.json").read_text(encoding="utf-8-sig"))
for task in iface.get("task", []):
    if task.get("entry") not in nodes:
        errs.append(f"IFACE entry missing: {task.get('name')} -> {task.get('entry')}")
    for opt in task.get("option", []):
        if opt not in iface.get("option", {}):
            errs.append(f"IFACE option missing: {opt}")

print(f"files={len(files)} nodes={len(nodes)} errors={len(errs)}")
for e in errs[:60]:
    print(" ", e)
sys.exit(1 if errs else 0)
