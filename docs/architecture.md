# 架构说明

## 为什么要分层

真机链路没法在 CI 里跑，所以本项目的核心目标是：**让尽可能多的逻辑能在没有 iPhone 的机器上测试**。

```
                ┌──────────────────────────┐
                │  cli.py  (参数、编排)     │
                └───────────┬──────────────┘
                            │
        ┌───────────────────┼────────────────────┐
        │                   │                    │
┌───────▼──────┐   ┌────────▼────────┐   ┌───────▼────────┐
│  config.py   │   │  simulator.py   │   │   device.py    │
│  配置+校验    │   │  跑圈调度(异步)  │   │ 隧道+DVT(真机)  │
└──────────────┘   └────────┬────────┘   └────────────────┘
                            │
                    ┌───────▼────────┐   ┌────────────────┐
                    │ route_math.py  │◄──┤   route.py     │
                    │ 坐标/距离/插值   │   │ 路线解析+校验   │
                    └────────────────┘   └────────────────┘
```

只有 `device.py` 会在运行时 import `pymobiledevice3`，而且是**函数内延迟导入**。
因此 `pytest` 在没装 pymobiledevice3 的环境里也能跑完（CI 就是这么做的）。

## 数据流

```text
路线文件 (BD-09)                        config.yaml
      │                                      │
      ▼                                      ▼
  route.py  ──►  Route(points)  ──►  simulator.Simulator(speed, interval)
                                          │
                          interpolate()   │  按 speed 把 418 m 的圈插值成
                                （route_math）│  约 634 个点（间隔 0.2 s）
                                          ▼
                          randomize_route()  把一圈切成 5~9 段，每段整体偏移几米
                                          │
                                          ▼
                          bd09_to_wgs84()  BD-09 → GCJ-02 → WGS-84
                                          │
                                          ▼
                          DeviceLink.set_location(lat, lng)
                                          │
                                          ▼
                          DVT: simulateLocationWithLatitude:longitude:
                                          │
                                          ▼
                                     iPhone 位置
```

## 坐标系为什么要转两次

- 路线编辑器的底图是高德瓦片，点选得到的是 **GCJ-02**（国测局加密坐标）
- 路线文件约定用**百度 BD-09**（与 iOSFakeRun / iOSRealRun 生态一致）
- iOS 设备上报和接受的是 **WGS-84**

所以链路是 `GCJ-02 → BD-09`（编辑器导出时）→ `BD-09 → GCJ-02 → WGS-84`（运行时）。
两级反算的残差在 0.1~0.5 m 量级，对跑步轨迹完全可忽略；`tests/test_route_math.py`
里有往返测试守着这条链路。

> 如果直接把 GCJ-02 当 WGS-84 用，轨迹会整体偏移几百米，跑到马路对面去。

## 设备层为什么用 userspace 隧道

iOS 17+ 的开发者服务不再通过 USB lockdown 暴露，只能走 RemoteServiceDiscovery（RSD）。
访问 RSD 要先建立 CoreDevice 隧道，有两种实现：

| | 传统隧道 | userspace 隧道（本项目） |
| --- | --- | --- |
| 实现 | 创建 tun 设备 + 路由 | 纯 Python 网络栈（PyTCP） |
| 权限 | root / 管理员 | 普通用户 |
| Windows | 需安装 WinTun 驱动 | 无需额外驱动 |

上游用传统隧道，所以在 Windows 上必须"以管理员身份运行"。本项目用
`pymobiledevice3.remote.userspace_tunnel.establish_userspace_rsd()`，省掉了这层麻烦。

## 速度模型

- `config.speed`（即 `v`）是基准速度，m/s
- 每圈开始时在 `speed ± speed_jitter` 内随机一次，按配速等比例换算：
  `v' = 1000 / (1000/v + δ)`，其中 `δ ∈ [-jitter, +jitter]`
- 圈内匀速，但路线本身做了随机分段偏移，所以每圈轨迹不完全重合

这样做的目的与原项目一致：让日志看起来像真人跑步，而不是机械重复。注意本项目**不模拟步数**
（DVT 不提供该能力，上游也一样）。
