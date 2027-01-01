# MaaPCR 开发手册

本文档描述 MaaPCR 当前的开发路线、目录结构、运行架构、构建流程、功能实现原则、模块职责和后续迭代步骤。

MaaPCR 当前定位：

```text
MaaFramework 源码子项目
+ C++ Agent 主运行时
+ Python 工具层
+ MaaEnd 风格 install/ 发布目录
```

---

## 1. 总体目标

MaaPCR 目标是将 Princess-connection-farm 的业务能力迁移到 MaaFramework 生态中，并采用更适合长期维护的工程结构。

### 1.1 为什么不继续旧 Princess-connection-farm 架构

旧项目主要问题：

- 自动化流程散落在 Python 代码中；
- UI 元素和坐标大量硬编码；
- OpenCV/uiautomator2 执行链路复杂；
- 多进程调度和状态恢复成本高；
- 缺少 MaaFramework 的可视化、Pipeline、资源热更新和客户端生态。

### 1.2 为什么不走纯 Python Agent

M9A 使用 Python Agent + `maafw` pip 包，这适合快速开发，但 MaaPCR 当前希望直接使用本地 MaaFramework 源码并形成类似 MaaEnd 的完整发布目录。

纯 Python Agent 的问题：

- 需要处理 Python binding 的 `maa/bin`；
- 运行环境依赖 Python 和 pip 包；
- 发布包稳定性不如单独 C++ Agent；
- 性能敏感识别和复杂回调不如 C++ 直接。

### 1.3 为什么不使用 Go

MaaEnd 使用 Go + C++ 是非常成熟的模式，但 MaaPCR 当前不希望引入第三种主运行时语言。C++ + Python 的边界更清晰：

- C++：运行时 Agent、自定义 Action/Recognition、高频逻辑；
- Python：离线工具、迁移工具、配置处理、数据生成、低频策略脚本。

---

## 2. 参考项目对比

### 2.1 M9A 模式

```text
assets/interface.json
  -> agent.child_exec = python
  -> agent/main.py
  -> pip install maafw
  -> AgentServer.start_up(socket_id)
```

特点：

- Python Agent；
- 开发门槛低；
- 依赖 Python 运行环境；
- MaaFramework 通过 pip `maafw` 包提供。

适合：快速开发、脚本逻辑较多的项目。

### 2.2 MaaEnd 模式（仅作为参考）

MaaEnd 的核心参考价值是 `install/` 发布目录、内置 `maafw/` 运行时、多 Agent 启动和 CI 构建方式。MaaPCR 借鉴这些工程结构，但不保留 MaaEnd 的 Go Agent 技术栈。

特点：

- 发布包自带 `maafw/`；
- Agent 是编译产物；
- CI 构建完整 install 目录；
- 业务和算法分层明确。

适合：大型项目、稳定发布、多平台分发。

### 2.3 MaaPCR 当前模式

```text
assets/interface.json
  -> agent/cpp-agent
  -> cpp-agent uses MaaAgentServer C API
  -> Pipeline invokes C++ callbacks
  -> Python tools only for offline/helper work
```

特点：

- 接近 MaaEnd 的 install 发布模式；
- 不引入 Go；
- 直接使用 MaaFramework C/C++ API；
- Python 保留为工具层。

---

## 3. 当前模式的额外优势

MaaPCR 当前模式不是简单照搬官方模板，也不是完全照搬 MaaEnd，而是组合了两者优点。

### 3.1 相比官方 Python 模板的优势

官方 MaaPracticeBoilerplate 更偏向 Python Agent + `deps/bin` 模式。MaaPCR 当前模式额外具备：

- C++ Agent 直接对接 MaaFramework C API；
- 不依赖 Python binding 的 `maa/bin`；
- 更适合高频回调、复杂识别和长期发布；
- Python 仍可保留为工具层，不影响运行时稳定性；
- 可以使用 MaaFramework submodule 跟踪源码版本。

### 3.2 相比 MaaEnd Go/C++ 模式的优势

MaaEnd 的 Go + C++ 模式适合大型项目，但 MaaPCR 当前不引入 Go，因此：

