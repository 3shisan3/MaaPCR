# 战斗轴复现（手操回放）

MaaPCR 支持把一场 PCR 战斗中的手操录成「轴文件」，之后自动复现；也可以直接
使用别人分享的轴文件。对应 `note.txt` 里的「复现指定好的战斗流程」。

---

## 1. 时间基准：游戏内倒计时，不是墙钟

这是整套设计的核心决定。

**不用墙钟毫秒**，因为不同设备 / 模拟器的墙钟精度不可靠——帧率、CPU 调度、
后台负载都会让实际执行时刻漂移，30 秒的轴末尾可能偏出几百毫秒。

**用游戏内倒计时**（战斗界面的 `1:30 → 0:00`）作为基准：

- 模拟器卡顿时游戏计时器也跟着慢，两者自动保持同步；
- 倒计时是游戏的权威时钟，跨设备、跨倍速都一致；
- 代价是需要 OCR 读取，有 100–300ms 的轮询粒度——但这正好匹配
  「秒级 + 秒内顺序」的实际手操写法。

所以轴的主力写法是：

```json
{ "at": "1:20", "unit": "5", "gap": 300 },
{                "unit": "2"              }
```

意思是「倒计时到 1:20 时先点 5 号，隔 300ms 再点 2 号」。

---

## 2. 四种触发方式

| 触发 | 写法 | 用途 |
|---|---|---|
| **游戏倒计时** | `"at": "1:20"` | **主力**。OCR 读倒计时，到点执行 |
| **图像条件** | `"when": { ... }` | 看到某个画面再动作，不依赖时间 |
| **相对延时** | `"after": 800` | 秒内微调，相对上一步的墙钟延时 |
| **立即** | 都不写 | 紧接上一步，靠数组顺序表达先后 |

优先级：`when` > `at` > `after` > 立即。

### 秒内顺序怎么表达

同一秒里的多次操作，靠 **数组排列** + **`gap`** 控制：

```json
"steps": [
    { "at": "1:20", "unit": "5", "gap": 300, "note": "先 5 号" },
    {               "unit": "2", "gap": 200, "note": "再 2 号" },
    {               "unit": "3",             "note": "最后 3 号" }
]
```

`gap` 是本步执行**后**的强制等待，用来避免点击被游戏合并。

### 图像条件

```json
{
    "when": {
        "template": "arena/battle_skip.png",
        "roi": [1100, 600, 170, 100],
        "threshold": 0.8,
        "timeout": 15000,
        "on_timeout": "skip"
    },
    "unit": "1"
}
```

- `template` / `text` — 模板匹配或 OCR，可以是字符串或数组；
- `roi` — 识别区域，按轴的 `resolution` 基准；
- `timeout` — 等待条件成立的最长时间；
- `on_timeout` — `skip` 跳过本步继续 / `abort` 中止整条轴。

---

## 3. 入场状态：开关与编队

轴写的是「1:20 点 3 号技能」。三件事会让这条指令的含义跑偏：

1. **自动开着** —— 游戏自己选技能自己打，和轴抢同一批按钮。
2. **立即发动状态不对** —— 同一次点击是「立刻放 UB」还是「进队列」，效果完全不同。
3. **编队角色不对** —— 换了队、编组被覆盖、上次任务留了别的队。
   PCR 的站位由角色属性自动决定，所以**只要角色集合对，站位就是对的**；
   但角色错了整条轴就错，而且不会报错，只会静默打崩。

### 3.1 两个开关（`state`）

战斗界面右侧有**两个互相独立的圆形按钮**，都是 **蓝底 = 启用 / 白底 = 停用**：

```text
        ┌─────────┐
        │ 立即发动 │  ← 逐角色设置，这个按钮是五个角色的「与」
        └─────────┘
        ┌─────────┐
        │  自动   │  ← 游戏自己选技能自己打
        └─────────┘
```

#### 自动

