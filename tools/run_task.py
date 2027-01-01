#!/usr/bin/env python3
"""MaaPCR 命令行运行与真机调试工具（零第三方依赖，直接调用 MaaFramework C API）。

功能：
  1. 连接 MuMu / ADB 模拟器，加载 install/resource 与 cpp-agent.exe；
  2. 运行任意任务（支持 interface.json 任务名或 pipeline 入口节点名）；
  3. 实时打印节点识别命中 / 未命中 / 动作执行事件；
  4. 支持 --screencap 截屏、--ocr 当前画面 OCR、--probe 测试单节点识别分数。

用法示例：
  python tools/run_task.py --list
  python tools/run_task.py --screencap debug_screen.png
  python tools/run_task.py --ocr
  python tools/run_task.py --probe PCRHomeGuard
  python tools/run_task.py --task StartGame --timeout 180
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INSTALL = ROOT / "install"

MAA_STATUS_SUCCEEDED = 3000
MAA_STATUS_FAILED = 4000

MAA_GLOBAL_LOG_DIR = 1
MAA_GLOBAL_SAVE_DRAW = 2
MAA_GLOBAL_STDOUT_LEVEL = 4
MAA_GLOBAL_DEBUG_MODE = 6
MAA_GLOBAL_SAVE_ON_ERROR = 7

MAA_CTRL_SCREENSHOT_TARGET_LONG_SIDE = 1
MAA_CTRL_SCREENSHOT_TARGET_SHORT_SIDE = 2

# MaaAdbScreencapMethod_Default = All & ~RawByNetcat & ~MinicapDirect & ~MinicapStream
MAA_SCREENCAP_DEFAULT = (~0 & 0xFFFFFFFFFFFFFFFF) & ~((1 << 3) | (1 << 4) | (1 << 5))
# Enable all input methods (including EmulatorExtras for MuMu v5+ multi-display support)
MAA_INPUT_ALL = ~0 & 0xFFFFFFFFFFFFFFFF
MAA_INPUT_DEFAULT = (~0 & 0xFFFFFFFFFFFFFFFF) & ~(1 << 3)


class MaaRect(ctypes.Structure):
    _fields_ = [
        ("x", ctypes.c_int32),
        ("y", ctypes.c_int32),
        ("width", ctypes.c_int32),
        ("height", ctypes.c_int32),
    ]


EVENT_CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p)


def find_adb(explicit: str | None) -> str:
    if explicit and Path(explicit).exists():
        return str(Path(explicit).resolve())
    in_path = shutil.which("adb")
    if in_path:
        return in_path
    candidates = [
        Path(r"D:\App\Games\MuMuPlayer\nx_device\12.0\shell\adb.exe"),
        Path(r"D:\App\Games\MuMuPlayer\nx_device\15.0\shell\adb.exe"),
        Path(r"D:\App\Games\MuMuPlayer\nx_main\adb.exe"),
        Path(r"C:\Program Files\Netease\MuMuPlayer-12.0\shell\adb.exe"),
        Path(r"C:\Program Files\Netease\MuMu Player 12\shell\adb.exe"),
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    raise FileNotFoundError("未找到 adb.exe，请通过 --adb 指定路径")


def load_agent_exe(install_dir: Path) -> Path:
    root = install_dir.resolve()
    agents = json.loads((root / "interface.json").read_text(encoding="utf-8-sig")).get("agent")
    if not isinstance(agents, list) or len(agents) != 1 or not isinstance(agents[0], dict):
        raise ValueError("MaaPCR 要求 agent 数组仅包含一个对象")
    agent = agents[0]
    if agent.get("child_args", []) != [] or agent.keys() - {"child_exec", "child_args"}:
        raise ValueError("不支持额外的 agent 参数，child_args 必须为空数组或省略")
    child = agent.get("child_exec")
    if child not in ("agent/cpp-agent.exe", "maafw/cpp-agent.exe"):
        raise ValueError(f"不支持的 agent.child_exec: {child!r}")
    exe = root / child
    if exe.resolve() != exe:
        raise ValueError(f"agent.child_exec 指向非预期路径: {exe}")
    if not exe.is_file():
        raise FileNotFoundError(f"缺少 agent.child_exec 文件: {exe}")
    return exe


def load_interface_tasks(install_dir: Path) -> dict[str, dict]:
    iface_path = install_dir / "interface.json"
    data = json.loads(iface_path.read_text(encoding="utf-8-sig"))
    tasks: dict[str, dict] = {}

    def add_tasks(fragment: dict) -> None:
        for task in fragment.get("task", []):
            name = task["name"]
            if name in tasks:
                raise ValueError(f"任务名重复: {name}")
            tasks[name] = task

    add_tasks(data)
    for imp in data.get("import", []):
        p = install_dir / imp
        if not p.is_file():
            raise FileNotFoundError(f"缺少任务文件: {p}")
        sub = json.loads(p.read_text(encoding="utf-8-sig"))
        add_tasks(sub)
    return tasks


class MaaSession:
    def __init__(
        self,
        install_dir: Path,
        adb_path: str | None,
        address: str | None,
        log_dir: Path,
        config_json: str | None = None,
        verbose: bool = True,
    ):
        self.install_dir = install_dir = install_dir.resolve()
        self.maafw_dir = install_dir / "maafw"
        if not (self.maafw_dir / "MaaFramework.dll").is_file():
            self.maafw_dir = install_dir
        self.adb_path = adb_path
        self.address = address
        self.config_json = config_json
        self.log_dir = log_dir
        self.verbose = verbose

        self._dll_dir = os.add_dll_directory(str(self.maafw_dir)) if os.name == "nt" else None
        try:
            self.fw = ctypes.CDLL(str(self.maafw_dir / "MaaFramework.dll"))
            self.ac = ctypes.CDLL(str(self.maafw_dir / "MaaAgentClient.dll"))
            self.tk = ctypes.CDLL(str(self.maafw_dir / "MaaToolkit.dll"))
            self._bind_signatures()
        except Exception:
            if self._dll_dir:
                self._dll_dir.close()
            raise

        self.res = None
        self.ctrl = None
        self.tasker = None
        self.client = None
        self.agent_proc: subprocess.Popen | None = None
        self._sink_cb = None

    def _prepare_device(self, display_id: int | None = None) -> None:
        if not self.adb_path or not self.address or self.config_json is None:
            discovered = self._discover_device(self.address)
            if discovered:
                d_name, d_adb, d_addr, d_cfg = discovered
                self.adb_path = self.adb_path or d_adb
                self.address = self.address or d_addr
                if self.config_json is None:
                    self.config_json = d_cfg
                    try:
                        cfg = json.loads(d_cfg)
                    except (ValueError, TypeError):
                        cfg = None
                    extras = cfg.get("extras") if isinstance(cfg, dict) else None
                    mumu = extras.get("mumu") if isinstance(extras, dict) else None
                    if (
                        isinstance(mumu, dict)
                        and mumu.get("enable") is True
                        and "app_package" not in mumu
                    ):
                        mumu["app_package"] = "com.bilibili.priconne"
                        self.config_json = json.dumps(cfg)
                print(f"[MaaPCR] MaaToolkit 发现设备: {d_name} ({self.address})")
        if not self.adb_path:
            self.adb_path = find_adb(None)
        if not self.address:
            raise RuntimeError("未发现设备，请指定 --address")
        if self.config_json is None:
            self.config_json = "{}"
        if display_id is not None:
            try:
                cfg = json.loads(self.config_json)
            except (ValueError, TypeError):
                cfg = None
            extras = cfg.get("extras") if isinstance(cfg, dict) else None
            mumu = extras.get("mumu") if isinstance(extras, dict) else None
            if not (isinstance(mumu, dict) and mumu.get("enable") is True):
                raise ValueError("--display-id 需要匹配的 MuMu 设备配置")
            mumu["display_id"] = display_id
            self.config_json = json.dumps(cfg)
            print("警告：已透传 display_id，但 MaaFramework 5.12.2 的 MuMu 后端会忽略该字段", file=sys.stderr)

    def _discover_device(self, preferred_address: str | None) -> tuple[str, str, str, str] | None:
        tk = self.tk
        lst = tk.MaaToolkitAdbDeviceListCreate()
        try:
            tk.MaaToolkitAdbDeviceFind(lst)
            n = tk.MaaToolkitAdbDeviceListSize(lst)
            if n == 0:
                return None
            if not preferred_address and n > 1:
                raise RuntimeError("发现多个设备，请指定 --address")
            for i in range(n):
                dev = tk.MaaToolkitAdbDeviceListAt(lst, i)
                name = tk.MaaToolkitAdbDeviceGetName(dev).decode("utf-8", errors="replace")
                adb = tk.MaaToolkitAdbDeviceGetAdbPath(dev).decode("utf-8", errors="replace")
                addr = tk.MaaToolkitAdbDeviceGetAddress(dev).decode("utf-8", errors="replace")
                cfg = tk.MaaToolkitAdbDeviceGetConfig(dev).decode("utf-8", errors="replace")
                if not preferred_address or addr == preferred_address:
                    return (name, adb, addr, cfg)
            return None
        finally:
            tk.MaaToolkitAdbDeviceListDestroy(lst)

    def _bind_signatures(self) -> None:
        fw, ac = self.fw, self.ac
        vp = ctypes.c_void_p
        cp = ctypes.c_char_p
        u8 = ctypes.c_uint8
        i32 = ctypes.c_int32
        i64 = ctypes.c_int64
        u64 = ctypes.c_uint64

        fw.MaaVersion.restype = cp
        fw.MaaGlobalSetOption.argtypes = [i32, vp, u64]
        fw.MaaGlobalSetOption.restype = u8

        fw.MaaStringBufferCreate.restype = vp
        fw.MaaStringBufferDestroy.argtypes = [vp]
        fw.MaaStringBufferGet.argtypes = [vp]
        fw.MaaStringBufferGet.restype = cp
        fw.MaaStringBufferSet.argtypes = [vp, cp]
        fw.MaaStringBufferSet.restype = u8

        fw.MaaStringListBufferCreate.restype = vp
        fw.MaaStringListBufferDestroy.argtypes = [vp]
        fw.MaaStringListBufferSize.argtypes = [vp]
        fw.MaaStringListBufferSize.restype = u64
        fw.MaaStringListBufferAt.argtypes = [vp, u64]
        fw.MaaStringListBufferAt.restype = vp

        fw.MaaImageBufferCreate.restype = vp
        fw.MaaImageBufferDestroy.argtypes = [vp]
        fw.MaaImageBufferGetEncoded.argtypes = [vp]
        fw.MaaImageBufferGetEncoded.restype = ctypes.POINTER(ctypes.c_uint8)
        fw.MaaImageBufferGetEncodedSize.argtypes = [vp]
        fw.MaaImageBufferGetEncodedSize.restype = u64
        fw.MaaImageBufferWidth.argtypes = [vp]
        fw.MaaImageBufferWidth.restype = i32
        fw.MaaImageBufferHeight.argtypes = [vp]
        fw.MaaImageBufferHeight.restype = i32

        fw.MaaResourceCreate.restype = vp
        fw.MaaResourceDestroy.argtypes = [vp]
        fw.MaaResourcePostBundle.argtypes = [vp, cp]
        fw.MaaResourcePostBundle.restype = i64
        fw.MaaResourceWait.argtypes = [vp, i64]
        fw.MaaResourceWait.restype = i32
        fw.MaaResourceLoaded.argtypes = [vp]
        fw.MaaResourceLoaded.restype = u8
        fw.MaaResourceGetNodeList.argtypes = [vp, vp]
        fw.MaaResourceGetNodeList.restype = u8
        fw.MaaResourceGetNodeData.argtypes = [vp, cp, vp]
        fw.MaaResourceGetNodeData.restype = u8

        fw.MaaAdbControllerCreate.argtypes = [cp, cp, u64, u64, cp, cp]
        fw.MaaAdbControllerCreate.restype = vp
        fw.MaaControllerDestroy.argtypes = [vp]
        fw.MaaControllerSetOption.argtypes = [vp, i32, vp, u64]
        fw.MaaControllerSetOption.restype = u8
        fw.MaaControllerPostConnection.argtypes = [vp]
        fw.MaaControllerPostConnection.restype = i64
        fw.MaaControllerPostScreencap.argtypes = [vp]
        fw.MaaControllerPostScreencap.restype = i64
        fw.MaaControllerWait.argtypes = [vp, i64]
        fw.MaaControllerWait.restype = i32
        fw.MaaControllerConnected.argtypes = [vp]
        fw.MaaControllerConnected.restype = u8
        fw.MaaControllerCachedImage.argtypes = [vp, vp]
        fw.MaaControllerCachedImage.restype = u8
        fw.MaaControllerGetResolution.argtypes = [vp, ctypes.POINTER(i32), ctypes.POINTER(i32)]
        fw.MaaControllerGetResolution.restype = u8

        fw.MaaTaskerCreate.restype = vp
        fw.MaaTaskerDestroy.argtypes = [vp]
        fw.MaaTaskerBindResource.argtypes = [vp, vp]
        fw.MaaTaskerBindResource.restype = u8
        fw.MaaTaskerBindController.argtypes = [vp, vp]
        fw.MaaTaskerBindController.restype = u8
        fw.MaaTaskerInited.argtypes = [vp]
        fw.MaaTaskerInited.restype = u8
        fw.MaaTaskerAddContextSink.argtypes = [vp, EVENT_CALLBACK, vp]
        fw.MaaTaskerAddContextSink.restype = i64
        fw.MaaTaskerPostTask.argtypes = [vp, cp, cp]
        fw.MaaTaskerPostTask.restype = i64
        fw.MaaTaskerPostRecognition.argtypes = [vp, cp, cp, vp]
        fw.MaaTaskerPostRecognition.restype = i64
        fw.MaaTaskerPostStop.argtypes = [vp]
        fw.MaaTaskerPostStop.restype = i64
        fw.MaaTaskerWait.argtypes = [vp, i64]
        fw.MaaTaskerWait.restype = i32
        fw.MaaTaskerStatus.argtypes = [vp, i64]
        fw.MaaTaskerStatus.restype = i32
        fw.MaaTaskerGetRecognitionDetail.argtypes = [
            vp, i64, vp, vp, ctypes.POINTER(u8), ctypes.POINTER(MaaRect), vp, vp, vp
        ]
        fw.MaaTaskerGetRecognitionDetail.restype = u8
        fw.MaaTaskerGetTaskDetail.argtypes = [
            vp, i64, vp, ctypes.POINTER(i64), ctypes.POINTER(u64), ctypes.POINTER(i32)
        ]
        fw.MaaTaskerGetTaskDetail.restype = u8
        fw.MaaTaskerGetNodeDetail.argtypes = [
            vp, i64, vp, ctypes.POINTER(i64), ctypes.POINTER(i64), ctypes.POINTER(u8)
        ]
        fw.MaaTaskerGetNodeDetail.restype = u8

        ac.MaaAgentClientCreateV2.argtypes = [vp]
        ac.MaaAgentClientCreateV2.restype = vp
        ac.MaaAgentClientDestroy.argtypes = [vp]
        ac.MaaAgentClientIdentifier.argtypes = [vp, vp]
        ac.MaaAgentClientIdentifier.restype = u8
        ac.MaaAgentClientBindResource.argtypes = [vp, vp]
        ac.MaaAgentClientBindResource.restype = u8
        ac.MaaAgentClientConnect.argtypes = [vp]
        ac.MaaAgentClientConnect.restype = u8
        ac.MaaAgentClientDisconnect.argtypes = [vp]
        ac.MaaAgentClientDisconnect.restype = u8
        ac.MaaAgentClientSetTimeout.argtypes = [vp, i64]
        ac.MaaAgentClientSetTimeout.restype = u8

        tk = self.tk
        tk.MaaToolkitAdbDeviceListCreate.restype = vp
        tk.MaaToolkitAdbDeviceListDestroy.argtypes = [vp]
        tk.MaaToolkitAdbDeviceFind.argtypes = [vp]
        tk.MaaToolkitAdbDeviceFind.restype = u8
        tk.MaaToolkitAdbDeviceListSize.argtypes = [vp]
        tk.MaaToolkitAdbDeviceListSize.restype = u64
        tk.MaaToolkitAdbDeviceListAt.argtypes = [vp, u64]
        tk.MaaToolkitAdbDeviceListAt.restype = vp
        for fn in (
            "MaaToolkitAdbDeviceGetName",
            "MaaToolkitAdbDeviceGetAdbPath",
            "MaaToolkitAdbDeviceGetAddress",
            "MaaToolkitAdbDeviceGetConfig",
        ):
            f = getattr(tk, fn)
            f.argtypes = [vp]
            f.restype = cp

    def start(self, with_agent: bool = True, save_draw: bool = False, *,
              check_tasks: dict | None = None, display_id: int | None = None) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
        log_b = str(self.log_dir).encode("utf-8")
        self.fw.MaaGlobalSetOption(MAA_GLOBAL_LOG_DIR, ctypes.c_char_p(log_b), len(log_b))
        lvl = ctypes.c_int32(2)  # Error to stdout
        self.fw.MaaGlobalSetOption(MAA_GLOBAL_STDOUT_LEVEL, ctypes.byref(lvl), ctypes.sizeof(lvl))
        sd = ctypes.c_bool(save_draw)
        self.fw.MaaGlobalSetOption(MAA_GLOBAL_SAVE_DRAW, ctypes.byref(sd), ctypes.sizeof(sd))
        soe = ctypes.c_bool(True)
        self.fw.MaaGlobalSetOption(MAA_GLOBAL_SAVE_ON_ERROR, ctypes.byref(soe), ctypes.sizeof(soe))

        print(f"[MaaPCR] MaaFramework {self.fw.MaaVersion().decode()}")

        self.res = self.fw.MaaResourceCreate()
        if not self.res:
            raise RuntimeError("创建资源失败")
        res_path = str(self.install_dir / "resource").encode("utf-8")
        rid = self.fw.MaaResourcePostBundle(self.res, res_path)
        st = self.fw.MaaResourceWait(self.res, rid)
        if st != MAA_STATUS_SUCCEEDED or not self.fw.MaaResourceLoaded(self.res):
            raise RuntimeError(f"资源加载失败 (status={st}): {res_path.decode()}")

        node_list = self.fw.MaaStringListBufferCreate()
        try:
            if not node_list or not self.fw.MaaResourceGetNodeList(self.res, node_list):
                raise RuntimeError("读取节点列表失败")
            node_cnt = self.fw.MaaStringListBufferSize(node_list)
            print(f"[MaaPCR] 资源加载成功: {node_cnt} 个 pipeline 节点")
            if check_tasks is not None:
                nodes = {
                    self.fw.MaaStringBufferGet(self.fw.MaaStringListBufferAt(node_list, i)).decode()
                    for i in range(node_cnt)
                }
                missing = [name for name, task in check_tasks.items() if task.get("entry") not in nodes]
                if not check_tasks or missing:
                    raise RuntimeError(f"任务列表为空或入口缺失: {missing}")
        finally:
            self.fw.MaaStringListBufferDestroy(node_list)

        if with_agent:
            agent_exe = load_agent_exe(self.install_dir)
            ident = f"maapcr-{uuid.uuid4().hex[:8]}"
            ident_buf = self.fw.MaaStringBufferCreate()
            try:
                if not ident_buf or not self.fw.MaaStringBufferSet(ident_buf, ident.encode()):
                    raise RuntimeError("创建代理标识失败")
                self.client = self.ac.MaaAgentClientCreateV2(ident_buf)
            finally:
                self.fw.MaaStringBufferDestroy(ident_buf)
            if not self.client or not self.ac.MaaAgentClientSetTimeout(self.client, 15000):
                raise RuntimeError("初始化代理客户端失败")
            if not self.ac.MaaAgentClientBindResource(self.client, self.res):
                raise RuntimeError("代理绑定资源失败")

            env = None
            if agent_exe.parent.name == "agent":
                env = dict(os.environ, PATH=str(self.maafw_dir) + os.pathsep + os.environ.get("PATH", ""))
            self.agent_proc = subprocess.Popen(
                [str(agent_exe), ident],
                cwd=str(self.install_dir),
                env=env,
                stdout=sys.stdout,
                stderr=sys.stderr,
            )
            if not self.ac.MaaAgentClientConnect(self.client):
                raise RuntimeError("连接 cpp-agent.exe 失败")
            print(f"[MaaPCR] cpp-agent 已连接 (id={ident})")

        if check_tasks is not None:
            print(f"[MaaPCR] 检查通过: {len(check_tasks)} 个任务入口，未访问设备")
            return

        self._prepare_device(display_id)
        agent_bin = str(self.maafw_dir / "MaaAgentBinary").encode("utf-8")
        use_extras = "extras" in self.config_json
        screencap_method = (1 << 6) if use_extras else MAA_SCREENCAP_DEFAULT
        self.ctrl = self.fw.MaaAdbControllerCreate(
            self.adb_path.encode("utf-8"),
            self.address.encode("utf-8"),
            screencap_method,
            MAA_INPUT_ALL if use_extras else MAA_INPUT_DEFAULT,
            self.config_json.encode("utf-8"),
            agent_bin,
        )
        long_side = ctypes.c_int32(1280)
        self.fw.MaaControllerSetOption(
            self.ctrl, MAA_CTRL_SCREENSHOT_TARGET_LONG_SIDE, ctypes.byref(long_side), ctypes.sizeof(long_side)
        )
        cid = self.fw.MaaControllerPostConnection(self.ctrl)
        st = self.fw.MaaControllerWait(self.ctrl, cid)
        if st != MAA_STATUS_SUCCEEDED or not self.fw.MaaControllerConnected(self.ctrl):
            raise RuntimeError(f"连接 ADB 设备失败 ({self.address}, status={st})")

        # Grab initial screencap so resolution is populated
        sid = self.fw.MaaControllerPostScreencap(self.ctrl)
        self.fw.MaaControllerWait(self.ctrl, sid)
        w, h = ctypes.c_int32(0), ctypes.c_int32(0)
        self.fw.MaaControllerGetResolution(self.ctrl, ctypes.byref(w), ctypes.byref(h))
        print(f"[MaaPCR] ADB 已连接: {self.address} (raw={w.value}x{h.value})")

        self.tasker = self.fw.MaaTaskerCreate()
        self.fw.MaaTaskerBindResource(self.tasker, self.res)
        self.fw.MaaTaskerBindController(self.tasker, self.ctrl)
        if not self.fw.MaaTaskerInited(self.tasker):
            raise RuntimeError("MaaTasker 初始化失败")

        if self.verbose:
            def _on_event(_handle, msg_b, detail_b, _arg):
                msg = msg_b.decode("utf-8", errors="replace") if msg_b else ""
                if msg in (
                    "Node.NextList.Starting",
                    "Node.Recognition.Succeeded",
                    "Node.Recognition.Failed",
                    "Node.Action.Starting",
                    "Node.Action.Succeeded",
                    "Node.Action.Failed",
                    "Node.PipelineNode.Succeeded",
                    "Node.PipelineNode.Failed",
                ):
                    try:
                        d = json.loads(detail_b.decode("utf-8", errors="replace")) if detail_b else {}
                    except Exception:
                        d = {}
                    name = d.get("name", "")
                    if msg == "Node.NextList.Starting":
                        nxt = [x.get("name", "") for x in d.get("list", [])]
                        print(f"  [NEXT] {name} -> {nxt}", flush=True)
                    elif msg == "Node.Recognition.Succeeded":
                        print(f"  [HIT ] {name} (reco_id={d.get('reco_id')})", flush=True)
                    elif msg == "Node.Action.Starting":
                        print(f"  [ACT ] {name}", flush=True)
                    elif msg == "Node.Action.Failed":
                        print(f"  [FAIL] action {name}", flush=True)

            self._sink_cb = EVENT_CALLBACK(_on_event)
            self.fw.MaaTaskerAddContextSink(self.tasker, self._sink_cb, None)

    def screencap(self, out_path: Path | None = None) -> tuple[bytes, int, int]:
        sid = self.fw.MaaControllerPostScreencap(self.ctrl)
        st = self.fw.MaaControllerWait(self.ctrl, sid)
        if st != MAA_STATUS_SUCCEEDED:
            raise RuntimeError(f"截屏失败 (status={st})")
        buf = self.fw.MaaImageBufferCreate()
        try:
            self.fw.MaaControllerCachedImage(self.ctrl, buf)
            w = self.fw.MaaImageBufferWidth(buf)
            h = self.fw.MaaImageBufferHeight(buf)
            ptr = self.fw.MaaImageBufferGetEncoded(buf)
            sz = self.fw.MaaImageBufferGetEncodedSize(buf)
            png = ctypes.string_at(ptr, sz)
            if out_path:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(png)
            return png, w, h
        finally:
            self.fw.MaaImageBufferDestroy(buf)

    def run_ocr(self, roi: list[int] | None = None) -> dict:
        sid = self.fw.MaaControllerPostScreencap(self.ctrl)
        self.fw.MaaControllerWait(self.ctrl, sid)
        img = self.fw.MaaImageBufferCreate()
        self.fw.MaaControllerCachedImage(self.ctrl, img)
        param: dict = {}
        if roi:
            param["roi"] = roi
        tid = self.fw.MaaTaskerPostRecognition(self.tasker, b"OCR", json.dumps(param).encode("utf-8"), img)
        self.fw.MaaTaskerWait(self.tasker, tid)
        detail = self._get_task_first_reco_detail(tid)
        self.fw.MaaImageBufferDestroy(img)
        return detail

    def probe_node(self, node_name: str) -> dict:
        buf = self.fw.MaaStringBufferCreate()
        ok = self.fw.MaaResourceGetNodeData(self.res, node_name.encode("utf-8"), buf)
        raw_str = self.fw.MaaStringBufferGet(buf).decode("utf-8", errors="replace") if ok else ""
        self.fw.MaaStringBufferDestroy(buf)
        if not ok or not raw_str:
            return {"error": f"node not found: {node_name}"}
        node = json.loads(raw_str)
        reco = node.get("recognition", {})
        if isinstance(reco, str):
            reco_type, reco_param = reco, {}
        else:
            reco_type = reco.get("type", "DirectHit")
            reco_param = reco.get("param", {})

        sid = self.fw.MaaControllerPostScreencap(self.ctrl)
        self.fw.MaaControllerWait(self.ctrl, sid)
        img = self.fw.MaaImageBufferCreate()
        self.fw.MaaControllerCachedImage(self.ctrl, img)
        tid = self.fw.MaaTaskerPostRecognition(
            self.tasker, reco_type.encode("utf-8"), json.dumps(reco_param, ensure_ascii=False).encode("utf-8"), img
        )
        self.fw.MaaTaskerWait(self.tasker, tid)
        res = self._get_task_first_reco_detail(tid)
        res["node"] = node_name
        res["reco_type"] = reco_type
        self.fw.MaaImageBufferDestroy(img)
        return res

    def _get_task_first_reco_detail(self, task_id: int) -> dict:
        entry_b = self.fw.MaaStringBufferCreate()
        node_ids = (ctypes.c_int64 * 16)()
        cnt = ctypes.c_uint64(16)
        status = ctypes.c_int32(0)
        self.fw.MaaTaskerGetTaskDetail(self.tasker, task_id, entry_b, node_ids, ctypes.byref(cnt), ctypes.byref(status))
        self.fw.MaaStringBufferDestroy(entry_b)
        if cnt.value == 0:
            return {"status": status.value, "hit": False}
        nname = self.fw.MaaStringBufferCreate()
        reco_id = ctypes.c_int64(0)
        act_id = ctypes.c_int64(0)
        completed = ctypes.c_uint8(0)
        self.fw.MaaTaskerGetNodeDetail(
            self.tasker, node_ids[0], nname, ctypes.byref(reco_id), ctypes.byref(act_id), ctypes.byref(completed)
        )
        self.fw.MaaStringBufferDestroy(nname)

        rn = self.fw.MaaStringBufferCreate()
        alg = self.fw.MaaStringBufferCreate()
        det = self.fw.MaaStringBufferCreate()
        hit = ctypes.c_uint8(0)
        box = MaaRect()
        self.fw.MaaTaskerGetRecognitionDetail(
            self.tasker, reco_id.value, rn, alg, ctypes.byref(hit), ctypes.byref(box), det, None, None
        )
        out = {
            "hit": bool(hit.value),
            "algorithm": self.fw.MaaStringBufferGet(alg).decode("utf-8", errors="replace"),
            "box": [box.x, box.y, box.width, box.height],
            "detail": json.loads(self.fw.MaaStringBufferGet(det).decode("utf-8", errors="replace") or "{}"),
        }
        self.fw.MaaStringBufferDestroy(rn)
        self.fw.MaaStringBufferDestroy(alg)
        self.fw.MaaStringBufferDestroy(det)
        return out

    def run_task(self, entry: str, override: dict | None = None, timeout_sec: float = 120.0) -> int:
        ov_str = json.dumps(override or {}, ensure_ascii=False).encode("utf-8")
        print(f"[MaaPCR] 开始执行入口: {entry} (timeout={timeout_sec}s)", flush=True)
        tid = self.fw.MaaTaskerPostTask(self.tasker, entry.encode("utf-8"), ov_str)
        timed_out = False

        def _watchdog():
            nonlocal timed_out
            timed_out = True
            print(f"[MaaPCR] 达到超时 {timeout_sec}s，发送停止信号...", flush=True)
            self.fw.MaaTaskerPostStop(self.tasker)

        timer = threading.Timer(timeout_sec, _watchdog)
        timer.daemon = True
        timer.start()
        try:
            t0 = time.monotonic()
            st = self.fw.MaaTaskerWait(self.tasker, tid)
            elapsed = time.monotonic() - t0
            status_name = {3000: "SUCCEEDED", 4000: "FAILED"}.get(st, str(st))
            print(
                f"[MaaPCR] 任务结束: {entry} -> {status_name} ({elapsed:.1f}s, timeout={timed_out})",
                flush=True,
            )
            return st
        finally:
            timer.cancel()

    def close(self) -> None:
        if self.tasker:
            self.fw.MaaTaskerDestroy(self.tasker)
            self.tasker = None
        if self.ctrl:
            self.fw.MaaControllerDestroy(self.ctrl)
            self.ctrl = None
        if self.client:
            self.ac.MaaAgentClientDisconnect(self.client)
            self.ac.MaaAgentClientDestroy(self.client)
            self.client = None
        if self.res:
            self.fw.MaaResourceDestroy(self.res)
            self.res = None
        if self.agent_proc:
            try:
                self.agent_proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.agent_proc.kill()
                self.agent_proc.wait()
            self.agent_proc = None
        if self._dll_dir:
            self._dll_dir.close()
            self._dll_dir = None


def main() -> int:
    parser = argparse.ArgumentParser(description="MaaPCR CLI 任务运行与真机调试工具")
    parser.add_argument("--install", type=Path, default=DEFAULT_INSTALL, help="install 目录路径")
    parser.add_argument("--adb", help="adb.exe 路径（默认由 MaaToolkit 自动发现）")
    parser.add_argument("--address", help="ADB 设备地址（默认自动发现，如 127.0.0.1:16384）")
    parser.add_argument("--display-id", type=int, help="MuMu 多屏模式指定 display_id")
    parser.add_argument("--check", action="store_true", help="离线检查资源、任务入口和代理，不访问设备")
    parser.add_argument("--list", action="store_true", help="列出所有已注册任务")
    parser.add_argument("--screencap", type=Path, help="截取当前 1280x720 画面并保存为 PNG")
    parser.add_argument("--ocr", nargs="?", const="full", help="对当前画面运行 OCR，可选 x,y,w,h")
    parser.add_argument("--probe", action="append", default=[], help="测试单个 pipeline 节点的识别结果")
    parser.add_argument("--task", help="执行任务名（interface.json 中定义）或直接传 pipeline 入口节点名")
    parser.add_argument("--override", help="JSON 格式 pipeline_override")
    parser.add_argument("--timeout", type=float, default=120.0, help="任务超时秒数（默认 120）")
    parser.add_argument("--no-agent", action="store_true", help="不启动 cpp-agent")
    parser.add_argument("--save-draw", action="store_true", help="保存 MaaFramework 识别绘制图")
    parser.add_argument("--log-dir", type=Path, default=ROOT / "logs" / "cli-debug", help="日志目录")
    args = parser.parse_args()

    if args.check and (args.list or args.probe or args.task is not None or args.screencap or args.ocr is not None):
        parser.error("--check 不可与其他操作组合")
    try:
        return _run(args)
    except Exception as exc:
        print(f"[MaaPCR] 错误: {exc}", file=sys.stderr)
        return 1


def _run(args: argparse.Namespace) -> int:
    install_dir = args.install.resolve()
    tasks = load_interface_tasks(install_dir)

    if args.list:
        for name, info in tasks.items():
            print(f"{name:24s} -> {info['entry']:32s}  {info.get('label', '')}")
        return 0

    need_agent = bool(args.task) and not args.no_agent
    session = MaaSession(install_dir, args.adb, args.address, args.log_dir)
    try:
        if args.check:
            session.start(with_agent=not args.no_agent, check_tasks=tasks)
            return 0
        session.start(with_agent=need_agent, save_draw=args.save_draw, display_id=args.display_id)

        if args.screencap:
            _, w, h = session.screencap(args.screencap)
            print(f"[MaaPCR] 截图已保存: {args.screencap} ({w}x{h})")

        if args.ocr:
            roi = None if args.ocr == "full" else [int(x) for x in args.ocr.split(",")]
            res = session.run_ocr(roi)
            print("[MaaPCR] OCR 结果:")
            for item in res.get("detail", {}).get("all", []):
                print(f"  {item.get('box')}  score={item.get('score', 0):.3f}  text={item.get('text')!r}")

        for node_name in args.probe:
            res = session.probe_node(node_name)
            best = res.get("detail", {}).get("best") if isinstance(res.get("detail"), dict) else None
            print(f"[PROBE] {node_name}: hit={res.get('hit')} box={res.get('box')} best={best}")

        if args.task:
            entry = tasks[args.task]["entry"] if args.task in tasks else args.task
            override = json.loads(args.override) if args.override else None
            st = session.run_task(entry, override=override, timeout_sec=args.timeout)
            return 0 if st == MAA_STATUS_SUCCEEDED else 2

        return 0
    finally:
        session.close()


if __name__ == "__main__":
    raise SystemExit(main())
