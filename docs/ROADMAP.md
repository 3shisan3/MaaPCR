# MaaPCR 开发路线图

## 当前状态（迁移已完成，已同步 Rino 2026-09 版本）

**Rino 上游 47 份 pipeline 全部迁移到 MaaPCR 架构**：45 个任务入口、27 份 task JSON、
27 个功能域、418 张 PNG 模板、683 个 pipeline 节点。
同步工具：`tools/diff_against_rino.py`（节点 / 模板 / 覆盖率三向比对）。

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
| DailyFull | 一键完整日常，SubTask 串起 22 个子任务 |

### 关键机制

- **13 个 interface option**：碎片商店的三卡槽 × 32 角色 + 三档刷新次数策略（`pipeline_override` 注入 `PCRFragmentSlot1/2/3` + `PCRFragmentRefreshDispatch`）；战斗轴轮询间隔；巡游"吃料理"分支（`PCRCruiseRoll` → `PCRCruiseEatDispatch`）。
- **C++ 侧**：`common/param_utils.{h,cpp}` + 4 个 PCR 业务 Action（`PCRLogin` / `PCRDailyReward` / `PCRSweep` / `PCRShopBuy`）解析参数并结构化日志。

### 下一步优先级

1. **真机冒烟**：跑 `DailyFull` 端到端验证子任务循环阈值、pipeline 节点分派、超时；
   重点回归本轮新迁移的 `AutoActivity` / `SideActivity` / `GuildClanBattle` / `ToolGearEnhance`。
2. **本地化变体补齐**：本轮从 Rino 导入的 47 张模板只有繁中（默认）一套，
   需要按 `LOCALE_ASSETS.md` 补 `.jz.png`（简中）/ `.jp.png`（日服）变体。
3. **Story\* 时序微调**：5 个剧情入口共享 dispatch，实测可能需要按剧情类型微调 skip 时序。
4. **C++ 侧真业务**：
   - `PCRSweep` 接入体力 OCR + `Expression` 表达式 `{StaminaOCR} >= 12`；
   - `PCRShopBuy` 加商品名 OCR + 价格判断，替代当前"全选一次购买"；
   - `Expression` 从 `100 >= 50` 扩展到 `{NodeName}` 表达式解析。

参考素材导入命令（Rino 上游有更新时）：

```powershell
python tools\import_from_rino.py           # 增量同步（已适配 Resource/base 新布局）
python tools\import_from_rino.py --clean   # 重置
python tools\diff_against_rino.py          # 节点 / 模板 / 覆盖率差集
python tools\verify_pipeline.py            # pipeline 自检（JSON / 模板 / 引用 / interface）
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

验收：执行 `DailyFull`，看到 C++ Agent 输出 `PCRLogin/PCRDailyReward/PCRShopBuy/PCRSweep` 日志。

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