```json
"auto": {
    "want": "off",
    "roi": [1183, 532, 70, 70],
    "label": ["自动", "自動", "AUTO"],
    "on_lower": [95, 90, 90],
    "on_upper": [130, 255, 255],
    "on_count": 400
}
```

| 字段 | 说明 |
|---|---|
| `want` | `off` / `on` / `any`（不管）。手写轴通常 `off` |
| `roi` | 按钮区域。**中心点会被用作点击位置** |
| `label` | 各服文字写法，用于确认按钮确实在 `roi` 里 |
| `on_lower` / `on_upper` | **蓝底**的 HSV 区间。必填 |
| `on_count` | 落在区间内的像素数阈值 |

**为什么用颜色而不是模板**：「自动」二字在开关两种状态下都画在按钮上，
识别文字只能确认按钮存在，分不出开没开。区分靠的是**背景色**。

**为什么 `label` 用 OCR 列多写法**：国服「自动」、台服「自動」、部分版本
"AUTO"。一个 `["自动","自動","AUTO"]` 跨服通用，不用维护多套图片。

#### 立即发动（逐角色）

这是**每个角色独立**的设置，比一个全局开关复杂：

- 角色头顶的**气泡** = 该角色已启用立即发动
- 右侧**全局按钮** = 五个角色的**与**，只要有一个没启用就显示 off（白底）
- 点**全局按钮** = 一次性设置所有角色
- 点**角色头像** = 只切换该角色

对轴的影响：轴点击角色 N 时，隐含假设 N 的立即发动处于录制时那个状态。
如果录制时是关的（需手点才放 UB）、回放时变成开的，游戏已经自己放掉了，
轴那一下就**打空或误触发下一个技能**。

**全体状态一致**时只写 `global`，一次点击搞定：

```json
"instant_ub": {
    "global": {
        "want": "on",
        "roi": [1183, 430, 70, 70],
        "label": ["立即发动", "立即發動"],
        "on_lower": [95, 90, 90],
        "on_upper": [130, 255, 255]
    },
    "bubble_offset": [-10, -120, 90, 60],
    "bubble_label": ["立即发动", "立即發動"]
}
```

**混合状态**时必须写 `per_unit` 逐角色校验：

```json
"instant_ub": {
    "per_unit": { "1": "off", "2": "on", "3": "on", "4": "on", "5": "on" },
    "bubble_offset": [-10, -120, 90, 60],
    "bubble_label": ["立即发动", "立即發動"],
    "allow_unit_fix": false
}
```

| 字段 | 说明 |
|---|---|
| `global` | 全局按钮，同 `auto` 的字段结构 |
| `per_unit` | 键必须是 `units` 表里的别名，值 `off` / `on` |
| `bubble_offset` | 气泡相对该角色点击位置的 `[dx, dy, w, h]`。一组数值适用于全部五个 |
| `bubble_label` | 气泡文字的各服写法 |
| `allow_unit_fix` | 逐角色状态不符时是否允许点角色头像纠正。**默认 false** |

**为什么 `allow_unit_fix` 默认关**：纠正单个角色要点他的头像，而**点角色会
顺带放掉已充能的 UB**。默认只报告并中止，让你手动设置好，比自动纠正时误放
一个 UB 更安全。确认可接受再开。

**为什么混合状态不能只看全局按钮**：全局按钮是「与」的结果，它显示 off
只说明「至少有一个角色没启用」，说不出是哪个。而轴恰恰关心具体某个角色。

#### 加载期矛盾检测

`global` 和 `per_unit` 可能互相矛盾，这类笔误在加载时就被拦住：

```text
state.instant_ub: global wants "on" but per_unit["1"] wants "off";
the global button is on only when every character is on
```

同样会拦住的：`per_unit` 引用了 `units` 里不存在的别名、写了 `per_unit`
但漏了 `bubble_offset`、`on_lower`/`on_upper` 通道数不一致。

