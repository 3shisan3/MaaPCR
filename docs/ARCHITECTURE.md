# MaaPCR 架构概览

MaaPCR 当前采用 **C++ Agent + Python 工具层** 的结构。

## 为什么选择 C++ + Python

- C++ 可以直接使用 MaaFramework C API，避免 Python binding 的打包和 `maa/bin` 问题；
- C++ 适合高频 CustomAction / CustomRecognition 回调和性能敏感逻辑；
- Python 适合配置处理、旧项目迁移、图片工具、Pipeline 生成和离线分析；
- 该组合比纯 Python 更稳定，比 C++ 全包更易迭代。

## 运行流程

```text
MaaX / MaaPiCli / MXU
  -> 加载 install/interface.json 或 install-mxu/interface.json
  -> 启动 agent/cpp-agent(.exe) <socket_id>
  -> cpp-agent 注册 C++ 回调
  -> MaaAgentServerStartUp(socket_id)
  -> Pipeline 执行时调用 C++ 回调
```

## 主要组件

### C++ Agent

位置：

```text
agent/cpp-agent
```

当前注册的回调：

- `Log`
- `SubTask`
- `PipelineOverride`
- `Expression`
- `PCRLogin`
- `PCRDailyReward`
- `PCRSweep`
- `PCRShopBuy`

### Python 工具层

位置：

```text
agent/python-tools
tools
```

Python 不作为主 Agent 运行时，而用于：

- 账号/配置校验；
- 旧 Princess-connection-farm 数据迁移；
- 图片优化和模板裁剪；
- Pipeline 自动生成；
- 数据统计和离线分析。

## 构建后的运行目录

基础项目包：

```text
install/
├── interface.json
├── maafw/
│   ├── MaaFramework.dll / libMaaFramework.so
│   ├── MaaAgentServer.dll / libMaaAgentServer.so
│   └── MaaAgentBinary/
├── agent/cpp-agent(.exe)
├── resource/
├── tasks/
├── config/
└── python-tools/
```

`install/` 不包含 GUI exe，需要由 MaaX、MaaPiCli、MXU 等客户端加载 `install/interface.json`。

可选 MXU GUI 包：

```text
install-mxu/
├── MaaPCR.exe
├── interface.json
├── maafw/
├── agent/cpp-agent(.exe)
├── resource/
├── tasks/
├── config/
└── python-tools/
```

提供 `mxu.exe`、使用 `--build-mxu` 成功构建 MXU，或使用 release 下载回退时，`install-mxu/` 中才会存在 `MaaPCR.exe`。

## MaaFramework 源码与运行时的区别

`third_party/MaaFramework` 是源码 submodule，不是可直接运行的运行时。

必须先构建 MaaFramework，得到包含以下内容的安装目录：

```text
<maafw-install>/bin
<maafw-install>/lib
<maafw-install>/share/MaaAgentBinary
```

当前 CMake 的 `build_maafw` target 会自动下载 MaaDeps，然后把 MaaFramework 安装到默认目录：

```text
build/maafw-install
```

之后 `tools/build_and_install.py` 会把 runtime 复制到：

```text
install/maafw
install-mxu/maafw
install-cli/maafw
```

## 推荐开发顺序

1. 初始化 submodule；
2. 运行 `cmake --build build --config Release --target build_maafw`，生成 `build/maafw-install`；
3. 运行 `python tools/build_and_install.py --maafw-install build/maafw-install` 生成安装目录；
4. 用 MaaX 加载 `install/interface.json`，或准备 MXU 后运行 `install-mxu/MaaPCR.exe`；
5. 将占位 DirectHit 任务替换为真实 PCR Pipeline；
6. 只把 Pipeline 难以表达的逻辑放入 C++ 回调。
