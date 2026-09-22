#!/usr/bin/env python3
"""录制 PCR 战斗手操，输出 MaaPCR 战斗轴文件（config/battle/*.json，v2 格式）。

原理
----
三路数据采集后合并：

1. **入场状态**（录制开始前一次）：读右侧两个圆形开关的底色（蓝=启用/
   白=停用）和每个角色头顶有无「立即发动」气泡。这是轴成立的前提条件——
   回放时状态不一致，同样的点击含义就变了。
2. **触摸事件**：``adb shell getevent -lt`` 解析出「按下 → 抬起」配对；
3. **游戏倒计时**：定期 ``adb exec-out screencap`` 截图，OCR 倒计时区域，
   建立「墙钟时间 → 游戏剩余秒数」的映射。

合并后每个触摸都能标注它发生在游戏倒计时的哪一秒，输出成 v2 轴的
``{"at": "1:20", ...}``。同一秒内的多次点击按顺序排列，第一个带 ``at``，
后续用 ``after`` 表达先后。

关于立即发动
------------
这是**逐角色**设置：每个角色头顶的气泡表示该角色已启用，右侧全局按钮是
五个角色的**与**（只要有一个没启用就显示 off）。录制时：

- 五个角色状态**一致** → 写成 ``instant_ub.global``，回放时一次点击搞定
- 状态**混合** → 写成 ``instant_ub.per_unit`` 逐角色校验

必须逐角色校验的原因：只看全局按钮发现不了「某一个角色被翻转」，而那正好
会让轴对该角色的点击打空或误触发。

**为什么要以游戏倒计时为基准**：不同设备/模拟器的墙钟精度不可靠，模拟器
卡顿时游戏也跟着慢。绑定游戏计时器能自动保持同步，墙钟会跑飞。

OCR 依赖
--------
计时器识别需要一个 OCR 后端，按可用性依次尝试：

- ``pytesseract`` + Tesseract（``pip install pytesseract``，另需装 Tesseract）
- ``--no-ocr`` 模式：不采集倒计时，只录墙钟相对时间，输出全 ``after`` 的轴，
  之后手工把关键步骤改成 ``at``

用法
----
    # 完整录制（触摸 + 倒计时），Ctrl-C 结束
    python tools/record_battle.py --out config/battle/my_axis.json --name "露娜塔EX3"

    # 不做 OCR，只录相对时序（之后手工标注 at）
    python tools/record_battle.py --no-ocr --out config/battle/my_axis.json

    # 不采集入场状态（回放时就不会校验开关）
    python tools/record_battle.py --no-state --out config/battle/my_axis.json

    # 先抓事件日志再离线转换
    adb shell getevent -lt > raw.txt
    python tools/record_battle.py --from-log raw.txt --source-resolution 1280x720 --no-ocr

    # 只打印不写文件
    python tools/record_battle.py --dry-run
"""

from __future__ import annotations

import argparse
import json
import re
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

# [   12345.678901] /dev/input/event4: EV_ABS ABS_MT_POSITION_X 000004d2
EVENT_RE = re.compile(
    r"^\[\s*(?P<ts>\d+\.\d+)\]\s+(?P<dev>\S+):\s+(?P<type>\S+)\s+(?P<code>\S+)\s+(?P<value>\S+)\s*$"
)

TRACKING_ID_UP = "ffffffff"

# 战斗倒计时的默认 OCR 区域（1280x720 基准）
DEFAULT_TIMER_ROI = (1050, 10, 90, 40)

# 五个角色技能框在 1280x720 下的中心坐标
DEFAULT_UNITS = {
    "1": [320, 571],
    "2": [481, 571],
    "3": [640, 571],
    "4": [801, 571],
    "5": [960, 571],
}

# 右侧两个圆形开关（蓝底=启用，白底=停用）
DEFAULT_AUTO_ROI = (1183, 532, 70, 70)
DEFAULT_INSTANT_ROI = (1183, 430, 70, 70)

# 「立即发动」气泡相对角色点击位置的偏移与尺寸
DEFAULT_BUBBLE_OFFSET = (-10, -120, 90, 60)

# 启用状态的蓝底 HSV 区间（OpenCV H 为 0-179）
BLUE_LOWER = [95, 90, 90]
BLUE_UPPER = [130, 255, 255]