#### 执行顺序

先 `auto` 再 `instant_ub`。因为设置立即发动可能要点角色，而在「自动」还开着
的时候点角色会和游戏自己的出手抢时机。

### 3.2 编队校验（`party`）

```json
"party": {
    "roi": [250, 520, 700, 120],
    "threshold": 0.75,
    "members": [
        { "template": "party/可可萝.png",   "name": "可可萝" },
        { "template": "party/佩可莉姆.png", "name": "佩可莉姆" }
    ],
    "try_presets": [1, 2],
    "abort_on_mismatch": true
}
```

| 字段 | 说明 |
|---|---|
| `roi` | 上场角色头像所在区域。角色在**该区域内任意位置**命中即算通过 |
| `threshold` | 头像匹配阈值，默认 0.75 |
| `members[].template` | 该角色可接受的头像，可以是数组（同角色不同皮肤） |
| `members[].name` | 角色名，只用于日志可读性 |
| `try_presets` | 角色不齐时依次尝试的预设编组槽位。留空 = 只校验不切换 |
| `abort_on_mismatch` | 全都找不到时是否中止。默认 `true` |

**只校验「角色是否在场」，不校验站位**。这不是偷懒——PCR 按角色属性排站位，
站位是角色集合的函数，额外校验站位只会增加一层我可能算错的间接映射。

**只需声明关键角色**，不必凑满五个。如果轴的成立只依赖某两个角色的位置，
就只写那两个。

执行逻辑：

```text
校验当前编队
  ├─ 角色都在 → 继续
  └─ 有缺失 → 依次点 try_presets 的预设槽位，每换一个重新校验
                ├─ 某个齐了 → 继续
                └─ 全都不齐 → abort_on_mismatch ? 中止 : 照常回放（有风险）
```

### 3.3 裁头像模板

**不能复用碎片商店的角色图标** —— 那是 90×76 的商店缩略图，和编队界面的
头像在尺寸、边框、等级角标上都不同。用 `tools/crop_party.py` 自己裁：

```powershell
# 1. 把队配好，停在战斗前的编队确认界面
# 2. 先标定 ROI（反复调到红框各自框住一个头像）
python tools\crop_party.py --roi 250,520,700,120 --preview

# 3. 确认无误后裁剪 + 命名（只给需要校验的角色命名，其余回车跳过）
python tools\crop_party.py --roi 250,520,700,120 --names 优衣,可可萝,,,佩可莉姆
```

输出到 `assets/resource/image/party/<名字>.png`，并打印可直接粘贴的
`party` 配置块。

### 3.4 能做到什么程度

**能做的**：
- 锁定「立即发动」和「自动」两个开关的状态
- 校验期望角色是否在场
- 在若干**预设编组槽位**之间轮换，找到角色齐的那个

**不能做的**：
- 从角色仓库里逐个挑人自动组队 —— 编组界面的角色缩略图小、有角标遮挡、
  还可能要翻页搜索，全自动组队不可靠，不如让你自己把队存进预设槽位
- 校验等级 / 星级 / 专武 / 装备 —— 只看头像，认不出这些

实际工作流：**把常用队配好存在预设槽位 1~5，轴里写 `try_presets`，
工具负责确认现在上场的确实是那队、且两个开关都在对的状态**。

### 3.5 标定（必做）

`config/battle/example.json` 里所有坐标都是**按一张 B 站录屏估算的**，
直接用大概率不准。第一次用之前必须在自己的环境上标定这几组：

| 要标的 | 怎么标 |
|---|---|
| `timer_roi` | 框住右上角倒计时数字 |
| `units` | 五个技能框的中心点 |
| `state.*.roi` | 右侧两个圆形按钮 |
| `state.*.on_lower/on_upper` | 分别在开关**开启**和**关闭**时取按钮的 HSV，找能区分两者的区间 |
| `party.roi` | 五个角色头像所在的行 |

