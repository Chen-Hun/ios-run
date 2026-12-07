# iOS 27 实测记录：上游为什么在 iOS 27 上定位不生效

这份笔记记录了把上游 iOSRealRun-cli-17 部署到 **iOS 27.0.1**（iPhone18,3，Build 24A446）时
做的排查，也是本项目重写设备层的依据。所有结论都来自实机抓取，不是推测。

## 现象

按上游 README 部署，装上 `pymobiledevice3 2.46.1` 后程序"跑起来了"，但：

- 手机定位毫无变化
- 有时窗口里什么都不显示，看起来像没启动

## 排查过程

### 1. 依赖被新版打爆（三个）

| 现象 | 原因 | 处置 |
| --- | --- | --- |
| `ImportError: cannot import name 'packet_builder' from 'qh3.quic'` | `qh3 2.x` 用 Rust 重写后删掉了 `qh3.quic.packet_builder`，而 pmd3 2.46.1 在 import 阶段就依赖它 | 锁 `qh3==0.15.1` |
| 配对时 `AssertionError`，位于 `core_device_tunnel_service.py:502 _verify_proof` | `srptools 2.0` 改了 `verify_proof` 的入参语义，只按 `str` 处理；pmd3 传的是 `bytes`，于是比对恒假 | 锁 `srptools==1.0.1` |
| `ModuleNotFoundError: No module named 'ipsw_parser.img4'` | `ipsw-parser 1.10` 删了 `img4` 子模块 | 只影响挂载镜像，定位链路不走它，暂不处理 |

### 2. 一个静默卡死

`init/tunnel.py` 的隧道跑在子进程里，子进程抛异常后直接退出，而父进程仍阻塞在
`queue.get()` 上，**界面上没有任何输出**。这就是"看起来没启动"的直接原因。

### 3. 真正的 hard blocker：拿不到 DVT 定位服务

把隧道打通后（配对成功、`UsbNcm Network(WeTest)` 网卡状态 Up），对比两套依赖在
**同一台设备、同一根线**上能看到的 RSD 服务：

```text
上游 pymobiledevice3 2.46.1  ——  7 个服务，全是 untrusted
  com.apple.fusion.remote.service
  com.apple.internal.dt.coredevice.untrusted.tunnelservice
  com.apple.internal.ptdremoted
  com.apple.mobile.insecure_notification_proxy.remote
  com.apple.mobile.insecure_notification_proxy.shim.remote
  com.apple.mobile.lockdown.remote.untrusted
  com.apple.osanalytics.logTransfer

本项目 pymobiledevice3 11.69.1 ——  64 个服务
  ... com.apple.instruments.dtservicehub ✅   ← 定位就靠它
  com.apple.dt.remoteFetchSymbols
  com.apple.dt.remotepairingdeviced.lockdown.shim.remote
  ...
```

`com.apple.instruments.dtservicehub` 不存在，`DvtSecureSocketProxyService` 就无从连起，
上游的定位流程在这种设备上**不可能成功**，这不是配置问题。

### 4. 另外两个附带发现

- 上游 `DvtSecureSocketProxyService(lockdown)` 走 USB lockdown 时直接 `InvalidService`：
  iOS 17+ 的开发者服务只在受信 RSD 隧道里暴露，不再走普通 lockdown。
- 上游 `init/init.py` 里的版本判断 `version.split(".")[0] < "17"` 是**字符串比较**，
  `"27" < "17"` 恰好为 False 才没有误拦，纯属巧合。

## 本项目的解法

- 升到 `pymobiledevice3 >= 11`，用 `establish_userspace_rsd()` 的 userspace 隧道
  （顺带不再需要管理员权限）
- 用 `DvtProvider` + `LocationSimulation` 异步写坐标
- 隧道/DVT 失败都给出明确报错，不再静默卡死

验证方式见 `iosrealrun --diagnose`：它会真写一个测试坐标并保持 5 秒，手机上打开
「地图」能直接看到。

## 附：设备与工具版本

```text
设备      iPhone18,3 / iOS 27.0.1 / Build 24A446
主机      Windows 11 (MINGW64)
Python    3.12.10
pmd3      2.46.1（上游，失败） / 11.69.1（本项目，成功）
```