- 语言栈更少；
- 构建链更简单；
- 与 MaaFramework 本体更直接；
- C++ 与 Python 的职责边界更清晰。

### 3.3 相比只使用 release 运行时的优势

MaaPCR 同时支持：

```text
third_party/MaaFramework  # 源码 submodule，用于调试和跟进框架

deps/                     # 官方 release 或本地构建产物，用于快速构建

--maafw-install           # 显式指定构建产物，用于 CI 或本地多版本测试
```

这样既可以快速接入官方 release，又可以在需要时深入调试 MaaFramework 源码。

### 3.4 当前是否有程序界面

MaaPCR 当前不自研 GUI。

程序界面来自 MaaFramework 客户端，例如：

- MaaX；
- MXU；
- MaaPiCli；
- 其他兼容 ProjectInterfaceV2 的客户端。

MaaPCR 的基础产物是 ProjectInterface 项目包：

```text
install/interface.json
install/resource/
install/tasks/
install/agent/cpp-agent
```

`install/` 不包含可双击启动的 GUI exe，需要由 MaaX/MXU/MaaPiCli 加载 `install/interface.json`。

如果提供 MXU，可额外生成：

```text
install-mxu/MaaPCR.exe
```

这个 exe 是 `mxu.exe` 复制并重命名后的通用客户端，不是 MaaPCR 自研 GUI。客户端负责展示任务列表、配置控制器、启动任务和显示日志；MaaPCR 的 C++ Agent 作为后台子进程被客户端启动。

---

## 4. 当前目录结构

```text
MaaPCR/
├── CMakeLists.txt
├── README.md
│
├── third_party/
│   └── MaaFramework/                # 本地 MaaFramework 源码链接
│
├── agent/
│   ├── cpp-agent/
│   │   ├── CMakeLists.txt
│   │   └── source/
│   │       ├── main.cpp
│   │       ├── register_all.cpp
│   │       ├── register_all.h
│   │       │
│   │       ├── common/
│   │       │   ├── log_action.cpp/.h
│   │       │   ├── subtask_action.cpp/.h
│   │       │   ├── pipeline_override_action.cpp/.h
│   │       │   └── expression_recognition.cpp/.h
│   │       │
│   │       ├── pcr/
│   │       │   └── pcr_actions.cpp/.h
│   │       │
│   │       └── python_bridge/
│   │           └── PythonBridge.cpp/.h
│   │
│   └── python-tools/
│       ├── maapcr_tools/
│       │   ├── __init__.py
│       │   └── config.py
│       └── scripts/
│           └── print_account.py
│
├── assets/
│   ├── interface.json
│   ├── resource/
│   │   └── pipeline/
│   │       └── Common.json
│   └── tasks/
│       ├── Startup.json
│       ├── DailyReward.json
│       ├── Combat.json
│       ├── Shop.json
│       └── preset/
│           └── DailyFull.json
│
├── config/
│   └── accounts/
│       └── example.json
│
├── docs/
│   ├── ARCHITECTURE.md
│   ├── BUILD.md
│   └── DEVELOPER_MANUAL.md
│
└── tools/
    ├── build_and_install.py
    ├── init_submodules.ps1
    └── verify.py
```

---

## 4. 运行架构

### 4.1 MaaX/MaaPiCli 到 C++ Agent

```text
MaaX / MaaPiCli
  1. 加载 install/interface.json
  2. 加载 install/resource 与 install/tasks
  3. 启动 install/agent/cpp-agent.exe <socket_id>
  4. cpp-agent 注册 CustomAction / CustomRecognition
  5. cpp-agent 调用 MaaAgentServerStartUp(socket_id)
  6. Pipeline 执行时回调 C++ 函数
```

### 4.2 C++ Agent 生命周期

`agent/cpp-agent/source/main.cpp` 的生命周期：

```text
main(argc, argv)
  -> 检查 argv[1] socket identifier
  -> 设置 MaaGlobalOption_LogDir
  -> register_all()
  -> MaaAgentServerStartUp(identifier)
  -> MaaAgentServerJoin()
  -> MaaAgentServerShutDown()
```

### 4.3 Callback 注册

`register_all.cpp` 注册当前所有组件：