工具：MaaFramework 自带的 ImageCropper（`third_party/MaaFramework/tools/ImageCropper/`，
有 `colormatcher.py` 专门用来取 HSV），或 VSCode 的 Maa Pipeline Support 插件。

标完先跑 **BattleReplayDryRun**，它会把每个 ROI 和点击位置打印出来核对。

---

## 4. 轴文件格式（v2）

位置：`config/battle/*.json`，Schema：`config/battle/axis.schema.json`。

```json
{
    "name": "露娜塔 EX3 三保一",
    "author": "某位大佬",
    "version": 2,
    "server": "CN",
    "resolution": [1280, 720],
    "timer_roi": [1090, 20, 150, 50],
    "poll_interval": 200,
    "units": {
        "1": [262, 590], "2": [417, 590], "3": [578, 590],
        "4": [726, 590], "5": [888, 590]
    },
    "state": {
        "auto": { "want": "off", "roi": [1183, 532, 70, 70], "label": ["自动","自動","AUTO"],
                  "on_lower": [95,90,90], "on_upper": [130,255,255] },
        "instant_ub": {
            "global": { "want": "on", "roi": [1183, 430, 70, 70], "label": ["立即发动"],
                        "on_lower": [95,90,90], "on_upper": [130,255,255] },
            "bubble_offset": [-10, -120, 90, 60], "bubble_label": ["立即发动"]
        }
    },
    "party": {
        "roi": [250, 520, 700, 120],
        "members": [ { "template": "party/可可萝.png", "name": "可可萝" } ],
        "try_presets": [1, 2]
    },
    "steps": [
        { "at": "1:20", "unit": "5", "gap": 300 },
        {               "unit": "2" },
        { "at": "1:12", "unit": "3" },
        { "when": { "template": "xxx.png", "timeout": 15000 }, "unit": "1" },
        { "after": 800, "unit": "4" }
    ]
}
```

### 顶层字段

| 字段 | 说明 |
|---|---|
| `version` | 必须为 `2` |
| `resolution` | 录制时的基准分辨率，回放时按设备实际分辨率**等比缩放** |
| `timer_roi` | 倒计时的 OCR 区域 `[x, y, w, h]`。**必须按自己的截图标定** |
| `poll_interval` | 读倒计时 / 检测条件的轮询间隔（毫秒），默认 200 |
| `units` | 技能位坐标别名表。步骤里写 `"unit": "3"` 即可，比裸坐标可读 |
| `state` | 入场状态：自动 + 立即发动（逐角色）。见 §3.1 |
| `party` | 编队校验。见 §3.2。省略则不校验（有风险） |

### 步骤字段

| 字段 | 说明 |
|---|---|
| `at` | 等倒计时到达该值，格式 `"M:SS"` 或 `"SS"` |
| `after` | 相对上一步的延时（毫秒） |
| `when` | 图像 / OCR 条件 |
| `unit` | 引用 `units` 表的别名 |
| `target` | `[x, y]` 坐标，与 `unit` 二选一（同时存在时 `target` 优先） |
| `hold` | 长按毫秒数 |
| `swipe_to` | 滑动终点 |
| `gap` | 本步执行后的强制等待（毫秒） |
| `note` | 说明，会打进日志 |

### 解析期校验

加载轴时会做这些检查，不合法直接报错：

- `version` 必须是 2；
- 每一步必须能解析出坐标（有 `target` 或可解析的 `unit`）；
- **`at` 必须单调不增** —— 倒计时只会递减，先等 `1:10` 再等 `1:20` 永远不会成立，
  这类笔误会在加载时就被拦住并指出是第几步；
