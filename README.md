# MaaPCR

**Windows 便携包用户**：完整解压 `MaaPCR-win-x86_64-*-MXU.zip`，双击 `MaaPCR.exe`。先看[首次使用](docs/QUICKSTART.md)，无需编译。开发者打包见[便携构建](docs/BUILD.md#便携构建)。

> **⚠️ 免责声明**
> 本项目为第三方开源工具，**与《公主连结 Re:Dive》游戏官方无关**，未获官方授权或认可。
> 游戏自动化操作可能违反游戏用户协议，使用本项目所产生的一切后果（包括但不限于账号风险）由使用者自行承担。
> 请在自行确认符合游戏规则的前提下使用。

MaaPCR 是一个面向《公主连结 Re:Dive》的 MaaFramework 自动化项目。当前架构：

```text
C++ Agent 主运行时 + Python 工具层 + MaaFramework submodule + install/ 发布目录
```

> 本项目借鉴了多个上游 / 同类 / 前代项目的经验，完整对照（含仓库链接）见
> [`docs/REFERENCE_PROJECTS.md`](docs/REFERENCE_PROJECTS.md)。同时提供
> [`tools/import_from_rino.py`](tools/import_from_rino.py) 用于按需导入 PCR 域的
> pipeline 与图片素材，详见 [`docs/RINO_INTEGRATION.md`](docs/RINO_INTEGRATION.md)。

---

## 目录

- [1. 项目结构](#1-项目结构)
- [2. 环境准备（必看）](#2-环境准备必看)
- [3. 从零到跑起来：分步部署](#3-从零到跑起来分步部署)
  - [Step 1 — 克隆仓库](#step-1--克隆仓库)
  - [Step 2 — 初始化 submodule](#step-2--初始化-submodule)
  - [Step 3 — 生成 CMake 工程](#step-3--生成-cmake-工程)
  - [Step 4 — 构建 MaaFramework runtime](#step-4--构建-maaframework-runtime)
  - [Step 5 — 构建 C++ Agent](#step-5--构建-c-agent)
  - [Step 6 — 打包 install 目录](#step-6--打包-install-目录)
  - [Step 7 — 挂到客户端上运行](#step-7--挂到客户端上运行)
- [4. 三种构建方式（进阶）](#4-三种构建方式进阶)
- [5. 生成 MXU GUI 目录](#5-生成-mxu-gui-目录)
- [6. 使用外部 MaaFramework runtime](#6-使用外部-maaframework-runtime)
- [7. 常见问题速查](#7-常见问题速查)
- [8. 当前完成度 & 文档索引](#8-当前完成度--文档索引)

---

## 1. 项目结构

```text
MaaPCR/
├── CMakeLists.txt
├── cmake/                        # CMake 辅助脚本 (build_maafw / package_maapcr)
├── third_party/
│   ├── MaaFramework/             # MaaFramework 源码 submodule
│   └── MXU/                      # MXU GUI 客户端 submodule（可选）
├── agent/
│   ├── cpp-agent/                # 主 Agent，MaaAgentServer C API
│   │   ├── CMakeLists.txt
│   │   └── source/
│   │       ├── main.cpp
│   │       ├── register_all.{h,cpp}
│   │       ├── common/           # Log / SubTask / PipelineOverride / Expression
│   │       ├── pcr/              # PCR 业务 Action：Login / DailyReward / Sweep / ShopBuy
│   │       └── python_bridge/    # 可选 Python 子进程桥
│   └── python-tools/             # 离线工具层（不参与运行时）
├── assets/
│   ├── interface.json            # ProjectInterface v2 定义
│   ├── resource/                 # image / pipeline / model
│   └── tasks/                    # Startup / DailyReward / Combat / Shop / preset
├── config/                       # 账号等运行时配置
├── deps/                         # 可选：官方 release 或外部 runtime
├── docs/                         # 架构 / 构建 / 开发手册 / 路线图
├── tools/
│   ├── init_submodules.ps1       # 初始化 submodule
│   ├── build_and_install.py      # 构建 + 打包 install / install-mxu / install-cli（自动拆分 pipeline）
│   ├── run_task.py               # 零依赖 CLI 离线自检 / 真机运行 / 截屏 / OCR / 节点探针（自动发现 MuMu）
│   ├── verify_pipeline.py        # 自检 JSON / 模板 / 引用 / interface / OCR 模型 / v5 坐标规范
│   ├── import_from_rino.py       # 从参考项目 Rino_PCRautomation 导入 pipeline / 图片素材
│   ├── import_locale_assets.py   # 导入简中 / 日服图片变体，实现跨服通用
│   ├── dump_locale_mapping.py    # 同步 LOCALE_ASSETS.md 的模板对照表附录
│   ├── record_battle.py          # 录制战斗手操，输出战斗轴
│   ├── crop_party.py             # 裁编队头像模板
│   └── verify.py                 # 校验工程结构与 JSON
├── install/                      # 基础 ProjectInterface 包（生成物，不包含 GUI exe）
├── install-mxu/                  # MXU GUI 目录（有 MXU 时才生成 MaaPCR.exe）
└── install-cli/                  # MaaPiCli CLI 目录（MaaFramework runtime 平铺）
```

> `install/` / `install-mxu/` / `install-cli/` 三个目录的差异见
> [`docs/GUI.md`](docs/GUI.md) 和 [`docs/BUILD.md`](docs/BUILD.md)。

---

## 2. 环境准备（必看）

在开始之前请确认以下工具已安装好、加进 PATH、并能在新开的 PowerShell 里被找到：

| 工具         | 最低版本 | 用途                                             | 快速检查                        |
| ------------ | -------- | ------------------------------------------------ | ------------------------------- |
| Git          | 2.30+    | clone、submodule                                  | `git --version`                 |
| CMake        | 3.22+    | 构建 MaaFramework 和 cpp-agent                    | `cmake --version`               |
| Python       | 3.10+    | 构建脚本、MaaDeps 下载                            | `python --version`              |
| Ninja        | 任意     | 推荐生成器（可选，也可用 VS 2022）                | `ninja --version`               |
| MSVC / 编译器 | 2022     | Windows 用 VS 2022 或 Build Tools（含 C++20）      | `cl` 或 VS Installer            |
| PowerShell   | 5.1+     | 运行 `.ps1` 脚本                                  | `$PSVersionTable.PSVersion`     |

**只有构建 MXU GUI 时才需要**（Step 5.3）：

| 工具    | 说明                              |
| ------- | --------------------------------- |
| Node.js | 20+，含 `corepack`                 |
| pnpm    | `corepack enable pnpm`             |
| Rust    | 1.75+，`cargo` 在 PATH             |
| Tauri  | 见 Tauri 官方 Windows 前置条件      |

> 只想双击 GUI，不想自己编译 MXU → 用 `--download-mxu` 让脚本下载 release，
> **上面 4 个都可以不装**。

---

## 3. 从零到跑起来：分步部署

下面的命令假设仓库放在 `D:\CodeSpace\MaaPCR\`（Windows PowerShell）。
每一步执行完再进下一步，出错先看 [第 7 节 常见问题](#7-常见问题速查)。

### Step 1 — 克隆仓库

```powershell
cd D:\CodeSpace
git clone <your-fork-or-origin-url>.git MaaPCR
cd MaaPCR
```

### Step 2 — 初始化 submodule

MaaPCR 依赖 `third_party/MaaFramework`（源码）和 `third_party/MXU`（可选 GUI）：

```powershell
.\tools\init_submodules.ps1
```

等价于：

```powershell
git submodule update --init --recursive
```

完成后应存在：

```text
third_party\MaaFramework\CMakeLists.txt
third_party\MXU\package.json        # 可选，用来自己编译 MXU
```

> 网络卡在 clone github 时，可以先给 git 设一个代理：
> `git config --global http.proxy http://127.0.0.1:7890` 之类。

### Step 3 — 生成 CMake 工程

```powershell
cmake -S . -B build
```

如果想用 Ninja（更快）：

```powershell
cmake -S . -B build -G Ninja
```

`build/` 是所有构建产物的根目录，可以随时删掉重来。

### Step 4 — 构建 MaaFramework runtime

C++ Agent 需要 MaaFramework 的 `.dll` / `.lib` / `MaaAgentBinary`。默认由 CMake
target `build_maafw` 自动完成：

```powershell
cmake --build build --config Release --target build_maafw
```

内部做了两件事：

1. 运行 `python third_party\MaaFramework\tools\maadeps-download.py` 下载 MaaDeps；
2. 配置 + 构建 + 安装 MaaFramework 到 `build\maafw-install\`。

完成后应存在：

```text
build\maafw-install\bin\MaaFramework.dll
build\maafw-install\bin\MaaAgentServer.dll
build\maafw-install\lib\MaaFramework.lib
build\maafw-install\lib\MaaAgentServer.lib
build\maafw-install\share\MaaAgentBinary\
```

这一步耗时较长（首次 10–30 分钟，取决于网络和 CPU），失败请看 [7.2 / 7.3](#7-常见问题速查)。

### Step 5 — 构建 C++ Agent

有两种等价方式，任选一个：

**方式 A（推荐）** — 单独构建 `cpp-agent`：

```powershell
cmake --build build --config Release --target cpp-agent
```

**方式 B** — 直接由 `build_and_install.py` 顺带构建（Step 6 会做）。

产物位于：

```text
build\cpp-agent\ ...\cpp-agent.exe
```

### Step 6 — 打包 install 目录

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --config Release
```

这一步会：

1. 编译 `cpp-agent`（如果 Step 5 未做）；
2. 清空并生成 `install/`；
3. 复制 `interface.json` / `resource` / `tasks` / `config` / `python-tools`；
4. 复制 `cpp-agent.exe` 到 `install\agent\cpp-agent.exe`；
5. 复制 MaaFramework runtime 到 `install\maafw\`；
6. 尝试生成 `install-mxu/`（不带 MXU 时不会有 `MaaPCR.exe`）；
7. 生成 `install-cli/`（平铺 MaaFramework runtime，含 `MaaPiCli.exe`）。

想跳过 MXU / CLI 目录、只做基础包：

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --config Release --skip-mxu --skip-cli
```

打包完成后再跑一次结构校验：

```powershell
python tools\verify.py
python tools\verify_pipeline.py
```

### Step 7 — 挂到客户端上运行

MaaPCR 本身不含 GUI，需要一个 MaaFramework 客户端来加载它。

- **用 MaaX**：打开 MaaX → 添加项目 → 选择 `install\interface.json`。
- **用 MXU（推荐，双击即用）**：先按 [第 5 节](#5-生成-mxu-gui-目录) 生成 MXU
  目录，然后双击 `install-mxu\MaaPCR.exe`。
- **用内置 CLI 调试器（零依赖，自动发现 MuMu）**：

```powershell
python tools\run_task.py --install install-cli --check              # 离线自检：资源 + Agent（不连设备）
python tools\run_task.py --install install-cli --check --no-agent   # 跳过 Agent，仅检查资源
python tools\run_task.py --install install-cli --list               # 列出全部任务
python tools\run_task.py --install install-cli --probe PCRHomeGuard --no-agent  # 只读识别探针，不执行动作
# 确认设备后再单独执行：python tools\run_task.py --install install-cli --task CheckHome
```

  多设备时必须显式指定地址。MuMu 多屏请先核对画面：当前框架 5.12.2 不按 `--display-id` 切屏。

```powershell
python tools\run_task.py --install install-cli --adb "D:\App\Games\MuMuPlayer\nx_device\15.0\shell\adb.exe" --address 127.0.0.1:16384 --probe PCRHomeGuard --no-agent
```

- **用 MaaPiCli（命令行，自带于 `install-cli/`）**：

  ```powershell
  cd install-cli
  .\MaaPiCli.exe          # 交互模式，首次使用会引导选控制器 / 设备 / 任务
  .\MaaPiCli.exe -d       # 直接运行已保存的配置（config\maa_pi_config.json）
  ```

  详见 [`docs/GUI.md`](docs/GUI.md) 第 5 节。

**首次启动顺序（PowerShell）**：打包 → `--check` 离线自检 → `--list` 确认任务 →
`--probe <节点> --no-agent` 只读确认画面 → `--task <任务>`，或双击
`install-mxu\MaaPCR.exe` / 在 `install-cli\` 运行 `.\MaaPiCli.exe`。

> **安全边界**：仅在符合游戏规则的模拟器 / 账号上使用；`config/`、`logs/`、
> `install-cli\config\maa_pi_config.json` 含本机配置或运行记录，勿提交、勿外发；
> 不要连接未知 ADB 地址或真实设备。`--check` / `--list` 为离线只读，
> `--probe` 只截屏识别不点击，`--task` 会实际操作游戏。

**首次验证**：手动进入游戏主页，只选 `主页识别检查（不点击）`（`CheckHome`）。
它只匹配主页商店图标。`DailyFull` 会购买物品和消耗资源，不适合作为测试任务；宝石买体力需要单独添加。

---

## 4. 三种构建方式（进阶）

上面 Step 4–6 是最标准的路径。以下三种是可选组合：

### 方式 A — 一键脚本（等同 Step 4+5+6）

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --config Release
```

如果 `build\maafw-install` 不存在，脚本会报错——先跑 Step 4 的
`build_maafw` target。

### 方式 B — CMake target `package_maapcr`

```powershell
cmake -S . -B build
cmake --build build --config Release --target package_maapcr
```

`package_maapcr` 依赖 `build_maafw` + `cpp-agent` + `build_and_install.py`，
一次性生成 `install/` / `install-mxu/` / `install-cli/`。

### 方式 C — 用现成 MaaFramework runtime

跳过 `build_maafw`，指定已有的 install 目录：

```powershell
python tools\build_and_install.py --maafw-install D:\path\to\maafw-install --config Release
```

`<maafw-install>` 至少应包含：

```text
<maafw-install>\bin
<maafw-install>\lib
<maafw-install>\share\MaaAgentBinary
```

或者把这三个子目录放到 `deps\` 下，然后不传 `--maafw-install` 让脚本自动发现：

```text
deps\bin\
deps\lib\
deps\share\MaaAgentBinary\
```

---

## 5. 生成 MXU GUI 目录

MXU 是通用 MaaFramework GUI 客户端，构建脚本会把它复制并重命名为
`install-mxu\MaaPCR.exe`。**任选一种方式**：

### 5.1 用本地 `deps\mxu\mxu.exe`

```powershell
mkdir deps\mxu
copy path\to\mxu.exe deps\mxu\
python tools\build_and_install.py --maafw-install build\maafw-install --config Release
```

### 5.2 命令行显式指定

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --mxu-install path\to\mxu.exe --config Release
```

### 5.3 从 `third_party\MXU` 源码构建

需要 Node.js + pnpm + Rust + Tauri 环境（见第 2 节）：

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --build-mxu --config Release
```

工具链不可用时脚本会自动退回下载最新 release。**只想尝试源码构建、不想下载**：

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --build-mxu --no-download-mxu --config Release
```

### 5.4 直接下载最新 release

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --download-mxu --config Release
```

无论哪种方式，成功后：

```text
install-mxu\MaaPCR.exe        # 双击启动
install-mxu\interface.json
install-mxu\maafw\...
install-mxu\maafw\cpp-agent.exe
install-mxu\resource\
install-mxu\tasks\
```

---

## 6. 使用外部 MaaFramework runtime

如果你的 CI / 团队有统一发布的 MaaFramework release，可以完全跳过 `build_maafw`：

```powershell
# 方式 1：显式路径
python tools\build_and_install.py --maafw-install E:\shared\maafw-install --config Release

# 方式 2：deps/
copy-item -Recurse E:\shared\maafw-install\bin   deps\
copy-item -Recurse E:\shared\maafw-install\lib   deps\
copy-item -Recurse E:\shared\maafw-install\share deps\
python tools\build_and_install.py --config Release
```

CMake 侧的变量映射（`docs/BUILD.md §6` 有完整说明）：

```text
MAAPCR_MAAFW_INSTALL   ← --maafw-install
MAAPCR_BUILD_MAAFW=OFF ← 使用外部 runtime 时脚本会传
MAAFW_INSTALL          ← 兼容旧变量名
```

---

## 7. 常见问题速查

| 症状                                                | 原因 & 解决                                                                                                                              |
| --------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `git submodule` 慢 / 断                              | 用国内镜像或代理；`.gitmodules` 也可以临时改成 `git@github.com:` 走 SSH。                                                                     |
| `maadeps-download.py` 失败                            | 网络问题。可以手动运行 `python third_party\MaaFramework\tools\maadeps-download.py`；或 clone 官方 release 后放到 `<repo>\deps\`。               |
| `LNK1104: MaaAgentServer.lib` / `MaaFramework.lib`   | Step 4 没做完。跑一次 `cmake --build build --config Release --target build_maafw`，或用 `--maafw-install <dir>` 指到已有 install。         |
| 构建 `cpp-agent` 报 C++20 相关                        | 编译器版本太旧。Windows 装 VS 2022 或 Build Tools；Linux/Mac 用 GCC 11+ / Clang 14+。                                                       |
| `install/` 里没有 `MaaPCR.exe`                         | 正常。`install/` 是项目包，不含 GUI；GUI 走 MaaX 加载，或按 [第 5 节](#5-生成-mxu-gui-目录) 生成 `install-mxu/MaaPCR.exe`。                     |
| MXU 提示 MaaFramework 版本过低 / `DEBUG_VERSION`       | 参见 `docs/BUILD.md §7.4`：重新 `build_maafw` + 重打包，然后完全重启 `install-mxu\MaaPCR.exe`。                                            |
| MXU 源码构建失败（缺 pnpm / cargo）                    | 装 Node.js + `corepack enable pnpm` + Rust，或改用 `--download-mxu`。                                                                     |
| C++ Agent 启动后立刻退出                              | 检查 `install\logs\` 里最新的日志；确认客户端启动 Agent 时传了 socket identifier；`agent\cpp-agent.exe` 的目录应包含 `..\maafw\*.dll`。       |
| Python 脚本报 `ModuleNotFoundError`                    | MaaPCR 的构建脚本用标准库，无需额外 pip。若是运行 `agent/python-tools/scripts/*.py`，看每个脚本头部注释。                                     |
| `run_task.py` 找不到 adb / 设备                          | 自动发现失败时用 `--adb <adb.exe路径>` 与 `--address <host:port>`；多个设备时必须指定地址。                                          |
| `--check` 报资源或 Agent 失败                            | 重新执行 `build_and_install.py` 生成 `install-cli/`；`install-cli\agent\cpp-agent.exe` 应存在，运行时 DLL 与 `interface.json` 同级。                |
| MaaPiCli 启动报缺 DLL                                    | `install-cli\` 必须保留平铺的 `MaaFramework.dll` / `MaaUtils.dll` / `MaaAgentBinary\`，不要移动进 `maafw\` 子目录。                              |
| `--probe` 识别不到节点                                   | 确认模拟器已连接且游戏在前台（1280×720，DPI 240）；先核对 `resource/pipeline` 内的节点名，再检查对应服务器素材。                                                |

更多问题见 [`docs/BUILD.md §7`](docs/BUILD.md)。

---

## 8. 当前完成度 & 文档索引

**已实现（MuMu 15.0 简中 B 服真机联调通过）**：

- **C++ Agent**（零警告 MSVC `/utf-8` 构建）：
  - 通用回调：`Log`、`SubTask`、`PipelineOverride`、`Expression`（支持 `{NodeName}` / `{NodeName.max}` OCR 数值解析与 `&&`/`||`/`+`/`-` 表达式）；
  - PCR 业务回调：`PCRLogin`（支持 `config/accounts/<id>.json` 覆写包名）、`PCRDailyReward`、`PCRSweep`（接入体力 OCR 阈值门禁）、`PCRShopBuy`、`PCRBattleReplay`（基于游戏倒计时的战斗轴回放与 dry-run 校验）；
- **任务与资源**：49 个任务入口、29 份 task JSON、716 个 pipeline 节点、431 张多服模板，内置 OCR 模型；
- **打包与自检**：`build_and_install.py` 自动将 `assets/tasks/` 拆分为纯净 PI import 片段与 `resource/pipeline/` 运行时管道，同步产出 `install/`、`install-mxu/MaaPCR.exe`、`install-cli/`；`verify_pipeline.py` 校验节点引用、`[JumpBack]`、图片与 `.jz.png` 绑定、interface option、OCR 模型及 MaaFramework v5 坐标规范；
- **CLI 调试**：`tools/run_task.py --check` 离线检查资源与 Agent；连接设备后可截屏、OCR、探测节点和执行任务。`tools/smoke_probe.py` 会产生真实点击，不用于只读检查；
- **已真机跑通任务**：`StartGame`（含更新下载弹窗与通知公告关闭）、`DailySchedule`、`DailyGift`、`TaskReward`、`ExploreDaily`、`AlchemyDaily`、`GuildHouseReward`、`ShopBuy`、`Arena`、`PrincessArena`、`FreeGacha`、`BattleReplayDryRun`、`PCRStaminaEnough`。

**下一步（详见 [`docs/ROADMAP.md`](docs/ROADMAP.md)）**：深度实测剩余活动/巡游/主线扫荡/公主竞技场/公会战模块，继续补全简中素材与缺失玩法。

**文档**：

- [`docs/REFERENCE_PROJECTS.md`](docs/REFERENCE_PROJECTS.md) — 参考项目对照（借鉴来源与边界）；
- [`docs/BUILD.md`](docs/BUILD.md) — 构建和打包指南；
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — 架构概览；
- [`docs/GUI.md`](docs/GUI.md) — `install/` / `install-mxu/` / `install-cli/` 界面形态；
- [`docs/DEVELOPER_MANUAL.md`](docs/DEVELOPER_MANUAL.md) — 开发手册；
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — 分阶段开发路线图；
- [`docs/RINO_INTEGRATION.md`](docs/RINO_INTEGRATION.md) — 参考资源导入与迁移原则；
- [`docs/BATTLE_REPLAY.md`](docs/BATTLE_REPLAY.md) — 战斗轴复现（手操回放 + 录制）；
- [`docs/LOCALE_ASSETS.md`](docs/LOCALE_ASSETS.md) — 多语言资源（简中 / 繁中 / 日服）；
- [`docs/GO_CONSIDERATION.md`](docs/GO_CONSIDERATION.md) — 为什么当前不使用 Go。

---

如果这个项目帮到你，欢迎赞赏支持：https://sszc.space/support/
