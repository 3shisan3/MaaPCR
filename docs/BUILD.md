# MaaPCR 构建指南

MaaPCR 使用 C++ Agent，因此构建时需要 MaaFramework 的运行时与链接产物。

当前构建链路支持：

```text
MaaFramework 源码 submodule
  -> build_maafw 自动下载 MaaDeps 并构建到 build/maafw-install
  -> cpp-agent 链接 MaaAgentServer / MaaFramework
  -> build_and_install.py 生成 install / install-mxu / install-cli
```

## 便携构建

Windows x64，先按下文准备 Release 运行库、编译环境、两个子模块和可信的 MXU 客户端。仓库根目录执行：

```powershell
python tools/build_and_install.py --portable --maafw-install build/maafw-install --mxu-install deps/mxu/mxu.exe --version v0.1.0-rc.2
python tools/run_task.py --install dist/MaaPCR-win-x86_64-v0.1.0-rc.2-MXU --check
python -B -m unittest discover -s tools/tests
```

`--check` 验证任务入口、当前包的 Agent 启动配置和实际握手；`--no-agent` 只验证资源与入口。
这两种检查都不会打开 MXU 或连接设备。若清单指向的 Agent 缺失，请重新解压到空目录，不要从不同版本的包里拼接文件。

`dist/` 下生成独立目录和同名 ZIP，不重建 `install*`，同名产物已存在时换版本号。
仅打包示例配置和架构，不从旧目录迁移账号。以干净源码打包，勿把运行过的目录重新压缩发给别人。
普通构建（不带 `--portable`）会清空对应安装目录，重建前请另存个人配置。

## 1. 构建产物说明

### 1.1 `install/`

`install/` 是基础 ProjectInterface 项目目录，不是 GUI 程序目录，也不会包含可双击启动的 `MaaPCR.exe`。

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

用途：由 MaaX、MaaPiCli、MXU 或其他兼容 ProjectInterfaceV2 的客户端加载：

```text
客户端加载 install/interface.json
  -> 启动 install/agent/cpp-agent.exe <socket_id>
  -> cpp-agent 注册回调并执行 Pipeline
```

### 1.2 `install-mxu/`

如果提供 MXU 可执行文件，构建后会生成可双击启动的 GUI 目录：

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

`MaaPCR.exe` 不是 MaaPCR 自研 GUI，而是将 `mxu.exe` 复制并重命名后的通用 MaaFramework GUI 客户端。

### 1.3 `install-cli/`

`install-cli/` 生成可直接运行的 MaaPiCli 目录：运行时平铺在根目录（MaaPiCli 以
`MaaUtils.dll` 所在目录作为项目根），并跳过 `bin/msvc-debug`：

```text
install-cli/
├── MaaPiCli.exe
├── interface.json
├── MaaFramework.dll
├── MaaUtils.dll / MaaToolkit.dll / ...
├── MaaAgentBinary/
├── agent/cpp-agent.exe
├── resource/
├── tasks/
├── config/
└── python-tools/
```

打包脚本还会在 Windows 下为 `interface.json` 的 `agent.child_exec` 自动补 `.exe` 后缀
（MaaPiCli 不会自动补全）。

## 2. 初始化 submodule

```powershell
.\tools\init_submodules.ps1
```

等价于：

```powershell
git submodule update --init --recursive
```

这会初始化：

```text
third_party/MaaFramework
third_party/MXU
```

注意：`third_party/MaaFramework` 是源码，不是 runtime。C++ Agent 链接时需要 `.lib`，运行时需要 `.dll` 和 `MaaAgentBinary`。

## 3. MaaFramework runtime 来源

MaaPCR 支持三种 MaaFramework runtime 来源。

### 3.1 默认源码构建

CMake 默认使用：

```text
build/maafw-install
```

当 `MAAPCR_BUILD_MAAFW=ON` 且使用默认 `MAAPCR_MAAFW_INSTALL` 时，`cpp-agent` 会依赖 `build_maafw`。

`build_maafw` 会执行：

```powershell
python third_party\MaaFramework\tools\maadeps-download.py
cmake -S third_party\MaaFramework -B build\maafw-source -DCMAKE_INSTALL_PREFIX=build\maafw-install
cmake --build build\maafw-source --config <Config> --target install
```

生成：

```text
build/maafw-install/
├── bin/
├── lib/
├── include/
└── share/MaaAgentBinary/
```

### 3.2 显式传入已构建目录

如果已经有 MaaFramework install 目录：

```powershell
python tools\build_and_install.py --maafw-install <maafw-install>
```

`<maafw-install>` 应至少包含：

```text
<maafw-install>/
├── bin/
│   ├── MaaFramework.dll
│   ├── MaaAgentServer.dll
│   └── ...
├── lib/
│   ├── MaaFramework.lib
│   ├── MaaAgentServer.lib
│   └── ...
└── share/
    └── MaaAgentBinary/
```

### 3.3 使用 `deps/`

也可以将官方 release 或本地构建产物放入：

```text
deps/
├── bin/
├── lib/
└── share/MaaAgentBinary/
```

然后执行：

```powershell
python tools\build_and_install.py
```

脚本会自动识别 `deps/` 作为 MaaFramework runtime 来源。

## 4. 推荐构建流程

### 4.1 只生成基础 `install/`

```powershell
cmake -S . -B build
cmake --build build --config Release --target build_maafw
python tools\build_and_install.py --maafw-install build\maafw-install --skip-mxu --skip-cli --config Release
```