- `party.members` 每项至少要有一个模板，最多 5 个成员；
- 声明了 `party.members` 就必须给 `party.roi`；
- `party.try_presets` 里的预设编号必须在 1~5；
- 设了某个开关的 `want` 就必须给它的 `roi` 和 `on_lower`/`on_upper`；
- `on_lower` 和 `on_upper` 的通道数必须一致；
- `instant_ub.per_unit` 的键必须是 `units` 里存在的别名，值不能是 `any`；
- 写了 `per_unit` 就必须给 `bubble_offset`；
- `global` 与 `per_unit` 不能互相矛盾（全局是「与」的结果）。

---

## 5. 录制

工具：`tools/record_battle.py`。同时采集两路数据再合并：

1. **触摸事件** — `adb shell getevent -lt` 解析「按下 → 抬起」；
2. **游戏倒计时** — 后台定期 `adb exec-out screencap` + OCR，建立
   「墙钟 → 剩余秒数」映射。

合并后每个触摸都能标出它发生在倒计时的哪一秒，输出成 `at`；同一秒内的后续
操作自动用 `after` 表达。落在技能框附近的点击会自动写成 `unit` 而不是裸坐标。

### 5.1 完整录制

```powershell
python tools\record_battle.py --out config\battle\my_axis.json --name "露娜塔EX3"
```

需要 OCR 依赖：

```powershell
pip install pytesseract pillow
# 另需安装 Tesseract 本体并加入 PATH
```

依赖不全时会自动降级成「只录相对时序」并给出提示。

### 5.2 不做 OCR，只录相对时序

```powershell
python tools\record_battle.py --no-ocr --out config\battle\my_axis.json
```

输出的轴全是 `after`，之后**手工把关键步骤改成 `at "M:SS"`**——这是最常用的
工作流：先录一遍拿到操作顺序和大致间隔，再对着录像把关键节点标成倒计时锚点。

### 5.3 离线转换

```powershell
adb shell getevent -lt > raw.txt
python tools\record_battle.py --from-log raw.txt --source-resolution 1280x720
```

`--from-log` 无法回溯采集倒计时，会自动按 `--no-ocr` 处理。

### 5.4 常用参数

```powershell
--serial 127.0.0.1:16384          # 多开时指定设备
--base 1280x720                   # 轴基准分辨率（默认）
--source-resolution 1920x1080     # 源坐标空间；实时模式自动查询
--timer-roi 1090,20,150,50        # 倒计时 OCR 区域
--timer-interval 0.5              # 倒计时采样间隔（秒）
--no-ocr                          # 不采集倒计时
--hold-threshold 250              # 超过多少毫秒算长按
--swipe-threshold 40              # 移动多少像素算滑动
--dry-run                         # 只打印不写文件
```

### 5.5 录制的坑

- **触摸坐标不等于屏幕坐标**：部分设备的触摸空间是 `32767x32767`。脚本先用
  `getevent -p` 读 `ABS_MT_POSITION_X/Y` 的 max 换算，读不到再退回 `wm size`。
  换算不对时手动传 `--source-resolution`。
- **模拟器支持度不一**：MuMu / 雷电 / 夜神通常可用；部分模拟器需要 root
  或不支持 `getevent`。
- **`timer_roi` 必须自己标定**：默认值只是参考。用 MaaFramework 的
  ImageCropper 或 Maa Pipeline Support 插件在自己的截图上量。

---

## 6. 回放

### 6.1 任务入口

| 任务 | 说明 |
|---|---|
| **BattleReplay** | 确认已在战斗界面 → 按轴执行 |
| **BattleReplayDryRun** | 不碰设备，只打印执行计划。用来校验轴文件 |

GUI 配置项：**战斗轴文件**、**轮询间隔**（100–500ms）。

注意**没有**「锚点补偿」和「倍速」选项——绑定游戏计时器后这两者天然免疫：
倍速只是让倒计时走得快，`at` 判定不受影响。

### 6.2 先跑 DryRun

