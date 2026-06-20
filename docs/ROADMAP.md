# MaaPCR 开发路线图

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
