# Rino_PCRautomation 集成参考

MaaPCR 参考已存在的一份 **成熟的 PCR MaaFramework 实现**：
[`Rino_PCRautomation`](https://github.com/miaoyu2233/Rino_PCRautomation)（"璃乃"）。
它使用 Python Agent + MaaFramework，覆盖了 PCR 绝大多数日常玩法。

MaaPCR **目前直接复用 Rino 的图片模板和 pipeline 结构**，只重写 custom
回调实现。本文档记录 MaaPCR 迁移工作的**主要素材图**。

---

## 1. 两个项目的对照

|         | Rino_PCRautomation                          | MaaPCR                                                     |
| ------- | ------------------------------------------- | ---------------------------------------------------------- |
| Agent   | Python (`agent/main.py`, `AgentServer`)     | C++ (`agent/cpp-agent`, `MaaAgentServer` C API)            |
| 依赖    | pip 安装 `maafw`                            | `third_party/MaaFramework` 源码 + `build_maafw` 自动构建   |
| 发布    | 单目录 `install/`（GUI 由 MFAWPF 附带）     | 三目录 `install/` + `install-mxu/` + `install-cli/`        |
| 服务器  | 繁中台服 + 简中官服 + 日服（GUI 发行版含 JZ/JP 覆盖图）| 多模板并列，跨服通用（见 [`LOCALE_ASSETS.md`](./LOCALE_ASSETS.md)）|
| 分辨率  | **1280×720 (DPI 240)**                      | **同左**，Pipeline 基准一致                                 |

**结论**：两者的 pipeline JSON、图片模板、ROI 基准 **完全兼容**，Rino 的资源
可以直接搬进来用。

---

## 2. Rino 仓库布局变更（2026-08 WFP 改版）

Rino 上游改版为 WPF 工程（`Rino_WFP`）后，资源布局有变，**新旧布局脚本均已兼容**：

| 内容         | 旧布局                       | 新布局（当前）            |
| ------------ | ---------------------------- | ------------------------- |
| pipeline     | `assets/resource/pipeline/`  | `Resource/base/pipeline/` |
| image        | `assets/resource/image/`     | `Resource/base/image/`    |
| interface    | `assets/interface.json`      | `interface.json`（根目录）|
| 任务清单     | 30+ 任务                     | 17 个基础任务（其余由 WPF 任务编排） |

---

## 2.1 导入 Rino 资源到参考目录

MaaPCR 提供只读导入脚本，把 Rino 的 `image/`、`pipeline/`、`model/` 拷贝到
`assets/resource-rino-ref/`，并生成 `MANIFEST.json`：

```powershell
python tools\import_from_rino.py           # 增量导入
python tools\import_from_rino.py --clean   # 清空后重新导入
python tools\import_from_rino.py --list    # 只列出 Rino 的任务清单
python tools\import_from_rino.py --source D:\path\to\Rino_PCRautomation
```

同步 / 比对工具：

```powershell
python tools\diff_against_rino.py               # 节点差集 + 模板差集 + 任务清单
python tools\diff_against_rino.py --only coverage   # 每个 Rino pipeline 的模板图覆盖率
python tools\diff_against_rino.py --only images     # 按内容 hash 找 MaaPCR 缺失的模板
python tools\verify_pipeline.py                 # MaaPCR 侧自检（JSON / 模板 / 引用 / interface）
```

`diff_against_rino.py --only coverage` 是同步 Rino 更新的首选入口：
它按内容 hash 判断 Rino 每个 pipeline 引用的模板是否已存在于 MaaPCR，
覆盖率低于 100% 的文件就是待迁移 / 待补图的功能域。

导入后：

```text
MaaPCR/
└── assets/
    ├── resource/               # ← MaaPCR 真正加载的资源
    ├── resource-rino-ref/      # ← Rino 参考资源，运行时不加载
    │   ├── image/              # 362+ PNG 模板
    │   ├── pipeline/           # 46 份 pipeline JSON
    │   ├── model/              # OCR 模型
    │   └── MANIFEST.json       # 任务清单 + pipeline 节点汇总
    └── ...
```

> `resource-rino-ref/` **不会** 被 `interface.json` 加载，也不会被
> `tools/build_and_install.py` 复制进 `install/`。它只是开发时的素材库。

---

## 3. Rino 提供的任务清单

Rino `interface.json` 声明的任务入口和可配置分支：

| 任务名                        | entry 节点                         | 配置项                                                        |
| ----------------------------- | ---------------------------------- | ------------------------------------------------------------- |
| 加速器加速 PCR                | `打开加速器加速PCR`                | Surfboard / ClashMeta                                         |
| 启动游戏                      | `启动游戏`                         | —                                                             |
| 行程表 / 日程表               | `行程表`                           | —                                                             |
| 商店买药                      | `商店`                             | —                                                             |
| 竞技场                        | `竞技场`                           | —                                                             |
| 主线扫荡预设                  | `主线扫荡预设`                     | 预设 1–7                                                       |
| 领取礼物邮件                  | `礼物`                             | —                                                             |
| 宝石买体力                    | `宝石买体力`                       | 买 1–6 次                                                       |
| 领取日常奖励                  | `领取任务奖励`                     | —                                                             |
| 遗迹 / 圣迹                   | `遗迹`                             | —                                                             |
| 神殿                          | `神殿`                             | —                                                             |
| 探险领取                      | `每日探险`                         | —                                                             |
| 探险缩短时间                  | `探险加速`                         | 加速第 1/2 个队伍                                              |
| 探险事件                      | `探险事件`                         | 100% 获得 / 概率获得                                            |
| 巡游                          | `巡游`                             | 骰子数量、是否吃料理                                            |
| 地下城角色碎片                | `商店买地下城角色碎片`             | 3 个碎片购买项 + 刷新次数（0/50/100/200/500/∞）                |
| 竞技场角色碎片                | `商店买竞技场角色碎片`             | 3 个碎片购买项 + 刷新次数                                       |
| 公主竞技场角色碎片            | `商店买公主竞技场角色碎片`         | 3 个碎片购买项 + 刷新次数                                       |
| 角色全部强化                  | `全部强化`                         | 强化完 LV 后：继续强 Rank / 停止                                |
| 喂蛋糕好感                    | `好感`                             | —                                                             |
| 角色剧情                      | `角色剧情`                         | —                                                             |
| 单个活动剧情                  | `活动剧情x`                        | 选活动第 1–4 个                                                |
| 露娜塔剧情 / 生日剧情 / 主线剧情 | 同名 entry                       | —                                                             |
| 小屋 Like（公会小屋）         | `公会小屋Like`                     | —                                                             |
| 究极炼成刷贯通                | `究极练成词条`                     | —                                                             |
| 小工具-角色倒下暂停           | `小工具_角色存活`                  | 识别频率 0.5s – 5s                                              |
| 小工具-剩余时间暂停           | `小工具_剩余时间`                  | —                                                             |
| 挂机或关闭游戏                | `游戏状态`                         | 主页挂机 / 关闭游戏                                            |

用 `python tools\import_from_rino.py --list` 可打印完整清单，最新数据以
`MANIFEST.json` 为准。

---

## 4. Rino 的 pipeline 文件划分

Rino 按功能域拆到 46 个 JSON（`assets/resource/pipeline/`），可直接作为
MaaPCR `assets/tasks/` 的拆分参照：

```text
start_task.json               启动 / 公告 / 更新
day_task.json                 日程表 & 领取任务
day_activities_task.json      每日活动
jjc_task.json                 竞技场
jjc4_task.json                公主竞技场
guild_task.json               公会
temple_task.json              神殿
relic_task.json               遗迹
explore_task.json             探险
explore_day_task.json         每日探险
explore_gun.json              探险加速
Gaiking_task.json             巡游
cruise_task.json              巡游子流程
knight_task.json              骑士副本
masterstroke_Sweep_task.json  主线扫荡预设
dungeon _shop_role_task.json  地下城角色碎片购买（原文含空格）
jjc_shop_role_task.json       竞技场角色碎片
gjjc_shop_role_task.json      公主竞技场角色碎片
day_ex_alchemy_task.json      日常究极炼成
tool_ex_alchemy_task.json     究极炼成刷贯通
tool_survive.json             角色倒下暂停
tool_time.json                剩余时间暂停
plot_task.json                主线剧情
mas_plot_task.json            角色剧情
dob_plot_task.json            生日剧情
roleplot_task.json            角色剧情子流程
xcwplot_task.json / activitiesplot_*  活动 / 支线剧情
guild_houses_task.json        公会之家
guild_houses_like_task.json   公会之家 Like
gift_task.json                礼物 / 邮件
shop_task.json                商店（买药）
stremgth_task.json            全部强化（原文拼写）
beg_task.json                 好感 / 蛋糕
breeding_task.json / cake_task.json / close_task.json / vpnnnnn_task.json ...
task.json / task_task.json    汇总入口
sample.json                   模板示例
```

MaaPCR 目前 `assets/tasks/` 已覆盖 Rino 全部 47 份 pipeline（27 份 task JSON、
27 个功能域），一个功能域对应一个 JSON，同名 entry 走 `SubTask` 组合。
Rino 的 `guild_task.json` 会战分支对应 `Guild.json` 的 `GuildClanBattle`，
`tool_outfit.json` 对应 `ToolGearEnhance.json`，
`gameActivities_task.json` / `gameActivities_arc_task.json` 对应
`ActivityAdvanced.json` 的 `AutoActivity` / `SideActivity`。

---

## 5. 迁移三档

Rino 素材的迁移按代价分三档：

### 5.1 直接迁移（低成本）

- **图片模板 PNG**：`resource-rino-ref/image/*.png` 挑需要的复制到
  `assets/resource/image/`；命名可保留中文，或统一改成 PascalCase。
- **ROI 坐标**：Rino 的 `target` / `roi` 用的都是 1280×720 基准，直接可用。
- **option 分支**：Rino 大量使用 `pipeline_override` + 多个 case，MaaPCR 的
  `interface.json` 结构完全一致。

### 5.2 结构迁移（中成本）

- **一功能一文件**：把 `jjc_task.json` / `explore_task.json` 拆分成 MaaPCR 的
  `assets/tasks/Arena.json` / `Explore.json`；`entry` 名字改成英文命名
  （`PCRArenaMain`）。
- **SubTask 组合**：Rino 用节点 `next` 串流程，MaaPCR 推荐 `custom_action:
  SubTask`，便于 C++ 侧统计每一步状态。

### 5.3 逻辑迁移（高成本，走 C++ 回调）

Rino 里靠 Python 判断或多次 override 的部分，MaaPCR 应放进 C++ Custom Action：

- **商店购买策略** → `PCRShopBuy`：Rino 的 3 个购买项 + 刷新次数是纯枚举；
  MaaPCR 可以 OCR 商品名 + 价格，按配置决定买 / 刷新 / 结束。
- **体力判断 & 扫荡次数** → `PCRSweep`：Rino 用固定次数，MaaPCR 应实现体力
  OCR + `Expression` 表达式 `{StaminaOCR} >= 12`。
- **登录 / 掉线** → `PCRLogin`：Rino **不做** 掉线重连，MaaPCR 可在 C++ 里
  做状态机，见 `ROADMAP.md 阶段 2`。

### 5.4 不迁移

- **加速器分支**（Surfboard / ClashMeta）：MaaPCR 面向 CN 服，先跳过。
- **DMM PC 端 Win32 特殊流程**：MaaPCR 已在 `interface.json` 预留
  `Win32-Window` controller，但 pipeline 层等阶段 6 再补。
- **MFAWPF GUI 配置**：MaaPCR 的 GUI 由 MXU / MaaX 提供。

---

## 6. 复用 Rino 的 custom 回调

Rino pipeline 里的 `custom_recognition` / `custom_action` 名字指向 Rino 的
Python Agent（`my_reco_222`、`my_action_111` 等骨架回调）。MaaPCR 的 C++
Agent 没有这些注册名，直接加载会 fallback 到 `DirectHit` → 误点。

**正确姿势**：搬 pipeline 时同步把 custom 节点改写成 MaaPCR 已注册的回调之一：

| Rino 回调（Python）     | MaaPCR 回调（C++）                                       |
| ----------------------- | -------------------------------------------------------- |
| 日志 / 调试             | `Log`                                                    |
| 组合子任务              | `SubTask`                                                |
| 动态修改 pipeline       | `PipelineOverride`                                        |
| 条件判断 / 数值比较     | `Expression`（未来接入 `{NodeName}` OCR 读值）           |
| 登录 / 账号选择         | `PCRLogin`                                                |
| 日常任务 / 邮件 / 礼物  | `PCRDailyReward`                                          |
| 扫荡 / 体力策略         | `PCRSweep`                                                |
| 商店购买 / 刷新策略     | `PCRShopBuy`                                              |
| 其它 Rino 独有回调      | 需在 MaaPCR 侧新增 C++ 回调后再引用                       |

C++ 回调注册见 `agent/cpp-agent/source/register_all.cpp`。

---

## 7. OCR 模型

Rino 的 `configure.py` 用 MaaCommonAssets 的 `ppocr_v5/zh_cn` 作为默认 OCR
模型。MaaPCR 未来接入 OCR 时走相同路径，`resource-rino-ref/model/` 只是备份，
不需要单独维护。

---

## 8. 参考

- Rino 项目仓库：<https://github.com/miaoyu2233/Rino_PCRautomation>
- **注意**：git 仓库只有繁中一套图；简中（JZ）/ 日服（JP）覆盖集只在
  **GUI 发行版**（`Rino-GUI-Vx.x.x/Resource/base/image/`）里。
  导入方式见 [`LOCALE_ASSETS.md`](./LOCALE_ASSETS.md)
- Rino 任务清单（interface）：源仓库 `assets/interface.json`
- Rino pipeline 文件：源仓库 `assets/resource/pipeline/*.json`
- 参考目录说明：[`../assets/resource-rino-ref/README.md`](../assets/resource-rino-ref/README.md)
- 参考项目对照：[`REFERENCE_PROJECTS.md`](./REFERENCE_PROJECTS.md)
- MaaPCR 迁移路线：[`ROADMAP.md`](./ROADMAP.md)
- MaaPCR pipeline 原则：[`DEVELOPER_MANUAL.md`](./DEVELOPER_MANUAL.md)
