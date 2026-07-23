# MaaPCR 开发路线图

## 当前状态（迁移已完成）

**所有 46 份 Rino 参考 pipeline 已 100% 迁移到 MaaPCR 架构**：43 个任务入口、25 份 task JSON、26 个功能域、270 张 PNG 模板。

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
| AutoActivity / SideActivity | `ActivityAdvanced.json` | **占位**：目前只调用 DailyActivity |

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

### Preset

| 任务 | 说明 |
|---|---|
| DailyFull | 一键完整日常，SubTask 串起 22 个子任务 |

### 关键机制

- **12 个 interface option** × **123 case**：碎片商店的三卡槽 × 32 角色 + 三档刷新次数策略，全部通过 `pipeline_override` 注入到通用 `PCRFragmentSlot1/2/3` + `PCRFragmentRefreshDispatch` 节点。
- **C++ 侧**：`common/param_utils.{h,cpp}` + 4 个 PCR 业务 Action（`PCRLogin` / `PCRDailyReward` / `PCRSweep` / `PCRShopBuy`）解析参数并结构化日志。

### 下一步优先级

1. **真机冒烟**：跑 `DailyFull` 端到端验证 22 个子任务的循环阈值、pipeline 节点分派、超时。
2. **深化剩余占位**：
   - `AutoActivity` / `SideActivity`（当期活动 / 支线活动）— 目前只调用 DailyActivity，Rino 的 `gameActivities_task.json` (257 行) / `gameActivities_arc_task.json` (433 行) 是最复杂的两份，需要单独 pipeline 化，涉及队伍编组、支线 BOSS 位置、活动剧情解放等状态机；
   - `Cruise` 目前跑通了骰子 + 事件循环，但没启用"吃料理"分支（node 已就位但没接入 option）；
   - `Story*` 5 个入口共享 dispatch，实测可能需要按剧情类型微调 skip 时序。
3. **C++ 侧真业务**：
   - `PCRSweep` 接入体力 OCR + `Expression` 表达式 `{StaminaOCR} >= 12`；
   - `PCRShopBuy` 加商品名 OCR + 价格判断，替代当前"全选一次购买"；
   - `Expression` 从 `100 >= 50` 扩展到 `{NodeName}` 表达式解析。
4. **迁移工具优化**：`tools/import_from_rino.py` 加 `--diff` 模式对比 Rino 上游 pipeline 的变更。

参考素材导入命令（Rino 上游有更新时）：

```powershell
python tools\import_from_rino.py           # 增量同步
python tools\import_from_rino.py --clean   # 重置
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
