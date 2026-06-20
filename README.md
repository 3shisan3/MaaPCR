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
├── tools                        # 构建、验证、submodule 初始化脚本
└── install                      # 构建后生成的可运行目录
```

## 运行目录形态

MaaPCR 借鉴 MaaEnd 的发布包结构，但 Agent 使用 C++，不使用 Go：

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

其中：

- `maafw/` 存放 MaaFramework 编译后的运行时文件；
- `agent/cpp-agent(.exe)` 是 MaaPCR 的 C++ Agent；
- `resource/` 与 `tasks/` 是 MaaFramework Pipeline 资源；
- `python-tools/` 只作为工具层，不作为主 Agent 运行时。

## 初始化 MaaFramework submodule

```powershell
.\tools\init_submodules.ps1
```

等价于：

```powershell
git submodule update --init --recursive
```

## 构建

MaaPCR 支持两种 MaaFramework 运行时来源。

方式一：显式传入已经构建好的 MaaFramework 安装目录：

```powershell
python tools\build_and_install.py --maafw-install <maafw-install>
```

方式二：按官方模板思路，把 MaaFramework release 或本地构建产物放入 `deps/`：

```text
deps/
├── bin/
├── lib/
└── share/MaaAgentBinary/
```

然后直接执行：

```powershell
python tools\build_and_install.py
```

如果目前只有源码，请先构建 MaaFramework，得到 `<maafw-install>` 或填充 `deps/` 后再执行构建。

## 运行和程序界面

MaaPCR 当前自身不提供独立 GUI 程序界面。它的界面来自 MaaFramework 客户端，例如：

- MaaX；
- MaaPiCli；
- 其他兼容 MaaFramework ProjectInterfaceV2 的客户端。

构建完成后，用 MaaX 或 MaaPiCli 加载：

```text
install/interface.json
```

因此当前运行形态是：

```text
MaaX/MaaPiCli 作为界面
+ MaaPCR C++ Agent 作为后台子进程
+ install/maafw 作为 MaaFramework 运行时
```

## 文档

- `docs/DEVELOPER_MANUAL.md` — 详细开发手册，包含设计说明、实现细节、构建流程、模块职责和迁移指南。
- `docs/BUILD.md` — 简明构建指南。
- `docs/ARCHITECTURE.md` — 架构概览。
- `docs/ROADMAP.md` — 分阶段开发路线图。
- `docs/GO_CONSIDERATION.md` — 为什么当前不使用 Go、Go 的优势和未来可能角色。
- `docs/GUI.md` — MaaPCR 的 MaaX/MXU/CLI 多界面方案，以及参考 M9A 的多界面发布策略。
- `docs/FULL_BUILD_RUN_RECORD.md` — 本机完整构建、安装和启动 MXU 界面的实测记录。
- `docs/VSCODE_CMAKE_WORKFLOW.md` — VS Code + CMake Tools 的配置、编译、打包、运行流程。

## 当前模式的额外优势

相比单纯 Python Agent 或只下载 release 的模板模式，当前模式有这些额外优势：

- 能同时支持 `third_party/MaaFramework` 源码开发和 `deps/` release 运行时；
- C++ Agent 直接对接 MaaFramework C API，适合性能敏感和稳定发布；
- Python 仍保留为工具层，用于迁移、生成、配置和离线分析；
- 最终 `install/` 结构接近 MaaEnd，便于后续 CI 和发布；
- 不引入 Go，语言栈更集中。

## 当前状态

- C++ Agent 已按 MaaAgentServer C API 实现启动骨架；
- 已实现通用回调：`Log`、`SubTask`、`PipelineOverride`、`Expression`；
- 已实现 PCR 业务占位回调：`PCRLogin`、`PCRDailyReward`、`PCRSweep`、`PCRShopBuy`；
- Python 工具层保留用于配置、迁移、生成和离线分析；
- 当前仍需要先构建 MaaFramework 产物，才能完成最终链接和运行。
