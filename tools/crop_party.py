#!/usr/bin/env python3
"""从战斗 / 编队界面截图中裁出上场角色的头像，用于战斗轴的编队校验。

背景
----
战斗轴是按特定角色写的（"1:20 点 3 号技能"）。PCR 的站位由角色属性自动决定，
所以只要**角色对**站位就是对的；但如果编队里的角色变了，整条轴就错了，而且
**不会报错，只会静默做错事**。所以回放前要校验角色是否在场。

校验需要角色头像模板。这些模板不能复用碎片商店的角色图标（尺寸、边框、角标
都不同），必须从**战斗前的编队界面**自己裁。本脚本负责这件事。

流程
----
1. 把队伍配好，停在战斗前的编队确认界面（能看到上场角色）
2. 跑本脚本，它会截图并按 ROI 均分成 5 格供裁剪
3. 人工确认裁出来的图对不对，给需要校验的角色命名
4. 输出到 assets/resource/image/party/<名字>.png
5. 把生成的 party 配置块粘进轴文件

只需要给**关键角色**命名（决定轴能否成立的那几个），不必凑满五个。

用法
----
    # 截图并裁剪（交互式命名）
    python tools/crop_party.py --roi 250,520,700,120

    # 用已有截图
    python tools/crop_party.py --image shot.png --roi 250,520,700,120

    # 直接给名字，跳过交互
    python tools/crop_party.py --roi 250,520,700,120 \\
        --names 优衣,可可萝,拉比林斯,凯露,佩可莉姆

    # 只预览不写文件（先标定 ROI 时用）
    python tools/crop_party.py --roi 250,520,700,120 --preview

标定 ROI
--------
``--roi x,y,w,h`` 是五个头像所在的**整行**区域，脚本会均分成 5 格。
先用 ``--preview`` 反复调，直到每格正好框住一个头像。也可以用
MaaFramework 的 ImageCropper 或 Maa Pipeline Support 插件量。
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

DEFAULT_OUT_DIR = Path("assets/resource/image/party")

# 战斗前编队界面五个上场角色的行区域（1280x720 基准）。
# 这只是起点，实测几乎一定要调。
DEFAULT_ROI = (250, 520, 700, 120)


def adb_screencap(serial: str | None) -> bytes:
    cmd = ["adb"]
    if serial:
        cmd += ["-s", serial]
    cmd += ["exec-out", "screencap", "-p"]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"adb screencap failed: {exc}")
    if not result.stdout:
        raise SystemExit("adb screencap returned no data; 确认设备已连接")
    return result.stdout


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--image", type=Path, help="已有截图；省略时用 adb 现场截图")
    parser.add_argument("--serial", help="adb 设备序列号")
    parser.add_argument(
        "--roi",
        default=",".join(str(v) for v in DEFAULT_ROI),
        help="五个头像所在整行区域 x,y,w,h（base 基准），会均分成 5 格",
    )
    parser.add_argument("--base", default="1280x720", help="ROI 的基准分辨率")
    parser.add_argument("--names", help="五个角色名，逗号分隔。省略则交互输入")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="头像输出目录")
    parser.add_argument("--preview", action="store_true", help="只保存预览图，不写模板")
    parser.add_argument(
        "--pad",
        type=int,
        default=0,
        help="每格向内收缩的像素，用于避开相邻头像的边框（默认 0）",
    )
    args = parser.parse_args()

    try:
        from PIL import Image, ImageDraw  # type: ignore
    except ImportError:
        raise SystemExit("需要 Pillow：pip install pillow")

    try:
        roi = tuple(int(v) for v in args.roi.split(","))
        if len(roi) != 4:
            raise ValueError
    except ValueError:
        raise SystemExit(f"invalid --roi: {args.roi}")

    try:
        base_w, base_h = (int(v) for v in args.base.lower().split("x"))
    except ValueError:
        raise SystemExit(f"invalid --base: {args.base}")

    # ---- 取图 ----
    if args.image:
        if not args.image.exists():
            raise SystemExit(f"image not found: {args.image}")
        img = Image.open(args.image)
    else:
        import io

        img = Image.open(io.BytesIO(adb_screencap(args.serial)))

    print(f"Screenshot: {img.width}x{img.height}", file=sys.stderr)

    # ROI 是 base 基准，换算到实际截图尺寸
    sx = img.width / base_w
    sy = img.height / base_h
    rx, ry, rw, rh = roi
    if abs(sx - 1.0) > 1e-6 or abs(sy - 1.0) > 1e-6:
        print(f"Scaling ROI by {sx:.3f}x{sy:.3f}", file=sys.stderr)

    cell_w = rw / 5
    boxes = []
    for i in range(5):
        left = rx + cell_w * i + args.pad
        right = rx + cell_w * (i + 1) - args.pad
        boxes.append(
            (
                int(left * sx),
                int((ry + args.pad) * sy),
                int(right * sx),
                int((ry + rh - args.pad) * sy),
            )
        )

    # ---- 预览图 ----
    preview = img.convert("RGB").copy()
    draw = ImageDraw.Draw(preview)
    for i, box in enumerate(boxes):
        draw.rectangle(box, outline=(255, 0, 0), width=3)
        draw.text((box[0] + 5, box[1] + 5), str(i + 1), fill=(255, 255, 0))

    args.out_dir.mkdir(parents=True, exist_ok=True)
    preview_path = args.out_dir / "_preview.png"
    preview.save(preview_path)
    print(f"Preview with crop boxes: {preview_path}", file=sys.stderr)

    if args.preview:
        print(
            "看一下预览图，五个红框是否各自正好框住一个头像。"
            "不对就调 --roi / --pad 再跑一次。",
            file=sys.stderr,
        )
        return

    # ---- 命名 ----
    if args.names:
        names = [n.strip() for n in args.names.split(",")]
        if len(names) != 5:
            raise SystemExit(f"--names 需要正好 5 个名字，收到 {len(names)} 个")
    else:
        print(
            f"\n先打开预览图确认框选正确：{preview_path}\n"
            "然后为需要校验的角色命名（直接回车跳过该格）：",
            file=sys.stderr,
        )
        names = []
        for i in range(5):
            try:
                name = input(f"  第 {i + 1} 格 角色名: ").strip()
            except EOFError:
                name = ""
            names.append(name)

    # ---- 裁剪 ----
    members = []
    for i, (box, name) in enumerate(zip(boxes, names), start=1):
        if not name:
            print(f"第 {i} 格: 跳过", file=sys.stderr)
            continue
        crop = img.crop(box)
        path = args.out_dir / f"{name}.png"
        crop.save(path)
        rel = f"party/{name}.png"
        print(f"第 {i} 格: {path}  ({crop.width}x{crop.height})", file=sys.stderr)
        members.append({"template": rel, "name": name})

    if not members:
        print("没有裁出任何头像。", file=sys.stderr)
        return

    # ---- 输出可直接粘贴的 party 配置 ----
    party = {
        "roi": list(roi),
        "threshold": 0.75,
        "members": members,
        "try_presets": [],
        "abort_on_mismatch": True,
    }
    print("\n把下面这段粘进轴文件的顶层（与 steps 同级）：\n")
    print('    "party": ' + json.dumps(party, ensure_ascii=False, indent=4).replace("\n", "\n    "))
    print(
        "\n提示：\n"
        "  - try_presets 填上你存队的预设槽位（如 [1,2]），站位不对时会自动切换尝试\n"
        "  - 阈值 0.75 是起点，误判就调高、漏判就调低\n"
        "  - 先跑 BattleReplayDryRun 确认每格 ROI 算出来的位置合理",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
