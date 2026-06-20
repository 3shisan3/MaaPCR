# MaaPCR

MaaPCR 是一个面向《公主连结 Re:Dive》的 MaaFramework 自动化项目。当前主线架构为：

```text
C++ Agent 主运行时 + Python 工具层 + MaaFramework submodule + MaaEnd 风格 install/ 发布目录
```

## 项目结构

```text
MaaPCR/
├── third_party/MaaFramework     # MaaFramework 源码 submodule
├── third_party/MXU              # MXU 图形界面客户端 submodule
├── agent/cpp-agent              # 主要 MaaFramework Agent，负责运行时回调
├── agent/python-tools           # 配置、迁移、生成、分析等 Python 工具
├── assets                       # interface、tasks、resource 等 Maa 资源
├── cmake                        # MaaPCR CMake 辅助 target
├── tools                        # 构建、验证、submodule 初始化脚本
├── install                      # 基础 ProjectInterface 目录，不包含 GUI exe
├── install-mxu                  # 可选 MXU GUI 目录，存在 MXU 时生成 MaaPCR.exe
└── install-cli                  # CLI 预留目录
```

## 构建产物的区别

### `install/`

`install/` 是基础 ProjectInterface 项目包，不是可双击启动的 GUI 程序目录：

```text
install/
├── interface.json
├── maafw/
├── agent/cpp-agent(.exe)
├── resource/
├── tasks/
├── config/
└── python-tools/
```

用途：由 MaaX、MaaPiCli、MXU 或其他兼容 MaaFramework ProjectInterfaceV2 的客户端加载：

```text
客户端加载 install/interface.json
  -> 启动 install/agent/cpp-agent(.exe)
  -> 使用 install/maafw 中的 MaaFramework runtime
```

### `install-mxu/`

只有提供 MXU 可执行文件或选择从源码构建 MXU 时，才会生成可双击启动的 GUI 入口：

```text
install-mxu/
├── MaaPCR.exe                   # 由 mxu.exe 复制并重命名而来
├── interface.json
├── maafw/
├── agent/cpp-agent(.exe)
├── resource/
├── tasks/
├── config/
└── python-tools/
```

如果未提供 MXU，脚本仍会生成项目文件，但不会生成 `MaaPCR.exe`，并会提示如何提供 MXU。

### `install-cli/`

`install-cli/` 当前是 MaaPiCli 风格的预留目录，会复制项目文件和 MaaFramework runtime，但还没有额外封装独立 CLI 启动器。

## 初始化 submodule

```powershell
.\tools\init_submodules.ps1
```

等价于：

```powershell
git submodule update --init --recursive
```

> 注意：`third_party/MaaFramework` 是源码，不是可直接链接/运行的 runtime。

## 构建 MaaFramework runtime

MaaPCR 的 C++ Agent 需要 MaaFramework 的头文件、导入库和运行时文件。当前支持三种来源：

1. **CMake 默认内建构建**：构建 `cpp-agent` 或 `package_maapcr` 时，如果使用默认 `build/maafw-install`，会先运行 `build_maafw`。
2. **显式传入已构建目录**：`--maafw-install <maafw-install>`。
3. **使用 `deps/`**：将官方 release 或本地构建产物放入 `deps/bin`、`deps/lib`、`deps/share/MaaAgentBinary`。

内建 `build_maafw` 会先运行：

```powershell
python third_party\MaaFramework\tools\maadeps-download.py
```

然后构建 MaaFramework 并安装到：

```text
build/maafw-install
```

## 推荐构建方式

### 方式 A：一键生成基础项目目录

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install
```

如果 `build/maafw-install` 尚不存在，可以先通过 CMake target 构建：

```powershell
cmake -S . -B build
cmake --build build --config Release --target build_maafw
python tools\build_and_install.py --maafw-install build\maafw-install
```

### 方式 B：直接用 CMake target

```powershell
cmake -S . -B build
cmake --build build --config Release --target package_maapcr
```

`package_maapcr` 会依赖 `build_maafw` 和 `cpp-agent`，并生成 `install/`、`install-mxu/`、`install-cli/`。

### 方式 C：使用外部 MaaFramework runtime

```powershell
python tools\build_and_install.py --maafw-install <maafw-install>
```

`<maafw-install>` 应至少包含：

```text
<maafw-install>/bin
<maafw-install>/lib
<maafw-install>/share/MaaAgentBinary
```

### 方式 D：生成 MXU GUI 目录

任选一种提供 MXU 的方式：

```powershell
# 1. 放入 deps/mxu/mxu.exe 后直接构建
python tools\build_and_install.py --maafw-install build\maafw-install

# 2. 显式指定 mxu.exe
python tools\build_and_install.py --maafw-install build\maafw-install --mxu-install <path-to-mxu.exe>

# 3. 从 third_party/MXU 构建；需 Node.js / pnpm / Rust / Tauri 环境 工具链不可用时会退回下载最新 MXU release
python tools\build_and_install.py --maafw-install build\maafw-install --build-mxu

# 4. 直接下载最新 MXU release
python tools\build_and_install.py --maafw-install build\maafw-install --download-mxu
```

## 当前状态

- C++ Agent 已按 MaaAgentServer C API 实现启动骨架；
- 已实现通用回调：`Log`、`SubTask`、`PipelineOverride`、`Expression`；
- 已实现 PCR 业务占位回调：`PCRLogin`、`PCRDailyReward`、`PCRSweep`、`PCRShopBuy`；
- `build_maafw` 会自动下载 MaaDeps 并构建 MaaFramework；
- `cpp-agent` 可在 MaaFramework runtime 准备好后完成链接；
- `install/` 是项目包，不包含 GUI exe；`install-mxu/` 在提供 MXU 时生成 `MaaPCR.exe`。

## 文档

- `docs/BUILD.md` — 构建和打包指南；
- `docs/ARCHITECTURE.md` — 架构概览；
- `docs/GUI.md` — `install/`、`install-mxu/`、`install-cli/` 的界面形态说明；
- `docs/DEVELOPER_MANUAL.md` — 开发手册；
- `docs/ROADMAP.md` — 分阶段开发路线图；
- `docs/GO_CONSIDERATION.md` — 为什么当前不使用 Go、Go 的优势和未来可能角色。
