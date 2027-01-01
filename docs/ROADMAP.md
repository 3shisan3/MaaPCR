# MaaPCR 开发路线图

## 当前状态（2026-12 MuMu 简中服多轮真机联调通过）

**Rino 上游 47 份 pipeline 全部迁移到 MaaPCR 架构，并已在 MuMu 15.0（简中 B 服 `com.bilibili.priconne`）完成多轮真机实测与架构完善**：48 个任务入口、29 份 task JSON、28 个功能域、432 张 PNG 模板、716 个 pipeline 节点、完整 `ppocr_v5/zh_cn` OCR 模型。
同步与自检工具：`tools/diff_against_rino.py`、`tools/verify_pipeline.py`、`tools/run_task.py`（零依赖 CLI 真机运行与节点探针）、`tools/smoke_probe.py`（全界面一键探测与多任务回归）。

### 本轮真机联调已解决的关键问题

- **打包与资源加载**：`tools/build_and_install.py` 自动将 `assets/tasks/**/*.json` 拆分为纯净 PI import 片段（`tasks/`）与运行时 pipeline（`resource/pipeline/tasks_*.json`），去除 `interface.json` 与 `tasks/*.json` 的 47 处重复任务定义，补齐 `活动剧情位置` option、`ppocr_v5/zh_cn` OCR 模型与 `logo.png`，并更新 `install-mxu/` 到 `MaaFramework v5.12.2`。
- **MaaFramework v5 零宽高坐标 & `[JumpBack]` 状态机全量修复**：
  - 将全仓库 24 份 JSON 中 259 处 `[x, y, 0, 0]` 坐标修正为 `[x, y, 1, 1]`（避免 v5 `normalize_rect` 扩展到右下角随机点击）；
  - 恢复迁移时遗失的 `[JumpBack]` 状态机循环前缀（覆盖 `Gacha`、`Story`、`ExploreEvent`、`Cruise`、`ActivityAdvanced`），并在 `verify_pipeline.py` 加入坐标规范、`[JumpBack]` 引用、缺失 `.jz.png` 与 OCR 模型门禁。
- **简中 B 服启动、更新、日常与 2026 新 UI 适配**：
  - `StartGame`：修正包名为 `com.bilibili.priconne/com.bilibili.permission.PermissionActivity`，新增数据更新弹窗 OCR+模板双重确认下载，补充 `startup/announce_close.jz.png`（通知标题），支持主页快速通过；
  - 已真机跑通：`StartGame`、`DailySchedule`、`DailyGift`、`TaskReward`、`ExploreDaily`、`AlchemyDaily`、`GuildHouseReward`、`ShopBuy`、`Arena`、`PrincessArena`、`FreeGacha`、`BattleReplayDryRun`、`PCRStaminaEnough`；
  - 适配 2026 简中「特别关卡」二级布局（修正 `Relic` 圣迹调查、`Temple` 神殿调查、`DungeonSweep` 露娜之塔入口与坐标），新增简中 `GourmetCarnival`（美食嘉年华任务+等级奖励领取）；
  - 实机裁切补充 14 张简中 `.jz.png` 模板（`announce_close` / `gained` / `depart_confirm` / `gift_limit` / `house_claim_all` / `house_random` / `done` / `adventure_entry`×2 / `activity` / `all_enhance` / `enhance_all` / `door_go` / `end` / `tower`，并更新 `shop_normal.jz.png`）。
- **C++ Agent 升级**：`Expression` 支持 `{NodeName}` / `{NodeName.max}` OCR 数值解析与 `&&`/`||`/`+`/`-` 表达式求值（真机实测 `{PCRStaminaOCR} >= 12` 识别 `960/419` 命中）；`PCRSweep` 接入体力 OCR 阈值门禁；`PCRLogin` 支持读取 `config/accounts/<id>.json` 覆写包名；CMake 补齐 MSVC `/utf-8` 消除编译警告。

### 2026 简中服尚待补充的新玩法（实机探测清单）

在 MuMu 实机界面中探测到以下尚未完全覆盖的 2026 简中服玩法，后续可按需求逐项补充：

- **深域关卡（红焰/苍波/翠岚/珀天/紫冥深域）**：右上角有每日「扫荡」入口及 5 属性 10/10 挑战次数；
- **追忆的战场**、**深渊讨伐战**、**黎明界迷宫**（均位于冒险页）；
- **公主骑士强化 4 标签页**（`属性等级` / `属性技能` / `大师技能` / `职能精通`）。