AUTO_LABELS = ["自动", "自動", "AUTO"]
INSTANT_LABELS = ["立即发动", "立即發動"]


@dataclass
class RawTouch:
    """一次完整的触摸（按下 → 抬起）。时间戳是 getevent 的单调时钟。"""

    t_down: float
    x: int
    y: int
    t_up: float | None = None
    moves: list[tuple[int, int]] = field(default_factory=list)

    @property
    def duration_ms(self) -> int:
        if self.t_up is None:
            return 0
        return int((self.t_up - self.t_down) * 1000)


@dataclass
class TimerSample:
    """某个墙钟时刻读到的游戏剩余秒数。"""

    wall: float
    seconds: int


def parse_hex(value: str) -> int:
    try:
        return int(value, 16)
    except ValueError:
        return 0


def adb_cmd(serial: str | None, *args: str) -> list[str]:
    cmd = ["adb"]
    if serial:
        cmd += ["-s", serial]
    return cmd + list(args)


# ---------------------------------------------------------------------------
# 触摸事件解析
# ---------------------------------------------------------------------------
def parse_event_stream(lines) -> list[RawTouch]:
    touches: list[RawTouch] = []
    current: RawTouch | None = None
    pending_x: int | None = None
    pending_y: int | None = None
    last_ts = 0.0

    for raw_line in lines:
        m = EVENT_RE.match(raw_line.rstrip("\n"))
        if not m:
            continue

        ts = float(m.group("ts"))
        code = m.group("code")
        value = m.group("value")
        last_ts = ts

        if code == "ABS_MT_TRACKING_ID":
            if value == TRACKING_ID_UP:
                if current is not None:
                    current.t_up = ts
                    touches.append(current)
                    current = None
                pending_x = pending_y = None
            else:
                current = None
                pending_x = pending_y = None
        elif code == "ABS_MT_POSITION_X":
            pending_x = parse_hex(value)
        elif code == "ABS_MT_POSITION_Y":
            pending_y = parse_hex(value)
        elif code == "SYN_REPORT":
            if pending_x is not None and pending_y is not None:
                if current is None:
                    current = RawTouch(t_down=ts, x=pending_x, y=pending_y)
                else:
                    current.moves.append((pending_x, pending_y))
                pending_x = pending_y = None

    if current is not None:
        current.t_up = last_ts
        touches.append(current)

    return touches


# ---------------------------------------------------------------------------
# 设备信息
# ---------------------------------------------------------------------------
def get_device_resolution(serial: str | None) -> tuple[int, int] | None:
    try:
        out = subprocess.run(
            adb_cmd(serial, "shell", "wm", "size"), capture_output=True, text=True, timeout=10
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"warning: cannot query device resolution: {exc}", file=sys.stderr)
        return None
    m = re.search(r"(\d+)x(\d+)", out)
    return (int(m.group(1)), int(m.group(2))) if m else None


