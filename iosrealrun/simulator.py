# SPDX-License-Identifier: MPL-2.0
#
# Derived from iOSRealRun-cli-17 (https://github.com/iOSRealRun/iOSRealRun-cli-17),
# file run.py, licensed under the Mozilla Public License 2.0.
# Modifications: rewritten as an asynchronous loop with asyncio.sleep pacing (the original
# busy-waited in a while loop), cooperative cancellation, mid-lap deadline handling and
# periodic progress reporting.

"""跑圈调度：把一条闭合路线变成持续写入设备的坐标流。"""

from __future__ import annotations

import asyncio
import random
import time
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from .route_math import LatLng, bd09_to_wgs84, interpolate, randomize_route

#: 每圈速度的随机幅度（m/s），与原项目 run.py 的 d=15 一致
SPEED_JITTER = 15.0

#: 进度上报间隔（秒）
PROGRESS_INTERVAL = 5.0

SetLocation = Callable[[float, float], Awaitable[None]]
"""把设备定位设置到 (lat, lng)。"""

Sleeper = Callable[[float], Awaitable[Any]]
"""注入点：默认 asyncio.sleep，测试时可替换。"""


class Simulator:
    """按路线反复跑圈，直到收到停止信号。

    :param set_location: 异步回调，通常来自 :class:`~iosrealrun.device.DeviceLink`
    :param points: 路线点（BD-09），写入前会转成 WGS-84
    :param speed: 基准速度 m/s
    :param interval: 每个点的发送间隔（秒）
    :param speed_jitter: 每圈速度随机幅度（m/s）
    :param random_parts: 路线随机扰动分段数
    :param on_progress: 进度回调，接收一行字符串
    :param rng: 随机源，传入固定种子可复现
    :param sleeper: 休眠实现，默认 ``asyncio.sleep``
    :param progress_interval: 进度上报间隔（秒），设为 0 表示每个点都报
    """

    def __init__(
        self,
        set_location: SetLocation,
        points: Sequence[LatLng],
        speed: float,
        interval: float = 0.2,
        speed_jitter: float = SPEED_JITTER,
        random_parts: int = 5,
        on_progress: Callable[[str], None] | None = None,
        rng: random.Random | None = None,
        sleeper: Sleeper | None = None,
        progress_interval: float = PROGRESS_INTERVAL,
    ) -> None:
        if len(points) < 3:
            raise ValueError("route needs at least 3 points")
        if speed <= 0:
            raise ValueError("speed must be positive")
        if interval <= 0:
            raise ValueError("interval must be positive")

        self._set_location = set_location
        self._points = list(points)
        self.speed = speed
        self.interval = interval
        self.speed_jitter = speed_jitter
        self.random_parts = random_parts
        self._on_progress = on_progress or (lambda _msg: None)
        self._rng = rng or random.Random()
        self._sleep: Sleeper = sleeper or asyncio.sleep
        self.progress_interval = progress_interval

        self.laps_completed = 0
        self.points_sent = 0
        self.last_point: LatLng | None = None

    # ---------------------------------------------------------------- 单圈
    async def run_lap(
        self,
        stop: Any,
        speed: float | None = None,
        deadline: float | None = None,
    ) -> bool:
        """跑一圈。

        返回 ``True`` 表示跑完；``False`` 表示被停止信号或截止时间打断。
        """
        speed = speed or self.speed
        planned = randomize_route(
            interpolate(self._points, speed, self.interval),
            parts=self.random_parts,
            rng=self._rng,
        )
        if not planned:
            raise RuntimeError("route interpolation produced no points")

        total = len(planned)
        started = time.monotonic()
        next_report = started + self.progress_interval

        for index, point in enumerate(planned, start=1):
            if stop.is_set():
                return False
            if deadline is not None and time.monotonic() >= deadline:
                return False

            wgs = bd09_to_wgs84(point)
            before = time.monotonic()
            await self._set_location(wgs["lat"], wgs["lng"])
            self.points_sent += 1
            self.last_point = wgs

            now = time.monotonic()
            if now >= next_report:
                self._on_progress(
                    f"模拟中 {now - started:4.0f}s  本圈 {index * 100.0 / total:3.0f}%  "
                    f"已发送 {self.points_sent:5d} 点  当前位置 {wgs['lat']:.6f}, {wgs['lng']:.6f}"
                )
                next_report = now + self.progress_interval

            # 精确控速：扣掉写入本身的耗时
            delay = self.interval - (now - before)
            if delay > 0:
                try:
                    await self._sleep(delay)
                except asyncio.CancelledError:  # pragma: no cover - 取消时按停止处理
                    return False

        return True

    # ---------------------------------------------------------------- 多圈
    async def run(
        self,
        stop: Any,
        max_laps: int | None = None,
        duration: float | None = None,
    ) -> int:
        """持续跑圈，直到 ``stop`` 置位、圈数到上限或时长到上限。返回完成圈数。"""
        deadline = time.monotonic() + duration if duration else None

        while not stop.is_set():
            speed = self._next_speed()
            finished = await self.run_lap(stop, speed, deadline)

            if not finished:
                if stop.is_set():
                    self._on_progress("已收到停止信号，结束模拟")
                else:
                    self._on_progress("已达到设定时长，结束模拟")
                break

            self.laps_completed += 1
            self._on_progress(
                f"跑完一圈了（第 {self.laps_completed} 圈，本圈速度 {speed:.2f} m/s，累计 {self.points_sent} 点）"
            )
            if max_laps is not None and self.laps_completed >= max_laps:
                break

        return self.laps_completed

    def _next_speed(self) -> float:
        """每圈在 speed ± speed_jitter 内随机一次（保持原项目的配速抖动）。"""
        if not self.speed_jitter:
            return self.speed
        try:
            delta = (2 * self._rng.random() - 1) * self.speed_jitter
            return max(0.5, 1000.0 / (1000.0 / self.speed + delta))
        except ZeroDivisionError:  # pragma: no cover - 极端参数
            return self.speed
