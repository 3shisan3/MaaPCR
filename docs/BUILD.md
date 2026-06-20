# MaaPCR 构建指南

MaaPCR 使用 C++ Agent，因此构建时需要 MaaFramework 的运行时与链接产物。

MaaPCR 支持两种 MaaFramework 运行时来源：

```text
优先级 1：--maafw-install <maafw-install>
优先级 2：deps/ 自动检测
优先级 3：CMake target build_maafw 从 third_party/MaaFramework 构建到 build/maafw-install
```

普通开发流程不需要手动传 `-DMAAFW_INSTALL`。该参数只是高级覆盖项，用于指定外部 MaaFramework 安装目录。

---

## 0. VS Code / CMake Tools 快速入口

仓库已提供：

```text
CMakePresets.json
.vscode/settings.json
cmake/MaaPCRTools.cmake
```

在 VS Code 中可直接选择 CMake preset：

```text
msvc-release
```

然后按顺序运行 target：

```text
init_submodules
build_maafw
package_maapcr
run_mxu
```

详细说明见：

```text
docs/VSCODE_CMAKE_WORKFLOW.md
```

## 1. 初始化 MaaFramework submodule

```powershell
.\tools\init_submodules.ps1
```

这会初始化：

```text
third_party/MaaFramework
```

该目录由 Git submodule 管理，版本信息记录在 `.gitmodules` 中。

注意：`third_party/MaaFramework` 是源码，不是运行时。

---

## 2. 准备 MaaFramework 运行时

### 方式 A：使用已构建安装目录

如果已经有 MaaFramework 的构建安装目录 `<maafw-install>`，它应至少包含：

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

构建 MaaPCR 时传入：

```powershell
python tools\build_and_install.py --maafw-install <maafw-install>
```

### 方式 B：使用 deps 目录

也可以按官方模板仓库 MaaPracticeBoilerplate 的思路，将 MaaFramework release 或本地构建产物放入：

```text
deps/
├── bin/
├── lib/
└── share/MaaAgentBinary/
```

然后直接执行：

```powershell
python tools\build_and_install.py
```

脚本会自动识别 `deps/`。

---

## 3. 构建 MaaPCR

```powershell
python tools\build_and_install.py --maafw-install <maafw-install>
```

或在 `deps/` 已准备好的情况下：

```powershell
python tools\build_and_install.py
```

生成基础 ProjectInterface 目录：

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

如果存在 `deps/mxu/mxu.exe`、传入 `--mxu-install`，或使用 `--build-mxu` 成功构建 MXU，还会生成：

```text
install-mxu/
├── MaaPCR.exe
├── interface.json
├── maafw/
├── agent/cpp-agent.exe
├── resource/
├── tasks/
├── config/
└── python-tools/
```

同时会生成 `install-cli/`，作为命令行客户端预留目录。

---

## 4. 程序界面和运行方式

MaaPCR 当前不单独提供 GUI 程序界面。

它通过 MaaFramework 客户端提供界面，例如：

- MaaX；
- MaaPiCli；
- 其他兼容 MaaFramework ProjectInterfaceV2 的客户端。

构建完成后，使用 MaaX 加载：

```text
install/interface.json
```

运行时结构：

```text
MaaX/MaaPiCli
  -> 加载 install/interface.json
  -> 启动 install/agent/cpp-agent.exe <socket_id>
  -> cpp-agent 注册 C++ 回调
  -> Pipeline 执行自动化任务
```

---

## 5. 工具链建议

Windows 下建议使用：

```text
MSVC x64 Release
```

并确保 MaaFramework 与 MaaPCR 使用相同 ABI 和平台架构。

不建议主线使用 MinGW，除非 MaaFramework 也完全使用 MinGW 构建并能提供兼容的导入库。

---

## 6. 当前本地验证状态

当前本机已经验证：

- CMake 配置可以通过；
- C++ 源码可以进入编译阶段；
- 如果没有 MaaFramework 的 `.lib` 文件，链接阶段会失败。

典型错误：

```text
LNK1181: cannot open input file MaaAgentServer.lib
```

这说明 MaaPCR 代码本身已进入链接阶段，下一步是准备 MaaFramework 的完整安装产物。
