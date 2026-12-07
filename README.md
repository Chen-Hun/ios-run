# iOSRealRun Modern

> 用 iPhone / iPad（iOS 17+，免越狱）模拟跑步定位，沿一条闭合路线反复跑圈。
> 基于 [iOSRealRun-cli-17](https://github.com/iOSRealRun/iOSRealRun-cli-17) 重写设备层，
> 适配 **pymobiledevice3 11.x**，**不需要管理员权限**。

![license](https://img.shields.io/badge/license-MPL--2.0-blue)
![python](https://img.shields.io/badge/python-3.10%2B-blue)
![platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

<p align="center">
  <img src="docs/assets/route-overlay.png" width="620" alt="路线叠加在卫星影像上的核对图">
</p>

---

## 为什么会有这个项目

上游 iOSRealRun-cli-17 锁定的是 `pymobiledevice3 2.46.1`（2023 年）。在 **iOS 27** 上实测：

| | 上游（2.46.1） | 本项目（11.x） |
| --- | --- | --- |
| 隧道后可见服务数 | **7 个（全部 untrusted）** | **64 个** |
| `com.apple.instruments.dtservicehub` | **不存在** ❌ | 存在 ✅ |
| 权限要求 | root / 管理员 + WinTun 驱动 | **普通用户即可** |
| 定位写入 | 无法进行 | 实测成功 |

此外上游还会被新版依赖连环打爆，这些在 `docs/troubleshooting.md` 里都记了原因
（`qh3` 删了 `packet_builder`、`srptools 2.0` 改了 `verify_proof` 语义、`init/tunnel.py`
在子进程崩溃时会让父进程永久卡死）。

所以本项目重写了设备层与调度层，其余思路（路线格式、坐标纠偏、配速随机）继承上游。

## 特性

- **免 root / 免管理员**：走 pymobiledevice3 的 userspace 隧道，不建 tun 设备、不弹 UAC
- **支持 iOS 17 / 18 / 26 / 27**：通过 DVT 的 `LocationSimulation` 通道写入坐标
- **精确配速**：`asyncio` 控速，每圈速度在 `v ± 15` m/s 内随机，路线还会随机分段偏移，避免轨迹机械重复
- **优雅退出**：`Ctrl+C` 后先收尾再清除模拟，恢复真实 GPS
- **实时可见**：每 5 秒打印进度（圈内百分比 + 当前坐标），不再“看起来没启动”
- **启动时选路线**：`routes/` 里有多个路线时自动弹出菜单，点序号即可，不必每次改配置
- **自带离线路线编辑器**：原上游指向的在线拾取站点已失效，本项目内置一个
- **纯计算层零硬件依赖**：`route_math` / `route` / `config` / `simulator` 都能在无设备环境下测试

## 前置条件

1. iPhone / iPad，**iOS ≥ 17**，已开启**开发者模式**
   （设置 → 隐私与安全性 → 开发者模式；开启后需重启并输入密码）
2. 电脑安装 **iTunes（Windows）** 或系统自带 Apple 设备服务（macOS）
3. Python **3.10+**（3.10 ~ 3.14 均可，推荐 3.12；Windows 双击 `start.bat` 会自己找，不用手动配 PATH）
4. **只连接一台** iOS 设备，解锁并点「信任」

## 快速开始

```bash
git clone https://github.com/Chen-Hun/ios-run.git
cd iosrealrun-modern

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
cp config.example.yaml config.yaml     # 然后按需修改
```

用自带的示例路线跑起来：

```bash
iosrealrun                    # 或：python -m iosrealrun
```

Windows 用户也可以直接双击 `start.bat`（会自动创建虚拟环境并装依赖）。

> **换电脑 / 拷贝文件夹时，不要带 `.venv`。** 虚拟环境里写死了创建它的那台电脑的
> Python 路径，拷到别的电脑会报
> `No Python at 'C:\Users\<另一个用户名>\...\python.exe'`，而且换源重装也没用
> ——根本没有解释器去执行 pip。新版 `start.bat` 会检测到这种
> “外来/损坏”的 `.venv` 并自动删除重建，所以直接双击就行。
>
> 要发给别人，先打一个干净的绿色包（自动排除 `.venv`、缓存、`config.yaml`
> 和你自己加的路线文件，只保留示例路线）：
>
> ```powershell
> powershell -ExecutionPolicy Bypass -File tools\make-portable-zip.ps1
> ```
>
> 产物在 `dist\iosrealrun-modern-portable.zip`。对方解压后双击 `start.bat`：
> 脚本会自动找本机的 Python（3.10+，优先 3.12），一个都没有时会提示用 winget
> 一键装 3.12（免管理员）。
>
> 想只准备环境、不启动程序，用 `start.bat --setup-only`。

### 只验证链路，不跑圈

```bash
iosrealrun --diagnose         # 写入一个测试坐标并保持 5 秒后清除
```

### 常用参数

```text
-c, --config FILE    配置文件（默认 config.yaml）
-r, --route FILE     路线文件，覆盖配置
-s, --speed FLOAT    速度 m/s，覆盖配置
-d, --duration SEC   只跑这么多秒（圈内也会停）
-n, --laps N         只跑 N 圈
-u, --udid UDID      指定设备
--connect-timeout SEC 建立隧道的超时（默认 60 秒；设备慢或首次配对可调大）
--no-prompt          不弹出路线选择菜单（脚本/自动化里用）
--dry-run            只解析路线打印统计，不连接设备
--diagnose           只做设备链路自检
-q, --quiet          不打印每 5 秒的进度
```

## 配置

```yaml
# config.yaml
v: 3.3                                    # 速度 m/s
routeConfig: "routes/swust-track.txt"   # 路线文件
```

> 仓库自带的示例路线是**绵阳 · 西南科技大学新区运动场**的 400 m 标准田径场
> （一圈 418.9 m，44 个点，已用卫星影像核对轨迹贴合跑道外圈），
> 详见 [`routes/README.md`](routes/README.md)。请换成你自己常跑的场地。

配速换算参考：

| 速度 (m/s) | 配速 |
| --- | --- |
| 2.78 | 6'00"/km |
| 3.33 | 5'00"/km |
| 4.17 | 4'00"/km |

可选项：`speed_jitter`（每圈速度随机幅度，默认 15）、`interval`（发点间隔，默认 0.2 秒）、
`random_parts`（路线随机分段数，默认 5）。

兼容上游字段名：`v` 也可写成 `speed`，`routeConfig` 也可写成 `route`。

## 制作自己的路线

上游 README 指向的 <https://fakerun.myth.cx/> **已彻底失效**（HTTP 200 但返回 0 字节空页面），
社区替代站也因百度地图 AK 被禁用而不可用。因此本项目内置了一个离线路线编辑器。

### 第 1 步：画一圈

1. 用浏览器打开 `route_editor/index.html`（Leaflet 已随仓库提供，不依赖 CDN）
2. 地图上单击加点，拖动圆点微调，点圆点删除；**只画一圈**，程序会自动闭合首尾
3. 右侧实时显示点数、一圈长度、单圈用时与配速
4. 点「生成坐标」，然后任选一种方式取走结果：
   - **复制** —— 自己粘到新建的文本文件里
   - **存为 .txt** —— 浏览器会下载一个 `myroute.txt`
   - （已画过的路线也可以用「导入 .txt」加载回来继续改）

### 第 2 步：把文件放进 `routes` 文件夹

仓库里有一个专门放路线文件的文件夹：

```text
iosrealrun-modern\
├── config.yaml
├── start.bat
└── routes\              ← 路线文件都放这里
    ├── README.md
    └── swust-track.txt   （自带示例：西南科技大学新区运动场）
```

把导出的 `myroute.txt` 拖进 `routes\` 就完成了。

> Windows 用户：浏览器默认下载到「下载」文件夹，把文件从那里**移动到**
> `C:\...\iosrealrun-modern` 下的 `routes\` 文件夹即可。
> 支持多个路线共存，文件名随意，但扩展名要用 `.txt`。

### 第 3 步：让程序用上它

**方式 A —— 长期使用，改配置**（推荐）

```yaml
# config.yaml
v: 3.3                              # 速度，m/s
routeConfig: "routes/myroute.txt"   # 注意带上 routes/ 前缀
```

**方式 B —— 临时使用，不动配置**

```bash
iosrealrun --route myroute
```

`--route` 会自动到 `routes\` 里找文件，而且**前缀和后缀都能省略**，下面四种写法等价：

```bash
iosrealrun --route myroute
iosrealrun --route myroute.txt
iosrealrun --route routes/myroute.txt
iosrealrun -r myroute              # 短参数
```

**方式 C —— 启动后再选**（最省事）

`routes/` 里有两条以上路线时，直接运行程序会先列出菜单让你挑：

```text
检测到 2 条路线（来自 routes/ 文件夹）：

  1) swust-track            44 点    418.9 m  ← 默认
  2) swust-track2           24 点    359.4 m

请选择路线（回车用默认 swust-track，或输入序号或名字，q 退出）：2
```

- 输入序号或路线名都可以（名字支持唯一前缀，比如 `lake` 匹配 `lakeside`）
- 直接回车用 `config.yaml` 里配的那条（菜单里标了 `← 默认`）
- 输入 `q` 退出
- 解析失败的路线会显示成 `不可用（原因）`，不会被选中

> 用管道/重定向跑（`iosrealrun > log.txt`）时不会弹菜单，免得卡住脚本；
> 需要强制关闭菜单就用 `--no-prompt`。

**三种方式怎么选**：只跑一条 → 方式 A；经常切换 → 方式 C；临时一次 → 方式 B。

`--route` 的优先级高于 `config.yaml`，也高于菜单（指定了就跳过菜单）：

```bash
iosrealrun -r lakeside              # 换路线
iosrealrun -r lakeside -s 2.78      # 同时换速度（6'00"/km）
```

### 第 4 步：先自检，再开跑

```bash
iosrealrun --route myroute.txt --dry-run
```

这一步不连设备，只看解析结果，确认三件事：

```text
点数       : 44          ← 至少 3 个，通常几十个
一圈长度   : 418.9 m     ← 和你画的场地吻合（400 m 跑道约 400~430 m）
配速       : 5'03"/km    ← 由 config.yaml 里的 v 换算
```

数字对得上，再去掉 `--dry-run` 正式跑：

```bash
iosrealrun
```

### 第 5 步（可选）：核对轨迹是否真的贴合场地

想确认坐标系没搞错，可以像 [`routes/README.md`](routes/README.md) 那样把轨迹叠到卫星图上比对——
一张图就能看出轨迹是贴着跑道，还是整体偏移到了场外。本项目自带的示例路线就是这么核对过的。

### 路线文件的格式要求

一行内容，多个对象用逗号分隔，**不要**外面再包一层 `[...]`：

```text
{"lng":"120.7335575167566","lat":"30.52802386594508"},{"lng":"120.7335664998117","lat":"30.527949984828833"},...
```

- 字段名必须是 `lng` / `lat`，值可以是字符串或数字
- 坐标必须是**百度 BD-09**（用自带编辑器导出的就是，不要手工贴高德/谷歌坐标）
- 至少 3 个点才能围成一圈
- 程序会自动把首尾连起来，所以**只画一圈**即可

解析失败时会给出具体原因（缺字段、坐标越界、点数不足等），照着提示改即可。

### 坐标系是怎么转的

编辑器底图使用高德（GCJ-02），导出时会自动转成路线文件需要的**百度 BD-09**，
运行时再由 `route_math.bd09_to_wgs84()` 转成 iOS 上报用的 **WGS-84**，实测全链路误差 < 0.5 m。
如果跳过任何一步换算，轨迹会整体偏移几百米。

## 项目结构

```text
iosrealrun/
├── cli.py          # 命令行入口与参数解析
├── device.py       # 隧道 + DVT + 定位通道（唯一与 pymobiledevice3 交互的模块）
├── simulator.py    # 跑圈调度（异步、精确控速、可中断）
├── route_math.py   # 坐标纠偏 / 距离 / 插值 / 随机扰动（零硬件依赖）
├── route.py        # 路线文件解析与校验
└── config.py       # 配置加载与校验
routes/             # 路线文件放这里（自带一个示例）
route_editor/       # 离线路线编辑器（HTML + Leaflet）
tests/              # 53 个测试，全部无需真机
docs/               # 架构说明、排错手册
tools/              # 辅助脚本（make-portable-zip.ps1 打可移植绿色包）
```

## 开发

```bash
pip install -e ".[dev]"

pytest                 # 53 个测试
ruff check .           # 静态检查
ruff format --check .  # 格式检查
```

VS Code 直接打开仓库根目录即可，已带 `.vscode/` 配置（调试、任务、推荐扩展）。

## 常见问题

见 [`docs/troubleshooting.md`](docs/troubleshooting.md)。最常见的三条：

- **提示没有检测到设备**：数据线、解锁、点「信任」，且只接一台设备
- **隧道建立失败**：重启 `Apple Mobile Device Service`，关掉爱思助手等占用设备的软件
- **定位没变化**：确认开发者模式已开启；打开手机「地图」看蓝点是否被挪走

## 免责声明

本项目仅供学习交流与自动化测试研究。虚拟定位可能违反某些打卡/健身平台的使用条款，
请自行评估风险，由此产生的一切后果由使用者自行承担。

## 许可

本项目是 [iOSRealRun-cli-17](https://github.com/iOSRealRun/iOSRealRun-cli-17) 的衍生作品，
沿用其 **MPL-2.0** 许可，详见 [`LICENSE`](LICENSE) 与 [`NOTICE`](NOTICE)。
所有改动过的文件都保留了来源声明。

---

## English

A cross-platform iOS virtual-location runner for **iOS 17+**, built on
**pymobiledevice3 11.x** instead of the upstream's 2.46.1. It requires **no root and no
Administrator rights** (userspace tunnel), can reach the DVT location service on iOS 27,
paces points precisely with an asyncio loop, and restores the real GPS on `Ctrl+C`.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp config.example.yaml config.yaml
iosrealrun --diagnose      # verify the device link
iosrealrun                 # run
```

Routes use Baidu BD-09 coordinates; they are converted to WGS-84 before being written to
the device. Use the bundled offline editor in `route_editor/index.html` to draw a loop.

This is a derivative work of iOSRealRun-cli-17, licensed under **MPL-2.0** — see `LICENSE`
and `NOTICE`. See [`PUBLISHING.md`](PUBLISHING.md) for how to publish your fork.