```cpp
MaaAgentServerRegisterCustomAction("Log", log_action, nullptr);
MaaAgentServerRegisterCustomAction("SubTask", subtask_action, nullptr);
MaaAgentServerRegisterCustomAction("PipelineOverride", pipeline_override_action, nullptr);
MaaAgentServerRegisterCustomRecognition("Expression", expression_recognition, nullptr);

MaaAgentServerRegisterCustomAction("PCRLogin", pcr_login_action, nullptr);
MaaAgentServerRegisterCustomAction("PCRDailyReward", pcr_daily_reward_action, nullptr);
MaaAgentServerRegisterCustomAction("PCRSweep", pcr_sweep_action, nullptr);
MaaAgentServerRegisterCustomAction("PCRShopBuy", pcr_shop_buy_action, nullptr);
```

---

## 5. install 目录设计

MaaPCR 最终运行目录不是源码目录，而是生成后的安装目录。

基础 ProjectInterface 包：

```text
install/
├── interface.json
├── maafw/
│   ├── MaaFramework.dll
│   ├── MaaAgentServer.dll
│   ├── MaaToolkit.dll
│   └── MaaAgentBinary/
├── agent/
│   └── cpp-agent.exe
├── resource/
├── tasks/
├── config/
└── python-tools/
```

MXU GUI 包：

```text
install-mxu/
├── MaaPCR.exe
├── interface.json
├── maafw/
├── agent/
│   └── cpp-agent.exe
├── resource/
├── tasks/
├── config/
└── python-tools/
```

`install/` 本身没有 GUI exe；`install-mxu/MaaPCR.exe` 只有在提供 MXU 后才会生成。

### 5.1 为什么需要 install/maafw

C++ Agent 不依赖 pip `maafw` 包。它需要 MaaFramework 编译产物：

- Windows: `.dll` + `.lib`；
- Linux: `.so`；
- macOS: `.dylib`；
- MaaAgentBinary 资源目录。

MaaFramework 源码本身不是运行时。必须先构建 MaaFramework，再复制运行时文件到 `install/maafw`。

---

## 6. 构建步骤

### 6.1 初始化 MaaFramework submodule

```powershell
cd D:\CodeSpace\MaaPCR
.\tools\init_submodules.ps1
```

生成：

```text
third_party/MaaFramework
```

### 6.2 构建 MaaFramework

MaaPCR 需要一个 MaaFramework install 目录，形状如下：

```text
<maafw-install>/
├── bin/
├── lib/
└── share/MaaAgentBinary/
```

其中 Windows 至少需要：

```text
bin/MaaFramework.dll
bin/MaaAgentServer.dll
lib/MaaFramework.lib
lib/MaaAgentServer.lib
share/MaaAgentBinary/
```

当前项目提供 `build_maafw` target，可自动下载 MaaDeps 并构建 MaaFramework：

```powershell
cmake -S . -B build
cmake --build build --config Release --target build_maafw
```

生成默认安装目录：

```text
build/maafw-install
```

也可以使用外部已经构建好的 MaaFramework install 目录，或把官方 release / 本地构建产物放入 `deps/`。

### 6.3 构建 MaaPCR

