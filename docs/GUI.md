# MaaPCR 图形界面方案

MaaPCR 当前采用 MaaFramework 通用客户端提供图形界面，而不是从零编写 GUI。

## 1. 参考 M9A 的多界面发布方式

M9A 发布时会生成多种界面/运行版本：

```text
install/       # MFAAvalonia 版本
install-mxu/   # MXU 版本
install-cli/   # MaaPiCli 命令行版本
```

M9A 的关键实现方式：

- 下载 MaaFramework release 到 `deps/`；
- 下载 MFAAvalonia release 到 `MFA/`；
- 下载 MXU release 到 `MXU/`；
- 通过不同 install 脚本生成不同产物；
- MXU 版本将 MaaFramework 运行库复制到 `maafw/`；
- MXU 版本将 `mxu.exe` 复制并重命名为项目名，例如 `M9A.exe`。

MaaPCR 同步这个思路，但当前主线是：

```text
C++ Agent + MXU GUI + MaaFramework runtime
```

而不是 M9A 的 Python Agent。

## 2. MaaPCR 当前支持的界面形态

### 2.1 基础 ProjectInterface 目录

构建后生成：

```text
install/
├── interface.json
├── maafw/
├── agent/cpp-agent.exe
├── resource/
├── tasks/
└── config/
```

这个目录可以被 MaaX 手动加载。

### 2.2 MXU 图形界面目录

如果提供 MXU 可执行文件，构建后会生成：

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

用户双击：

```text
MaaPCR.exe
```

即可进入图形界面。

### 2.3 CLI 预留目录

构建脚本也会生成：

```text
install-cli/
```

当前是预留目录，后续可接入 MaaPiCli 或其他命令行客户端。

## 3. 为什么优先使用 MXU

MXU 是基于 MaaFramework ProjectInterfaceV2 协议的通用 GUI 客户端。

优点：

- 不需要 MaaPCR 自己写 GUI；
- 用户不需要额外安装 Python、Node、Rust；
- release 形态是单可执行文件；
- 支持任务列表、控制器配置、日志、截图、实例管理；
- 能直接读取 `interface.json`、`tasks/`、`resource/`；
- 可以与 C++ Agent 配合；
- 比自研 GUI 更快进入可用状态。

## 4. MXU 来源

MaaPCR 现在将 MXU 作为 submodule 引入：

```text
third_party/MXU
```

同时支持 release 快速接入：

```text
deps/mxu/mxu.exe
```

优先级：

```text
--mxu-install
> deps/mxu
> --build-mxu 从 third_party/MXU 构建
> 不生成 MaaPCR.exe，仅生成 install-mxu 项目目录
```

## 5. 构建命令

### 使用 deps/mxu

```powershell
python tools\build_and_install.py
```

要求：

```text
deps/mxu/mxu.exe
```

### 显式指定 MXU

```powershell
python tools\build_and_install.py --mxu-install <path-to-mxu.exe>
```

### 从源码构建 MXU

```powershell
python tools\build_and_install.py --build-mxu
```

这需要：

- Node.js；
- pnpm；
- Rust；
- Tauri 构建环境。

该方式适合开发者，不适合普通用户。

## 6. 当前是否有界面

当前 MaaPCR 不自研 GUI。

- 只生成 `install/` 时：需要用户用 MaaX 加载 `install/interface.json`；
- 生成 `install-mxu/` 且包含 `MaaPCR.exe` 时：双击即可打开 MXU 图形界面。

## 7. 后续可扩展的界面类型

可以继续参考 M9A，后续支持：

```text
install-mfa/    # MFAAvalonia 图形界面
install-mxu/    # MXU 图形界面
install-cli/    # MaaPiCli 命令行界面
```

当前优先实现 MXU，因为它更轻量，单文件分发，且不需要额外安装环境依赖。
