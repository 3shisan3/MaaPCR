# Go 在 MaaPCR 架构中的价值与后续使用可能性

MaaPCR 当前主线是：

```text
C++ Agent + Python 工具层
```

不使用 Go 作为当前运行时。但 Go 仍然有明确的工程价值，尤其是在 MaaEnd 这类项目中已经验证过。因此本文记录 Go 的优势、劣势、适用场景，以及 MaaPCR 后续是否需要引入 Go 的判断标准。

---

## 1. 当前为什么不使用 Go

MaaPCR 当前不使用 Go 的主要原因是：

1. 已经决定使用 C++ 直接对接 MaaFramework；
2. 项目本身已经引入 MaaFramework 源码 submodule；
3. C++ Agent 可以直接使用 MaaAgentServer C API；
4. Python 已足够承担工具层、迁移、配置、生成任务；
5. 引入 Go 会增加第三套主语言和构建链；
6. 当前阶段更重要的是跑通 MaaFramework、Pipeline、PCR 资源和业务流程。

也就是说，Go 不是不好，而是当前阶段引入 Go 的收益还不足以抵消复杂度。

---

## 2. Go 的优势

### 2.1 单二进制部署简单

Go 的最大优势之一是：

```text
源码 -> 一个可执行文件
```

相比 Python：

- 不需要用户安装 Python；
- 不需要虚拟环境；
- 不需要 pip 依赖；
- 不容易受系统 Python 版本影响。

相比 C++：

- 标准库更完整；
- 常见文件、JSON、HTTP、并发、日志功能更易写；
- 构建脚本和平台差异通常更少。

### 2.2 工程代码写起来比 C++ 轻

Go 很适合写：

- 配置解析；
- JSON 参数解析；
- 状态机；
- 业务策略；
- 日志；
- 文件读写；
- HTTP 请求；
- 并发任务调度。

这些在 C++ 中也能写，但代码量和心智负担更高。

### 2.3 并发模型好

Go 的 goroutine 和 channel 适合处理：

- 多任务状态监控；
- 多设备状态上报；
- 后台统计；
- 异步日志；
- HTTP API；
- 长时间等待但不能阻塞主回调的逻辑。

如果 MaaPCR 后续支持多账号、多设备、大量后台任务，Go 会有优势。

### 2.4 强类型但开发效率高

Go 比 Python 更容易在编译期发现错误；比 C++ 更少模板/ABI/内存管理负担。

对于业务层来说，Go 是一个折中：

```text
比 Python 稳定
比 C++ 轻量
```

### 2.5 MaaEnd 已验证该模式

MaaEnd 已经证明：

```text
Go Service + MaaFramework Go Binding + install/maafw
```

是可行且适合大型 Maa 项目的。

MaaEnd 中 Go 负责大量业务模块：

- 自动购物；
- 资源转移；
- 实时辅助；
- 地图追踪；
- 状态判断；
- 多种自定义识别和动作。

这说明 Go 很适合 MaaFramework 的 Agent 扩展层。

---

## 3. Go 的劣势

### 3.1 又多一套语言栈

MaaPCR 当前已有：

```text
C++
Python
JSON Pipeline
CMake
MaaFramework
```

如果再加入 Go，会变成：

```text
C++
Go
Python
JSON Pipeline
CMake
Go modules
MaaFramework
```

这会增加：

- 开发者学习成本；
- CI 配置成本；
- 依赖维护成本；
- 项目结构复杂度。

### 3.2 MaaFramework C++ 源码已经在项目内

既然 MaaPCR 已经通过 submodule 引入 MaaFramework，C++ Agent 可以直接对接 C API。此时再走 Go Binding，会多一层封装。

当前主线目标是“更直接使用 MaaFramework”，所以 C++ 更符合这个方向。

### 3.3 跨语言边界会变复杂

如果同时存在：

```text
C++ Agent
Go Service
Python Tools
```

那么需要明确：

- 谁是主 Agent？
- 是否多个 Agent 同时注册 callback？
- 同名 custom_action 如何避免冲突？
- 状态共享放在哪里？
- 配置由谁读取？

如果没有清晰边界，项目会变复杂。

### 3.4 当前 PCR 业务不一定需要 Go

公主连结这类游戏的自动化主要是：

- UI 导航；
- 模板匹配；
- OCR；
- 扫荡；
- 商店；
- 日常领取；
- 账号切换。

这些大部分可以由：

```text
Pipeline + C++ Callback + Python Tool
```

完成。除非后续功能变得非常复杂，否则 Go 不是刚需。

---

## 4. Go 适合在 MaaPCR 中承担什么角色

如果后续引入 Go，建议不要替代 C++ Agent 主线，而是作为“可选业务服务层”。

推荐角色：

