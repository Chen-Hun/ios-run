# SPDX-License-Identifier: MPL-2.0

"""跑圈调度测试（不需要设备：注入假的 set_location 与 sleeper）。"""

from __future__ import annotations

import asyncio
import random

import pytest

from iosrealrun.route_math import haversine
from iosrealrun.simulator import Simulator

# 边长约 22 m 的小方框：一圈 ~88 m，测试里用高速跑，一圈不到 1 秒
SQUARE = (
    {"lat": 31.5400, "lng": 104.7000},
    {"lat": 31.5400, "lng": 104.7002},
    {"lat": 31.5402, "lng": 104.7002},
    {"lat": 31.5402, "lng": 104.7000},
)

SPEED = 200.0  # m/s，仅用于测试加速
INTERVAL = 0.001


class Recorder:
    def __init__(self) -> None:
        self.points: list[tuple[float, float]] = []

    async def __call__(self, latitude: float, longitude: float) -> None:
        self.points.append((latitude, longitude))


@pytest.fixture
def stop_event() -> asyncio.Event:
    return asyncio.Event()


def make_simulator(recorder: Recorder, **kwargs) -> Simulator:
    params = {
        "speed": SPEED,
        "interval": INTERVAL,
        "speed_jitter": 0.0,
        "random_parts": 3,
        "progress_interval": 0.0,
    }
    params.update(kwargs)
    return Simulator(recorder, SQUARE, **params)


async def test_single_lap_sends_points(stop_event):
    recorder = Recorder()
    sim = make_simulator(recorder)
    finished = await sim.run_lap(stop_event)

    assert finished is True
    assert len(recorder.points) > 10
    assert sim.points_sent == len(recorder.points)


async def test_coordinates_are_converted_to_wgs84(stop_event):
    """写入设备的坐标应当比 BD-09 输入整体偏移数百米（说明确实做了转换）。"""
    recorder = Recorder()
    sim = make_simulator(recorder)
    await sim.run_lap(stop_event)

    first_lat, first_lng = recorder.points[0]
    shift = haversine(
        {"lat": first_lat, "lng": first_lng},
        {"lat": SQUARE[0]["lat"], "lng": SQUARE[0]["lng"]},
    )
    assert 100 < shift < 1500, shift


async def test_stop_event_interrupts_lap(stop_event):
    recorder = Recorder()
    sim = make_simulator(recorder, speed=20.0, interval=0.01)

    async def stop_soon() -> None:
        await asyncio.sleep(0.05)
        stop_event.set()

    task = asyncio.create_task(stop_soon())
    finished = await sim.run_lap(stop_event)
    await task

    assert finished is False
    assert sim.points_sent > 0


async def test_deadline_interrupts_lap(stop_event):
    """--duration 必须在圈内生效，而不是等这一圈跑完。"""
    recorder = Recorder()
    sim = make_simulator(recorder, speed=20.0, interval=0.01)
    deadline = asyncio.get_running_loop().time()

    finished = await sim.run_lap(stop_event, deadline=deadline)

    assert finished is False
    assert sim.points_sent == 0


async def test_run_respects_max_laps(stop_event):
    recorder = Recorder()
    sim = make_simulator(recorder)
    laps = await sim.run(stop_event, max_laps=2)

    assert laps == 2
    assert sim.laps_completed == 2


async def test_run_respects_duration(stop_event):
    recorder = Recorder()
    sim = make_simulator(recorder, speed=20.0, interval=0.01)
    laps = await sim.run(stop_event, duration=0.2)

    assert laps == 0  # 一圈都没跑完就被时长打断
    assert sim.points_sent > 0
    assert not stop_event.is_set()


async def test_run_reports_lap_completion(stop_event):
    messages: list[str] = []
    recorder = Recorder()
    sim = make_simulator(recorder, on_progress=messages.append)
    await sim.run(stop_event, max_laps=1)

    assert any("跑完一圈了" in m for m in messages)
    assert any("模拟中" in m for m in messages)


async def test_progress_can_be_disabled(stop_event):
    messages: list[str] = []
    recorder = Recorder()
    sim = make_simulator(recorder, on_progress=messages.append, progress_interval=3600.0)
    await sim.run_lap(stop_event)

    assert not any("模拟中" in m for m in messages)


async def test_speed_jitter_stays_in_range():
    sim = Simulator(Recorder(), SQUARE, speed=3.0, interval=0.2, rng=random.Random(7))
    speeds = [sim._next_speed() for _ in range(50)]  # noqa: SLF001 - 直接验证抖动范围

    assert all(0.5 <= s <= 6.5 for s in speeds)
    assert len(set(speeds)) > 1


async def test_no_jitter_returns_base_speed():
    sim = Simulator(Recorder(), SQUARE, speed=3.3, interval=0.2, speed_jitter=0.0)
    assert sim._next_speed() == pytest.approx(3.3)  # noqa: SLF001


async def test_rejects_short_route():
    with pytest.raises(ValueError, match="at least 3"):
        Simulator(Recorder(), SQUARE[:2], speed=3.0)


async def test_rejects_bad_interval():
    with pytest.raises(ValueError, match="interval"):
        Simulator(Recorder(), SQUARE, speed=3.0, interval=0)
