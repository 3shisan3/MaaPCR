# deps 目录说明

此目录用于放置 MaaFramework 官方 release 或本地构建得到的运行时文件，兼容 MaaPracticeBoilerplate 的思路。

期望结构：

```text
deps/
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

当存在上述结构时，可以直接执行：

```powershell
python tools\build_and_install.py
```

脚本会自动识别 `deps/` 作为 MaaFramework 运行时来源。

优先级：

```text
--maafw-install 显式参数 > deps/ 自动检测 > third_party/MaaFramework 源码提示
```

注意：

- `third_party/MaaFramework` 是源码 submodule，不是运行时；
- `deps/` 放的是构建产物或官方 release 解压产物；
- Windows 下建议 MaaFramework 与 MaaPCR 都使用 MSVC x64 Release。