生成后，用 MaaX 或其他客户端加载：

```text
install/interface.json
```

### 4.2 生成全部目录

```powershell
cmake -S . -B build
cmake --build build --config Release --target package_maapcr
```

该 target 会生成：

```text
install/
install-mxu/
install-cli/
```

如果没有提供 MXU，`install-mxu/` 中不会有 `MaaPCR.exe`，脚本会输出提示。

打包后做离线自检与任务列表确认（不连接设备）；`--no-agent` 可跳过 Agent 仅检查资源：

```powershell
python tools\run_task.py --install install-cli --check
python tools\run_task.py --install install-cli --check --no-agent
python tools\run_task.py --install install-cli --list
```

### 4.3 使用外部 MaaFramework runtime

```powershell
python tools\build_and_install.py --maafw-install <maafw-install> --config Release
```

脚本内部构建 `cpp-agent` 时会传入：

```text
-DMAAPCR_MAAFW_INSTALL=<maafw-install>
-DMAAPCR_BUILD_MAAFW=OFF
```

因此不会重新构建 MaaFramework。

## 5. 生成 MXU GUI

### 5.1 使用 `deps/mxu/mxu.exe`

```text
deps/mxu/mxu.exe
```

然后执行：

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --config Release
```

### 5.2 显式指定 MXU

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --mxu-install <path-to-mxu.exe> --config Release
```

### 5.3 从源码构建 MXU

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --build-mxu --config Release
```

需要额外环境：

- Node.js；
- pnpm；
- Rust；
- Tauri 构建环境。

如果工具链缺失，脚本会自动退回到下载 MXU GitHub 最新 release，并继续生成 `install-mxu/MaaPCR.exe`。

只想尝试源码构建、不允许下载 release 时：

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --build-mxu --no-download-mxu --config Release
```

也可以直接跳过源码构建，下载最新 release：

```powershell
python tools\build_and_install.py --maafw-install build\maafw-install --download-mxu --config Release
```

## 6. CMake 变量和 target

### 6.1 变量

```text
MAAPCR_MAAFW_INSTALL   MaaFramework install 目录，默认 build/maafw-install
MAAPCR_BUILD_MAAFW     使用默认 install 目录时，cpp-agent 是否依赖 build_maafw，默认 ON
MAAFW_INSTALL          兼容旧变量名，会映射到 MAAPCR_MAAFW_INSTALL
MAAPCR_MAAFW_VERSION   从 third_party/MaaFramework 的 git tag 推导，并传给 MaaFramework 的 MAA_HASH_VERSION
```

### 6.2 target

```text
init_submodules   初始化 git submodule
build_maafw       下载 MaaDeps，构建并安装 MaaFramework 到 MAAPCR_MAAFW_INSTALL
cpp-agent         构建 MaaPCR C++ Agent
package_maapcr    生成 install / install-mxu / install-cli
run_mxu           运行 install-mxu/MaaPCR.exe，需要已生成 GUI exe
```

## 7. 常见错误

### 7.1 `LNK1104: 无法打开文件“MaaAgentServer.lib”`

说明 C++ Agent 已进入链接阶段，但 MaaFramework install 目录中没有导入库。

解决方式：

```powershell
cmake --build build --config Release --target build_maafw
```

或传入有效的：

```powershell
python tools\build_and_install.py --maafw-install <maafw-install>
```

### 7.2 `MaaDeps/maadeps.cmake` 不存在

说明 MaaFramework 的预编译依赖 MaaDeps 尚未下载。

当前 `build_maafw` 已会自动执行：

```powershell
python third_party\MaaFramework\tools\maadeps-download.py
```

如果单独构建 MaaFramework，也可以手动运行该命令。

### 7.3 `install/` 里没有 GUI exe

这是正常现象。`install/` 是项目包，不是 GUI 包。

需要可双击界面时，请生成 `install-mxu/` 并确保其中存在：

```text
install-mxu/MaaPCR.exe
```

### 7.4 MXU 提示 MaaFramework 版本过低或 `DEBUG_VERSION`

如果 MXU 提示：

```text
当前 MaaFramework 版本 (DEBUG_VERSION) 低于最低支持版本
```

说明 MaaFramework 构建时没有注入可比较的版本号。当前 `build_maafw` 会从 `third_party/MaaFramework` 的 git tag 推导版本，并传给 MaaFramework：

```text
-DMAA_HASH_VERSION=<tag>
```

修复后需要重新构建 MaaFramework 并重新打包运行目录：

```powershell
cmake --build build --config Release --target build_maafw
python tools\build_and_install.py --maafw-install build\maafw-install --download-mxu --config Release
```

然后关闭并重新启动 `install-mxu/MaaPCR.exe`，确保加载新的 `maafw/*.dll`。

## 8. 本机验证状态

当前已验证：

```powershell
cmake --build build --config Debug --target cpp-agent
python tools\build_and_install.py --maafw-install build\maafw-install --skip-mxu --skip-cli --config Debug
```

结果：

- MaaDeps 可自动下载；
- MaaFramework 可构建安装到 `build/maafw-install`；
- `cpp-agent.exe` 可完成链接；
- 基础 `install/` 可生成。

完整打包后可用 `python tools\verify.py`、`python tools\verify_pipeline.py` 与
`python tools\run_task.py --install install-cli --check` 验收。