### Daily / 日常入口

| 任务 | pipeline 文件 | C++ 入口 |
|---|---|---|
| LaunchAccelerator | `Accelerator.json` | (纯 pipeline) |
| StartGame | `Startup.json` | `PCRLogin` |
| TaskReward | `TaskReward.json` | (纯 pipeline) |
| DailyReward / DailySchedule / DailyGift | `DailyReward.json` | `PCRDailyReward` |
| DailyActivity | `DailyActivity.json` | (纯 pipeline) |
| FreeGacha | `Gacha.json` | (纯 pipeline) |
| CakeAffection | `CakeAffection.json` | (纯 pipeline) |
| Knight / Enhance | `Enhance.json` | (纯 pipeline) |
| Breeding（角色养成） | `Breeding.json` | (纯 pipeline) |
| GuildBattleLike / GuildBeg / GuildHouseReward / GuildHouseLike | `Guild.json` | (纯 pipeline) |
| ExploreDaily / ExploreAccelerate | `Explore.json` / `Accelerator.json` | (纯 pipeline) |
| StoryRole / StoryTower / StoryActivity / StoryMain / StoryBirthday | `Story.json` | (纯 pipeline) |

### Combat / 战斗

| 任务 | pipeline 文件 | C++ 入口 |
|---|---|---|
| SweepStage | `Combat.json` | `PCRSweep` |
| DungeonSweep（露娜塔） | `Dungeon.json` | (纯 pipeline) |
| Temple / Relic | `Temple.json` / `Relic.json` | (纯 pipeline) |
| Arena / PrincessArena | `Arena.json` | (纯 pipeline) |
| AlchemyDaily / AlchemyPerforate | `Alchemy.json` | (纯 pipeline) |
| Cruise（巡游） | `Cruise.json` | (纯 pipeline) |
| ExploreEvent（探险事件 + 探险门） | `ExploreEvent.json` | (纯 pipeline) |
| AutoActivity / SideActivity | `ActivityAdvanced.json` | (纯 pipeline)：当期活动 `gameActivities_task.json` 与 支线活动 `gameActivities_arc_task.json` 已完整迁移 |

### Shop / 商店

| 任务 | pipeline 文件 | C++ 入口 |
|---|---|---|
| ShopBuy | `Shop.json` | `PCRShopBuy` |
| BuyStamina | `BuyStamina.json` | (纯 pipeline) |
| FragmentDungeon / FragmentArena / FragmentPrincessArena | `Fragments.json` | option-driven（3 卡槽 × 32 角色 + 6 刷新档） |

### Tools / 小工具

| 任务 | pipeline 文件 | C++ 入口 |
|---|---|---|
| ToolCharSurvive / ToolTimeRemain | `Tools.json` | (纯 pipeline) |
| ToolGearEnhance（装备一键强化） | `ToolGearEnhance.json` | (纯 pipeline) |

### Preset

| 任务 | 说明 |
|---|---|
| CheckHome | 只识别游戏主页，不点击 |
| DailyFull | 串联 21 个子任务，包含商店和强化，不含宝石买体力 |

### 关键机制

- **13 个 interface option**：碎片商店的三卡槽 × 32 角色 + 三档刷新次数策略（`pipeline_override` 注入 `PCRFragmentSlot1/2/3` + `PCRFragmentRefreshDispatch`）；战斗轴轮询间隔；巡游"吃料理"分支（`PCRCruiseRoll` → `PCRCruiseEatDispatch`）。
- **C++ 侧**：`common/param_utils.{h,cpp}` + 4 个 PCR 业务 Action（`PCRLogin` / `PCRDailyReward` / `PCRSweep` / `PCRShopBuy`）解析参数并结构化日志。

### 下一步优先级

1. **深度功能回归**：真机逐项验证当期活动 `AutoActivity` / 支线活动 `SideActivity` / `GuildClanBattle` / `ToolGearEnhance` / `Cruise` / `ExploreEvent` / `SweepStage`（含预设队切换）并按需补充简中模板。
2. **本地化变体继续补齐**：按 `LOCALE_ASSETS.md` 继续补齐剩余未覆盖的 `.jz.png`（简中）/ `.jp.png`（日服）变体（同步更新 `MAAPCR_TO_RINO`）。
3. **Story\* 与战斗轴实测**：真机实测 5 个剧情入口的跳过时序，以及使用 `tools/record_battle.py` 录制真实战斗轴并用 `BattleReplay` 回放校验。
4. **C++ 侧商店与账号增强**：
   - `PCRShopBuy` 接入商品名 OCR + 价格过滤策略（当前已支持参数解析与日志）；
   - 多账号切换与配置脱敏。

