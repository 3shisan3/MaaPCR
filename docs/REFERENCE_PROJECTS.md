# MaaPCR 参考项目对照

MaaPCR 不是从零起步的，借鉴了 6 个上游 / 同类 / 前代项目和一份本地重构设计
文档。本文档说明每个项目提供了什么、MaaPCR 借鉴到什么程度、以及 **不** 借鉴
哪些部分。

参考项目一览：

| 项目                         | 仓库                                                                                                       |
| ---------------------------- | ---------------------------------------------------------------------------------------------------------- |
| MaaFramework                 | <https://github.com/MaaXYZ/MaaFramework>                                                                    |
| MaaPracticeBoilerplate       | <https://github.com/MaaXYZ/MaaPracticeBoilerplate>                                                          |
| MaaEnd                       | <https://github.com/MaaEnd/MaaEnd>                                                                          |
| M9A                          | <https://github.com/MAA1999/M9A>                                                                            |
| Rino_PCRautomation           | <https://github.com/miaoyu2233/Rino_PCRautomation>                                                          |
| Princess-connection-farm     | <https://github.com/SimonShi1994/Princess-connection-farm>                                                  |
| PCR重构详细文档.md           | 本仓库外部的本地设计文档（非公开仓库）                                                                     |

---

## 1. 一张表：参考清单

| 项目                              | 类型            | 主要参考点                                                                       | MaaPCR 现状                                                    |
| --------------------------------- | --------------- | -------------------------------------------------------------------------------- | -------------------------------------------------------------- |
| **MaaFramework**                  | 上游框架        | C API、Pipeline v2、ProjectInterface、MaaAgentServer、MaaDeps                     | `third_party/MaaFramework` submodule + `build_maafw` 自动构建   |
| **MaaPracticeBoilerplate**        | 官方模板        | 目录布局、`interface.json` 结构、`configure.py`/`install.py`、common assets       | 参照其结构，但把 Python Agent 替换成 C++ Agent                  |
| **MaaEnd**                        | 大型样板        | `install/` 发布模式、`agent/cpp-algo` C++ 侧、`agent/go-service` 分层、多 assets  | 借鉴 install 发布 & C++ 分层；**不引入** Go                    |
| **M9A**                           | 大型样板        | `agent/custom/{action,reco,sink}` 分层、Python 工具生态、MirrorChyan 更新流       | Python 工具层参照 M9A；不采用其 Python Agent 主运行时           |
| **Rino_PCRautomation**            | 同类 PCR 实现   | 314+ 图片模板、46 份 pipeline JSON、任务清单、option 分支设计                     | 用作迁移素材，见 [`RINO_INTEGRATION.md`](./RINO_INTEGRATION.md) |
| **Princess-connection-farm**      | 上一代 PCR      | `core/Automator.py` 的功能域划分、`scenes/` 场景清单、`constant.py` 坐标         | 只借鉴功能划分与流程；坐标 / OpenCV 硬编码全部丢弃              |
| **PCR重构详细文档.md**            | 重构设计文档    | 阶段划分、"Pipeline 管流程 C++ 管难点" 原则、多设备与调度设想                     | ROADMAP 的骨架和阶段目标直接沿用                                |

---

## 2. MaaFramework（上游框架）

- 仓库：<https://github.com/MaaXYZ/MaaFramework>
- 引入方式：`third_party/MaaFramework` submodule + `build_maafw` CMake target
- 用到的东西：
  - **C API**：`MaaAgentServerStartUp` / `MaaAgentServerRegisterCustomAction` / `MaaAgentServerRegisterCustomRecognition`。
  - **Pipeline v2**：`assets/resource/pipeline/*.json`、`custom_action` / `custom_recognition`、`SubTask` 组合。
  - **ProjectInterface v2**：`assets/interface.json` 里的 `controller` / `resource` / `agent` / `task`。
  - **MaaAgentBinary**：随 runtime 一起打包到 `install/maafw/MaaAgentBinary/`。
  - **MaaDeps 预编译依赖**：由 `build_maafw` 内部的 `python tools/maadeps-download.py` 自动下载。
- **不做的事**：不使用 MaaFramework 的 Python binding（避免 `maa/bin` 打包问题）。

---

## 3. MaaPracticeBoilerplate（官方模板）

- 仓库：<https://github.com/MaaXYZ/MaaPracticeBoilerplate>
- 参考文件：
  - `assets/interface.json`（controller / resource / agent / task 结构）
  - `agent/main.py` + `my_action.py` + `my_reco.py`（AgentServer 启动骨架）
  - `configure.py`（OCR 模型拷贝逻辑）
  - `install.py`（deps → install 的打包思路）
