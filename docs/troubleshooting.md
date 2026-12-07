# 排错手册

先跑这两条，把输出贴到 Issue 里，能覆盖 90% 的问题：

```bash
iosrealrun --dry-run      # 配置 + 路线是否正常
iosrealrun --diagnose     # 设备 + 隧道 + 定位链路是否正常
```

---

## 1. 安装相关

### `No Python at 'C:\Users\<另一个用户名>\AppData\Local\Programs\Python\Python312\python.exe'`

整个项目文件夹是从**另一台电脑**复制过来的，`.venv` 也一起带过来了。

虚拟环境不能跨电脑、跨用户名复制：`.venv\pyvenv.cfg` 里写死了创建它的那台电脑的
base Python 绝对路径，而这台电脑上没有那个路径。`.venv\Scripts\python.exe` 只有
270 KB 左右，是个转发器，启动时按 `pyvenv.cfg` 去找真解释器，找不到就打印这行
`No Python at ...` 并以退出码 103 结束。所以 `[2/3]` 里的每一次 `pip` 调用都会失败，
**换清华源重装也没用**——根本没有解释器去执行 pip。

处理：

1. 删掉 `.venv` 文件夹
2. 重新双击 `start.bat`（macOS/Linux 重新运行 `./start.sh`）

新版 Windows 启动器（`start.bat`）会**先验证 `.venv` 能不能真正运行**（而不是只看
文件在不在），发现是外来/损坏的环境会自己删掉重建，正常情况下不需要手动删。

> 以后拷贝项目、发绿色包时不要带 `.venv`：用
> `powershell -ExecutionPolicy Bypass -File tools\make-portable-zip.ps1` 打包，
> 会自动排除 `.venv`、缓存和本机 `config.yaml`。

### `pip install` 很慢或超时

用国内镜像：

```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

新版 `start.bat` 在主源失败后会自动用清华镜像重试一次，一般不用手动操作。

### 首次安装特别慢 / 提示文件被占用

`.venv` 装好有 **200 MB 以上**。如果项目放在 OneDrive、坚果云等同步目录里，
首次安装会一边写文件一边被同步，速度明显变慢，偶尔还会因文件被锁导致 pip 失败。

建议把整个项目文件夹移到**不同步的本地目录**（例如 `D:\iosrealrun-modern`）再双击
`start.bat`——`.venv` 会自动重建，之前的配置和路线文件直接带过去即可。

### `ImportError: cannot import name 'packet_builder' from 'qh3.quic'`

你在用**上游的旧依赖**（pymobiledevice3 2.46.1 + qh3 2.x）。本项目要求
`pymobiledevice3>=11`：

```bash
pip install -U "pymobiledevice3>=11"
pip show pymobiledevice3     # 确认版本
```

### 在 Python 3.14 上装不上

上游那套旧依赖（pymobiledevice3 2.46.1 + qh3 2.x）在 3.14 上无法安装。本项目基于
**11.x**：3.10 ~ 3.14 均可安装，3.14 已实测（`pymobiledevice3 11.71.0`）可装可跑。

`start.bat` 会按 3.12 → 3.13 → 3.11 → 3.10 → 3.14 的顺序挑本机 Python；
如果只有 3.14 而某个依赖暂时没有 3.14 的 wheel，装个 3.12 再双击 `start.bat` 即可
（脚本会优先用 3.12）。

---

## 2. 连不上设备

### 提示 `could not establish the device tunnel`

按顺序排查：

1. **只连一台** iOS 设备（多台会让设备选择失败）
2. 手机**解锁**，并在弹窗里点「信任」，必要时输入锁屏密码
3. iTunes / Apple 设备服务在运行：
   - Windows：服务里确认 `Apple Mobile Device Service` 是「正在运行」
   - 失败就重启该服务：`net stop "Apple Mobile Device Service" && net start "Apple Mobile Device Service"`
4. 关掉可能占用设备的软件：爱思助手、iMazing、Xcode 的 Devices 窗口等
5. 换一根**能传数据**的线（很多线只能充电）
6. 重新插拔，等 5 秒再试

### 安全软件导致隧道卡住

部分国产安全软件（如某些企业 VPN / 主动防御组件）会拦截 `UsbNcm` 虚拟网卡，表现是
程序停在「正在建立无根隧道...」很久然后超时。处理方式：

- 临时关闭该安全软件的「网络防护 / 主动防御」
- 或在它的白名单里放行 `python.exe` 与 `UsbNcm Network` 设备

### `device does not expose com.apple.instruments.dtservicehub`

说明设备没给出开发者服务，最常见原因是**开发者模式没开**：

设置 → 隐私与安全性 → 开发者模式 → 打开 → 重启 → 输入密码 → 再运行。

如果开关不出现，可以先连一次 Xcode，或确认 USB 信任已完成。

> 这也是上游版本在 iOS 27 上的表现：隧道里只有 7 个 untrusted 服务，`dtservicehub`
> 完全不存在。换成本项目的 11.x 依赖后是 64 个服务。

---

## 3. 连上了但定位没变化

1. **确认写入真的发生了**：运行时每 5 秒会打印
   `模拟中 5s 本圈 4% 已发送 26 点 当前位置 ...`，没这行说明没跑起来
2. **打开手机「地图」**看蓝点是否被挪到路线起点（诊断模式下会停在测试坐标上 5 秒）
3. 目标 App 没重新请求定位：把它切到后台再切回来，或杀掉重开
4. 部分 App 会检测 mock 位置或加速度异常，B 端打卡软件尤其严格 —— 这属于平台风控，
   本项目无法绕过

---

## 4. 退出相关

### 退出后定位没恢复

- 正常做法是 `Ctrl+C`（只按一次），程序会清除模拟定位
- **连按两次会强制退出**，可能来不及清除
- 任何情况下，**重启手机**都能恢复真实定位

### 千万不要直接叉掉窗口

直接关闭终端会让清理逻辑来不及执行，残留的模拟定位直到重启手机才消失。

---

## 5. 路线相关

### `cannot parse route`

路线文件必须是一行内的多个对象，逗号分隔：

```text
{"lng":"120.73","lat":"30.52"},{"lng":"120.74","lat":"30.52"},...
```

常见错误：贴了带 `[{ }]` 的 JSON 数组、字段写成 `lon`、点少于 3 个。

### `route needs at least 3 points`

只画了 1~2 个点，围不成一圈。用 `route_editor/index.html` 重画。

### 轨迹整体偏移几百米

坐标被当成了错误的坐标系。路线文件必须是**百度 BD-09**；用自带编辑器导出即可，
不要手工粘贴高德/谷歌（GCJ-02/WGS-84）坐标。

### 原项目的在线拾取站点打不开

<https://fakerun.myth.cx/> 已失效（HTTP 200 但返回 0 字节），本项目的
`route_editor/index.html` 是离线替代品。

---

## 6. 收集完整日志

```bash
iosrealrun --diagnose > diagnose.log 2>&1
```

Windows 上如果控制台中文乱码，先执行 `chcp 65001`，或设置环境变量
`set PYTHONUTF8=1`。