### 4.1 长生命周期业务服务

例如：

- 本地 HTTP API；
- Web UI 后端；
- 多账号任务队列；
- 多设备状态监控；
- 任务历史记录服务；
- 统计数据库服务。

这些更像后台服务，不适合写在 C++ callback 里。

### 4.2 复杂策略引擎

例如：

- 根据库存、体力、活动时间动态规划刷图；
- 自动选择最优关卡；
- 商店购买策略；
- 活动资源收益计算；
- 多账号每日计划调度。

Go 很适合写这种业务规则。

### 4.3 可独立运行的辅助 CLI

例如：

```text
maapcr-plan.exe
maapcr-data-sync.exe
maapcr-account-manager.exe
```

这些可以不进入 Agent 主流程，只作为工具。

### 4.4 替代部分 Python 工具

当 Python 工具逐渐变重，且希望无 Python 环境运行时，可以迁移到 Go。

例如：

- 配置校验；
- Pipeline 生成；
- 数据下载；
- 图片清单生成；
- 发布前检查。

---

## 5. 不推荐 Go 做什么

### 5.1 不推荐与 C++ Agent 同时注册同类核心 Action

例如不要同时存在：

```text
C++: PCRSweep
Go:  PCRSweep
```

这会导致维护混乱。

### 5.2 不推荐让 Go 接管 Pipeline 流程

流程仍应由 Pipeline JSON 管理。

Go 如果引入，也应只做：

```text
复杂决策
数据服务
状态管理
辅助工具
```

而不是写大段：

```text
click -> wait -> click -> if -> loop
```

否则会回到旧项目硬编码流程的问题。

### 5.3 不推荐初期引入 Go

当前阶段目标是：

1. 构建 MaaFramework；
2. 编译 C++ Agent；
3. MaaX 加载 install；
4. 实现基础 Pipeline；
5. 跑通 PCR 日常。

Go 应该等这些稳定后再评估。

---

## 6. 后续引入 Go 的可能架构

如果后续确实需要 Go，推荐以下方式之一。

### 6.1 方式 A：Go 作为独立工具，不参与 Agent

```text
MaaPCR/
├── agent/cpp-agent/
├── agent/python-tools/
└── tools-go/
    ├── maapcr-plan/
    ├── maapcr-data-sync/
    └── maapcr-config-check/
```

优点：

- 不影响 Agent 主流程；
- 风险低；
- 可逐步引入；
- 构建失败不影响 C++ Agent。

适合最早尝试 Go。

### 6.2 方式 B：Go 作为本地后台服务

```text
install/
├── agent/cpp-agent.exe
├── services/maapcr-service.exe
└── maafw/
```

C++ Agent 和 Go Service 通过：

- HTTP；
- stdin/stdout；
- 本地文件；
- SQLite；
- named pipe；

通信。

适合：

- 多账号任务管理；
- Web UI；
- 状态统计；
- 长期后台任务。

### 6.3 方式 C：Go 作为第二 Agent

类似 MaaEnd：

```json
"agent": [
    {
        "child_exec": "agent/cpp-agent",
        "child_args": []
    },
    {
        "child_exec": "agent/go-service",
        "child_args": []
    }
]
```

这种方式最强，但也最复杂。

只有当 Go 需要直接注册 MaaFramework CustomAction/Recognition 时才考虑。

---

## 7. 是否应该预留 Go 扩展点

建议预留，但不实现。

可以预留目录说明：

```text
services/        # future optional services, not part of current runtime
```

但不要放 Go 源码，避免让当前项目看起来仍依赖 Go。

如果未来需要，可以新增：

```text
services/go-service/
```

并在文档中明确：

```text
optional, not required for core MaaPCR runtime
```

---

## 8. 引入 Go 的判断标准

只有满足以下条件之一，才建议引入 Go：

1. Python 工具层变得太重，发布时不希望用户安装 Python；
2. 需要长期运行的本地后台服务；
3. 需要多账号/多设备任务调度中心；
4. 需要 Web UI 后端；
5. 需要复杂策略引擎且 C++ 实现成本过高；
6. 需要比 Python 更稳定、更易部署的业务层；
7. 已经有维护者愿意长期维护 Go 代码。

否则继续保持：

```text
C++ Agent + Python Tools
```

---

## 9. 当前结论

MaaPCR 当前不使用 Go 是合理的。

当前推荐主线：

```text
C++ Agent
+ Python Tools
+ MaaFramework submodule
+ MaaEnd-style install layout
```

Go 的定位是：

```text
未来可选增强，不是当前核心依赖
```

最可能的未来使用方式：

1. 先作为独立 CLI 工具；
2. 再作为本地后台服务；
3. 最后才考虑作为第二 MaaFramework Agent。