使用默认 MaaFramework install：

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install
```

或者直接使用 CMake target：

```powershell
cmake --build build --config Release --target package_maapcr
```

脚本执行：

1. 编译 `agent/cpp-agent`；
2. 清空并重建 `install/`；
3. 复制 `assets/interface.json`；
4. 复制 `assets/resource`；
5. 复制 `assets/tasks`；
6. 复制 `config`；
7. 复制 `agent/python-tools`；
8. 复制 C++ Agent 到 `install/agent/cpp-agent.exe`；
9. 复制 MaaFramework 运行时到 `install/maafw`；
10. 未跳过时生成 `install-mxu/` 和 `install-cli/`；
11. 如果提供了 MXU，则复制并重命名为 `install-mxu/MaaPCR.exe`。

### 6.4 当前验证状态

当前本机已验证：

```powershell
cmake --build build --config Debug --target cpp-agent
python tools\build_and_install.py --maafw-install build\maafw-install --skip-mxu --skip-cli --config Debug
```

结果：

- MaaDeps 可自动下载；
- MaaFramework 可构建并安装到 `build/maafw-install`；
- `cpp-agent.exe` 可完成链接；
- 基础 `install/` 可生成。

如果出现：

```text
LNK1104: cannot open input file MaaAgentServer.lib
```

说明 MaaFramework install 目录缺少 `lib/MaaAgentServer.lib`，需要先运行 `build_maafw` 或传入有效的 `--maafw-install`。

---

## 7. assets/interface.json 设计

当前 Agent 配置：

```json
"agent": [
    {
        "child_exec": "agent/cpp-agent",
        "child_args": []
    }
]
```

MaaFramework 会自动把 socket identifier 追加传给 Agent，因此 C++ Agent 中通过 `argv[1]` 获取。

> `child_exec` 必须能被操作系统直接解析：Windows 上 `build_and_install.py` 会自动补
> `.exe` 后缀（见 `normalize_agent_exec`）。MaaPiCli 用 `boost::process` 启动子进程，
> 不会自动补后缀，缺 `.exe` 会导致子进程启动失败。

资源配置：

```json
"resource": [
    {
        "name": "CN",
        "label": "官服 / B服",
        "path": [
            "./resource"
        ],
        "controller": [
            "ADB",
            "Win32-Window"
        ]
    }
]
```

> `assets/tasks/*.json` 是 PI 片段（`task` 定义 + `_comment_*` 注释）与 pipeline 节点的
> 混合体。MaaFramework 只从 resource 包的 `pipeline/` 目录加载节点，所以
> `build_and_install.py` 会把 tasks 拆分为纯净 PI 片段（`<install>/tasks/`）与 pipeline 节点
> （`<install>/resource/pipeline/tasks_*.json`，见 `sync_tasks_and_pipelines`）。

当前任务 import：

```json
"import": [
    "tasks/Startup.json",
    "tasks/DailyReward.json",
    "tasks/Combat.json",
    "tasks/Shop.json",
    "tasks/preset/DailyFull.json"
]
```

---

## 8. Pipeline 设计原则

### 8.1 Pipeline 管流程，C++ 管难点

MaaPCR 继承 MaaEnd 的核心原则：

```text
Pipeline JSON: 页面流程、跳转、点击、识别顺序
C++ Callback: Pipeline 难以表达的算法/计算/复杂决策
Python Tools: 离线生成、配置、迁移、统计
```

不要把大段业务流程写进 C++，否则会回到旧 PCR 的硬编码问题。

### 8.2 每一步操作都应有识别依据

推荐：

```text
识别当前界面 -> 点击 -> 识别新界面 -> 下一步
```

避免：

```text
点击固定坐标 -> sleep -> 假设已经跳转
```

### 8.3 尽量减少硬延迟

优先使用：

- 模板识别；
- OCR；
- DirectHit 仅用于测试或纯逻辑节点；
- 等待画面稳定机制。

### 8.4 任务拆分

推荐拆分：

```text
Startup
DailyReward
ShopBuy
SweepStage
Dungeon
Arena
ClanBattle
```

再通过 `SubTask` 组合：

```json
"PCRDailyFullMain": {
    "recognition": "DirectHit",
    "action": "Custom",
    "custom_action": "SubTask",
    "custom_action_param": {
        "sub": [
            "StartGame",
            "DailyReward",
            "ShopBuy",
            "SweepStage"
        ],
        "continue": true,
        "strict": false
    }
}
```

---

## 9. C++ 通用组件说明

### 9.1 Log

用于 Pipeline 中输出调试日志。

```json
{
    "recognition": "DirectHit",
    "action": "Custom",
    "custom_action": "Log",
    "custom_action_param": {
        "level": "info",
        "message": "start daily reward"
    }
}
```

当前实现仅输出 param 内容到 stdout，后续可接入 MaaFramework 日志宏。

### 9.2 SubTask

用于顺序执行多个任务。

参数：

```json
{
    "sub": ["TaskA", "TaskB"],
    "continue": true,
    "strict": false
}
```

当前实现会解析 `sub` 中的字符串并调用：

```cpp
MaaContextRunTask(context, task.c_str(), "{}");
```

后续应增强：

- 等待子任务完成；
- 判断子任务状态；
- 更严格 JSON 解析；
- 传递子任务参数。

### 9.3 PipelineOverride

用于动态覆盖 Pipeline。

当前实现：

```cpp
MaaContextOverridePipeline(context, custom_action_param);
```

因此参数应直接传 MaaFramework 可接受的 patch JSON。

### 9.4 Expression

用于简单表达式识别。

当前支持非常基础的形式：

```text
100 >= 50
1 == 1
10 < 20
```

后续目标：

```text
{StaminaOCR} >= 120
{CoinOCR} > 10000 && {StaminaOCR} >= 120
```

增强方向：

- 从 custom param 中提取 `{NodeName}`；
- 调用 `MaaContextRunRecognition`；
- 解析 detail 中的 OCR 数值；
- 支持 `&&`, `||`, `+`, `-`, `*`, `/`。

---

## 10. PCR 业务组件说明

当前业务组件是占位实现，负责验证架构和注册链路。

### 10.1 PCRLogin

当前行为：输出节点名和参数。

未来职责：

- 根据 account_id 读取账号配置；
- 通过 Pipeline 输入账号/密码；
- 处理登录弹窗；
- 处理服务器选择；
- 处理登录失败和验证码。

注意：账号密码输入流程应该优先用 Pipeline 表达，C++ 只读取配置和注入动态参数。

### 10.2 PCRDailyReward

未来职责：

- 领取任务奖励；
- 领取邮件；
- 领取礼物箱；
- 跳过奖励弹窗。

推荐实现方式：

- Pipeline 负责 UI 跳转和点击；
- C++ 负责判断是否继续、统计领取结果。

### 10.3 PCRSweep

未来职责：

- 识别当前体力；
- 判断扫荡次数；
- 判断是否使用药水/宝石；
- 执行或注入扫荡参数。

### 10.4 PCRShopBuy

未来职责：

- 识别商品名称；
- 识别价格；
- 根据配置判断是否购买；
- 处理刷新。

商店购买非常适合 Pipeline + C++ 决策混合实现。

---

## 11. Python 工具层说明

Python 不作为主 Agent 运行时。

当前包含：

```text
agent/python-tools/maapcr_tools/config.py
agent/python-tools/scripts/print_account.py
```

推荐后续加入：

```text
migrate_constant.py       # 旧 PCR 坐标迁移
pipeline_generate.py      # 生成 Pipeline JSON
image_cropper.py          # 截图裁剪模板
drop_stats.py             # 掉落统计
account_encrypt.py        # 账号配置处理
```

C++ 可以通过 `PythonBridge` 用子进程调用低频 Python 脚本，但不建议初期嵌入 Python 解释器。

---

## 12. 从旧 PCR 迁移的步骤

### 12.1 迁移 UI 元素

旧 PCR 中 `constant.py` 的元素可迁移成 Pipeline 节点：

```python
PCRelement(img="img/foo.png", at=(x1, y1, x2, y2))
```

转换为：

```json
{
    "recognition": "TemplateMatch",
    "template": "foo.png",
    "roi": [x, y, w, h],
    "action": "Click"
}
```

注意旧格式 `(x1, y1, x2, y2)` 需要转换为 MaaFramework ROI `[x, y, w, h]`：

```text
x = x1
y = y1
w = x2 - x1
h = y2 - y1
```

### 12.2 迁移任务流程

旧 Python 流程：

```python
click A
wait B
click C
if D: click E
```

转换为 Pipeline：

```text
RecognizeA -> ClickA -> RecognizeB -> ClickC -> CheckD -> ClickE / Skip
```

### 12.3 迁移复杂逻辑

以下逻辑适合 C++：

- OCR 数值解析；
- 商店购买策略；
- 体力恢复决策；
- 掉落结果分析；
- 多模板/多条件联合识别。

以下逻辑适合 Python 工具：

- 批量生成 Pipeline；
- 图片资源整理；
- 配置文件检查；
- 从旧项目迁移数据。

---

## 13. 开发迭代顺序

### 阶段 0：构建链路跑通

目标：生成可被 MaaX 加载的 `install/`。

任务：

1. 构建 MaaFramework install；
2. `python tools/build_and_install.py --maafw-install <dir>`；
3. MaaX 加载 `install/interface.json`；
4. 运行 `python tools/run_task.py --install install --check` 验证 Agent，再在客户端单独运行 `CheckHome`，不要用有消费操作的 `DailyFull` 做冒烟测试。

### 阶段 1：模板和基础导航

任务：

1. 截取 1280x720 模板；
2. 实现首页识别；
3. 实现返回/关闭弹窗；
4. 实现启动进入主界面。

### 阶段 2：日常奖励

任务：

1. 任务入口识别；
2. 一键领取；
3. 邮件领取；
4. 礼物箱领取；
5. 异常弹窗处理。

### 阶段 3：扫荡

任务：

1. 关卡入口；
2. 体力 OCR；
3. 扫荡券/次数判断；
4. 扫荡结果关闭；
5. 体力恢复策略。

### 阶段 4：商店

任务：

1. 商店入口；
2. 商品 OCR；
3. 价格识别；
4. 策略购买；
5. 刷新逻辑。

### 阶段 5：账号、多设备和发布

任务：

1. 多账号配置；
2. 账号切换；
3. 多设备任务编排；
4. CI 构建；
5. 发布包。

---

## 14. 编码规范

### 14.1 C++

- 使用 C++20；
- 每个 Action/Recognition 分离 `.h/.cpp`；
- 尽量不要在 C++ 写长流程；
- 参数解析失败应返回 false；
- Callback 不应抛异常越过 C API 边界；
- 高频路径避免启动 Python 子进程。

### 14.2 Pipeline JSON

- 节点命名使用 PascalCase 或功能前缀；
- 一个任务文件只负责一个功能域；
- `next` 尽量覆盖可能状态；
- 不要依赖固定 sleep；
- ROI 统一基准 1280x720。

### 14.3 Python 工具

- 工具脚本必须能独立运行；
- 不依赖 MaaFramework runtime；
- 输入输出尽量 JSON 化；
- 不保存账号明文到日志。

---

## 15. 常见问题

### 15.1 为什么源码里有 MaaFramework 但仍然不能链接

`third_party/MaaFramework` 是源码，不是编译产物。C++ Agent 链接需要：

```text
MaaAgentServer.lib
MaaFramework.lib
```

运行需要：

```text
MaaAgentServer.dll
MaaFramework.dll
MaaAgentBinary/
```

### 15.2 为什么不直接在 C++ 里加载 ./maafw

C++ Agent 本身需要先被系统加载并链接到 MaaAgentServer/MaaFramework。除非改成显式 `LoadLibrary` + 函数指针，否则仍需要链接导入库。

当前实现选择更简单的链接方式。

### 15.3 能不能后续改成动态加载

可以。后续可以实现：

```text
LoadLibrary("maafw/MaaAgentServer.dll")
GetProcAddress("MaaAgentServerStartUp")
```

这样 C++ Agent 编译时不需要 `.lib`，但代码复杂度会上升。

### 15.4 Python Bridge 什么时候用

只在低频复杂决策中使用，例如：

- 复杂商店购买策略；
- 离线数据查询；
- 生成临时 Pipeline patch；
- 大量配置读取和校验。

不要在每帧识别中调用 Python。

---

## 16. 当前完成度

已完成：

- C++ Agent 架构；
- Callback 注册；
- 通用组件骨架；
- PCR 业务组件占位；
- Python 工具层；
- MaaEnd 风格 install 构建脚本；
- 本地 MaaFramework 源码链接；
- `build_maafw` 自动下载 MaaDeps 并构建 MaaFramework；
- `cpp-agent.exe` 可在本地完成链接；
- 基础 `install/` 可生成；
- 文档和验证脚本。

待完成：

- MXU release 获取/打包流程；
- `install-cli/` 独立 CLI 启动器封装；
- 真实 PCR 模板资源；
- 真实 Pipeline 流程；
- 业务 Action 实现；
- 自动化测试和 CI。