- MaaPCR 的对照：
  - `assets/interface.json` 保留同样的 `interface_version: 2` 和 `agent`/`resource` 字段布局，
    把 `agent.child_exec` 由 `python` 改成 `agent/cpp-agent`。
  - `tools/build_and_install.py` 相当于 Boilerplate 的 `install.py` **升级版**：既支持 deps 又
    支持 CMake 构建产物，还多出 `install-mxu/` / `install-cli/`。
  - `agent/python-tools/` 保留 Python 层做离线工具，语义类似 Boilerplate 的 `agent/`，但不作为运行时。

---

## 4. MaaEnd（大型样板 — 终末地）

- 仓库：<https://github.com/MaaEnd/MaaEnd>
- 参考文件：
  - `agent/cpp-algo/` — C++ 侧目录 & CMake 分层；
  - `agent/go-service/` — 按功能域拆分子模块（`autofight/` / `dailyrewards/` / `essencefilter/` …），
    每个域一个包；
  - `assets/` 分多份（`resource_adb` / `resource_playcover` / `resource_wlroots`）— 多控制器资源
    分离的做法；
  - `tools/build_and_install.py` / `tools/setup_workspace.py` — 构建 & 校验工具组织；
  - `AGENTS.md` — "Pipeline 管流程，Go 管难点" 的强规范。
- MaaPCR 的对照：
  - `install/` 发布布局直接照抄 MaaEnd：**基础包 + GUI 包 + CLI 包** 三目录。
  - `agent/cpp-agent/source/{common,pcr,python_bridge}` 目录分层参考 MaaEnd
    `agent/cpp-algo/source` 的组织方式。
  - `docs/DEVELOPER_MANUAL.md §8` 的 "Pipeline 管流程，C++ 管难点" 原则原文借鉴 MaaEnd
    的 `AGENTS.md`。
- **不做的事**：
  - 不引入 Go 语言运行时（见 [`GO_CONSIDERATION.md`](./GO_CONSIDERATION.md)）。
  - 不做多 resource 目录（`resource_adb` / `resource_playcover`），MaaPCR 只有一份 `resource/`
    + `controller` 里区分 ADB / Win32。

---

## 5. M9A（大型样板 — 重返未来:1999）

- 仓库：<https://github.com/MAA1999/M9A>
- 参考文件：
  - `agent/main.py` + `agent/agent_runtime.py` + `agent/bootstrap.py` — Python Agent 生命周期；
  - `agent/custom/{action,reco,sink}/` — Custom Action / Recognition / Sink 三分层；
  - `agent/libs/` — 通用工具库；
  - `tools/migrate_pipeline_v5.py` / `tools/validate_schema.py` / `tools/optimize_templates/` — Python 工具生态；
  - MirrorChyan 更新流（`interface.json` 里的 `mirrorchyan_rid`）；
- MaaPCR 的对照：
  - **Python 工具层设计**：`agent/python-tools/maapcr_tools/` + `scripts/` 组织借鉴 M9A 的
    `agent/libs/` + `tools/`；
  - **C++ 侧的分组**：把 M9A 的 `action` / `reco` 划分映射到 C++ 侧，
    `agent/cpp-agent/source/common/` 放通用 Action/Recognition，`pcr/` 放业务 Action；
  - `interface.json` 里的 `mirrorchyan_rid: "MaaPCR-MXU"` 参照 M9A 的更新集成方式。
- **不做的事**：
  - 不采用 M9A 的 Python Agent 主运行时（M9A 依赖 `pip install maafw`，
    MaaPCR 选择 C++ Agent 直接对接 C API，避免 Python 环境打包）。
  - 不引入 Node/pnpm 的资源工具链（M9A 有 `maatools.config.mts` / `package.json`），
    MaaPCR 的资源生成走纯 Python 脚本。

---

## 6. Rino_PCRautomation（同类 PCR 实现）

- 仓库：<https://github.com/miaoyu2233/Rino_PCRautomation>
- 详细集成方式：见 [`RINO_INTEGRATION.md`](./RINO_INTEGRATION.md)。
- 概要：
  - Rino 是目前公开的 **最完整的 PCR MaaFramework 实现**（Python Agent）；
  - 314+ 图片模板、46 份 pipeline JSON，覆盖启动、日程、竞技场、公主竞技场、
    主线扫荡、露娜塔、地下城、探险、公会、巡游、支线/当期活动、剧情、商店买
    碎片、究极炼成刷贯通、角色倒下/时间暂停等；
  - 截图基准同为 1280x720，pipeline 结构完全兼容 MaaPCR。
- 用法：
  ```powershell
  python tools\import_from_rino.py --source <本地 clone 的 Rino_PCRautomation 目录>
  ```
  把 Rino 的 assets 拷到 `assets/resource-rino-ref/`（只读参考目录）。