```text
[MaaPCR][PCRBattleReplay] party check: 1 member(s), threshold 0.75, roi [250,520,700,120]
[MaaPCR][PCRBattleReplay]   expects party/可可萝.png  # 可可萝
[MaaPCR][PCRBattleReplay]   will try presets: 1 2
[MaaPCR][PCRBattleReplay]   on mismatch: abort
[MaaPCR][PCRBattleReplay] state check: 自动 must be off (white), roi [1183,532,70,70], tap at (1218,567)
[MaaPCR][PCRBattleReplay] state check: 立即发动(全局) must be on (blue), roi [1183,430,70,70], tap at (1218,465)
[MaaPCR][PCRBattleReplay] #0 [timer] wait countdown 1:20 -> click (578,590) +gap 300ms  unit=5
[MaaPCR][PCRBattleReplay] #1 [now] immediately -> click (417,590)  unit=2
[MaaPCR][PCRBattleReplay] #2 [timer] wait countdown 1:12 -> click (578,590)  unit=3
[MaaPCR][PCRBattleReplay] #3 [when] wait condition (timeout 15000ms, skip) -> click (262,590)  unit=1
[MaaPCR][PCRBattleReplay] #4 [after] wait 800ms -> click (726,590)  unit=4
```

DryRun 会把两个开关算出来的**点击位置**打印出来，这是检查 `roi` 标定对不对的
最快方法。用了 `per_unit` 时还会逐个打印气泡 ROI。

也可以用独立校验器离线检查轴文件（不需要设备）：

```powershell
cd agent\cpp-agent\source\battle\tools
cl /std:c++20 /EHsc axis_check.cpp ..\axis.cpp
.\axis_check.exe ..\..\..\..\..\config\battle\example.json
```

它会打印解析结果并对不合法的轴报出具体原因，适合放进 CI。

### 6.3 实战日志

```text
[MaaPCR][PCRBattleReplay] party check passed (1 member(s) found)
[MaaPCR][PCRBattleReplay] 自动 is off (white) as required
[MaaPCR][PCRBattleReplay] 立即发动(全局) is on (blue) as required
[MaaPCR][PCRBattleReplay] #0 [timer] @1:20 click (578,590)  unit=5
[MaaPCR][PCRBattleReplay] #1 [now] click (417,590)  unit=2
[MaaPCR][PCRBattleReplay] #3 [when] condition timed out, skipping
[MaaPCR][PCRBattleReplay] done: 4 executed, 1 skipped, of 5 steps
```

开关状态不对时会自动切换：

```text
[MaaPCR][PCRBattleReplay] 自动 is on, axis wants off; tapping
[MaaPCR][PCRBattleReplay] 自动 is off (white) as required
```

逐角色状态不符时，默认只报告并中止：

```text
[MaaPCR][PCRBattleReplay] 立即发动 unit 1: on (axis wants off)
[MaaPCR][PCRBattleReplay] 立即发动 mismatch on unit(s): 1
[MaaPCR][PCRBattleReplay] aborting: fixing this taps characters, which fires a ready UB.
                          Set the state by hand, or opt in with "allow_unit_fix": true
```

标定不对时会明确指出：

```text
[MaaPCR][PCRBattleReplay] 自动: label not found in roi; check the roi and the "label" spellings for this server
```

角色不齐时会先尝试切预设：

```text
[MaaPCR][PCRBattleReplay] party mismatch, trying preset 1
[MaaPCR][PCRBattleReplay] preset 1 has the expected party
[MaaPCR][PCRBattleReplay] party check passed (1 member(s) found)
```

全都不齐就中止，并列出缺哪些角色：

```text
[MaaPCR][PCRBattleReplay] party check failed, missing: [可可萝]
[MaaPCR][PCRBattleReplay] aborting: the axis expects a specific party
```

条件步骤超时被跳过是**预期行为**（`on_timeout: skip`），只要有步骤执行过
Action 就返回成功。一步都没跑才算失败。

### 6.4 内联轴

不想建文件时可以把轴内联进 pipeline：

