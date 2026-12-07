# SPDX-License-Identifier: MPL-2.0
#
# New file for iOSRealRun Modern (the upstream 2.x implementation was replaced entirely
# because pymobiledevice3 2.x cannot reach the DVT location service on iOS 17+).

"""设备链路：无根隧道 + DVT 定位通道。

这是与 pymobiledevice3 11.x 交互的唯一入口，其余模块只关心 ``set_location`` 回调。

为什么不用管理员权限：新版 pymobiledevice3 提供 userspace 隧道（纯 Python 网络栈），
不需要 tun 设备、不需要 WinTun 驱动，因此 Windows 上也不会弹 UAC。
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

logger = logging.getLogger(__name__)


class DeviceError(RuntimeError):
    """隧道或定位服务不可用。"""


class DeviceLink:
    """异步上下文管理器：建立隧道、连接 DVT、打开定位通道。

    用法::

        async with DeviceLink() as link:
            await link.set_location(31.54, 104.70)
            await link.clear()
    """

    def __init__(self, udid: str | None = None, connect_timeout: float = 60.0) -> None:
        self.udid = udid
        self.connect_timeout = connect_timeout
        self._rsd: Any = None
        self._dvt_cm: Any = None
        self._dvt: Any = None
        self._sim_cm: Any = None
        self._sim: Any = None

    # ------------------------------------------------------------------ 生命周期
    async def __aenter__(self) -> DeviceLink:
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()

    async def connect(self) -> None:
        from pymobiledevice3.remote.userspace_tunnel import establish_userspace_rsd

        try:
            self._rsd = await asyncio.wait_for(
                establish_userspace_rsd(serial=self.udid),
                timeout=self.connect_timeout,
            )
        except asyncio.TimeoutError as exc:
            raise DeviceError(
                f"tunnel establishment timed out after {self.connect_timeout:.0f}s.\n"
                "the device may have been unplugged, locked or asleep: reconnect it, unlock it "
                "and try again (raise --connect-timeout if your device needs longer)"
            ) from exc
        except Exception as exc:
            hint = ""
            if type(exc).__name__ == "NoDeviceConnectedError":
                hint = (
                    "\nthe device is not connected: check the cable, unlock the phone, make sure "
                    "exactly ONE device is attached, and tap Trust on the device"
                )
            raise DeviceError(f"could not establish the device tunnel: {exc}{hint}") from exc

        device_info = getattr(self._rsd, "peer_info", {}) or {}
        services = device_info.get("Services") or {}
        required = "com.apple.instruments.dtservicehub"
        if required not in services:
            raise DeviceError(
                f"device does not expose {required} ({len(services)} services advertised).\n"
                "developer mode must be enabled: Settings → Privacy & Security → Developer Mode"
            )

        from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
        from pymobiledevice3.services.dvt.instruments.location_simulation import LocationSimulation

        self._dvt_cm = DvtProvider(self._rsd)
        self._dvt = await self._dvt_cm.__aenter__()
        self._sim_cm = LocationSimulation(self._dvt)
        self._sim = await self._sim_cm.__aenter__()

    async def close(self) -> None:
        for cm in (self._sim_cm, self._dvt_cm):
            if cm is None:
                continue
            try:
                await cm.__aexit__(None, None, None)
            except Exception:  # pragma: no cover - 关闭阶段尽力而为
                logger.debug("error while closing device services", exc_info=True)
        self._sim = self._sim_cm = None
        self._dvt = self._dvt_cm = None
        self._rsd = None

    # ------------------------------------------------------------------ 操作
    async def set_location(self, latitude: float, longitude: float) -> None:
        """把设备上报的定位设置为给定坐标。"""
        if self._sim is None:
            raise DeviceError("device link is not connected")
        await self._sim.set(latitude, longitude)

    async def clear(self) -> None:
        """停止模拟，恢复真实 GPS。"""
        if self._sim is None:
            return
        await self._sim.clear()

    # ------------------------------------------------------------------ 信息
    @property
    def is_connected(self) -> bool:
        """定位通道是否已打开。"""
        return self._sim is not None

    @property
    def description(self) -> str:
        if self._rsd is None:
            return "not connected"
        return str(self._rsd)

    @property
    def product_version(self) -> str | None:
        return getattr(self._rsd, "product_version", None) if self._rsd is not None else None