- **不做的事**：
  - 不直接加载 Rino 的 pipeline（里面的 `custom_recognition` 名字指向 Rino 的 Python 回调）；
  - 不采用 Rino 的加速器分支（Surfboard / ClashMeta）；
  - 不引入 Rino 的 MFAWPF GUI（MaaPCR 用 MXU / MaaX）。

---

## 7. Princess-connection-farm（上一代 PCR）

- 仓库：<https://github.com/SimonShi1994/Princess-connection-farm>（**已归档 2026-01-30**，只读参考）
- 参考文件：
  - `core/Automator.py` + `automator_mixins/_*.py` — 功能域 mixin：
    `_login` / `_routine` / `_jjc` / `_dxc` / `_shop` / `_juqing` / `_enhance` / `_tools` / `_shuatu` …
  - `scenes/` — 场景清单（`caravan` / `clan` / `dxc` / `fight` / `huodong` …）
  - `constant.py` — 14 万行硬编码坐标（**反面教材**）
  - `sample_customtask/` — 用户自定义任务样例
- MaaPCR 的对照：
  - **功能域划分**：`agent/cpp-agent/source/pcr/` 里的 `PCRLogin` / `PCRDailyReward` /
    `PCRSweep` / `PCRShopBuy` 直接对应旧项目的 `_login` / `_routine` / `_shuatu` / `_shop` mixin。
  - **迁移路径**：`docs/DEVELOPER_MANUAL.md §12` 记录了旧 `PCRelement(img, at=(x1,y1,x2,y2))` 
    → MaaFramework `roi=[x,y,w,h]` 的转换公式。
  - **自定义任务**：`sample_customtask/` 的思路会在 Python 工具层保留，作为离线生成
    Pipeline patch 的入口，而不是运行时脚本。
- **不做的事**：
  - **绝对不迁移** `constant.py`；坐标以模板 + ROI 表达。
  - 不使用 uiautomator2 / adbutils（走 MaaFramework 的 Adb controller）。
  - 不做 OpenCV 直接模板匹配（走 MaaFramework 的 `TemplateMatch` / `OCR`）。
  - 不采用其调度器（`Schedule` / `moveset`），走 MaaFramework 的 Task 图 + SubTask。

---

## 8. PCR重构详细文档.md

- 类型：本仓库外部的本地设计文档（**非公开仓库**）。
- 参考内容：
  - **重构背景**（§1.1 / §2）— MaaPCR 引言直接复用；
  - **目标架构**（§3）— MaaPCR 的三层模型：`Pipeline JSON` + `C++ Callback` + `Python Tools` 与此对齐；
  - **分阶段实施计划**（§4）— `docs/ROADMAP.md` 的六阶段划分沿用文档中的推进顺序；
  - **Pipeline 设计规范**（§6）— `docs/DEVELOPER_MANUAL.md §8` 的四条 Pipeline 原则来源；
  - **迁移工具与自动化**（§7）— `tools/import_from_rino.py` 是该章节 "Rino 素材复用" 的落地。
- **和这份文档的差异**：
  - 文档中提到的 "10 倍性能提升" 目前是设想值，MaaPCR 尚无基准测试数据；
  - 文档假设主 Agent 是 Python，MaaPCR 最终选择 C++ Agent（原因见 `DEVELOPER_MANUAL.md §1.2`）。

---

## 9. 一句话总结每个参考

- **MaaFramework** → **框架和 C API 来源**。
- **MaaPracticeBoilerplate** → **目录布局与最小可用 interface.json**。
- **MaaEnd** → **install/ 发布模式 + C++ 侧分层 + Pipeline 强规范**。
- **M9A** → **Python 工具层组织 + Custom 分层思路 + MirrorChyan 更新**。
- **Rino_PCRautomation** → **PCR 域的图片模板 + pipeline 素材库**。
- **Princess-connection-farm** → **功能清单参考 & 反面教材（硬编码坐标）**。
- **PCR重构详细文档.md** → **总体设计蓝图 + 阶段划分依据**。

---

## 10. 相关文档

- [`ARCHITECTURE.md`](./ARCHITECTURE.md) — MaaPCR 架构概览
- [`DEVELOPER_MANUAL.md`](./DEVELOPER_MANUAL.md) — 开发手册（§2 有另一份参考对比）
- [`ROADMAP.md`](./ROADMAP.md) — 分阶段路线图
- [`RINO_INTEGRATION.md`](./RINO_INTEGRATION.md) — Rino 项目专项集成说明
- [`GO_CONSIDERATION.md`](./GO_CONSIDERATION.md) — 为什么不采用 MaaEnd 的 Go 栈