```json
{
    "recognition": "DirectHit",
    "action": "Custom",
    "custom_action": "PCRBattleReplay",
    "custom_action_param": {
        "axis_inline": {
            "version": 2,
            "resolution": [1280, 720],
            "timer_roi": [1090, 20, 150, 50],
            "units": { "3": [578, 590] },
            "steps": [ { "at": "1:20", "unit": "3" } ]
        }
    }
}
```

`axis_inline` 优先于 `axis`。

---

## 7. 使用别人分享的轴

轴文件是纯 JSON，可以直接分享。收到后：

1. 放进 `config/battle/`；
2. 检查 `resolution` / `server` / `timer_roi` 是否匹配自己的环境；
3. **`timer_roi` 大概率要改** —— 不同服 / 不同模拟器的 UI 位置有差异；
4. 跑 **BattleReplayDryRun** 看计划是否合理；
5. 实战验证。

`resolution` 会自动等比缩放，1280×720 录的轴能在 1080p 上跑。但如果对方的
UI 布局不同（不同服的技能框位置），缩放救不了，得手改 `units`。

---

## 8. 当前限制

- **轮询粒度**：`at` 的判定精度取决于 `poll_interval`（默认 200ms）+ 一次
  截图 OCR 的耗时。想更精确可以降到 100ms，代价是更高的截图频率。
- **OCR 漏冒号会按位置解读**：倒计时读成 `130` 时按 `1:30`（90 秒）处理，
  而不是 130 秒。若当成裸秒数，`1:30` 会被读成 `2:10`，而触发条件是
  「倒计时 ≤ 目标」，后续步骤就会一直等不到而空转到超时。
  注意轴文件里**手写**的 `"at": "90"` 仍按字面 90 秒处理——手写值是
  作者的本意，不做重解读。
- **倒计时读不到时会重试**：过场动画、技能特效遮挡都可能让 OCR 失败，
  这时只是继续轮询，不会误触发。但如果整场都读不到（`timer_roi` 标错），
  会等到 5 分钟上限后跳过该步。
- **编队校验只认头像**：认不出等级、星级、专武、装备。同一角色不同皮肤需要
  在 `template` 里列多个模板。
- **不校验站位**：PCR 站位由角色属性自动决定，角色对了站位就对了。
- **不能自动组队**：只能在预设编组槽位之间轮换，没法从角色仓库里挑人。
- **开关判定依赖 HSV 标定**：`on_lower`/`on_upper` 必须在自己的截图上量。
  示例值是按一张 B 站录屏估算的，直接用大概率不准。
- **逐角色纠正会误放 UB**：点角色头像切换立即发动时，若该角色 UB 已充能就会
  放出去。所以 `allow_unit_fix` 默认关闭。
- **不做战斗中的动态策略**：轴是固定的，不会因为「角色倒了」改变打法。
  需要保命判断时配合 `ToolCharSurvive`（角色倒下暂停）。
- **只支持单指操作**：多指同按（PCR 基本用不到）未实现。
- **`when` 条件是「等待成立」而非「持续监控」**：条件成立后执行一次就往下走。

---

## 9. 相关文件

| 路径 | 说明 |
|---|---|
| `config/battle/axis.schema.json` | 轴文件 JSON Schema |
| `config/battle/example.json` | 四种触发方式 + 站位校验的格式示例 |
| `assets/tasks/BattleReplay.json` | Pipeline 与任务入口 |
| `agent/cpp-agent/source/battle/axis.{h,cpp}` | 轴解析器 + 校验 |
| `agent/cpp-agent/source/battle/party.h` | 编队 / 入场状态数据结构 |
| `agent/cpp-agent/source/battle/tools/axis_check.cpp` | 轴文件离线校验器（不依赖设备） |
| `agent/cpp-agent/source/battle/battle_replay_action.{h,cpp}` | 回放 Action |
| `tools/record_battle.py` | 手操录制工具 |
| `tools/crop_party.py` | 编队头像裁剪工具 |