常用命令：

```powershell
python tools\run_task.py --list                    # 列出所有任务
python tools\run_task.py --task StartGame          # CLI 真机执行（自动发现 MuMu）
python tools\run_task.py --ocr --probe PCRHomeGuard # 实时画面 OCR 与节点探针
python tools\build_and_install.py --maafw-install build\maafw-install --config Release
python tools\verify_pipeline.py                    # pipeline + OCR + 坐标规范自检
python tools\diff_against_rino.py --only coverage  # 与 Rino 上游覆盖率比对
```

---

## 阶段 0：构建环境

目标：生成可被 MaaX/MXU 加载的基础 `install/`，并在提供 MXU 时生成可双击启动的 `install-mxu/MaaPCR.exe`。

步骤：

1. 初始化 MaaFramework submodule：

   ```powershell
   .\tools\init_submodules.ps1
   ```

2. 构建 MaaFramework，得到 `build/maafw-install`：

   ```powershell
   cmake -S . -B build
   cmake --build build --config Release --target build_maafw
   ```

   该 target 会自动下载 MaaDeps，并生成：

   ```text
   build/maafw-install/bin
   build/maafw-install/lib
   build/maafw-install/share/MaaAgentBinary
   ```

3. 构建 MaaPCR 安装目录：

   ```powershell
   python tools\build_and_install.py --maafw-install build\maafw-install
   ```

4. 运行方式：

   ```text
   MaaX / MXU 手动加载 install/interface.json
   或在提供 MXU 后双击 install-mxu/MaaPCR.exe
   ```

首次验收：先用 `--check` 验证 Agent 连接，再单独执行 `CheckHome`。不以消耗资源的 `DailyFull` 作为冒烟测试。

---

## 阶段 1：基础 UI 资源

目标：建立可稳定识别的基础节点。

任务：

- 截图基准：1280x720；
- 资源目录：`assets/resource/image`；
- 通用节点：
  - 返回；
  - 关闭；
  - 确认；
  - 取消；
  - 首页标识；
- 更新 `assets/resource/pipeline/Common.json`。

验收：在 MaaX 中单独测试通用节点能识别。

---

## 阶段 2：启动和登录

目标：从启动游戏进入主页。

任务：

- 补充 `assets/tasks/Startup.json`；
- 实现：
  - 启动按钮；
  - 登录按钮；
  - 进入游戏；
  - 公告关闭；
  - 网络错误处理；
  - 主页检测。

C++ 侧：`PCRLogin` 只负责账号参数读取/注入，不写长流程。

验收：`StartGame` 能稳定到主页。

---

## 阶段 3：日常奖励

目标：领取日常任务、邮件、礼物箱。

任务：

- 补充 `assets/tasks/DailyReward.json`；
- 页面跳转尽量 Pipeline 化；
- C++ 只做状态统计和复杂判断。

验收：重复运行不会误点，没奖励时能正常退出。

---

## 阶段 4：扫荡

目标：消耗体力扫荡关卡。

任务：

- 补充 `assets/tasks/Combat.json`；
- 实现体力 OCR 节点；
- 增强 `Expression` 支持 `{NodeName}`；
- `PCRSweep` 注入扫荡次数和关卡参数。

验收：能根据配置扫荡固定次数。

---

## 阶段 5：商店

目标：按配置购买商品。

任务：

- 补充 `assets/tasks/Shop.json`；
- 商品名 OCR；
- 价格 OCR；
- C++ 策略判断；
- 可选 Python 工具生成购买清单。

验收：只购买配置允许的商品。

---

## 阶段 6：账号和发布

目标：形成稳定发布包。

任务：

- 账号配置加密或脱敏；
- 多账号切换；
- `install/` 基础项目包打包；
- `install-mxu/` GUI 包打包；
- CI 构建；
- 文档完善。

验收：新机器解压后可通过 MaaX 加载 `install/interface.json`，或在带 MXU 的包中双击 `install-mxu/MaaPCR.exe` 运行。