def get_touch_range(serial: str | None) -> tuple[int, int] | None:
    """从 getevent -p 读触摸设备的 ABS_MT_POSITION 最大值。

    部分设备触摸坐标空间与屏幕分辨率不一致（例如 32767），必须用它换算。
    """
    try:
        out = subprocess.run(
            adb_cmd(serial, "shell", "getevent", "-p"), capture_output=True, text=True, timeout=15
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None

    max_x = max_y = None
    for line in out.splitlines():
        if "ABS_MT_POSITION_X" in line or "0035" in line:
            if m := re.search(r"max\s+(\d+)", line):
                max_x = int(m.group(1))
        elif "ABS_MT_POSITION_Y" in line or "0036" in line:
            if m := re.search(r"max\s+(\d+)", line):
                max_y = int(m.group(1))
    return (max_x, max_y) if max_x and max_y else None


# ---------------------------------------------------------------------------
# 倒计时采样
# ---------------------------------------------------------------------------
def make_ocr_reader():
    """返回 (image_bytes, roi) -> seconds|None 的读数函数，不可用时返回 None。"""
    try:
        import io

        import pytesseract  # type: ignore
        from PIL import Image  # type: ignore
    except ImportError:
        return None

    def read(png_bytes: bytes, roi: tuple[int, int, int, int], base: tuple[int, int]) -> int | None:
        try:
            img = Image.open(io.BytesIO(png_bytes))
        except Exception:
            return None

        # roi 是 base 基准，换算到实际截图尺寸
        sx = img.width / base[0]
        sy = img.height / base[1]
        x, y, w, h = roi
        box = (int(x * sx), int(y * sy), int((x + w) * sx), int((y + h) * sy))
        try:
            crop = img.crop(box).convert("L")
        except Exception:
            return None

        text = pytesseract.image_to_string(
            crop, config="--psm 7 -c tessedit_char_whitelist=0123456789:."
        )
        return parse_clock_text(text)

    return read


def parse_clock_text(text: str) -> int | None:
    """把 OCR 文本解析成剩余秒数。容忍分隔符被识别成 . ; , 等。"""
    cleaned = "".join(
        c if c.isdigit() else ":" for c in text.strip() if c.isdigit() or c in ":.;,'"
    )
    cleaned = re.sub(r":+", ":", cleaned).strip(":")
    if not cleaned:
        return None
    if ":" in cleaned:
        parts = cleaned.split(":")
        if len(parts) != 2 or not all(parts):
            return None
        try:
            minutes, seconds = int(parts[0]), int(parts[1])
        except ValueError:
            return None
        if not (0 <= seconds <= 59) or minutes < 0:
            return None
        return minutes * 60 + seconds
    try:
        value = int(cleaned)
    except ValueError:
        return None

    # 没有分隔符说明 OCR 漏了冒号。按位置解读：'130' 是 1:30，不是 130 秒。
    # 当成裸秒数会把 1:30 读成 2:10，录出来的 at 全部偏移。
    if len(cleaned) in (3, 4):
        minutes, seconds = int(cleaned[:-2]), int(cleaned[-2:])
        if 0 <= minutes <= 9 and 0 <= seconds <= 59:
            return minutes * 60 + seconds
        return None
    if len(cleaned) <= 2:
        # 不足一分钟时游戏只显示秒数
        return value if 0 <= value <= 59 else None
    return None


def sample_entry_state(
    serial: str | None,
    base: tuple[int, int],
    auto_roi: tuple[int, int, int, int],
    instant_roi: tuple[int, int, int, int],
    bubble_offset: tuple[int, int, int, int],
    units: dict[str, list[int]],
) -> dict | None:
    """截一张图，读出入场状态：两个开关是否为蓝底，以及每个角色有无气泡。

    录制时的入场状态是轴的一部分：回放时状态不一致，同样的点击含义就变了。
    读不出来时返回 None，让调用方降级成「不写 state」。
    """
    try:
        from PIL import Image  # type: ignore
    except ImportError:
        return None

    import io

    try:
        png = subprocess.run(
            adb_cmd(serial, "exec-out", "screencap", "-p"), capture_output=True, timeout=15
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    if not png:
        return None

    try:
        img = Image.open(io.BytesIO(png)).convert("RGB")
    except Exception:
        return None

    sx = img.width / base[0]
    sy = img.height / base[1]

    def is_blue(roi: tuple[int, int, int, int]) -> bool | None:
        """按 HSV 区间判断该区域是否为蓝底。"""
        x, y, w, h = roi
        box = (int(x * sx), int(y * sy), int((x + w) * sx), int((y + h) * sy))
        if box[2] <= box[0] or box[3] <= box[1]:
            return None
        try:
            crop = img.crop(box).convert("HSV")
        except Exception:
            return None
        pixels = list(crop.getdata())
        if not pixels:
            return None
        # PIL 的 H 是 0-255，换算到 OpenCV 的 0-179 以复用同一组阈值
        hits = sum(
            1
            for hh, ss, vv in pixels
            if BLUE_LOWER[0] <= hh * 179 / 255 <= BLUE_UPPER[0]
            and BLUE_LOWER[1] <= ss <= BLUE_UPPER[1]
            and BLUE_LOWER[2] <= vv <= BLUE_UPPER[2]
        )
        return hits >= max(1, len(pixels) // 10)

    auto_on = is_blue(auto_roi)
    instant_on = is_blue(instant_roi)
    if auto_on is None or instant_on is None:
        return None

    # 逐角色气泡：气泡有底色，用「该区域是否明显非背景」近似判断
    bdx, bdy, bw, bh = bubble_offset
    per_unit: dict[str, str] = {}
    for alias, (ux, uy) in units.items():
        state = is_blue((ux + bdx, uy + bdy, bw, bh))
        if state is None:
            per_unit = {}
            break
        per_unit[alias] = "on" if state else "off"

    return {
        "auto_on": auto_on,
        "instant_global_on": instant_on,
        "per_unit": per_unit,
    }


class TimerSampler(threading.Thread):
    """后台线程：定期截图并 OCR 倒计时。"""

    def __init__(
        self,
        serial: str | None,
        roi: tuple[int, int, int, int],
        base: tuple[int, int],
        interval: float,
        reader,
    ):
        super().__init__(daemon=True)
        self.serial = serial
        self.roi = roi
        self.base = base
        self.interval = interval
        self.reader = reader
        self.samples: list[TimerSample] = []
        self._stop = threading.Event()
        self.failures = 0

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            try:
                png = subprocess.run(
                    adb_cmd(self.serial, "exec-out", "screencap", "-p"),
                    capture_output=True,
                    timeout=10,
                ).stdout
            except (OSError, subprocess.SubprocessError):
                self.failures += 1
                png = b""

            if png:
                seconds = self.reader(png, self.roi, self.base)
                if seconds is not None:
                    self.samples.append(TimerSample(wall=time.monotonic(), seconds=seconds))
                else:
                    self.failures += 1

            elapsed = time.monotonic() - started
            self._stop.wait(max(0.0, self.interval - elapsed))


# ---------------------------------------------------------------------------
# 录制
# ---------------------------------------------------------------------------
def record_live(serial: str | None, sampler: TimerSampler | None) -> tuple[list[str], float]:
    """实时录制。返回 (事件行, getevent 时钟与墙钟的偏移)。"""
    print("Recording... 在模拟器里操作，完成后按 Ctrl-C 结束。", file=sys.stderr)

    proc = subprocess.Popen(
        adb_cmd(serial, "shell", "getevent", "-lt"),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )

    if sampler:
        sampler.start()

    lines: list[str] = []
    first_event_wall: float | None = None
    first_event_ts: float | None = None

    def stop(_signum, _frame):
        proc.terminate()

    old_handler = signal.signal(signal.SIGINT, stop)
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            lines.append(line)
            if first_event_ts is None:
                if m := EVENT_RE.match(line.rstrip("\n")):
                    first_event_ts = float(m.group("ts"))
                    first_event_wall = time.monotonic()
    except KeyboardInterrupt:
        pass
    finally:
        signal.signal(signal.SIGINT, old_handler)
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        if sampler:
            sampler.stop()
            sampler.join(timeout=5)

    # getevent 时钟是设备启动以来的秒数，需要和本机墙钟对齐才能跟 OCR 采样比对
    offset = 0.0
    if first_event_ts is not None and first_event_wall is not None:
        offset = first_event_wall - first_event_ts

    print(f"Captured {len(lines)} event lines.", file=sys.stderr)
    if sampler:
        print(
            f"Timer samples: {len(sampler.samples)} (failures: {sampler.failures})",
            file=sys.stderr,
        )
    return lines, offset


# ---------------------------------------------------------------------------
# 合并成轴
# ---------------------------------------------------------------------------
def countdown_at(samples: list[TimerSample], wall: float) -> int | None:
    """线性插值：估算某个墙钟时刻的游戏剩余秒数。"""
    if not samples:
        return None
    if wall <= samples[0].wall:
        return samples[0].seconds
    if wall >= samples[-1].wall:
        # 末尾外推：倒计时匀速递减
        last = samples[-1]
        return max(0, int(round(last.seconds - (wall - last.wall))))

    for prev, nxt in zip(samples, samples[1:]):
        if prev.wall <= wall <= nxt.wall:
            span = nxt.wall - prev.wall
            if span <= 0:
                return prev.seconds
            ratio = (wall - prev.wall) / span
            return int(round(prev.seconds + (nxt.seconds - prev.seconds) * ratio))
    return samples[-1].seconds


def format_clock(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def nearest_unit(x: int, y: int, units: dict[str, list[int]], tolerance: int = 45) -> str | None:
    """点击落在某个技能框附近时返回它的别名，便于生成可读的 unit 字段。"""
    best_alias = None
    best_dist = tolerance + 1
    for alias, (ux, uy) in units.items():
        dist = max(abs(x - ux), abs(y - uy))
        if dist < best_dist:
            best_dist = dist
            best_alias = alias
    return best_alias if best_dist <= tolerance else None


def touches_to_steps(
    touches: list[RawTouch],
    samples: list[TimerSample],
    *,
    clock_offset: float,
    src_w: int,
    src_h: int,
    base_w: int,
    base_h: int,
    units: dict[str, list[int]],
    hold_threshold_ms: int,
    swipe_threshold_px: int,
) -> list[dict]:
    if not touches:
        return []

    scale_x = base_w / src_w if src_w else 1.0
    scale_y = base_h / src_h if src_h else 1.0

    steps: list[dict] = []
    last_wall: float | None = None
    last_countdown: int | None = None

    for touch in touches:
        wall = touch.t_down + clock_offset
        x = round(touch.x * scale_x)
        y = round(touch.y * scale_y)

        step: dict = {}
        countdown = countdown_at(samples, wall) if samples else None

        if countdown is not None and countdown != last_countdown:
            # 进入新的一秒：用 at 锚定
            step["at"] = format_clock(countdown)
            last_countdown = countdown
        elif last_wall is not None:
            # 同一秒内的后续操作：用相对墙钟延时表达先后顺序
            delta = int((wall - last_wall) * 1000)
            if delta > 0:
                step["after"] = delta
        elif countdown is not None:
            step["at"] = format_clock(countdown)
            last_countdown = countdown

        if alias := nearest_unit(x, y, units):
            step["unit"] = alias
        else:
            step["target"] = [x, y]

        if touch.moves:
            end_x, end_y = touch.moves[-1]
            dist = abs(end_x - touch.x) + abs(end_y - touch.y)
            if dist * max(scale_x, scale_y) >= swipe_threshold_px:
                step.pop("unit", None)
                step["target"] = [x, y]
                step["swipe_to"] = [round(end_x * scale_x), round(end_y * scale_y)]
                step["hold"] = max(50, touch.duration_ms)
                steps.append(step)
                last_wall = wall
                continue

        if touch.duration_ms >= hold_threshold_ms:
            step["hold"] = touch.duration_ms

        steps.append(step)
        last_wall = wall

    return steps


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    src = parser.add_mutually_exclusive_group()
    src.add_argument("--from-log", type=Path, help="从已抓好的 getevent -lt 输出文件解析")
    src.add_argument("--serial", help="adb 设备序列号，例如 127.0.0.1:16384")

    parser.add_argument("--out", type=Path, help="输出轴文件路径")
    parser.add_argument("--name", default="", help="轴名称")
    parser.add_argument("--author", default="", help="作者 / 来源")
    parser.add_argument("--server", default="CN", choices=["CN", "TW", "JP"])
    parser.add_argument("--base", default="1280x720", help="轴的基准分辨率，默认 1280x720")
    parser.add_argument(
        "--source-resolution", help="录制源坐标空间 WxH；实时模式自动查询，--from-log 必填"
    )
    parser.add_argument(
        "--timer-roi",
        default=",".join(str(v) for v in DEFAULT_TIMER_ROI),
        help="倒计时 OCR 区域 x,y,w,h（base 基准）",
    )
    parser.add_argument(
        "--timer-interval", type=float, default=0.5, help="倒计时采样间隔（秒），默认 0.5"
    )
    parser.add_argument("--no-ocr", action="store_true", help="不采集倒计时，只录相对时序")
    parser.add_argument(
        "--no-state",
        action="store_true",
        help="不采集入场状态（自动 / 立即发动）。默认会采集并写入 state 块",
    )
    parser.add_argument(
        "--auto-roi",
        default=",".join(str(v) for v in DEFAULT_AUTO_ROI),
        help="自动开关区域 x,y,w,h（base 基准）",
    )
    parser.add_argument(
        "--instant-roi",
        default=",".join(str(v) for v in DEFAULT_INSTANT_ROI),
        help="立即发动开关区域 x,y,w,h（base 基准）",
    )
    parser.add_argument(
        "--bubble-offset",
        default=",".join(str(v) for v in DEFAULT_BUBBLE_OFFSET),
        help="立即发动气泡相对角色点击位置的偏移 dx,dy,w,h",
    )
    parser.add_argument("--hold-threshold", type=int, default=250, help="超过多少毫秒算长按")
    parser.add_argument("--swipe-threshold", type=int, default=40, help="移动多少像素算滑动")
    parser.add_argument("--dry-run", action="store_true", help="只打印结果，不写文件")
    args = parser.parse_args()

    def parse_wh(text: str) -> tuple[int, int]:
        m = re.fullmatch(r"(\d+)x(\d+)", text.strip())
        if not m:
            raise SystemExit(f"invalid resolution: {text}")
        return int(m.group(1)), int(m.group(2))

    base_w, base_h = parse_wh(args.base)

    def parse_quad(text: str, what: str) -> tuple[int, int, int, int]:
        try:
            quad = tuple(int(v) for v in text.split(","))
            if len(quad) != 4:
                raise ValueError
        except ValueError:
            raise SystemExit(f"invalid {what}: {text}")
        return quad  # type: ignore[return-value]

    timer_roi = parse_quad(args.timer_roi, "--timer-roi")
    auto_roi = parse_quad(args.auto_roi, "--auto-roi")
    instant_roi = parse_quad(args.instant_roi, "--instant-roi")
    bubble_offset = parse_quad(args.bubble_offset, "--bubble-offset")

    # ---- 采集 ----
    samples: list[TimerSample] = []
    clock_offset = 0.0
    entry_state: dict | None = None

    if args.from_log:
        if not args.from_log.exists():
            raise SystemExit(f"log not found: {args.from_log}")
        lines = args.from_log.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
        if not args.source_resolution:
            raise SystemExit("--from-log 模式必须提供 --source-resolution WxH")
        if not args.no_ocr:
            print(
                "note: --from-log 无法回溯采集倒计时，自动按 --no-ocr 处理",
                file=sys.stderr,
            )
    else:
        sampler = None
        if not args.no_ocr:
            reader = make_ocr_reader()
            if reader is None:
                print(
                    "warning: 找不到 pytesseract/Pillow，无法采集倒计时。"
                    "改用相对时序录制（等价 --no-ocr）；"
                    "装好依赖后重录可获得 at 锚点。",
                    file=sys.stderr,
                )
            else:
                sampler = TimerSampler(
                    args.serial, timer_roi, (base_w, base_h), args.timer_interval, reader
                )
        # 入场状态要在开始操作【之前】读，那才是轴成立的前提条件
        if not args.no_state:
            entry_state = sample_entry_state(
                args.serial, (base_w, base_h), auto_roi, instant_roi, bubble_offset, DEFAULT_UNITS
            )
            if entry_state is None:
                print(
                    "warning: 无法读取入场状态（需要 Pillow，且 adb 截图可用）。"
                    "输出的轴不会包含 state 块，回放时不会校验开关状态。",
                    file=sys.stderr,
                )
            else:
                print(
                    f"Entry state: 自动={'on' if entry_state['auto_on'] else 'off'}  "
                    f"立即发动(全局)={'on' if entry_state['instant_global_on'] else 'off'}",
                    file=sys.stderr,
                )
                if entry_state["per_unit"]:
                    per = "  ".join(f"{k}={v}" for k, v in sorted(entry_state["per_unit"].items()))
                    print(f"  立即发动 per-unit: {per}", file=sys.stderr)

        lines, clock_offset = record_live(args.serial, sampler)
        if sampler:
            samples = sampler.samples

    # ---- 源坐标空间 ----
    if args.source_resolution:
        src_w, src_h = parse_wh(args.source_resolution)
    else:
        if touch_range := get_touch_range(args.serial):
            src_w, src_h = touch_range
            print(f"Touch coordinate space: {src_w}x{src_h}", file=sys.stderr)
        elif screen := get_device_resolution(args.serial):
            src_w, src_h = screen
            print(f"Device resolution: {src_w}x{src_h}", file=sys.stderr)
        else:
            raise SystemExit("无法确定源坐标空间，请用 --source-resolution 手动指定")

    # ---- 解析与合并 ----
    touches = parse_event_stream(lines)
    if not touches:
        raise SystemExit("没有解析到任何触摸事件；确认 getevent 可用，或检查日志格式")

    print(f"Parsed {len(touches)} touches.", file=sys.stderr)

    steps = touches_to_steps(
        touches,
        samples,
        clock_offset=clock_offset,
        src_w=src_w,
        src_h=src_h,
        base_w=base_w,
        base_h=base_h,
        units=DEFAULT_UNITS,
        hold_threshold_ms=args.hold_threshold,
        swipe_threshold_px=args.swipe_threshold,
    )

    axis = {
        "$schema": "./axis.schema.json",
        "name": args.name or "recorded axis",
        "author": args.author,
        "version": 2,
        "server": args.server,
        "resolution": [base_w, base_h],
        "timer_roi": list(timer_roi),
        "poll_interval": 200,
        "units": DEFAULT_UNITS,
    }

    # 录制时的入场状态就是轴的前提条件，回放时要校验一致
    if entry_state is not None:
        state: dict = {
            "auto": {
                "want": "on" if entry_state["auto_on"] else "off",
                "roi": list(auto_roi),
                "label": AUTO_LABELS,
                "on_lower": BLUE_LOWER,
                "on_upper": BLUE_UPPER,
                "on_count": 400,
            }
        }

        per_unit = entry_state["per_unit"]
        uniform = per_unit and len(set(per_unit.values())) == 1
        if per_unit and not uniform:
            # 混合状态：必须逐角色校验，只看全局按钮发现不了单个角色被翻转
            state["instant_ub"] = {
                "per_unit": per_unit,
                "bubble_offset": list(bubble_offset),
                "bubble_label": INSTANT_LABELS,
                "allow_unit_fix": False,
            }
        else:
            # 全体一致：一次点全局按钮即可搞定
            want = (
                next(iter(per_unit.values()))
                if uniform
                else ("on" if entry_state["instant_global_on"] else "off")
            )
            state["instant_ub"] = {
                "global": {
                    "want": want,
                    "roi": list(instant_roi),
                    "label": INSTANT_LABELS,
                    "on_lower": BLUE_LOWER,
                    "on_upper": BLUE_UPPER,
                    "on_count": 400,
                },
                "bubble_offset": list(bubble_offset),
                "bubble_label": INSTANT_LABELS,
                "allow_unit_fix": False,
            }
        axis["state"] = state

    axis["steps"] = steps

    text = json.dumps(axis, ensure_ascii=False, indent=4)

    if args.dry_run or not args.out:
        print(text)
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")
        print(f"Wrote {len(steps)} steps to {args.out}", file=sys.stderr)

    timed = sum(1 for s in steps if "at" in s)
    print(
        f"-- {len(steps)} steps, {timed} anchored to the game countdown --",
        file=sys.stderr,
    )
    if not samples:
        print(
            "提示：本次没有倒计时数据，所有步骤都是相对时序（after）。"
            "建议手工把关键步骤改成 at \"M:SS\"，回放会更稳。",
            file=sys.stderr,
        )
    if entry_state is None:
        print(
            "提示：本次没有采集入场状态，轴里不含 state 块。回放时【不会】校验",
            file=sys.stderr,
        )
        print(
            "      自动 / 立即发动 开关，状态与录制时不一致会让点击含义变化。",
            file=sys.stderr,
        )
    elif "per_unit" in axis.get("state", {}).get("instant_ub", {}):
        print(
            "注意：检测到立即发动是【混合状态】，已写成 per_unit 逐角色校验。",
            file=sys.stderr,
        )
        print(
            "      回放时若状态不符会直接中止——纠正需要点角色头像，而那会",
            file=sys.stderr,
        )
        print(
            "      顺带放掉已充能的 UB。确认可接受再设 allow_unit_fix: true。",
            file=sys.stderr,
        )
    print(
        "回放前请先跑 BattleReplayDryRun 校验，并确认 timer_roi / auto_roi /"
        " instant_roi / bubble_offset 都已按自己的截图标定。",
        file=sys.stderr,
    )


if __name__ == "__main__":
    main()
