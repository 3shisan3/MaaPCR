# MaaPCR 图形界面方案

普通用户请直接阅读[便携包首次使用](QUICKSTART.md)；生成独立 ZIP 见[便携构建](BUILD.md#便携构建)。以下是开发用安装目录。

MaaPCR 当前不自研 GUI。它通过 MaaFramework 通用客户端提供界面，例如 MaaX、MXU、MaaPiCli 或其他兼容 ProjectInterfaceV2 的客户端。

## 1. 三类安装目录

当前构建脚本会围绕三种目录组织产物：

```text
install/       # 基础 ProjectInterface 项目包，不包含 GUI exe
install-mxu/   # MXU GUI 目录，提供 MXU 时包含 MaaPCR.exe
install-cli/   # MaaPiCli CLI 目录（runtime 平铺）
```

## 2. `install/`：基础项目包

`install/` 的用途是被外部客户端加载，不是直接双击运行。

```text
install/
├── interface.json
├── maafw/
├── agent/cpp-agent.exe
├── resource/
├── tasks/
├── config/
└── python-tools/
```

运行关系：

```text
MaaX / MaaPiCli / MXU
  -> 加载 install/interface.json
  -> 读取 install/resource 和 install/tasks
  -> 启动 install/agent/cpp-agent.exe <socket_id>
  -> cpp-agent 注册 MaaFramework CustomAction / CustomRecognition
```

因此，只生成 `install/` 时看不到 `MaaPCR.exe` 是正常的。

## 3. `install-mxu/`：可双击 GUI 目录

如果提供 MXU 可执行文件，构建脚本会复制它并重命名为 `MaaPCR.exe`：

```text
install-mxu/
├── MaaPCR.exe
├── interface.json
├── maafw/  # 含 cpp-agent.exe 与运行库
├── resource/
├── tasks/
├── config/
└── python-tools/
```

用户双击：

```text
install-mxu/MaaPCR.exe
```

即可打开 MXU 图形界面。

注意：`MaaPCR.exe` 本质上是 MXU 通用客户端，不是 MaaPCR 自研 GUI。

## 4. MXU 来源

构建脚本按以下顺序寻找或生成 MXU：

```text
--mxu-install <path>
> deps/mxu/mxu.exe
> --build-mxu 从 third_party/MXU 构建
> --build-mxu 工具链不可用时自动下载 GitHub 最新 release
> --download-mxu 直接下载 GitHub 最新 release
> 找不到 MXU 且禁用下载：仍生成项目目录，但不生成 MaaPCR.exe
```

### 4.1 使用 `deps/mxu/mxu.exe`

```text
deps/mxu/mxu.exe
```

然后执行：

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install
```

### 4.2 显式指定 MXU

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --mxu-install <path-to-mxu.exe>
```

### 4.3 从源码构建 MXU

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --build-mxu
```

需要：

- Node.js；
- pnpm；
- Rust；
- Tauri 构建环境。

如果工具链缺失，脚本会退回到下载 MXU GitHub 最新 release。若只想尝试源码构建、不允许下载，可追加：

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --build-mxu --no-download-mxu
```

也可以不构建源码，直接下载最新 release：

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --download-mxu
```

### 4.4 用普通权限调试 Windows ADB 连接

项目固定的 MXU Windows 正式版会主动请求管理员权限；若窗口权限高于桌面工具，可能只能查看界面。
需要本机联调时，可在**普通用户终端**中单独构建调试客户端，Agent 和框架仍使用 Release。
请先准备上述工具链、已初始化的 MXU 子模块和运行库。首次构建可能下载 pnpm 和 Cargo 依赖。

```powershell
python tools/build_and_install.py --portable --debug-mxu --version v0.1.0-local-debug --maafw-install build/maafw-install
python tools/run_task.py --install dist/MaaPCR-win-x86_64-v0.1.0-local-debug-MXU --check
```

打开新目录中的 `MaaPCR.exe`，选择 Android 模拟器，只启动“主页识别检查”。
此模式不复用旧客户端、不下载 MXU 正式版，缺少工具或调试产物时停止。
它不会降低已有进程权限，也不修改 Windows 安全设置。从管理员终端启动仍可能继承管理员权限。
调试包仅供本机验证，不作为正式版分发。

### 4.5 MuMu 多屏排查

- **预览仍是模拟器桌面**：不要启动任务，先在模拟器内打开游戏进入目标画面，再连接或刷新设备并核对实时截图。首次确认画面时只用 `Startup.json` 中的“主页识别检查（不点击）”，不要用会启动游戏的 `StartGame` 代替人工确认。
- **普通上游 MXU 不保证包含 MuMu 多屏适配**。需要 MaaPCR 专用构建时，先运行 `python tools/build_mxu_mumu.py`（可加 `--debug`），再用产物通过 `--mxu-install` 打包：

```powershell
$mxu = python tools/build_mxu_mumu.py --standard-user | Select-Object -Last 1
if ($LASTEXITCODE -ne 0 -or !$mxu -or !(Test-Path -LiteralPath $mxu -PathType Leaf)) { throw "MXU build failed" }
python tools/build_and_install.py --portable --version v0.1.0-mumu --maafw-install build/maafw-install --mxu-install "$mxu"
```

- **CLI 自动发现设备**：`tools/run_task.py` 发现启用 `extras.mumu` 的设备配置时，若缺少 `app_package` 会补 `com.bilibili.priconne`；`--display-id` 会透传，但当前 MaaFramework 5.12.2 的 MuMu 后端会忽略该字段，因此 `display_id` 无效。

`--standard-user` 用独立源码副本构建 Release 客户端，不主动请求提升权限，适用于 ADB。它不改变系统、已有进程或第三方子模块。显式指定的游戏包名和克隆序号不覆盖。若游戏还没启动或当前是登录奖励页，主页检查失败不代表连接异常。

## 5. `install-cli/`：可直接运行的 CLI 目录

`install-cli/` 生成 MaaPiCli 项目目录：

```text
install-cli/
├── MaaPiCli.exe        # 双击或在命令行运行
├── interface.json
├── MaaFramework.dll    # 运行时 DLL 与 interface.json 同级
├── MaaUtils.dll / MaaToolkit.dll / ...
├── MaaAgentBinary/
├── agent/cpp-agent.exe
├── resource/
├── tasks/
├── config/
└── python-tools/
```

> MaaPiCli 以 `MaaUtils.dll` 所在目录作为项目根（`library_dir`），所以运行时文件
> 必须和 `interface.json` 放在同一层。这正是 `install-cli/` 与 `install/` 的
> 区别：后者把运行时放进 `maafw/` 子目录，供 MXU 这类自带 runtime 的客户端加载。
> 打包时会跳过 `bin/msvc-debug`，并为 Windows `agent.child_exec` 补 `.exe` 后缀。

首次启动前可离线自检（不连接设备）：

```powershell
python tools\run_task.py --install install-cli --check              # 资源 + Agent
python tools\run_task.py --install install-cli --check --no-agent   # 跳过 Agent，仅检查资源
python tools\run_task.py --install install-cli --list               # 列出全部任务
python tools\run_task.py --install install-cli --probe PCRHomeGuard --no-agent  # 只读识别
```

只读探针会连接模拟器但只截屏识别、不点击；显式设备与安全边界见仓库根
[`README.md`](../README.md) 第 3 节 Step 7。

运行方式：

```powershell
cd install-cli
.\MaaPiCli.exe          # 交互模式，首次使用会引导选控制器 / 设备 / 任务
.\MaaPiCli.exe -d       # 直接运行已保存的配置（config/maa_pi_config.json）
```

## 6. 当前推荐使用方式

### 6.1 开发阶段

使用基础项目包：

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --skip-mxu --skip-cli
```

然后用 MaaX 或 MXU 手动加载：

```text
install/interface.json
```

### 6.2 想要双击 GUI

准备 MXU 后构建：

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --mxu-install <path-to-mxu.exe>
```

然后双击或运行：

```powershell
.\install-mxu\MaaPCR.exe
```

若 `install-mxu\` 中没有 `MaaPCR.exe`，检查 MXU 来源：放入 `deps\mxu\mxu.exe`、
传 `--mxu-install <path>`、`--build-mxu` 或 `--download-mxu` 后重新打包。
首次启动、显式设备与只读 probe 排障同 `install-cli\`，见上文第 5 节与 README。

## 7. 和 M9A / MaaEnd 的关系

MaaPCR 借鉴的是多目录发布思路：

```text
基础项目包 + GUI 客户端包 + CLI 包
```

但 MaaPCR 当前运行时是 C++ Agent：

```text
C++ Agent + MaaFramework runtime + 可选 MXU GUI
```

而不是 M9A 的 Python Agent，也不引入 MaaEnd 的 Go Agent 技术栈。
