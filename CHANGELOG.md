# 更新记录

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [1.0.0] - 2026-12-07

首个可发布版本：把上游 iOSRealRun-cli-17 的设备层整体迁移到 pymobiledevice3 11.x。

### 新增

- `iosrealrun` 命令行工具（`python -m iosrealrun` / `iosrealrun`），支持
  `--route`、`--speed`、`--duration`、`--laps`、`--udid`、`--dry-run`、`--diagnose`、`--quiet`
- 离线路线编辑器 `route_editor/index.html`（Leaflet 随仓库提供，不依赖 CDN），
  替换已失效的上游在线拾取站；带坐标往返回归测试
- `--diagnose` 自检：写入测试坐标 5 秒后清除，用于快速判断链路是否可用
- 完善的错误信息：隧道失败、服务缺失、路线解析失败都会给出可操作提示
- 84 个单元测试（全部不需要真机，设备侧失败路径用打桩覆盖）、ruff 静态检查、GitHub Actions CI（三平台 × 两个 Python 版本）
- VS Code 调试配置与任务（`.vscode/`）、Issue/PR 模板、`CONTRIBUTING.md`
- `start.bat` 自动探测本机 Python（3.10+，优先 3.12）：`py` 启动器、PATH、
  `%LOCALAPPDATA%\Programs\Python`、`Program Files`、`C:\Python3*` 都会找
- 找不到 Python 且有 winget 时，可一键为当前用户安装 Python 3.12（免管理员）
- `start.bat --setup-only`：只准备环境不启动程序，便于自检和 CI
- `tools/make-portable-zip.ps1`：打可移植绿色包，自动排除 `.venv`、缓存、`config.yaml`

### 变更

- **新增 `routes/` 文件夹**专门存放路线文件（自带示例 `swust-track.txt`），
  `--route` 会自动到该目录查找，且**可省略 `routes/` 前缀与 `.txt` 后缀**
  （`--route myroute` / `myroute.txt` / `routes/myroute.txt` 等价）；
  路线找不到时会打印项目目录、绝对路径与现有路线列表
- `.gitignore` 默认忽略 `routes/*.txt`，只保留自带示例 —— 避免把自己的常跑场地位置推上 GitHub

- **设备层重写**：改用 `establish_userspace_rsd()` 的 userspace 隧道 + `DvtProvider` +
  `LocationSimulation`，因此**不再需要管理员/root，也不需要 WinTun 驱动**
  （上游在 iOS 27 上只能拿到 7 个 untrusted 服务，`dtservicehub` 根本不存在）
- **调度改为异步**：`asyncio.sleep` 精确控速，替代上游 `while` 忙等；
  `--duration` 现在在圈内也生效
- **坐标与距离计算**：删除 `geopy` 依赖，改用模块内的 Haversine
- **路线解析加固**：支持 JSON 与 Python 字面量、容错换行/尾逗号/BOM、校验范围与点数，
  包成 `Route` 对象并提供长度/中心/包围盒
- **配置**：新增可读字段名 `speed` / `route`，同时兼容上游 `v` / `routeConfig`；
  增加取值校验
- `Ctrl+C` 现在是优雅停止：先收尾再清除模拟定位，恢复真实 GPS
- `README` / `docs/troubleshooting.md` / `docs/release-checklist.md` 增加
  “更换电脑 / 绿色包”说明，并修正 README 里两处被转义吞掉的路径

### 移除

- 上游的 `main.py` / `init/` / `driver/` 同步实现（其锁定的 pymobiledevice3 2.46.1
  无法在 iOS 17+ 上访问 DVT 定位服务）
- 对 `coloredlogs`、`geopy` 的依赖

### 修复

- 隧道建立增加了超时保护（默认 60 秒，可用 `--connect-timeout` 调整）：设备中途被拔掉或休眠时
  原来会一直卡在「正在建立无根隧道」，现在会快速失败并提示检查连接/信任状态
- 设备未连接时给出明确的排查提示，而不是直接抛底层异常
- 配速显示在四舍五入到 60 秒时未向分钟进位，`-s 2.78` 会显示成 `5'60"/km`（应为 `6'00"/km`）；
  单圈用时同样处理，并补了参数化回归测试
- 缺少 `config.yaml` 且未指定 `--route` 时，报错补充了两种解决方式的提示
- `--duration` 原来只在两圈之间判断，一圈要跑两分多钟才停；现在圈内立即生效
- **换电脑后双击 `start.bat` 直接报错**：`.venv` 是从另一台电脑拷来的，`pyvenv.cfg`
  指向那台机器才有的 base Python（`No Python at 'C:\Users\...\python.exe'`）。
  旧启动器只检查 `python.exe` 文件是否存在，坏环境也被当成可用，直接跳到装依赖，
  于是每一条 pip 命令都失败。现在会真正执行一次解释器做健康检查，
  损坏 / 外来的 `.venv` 自动删除重建
- 依赖安装失败时自动改用国内镜像重试（旧版只是打印一句“可以换镜像”的提示）
- pip 在非 UTF-8 控制台渲染进度条可能抛 `UnicodeEncodeError`，
  统一加 `--progress-bar off` / `--no-input` 规避

### 已知问题

- 部分第三方安全软件会拦截 `UsbNcm` 虚拟网卡的创建，会把隧道卡住，详见排错手册
- 连按两次 `Ctrl+C` 会强制退出，此时可能来不及清除模拟定位，重启手机即可恢复
