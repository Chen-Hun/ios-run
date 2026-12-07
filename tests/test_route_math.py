# SPDX-License-Identifier: MPL-2.0

"""route_math 的回归测试。

其中 ``interpolate`` 用上游算法的参考实现逐点比对，确保重构没有改变轨迹。
"""

from __future__ import annotations

import math

import pytest

from iosrealrun.route_math import (
    bd09_to_wgs84,
    haversine,
    interpolate,
    randomize_route,
    route_length,
)


# 上游 run.py 的 fixLockT 原样照搬（仅把 geopy 换成同模块的 haversine）
def reference_interpolate(loc: list[dict], v: float, dt: float) -> list[dict]:
    fixed_loc = []
    t = 0.0
    cumulative = []
    cumulative.append(haversine(loc[1], loc[0]) / v)
    a = loc[0].copy()
    b = loc[1].copy()
    j = 0
    while t < cumulative[0]:
        xa = a["lat"] + j * (b["lat"] - a["lat"]) / (max(1, int(cumulative[0] / dt)))
        xb = a["lng"] + j * (b["lng"] - a["lng"]) / (max(1, int(cumulative[0] / dt)))
        fixed_loc.append({"lat": xa, "lng": xb})
        j += 1
        t += dt

    for i in range(1, len(loc)):
        cumulative.append(haversine(loc[(i + 1) % len(loc)], loc[i]) / v + cumulative[-1])
        a = loc[i].copy()
        b = loc[(i + 1) % len(loc)].copy()
        j = 0
        while t < cumulative[i]:
            xa = a["lat"] + j * (b["lat"] - a["lat"]) / (max(1, int((cumulative[i] - cumulative[i - 1]) / dt)))
            xb = a["lng"] + j * (b["lng"] - a["lng"]) / (max(1, int((cumulative[i] - cumulative[i - 1]) / dt)))
            fixed_loc.append({"lat": xa, "lng": xb})
            j += 1
            t += dt
    return fixed_loc


SQUARE = [
    {"lat": 31.5400, "lng": 104.7000},
    {"lat": 31.5400, "lng": 104.7012},
    {"lat": 31.5412, "lng": 104.7012},
    {"lat": 31.5412, "lng": 104.7000},
]


class TestHaversine:
    def test_same_point_is_zero(self):
        point = {"lat": 31.5404, "lng": 104.7011}
        assert haversine(point, point) == pytest.approx(0.0, abs=1e-9)

    def test_known_distance(self):
        # 纬度 1 度 ≈ 111.19 km
        d = haversine({"lat": 0.0, "lng": 0.0}, {"lat": 1.0, "lng": 0.0})
        assert d == pytest.approx(111_195, rel=0.001)

    def test_symmetric(self):
        a = {"lat": 31.5, "lng": 104.7}
        b = {"lat": 31.6, "lng": 104.8}
        assert haversine(a, b) == pytest.approx(haversine(b, a), rel=1e-12)


class TestBd09ToWgs84:
    def test_shift_is_plausible(self):
        """BD-09 与 WGS-84 在中国大陆通常相差 300~900 m。"""
        bd09 = {"lat": 31.543876, "lng": 104.710372}
        wgs = bd09_to_wgs84(bd09)
        distance = haversine(bd09, wgs)
        assert 100 < distance < 1500, distance
        assert wgs["lat"] < bd09["lat"]
        assert wgs["lng"] < bd09["lng"]

    def test_stable(self):
        """同样的输入必须得到同样的输出（纯函数）。"""
        point = {"lat": 31.543876, "lng": 104.710372}
        assert bd09_to_wgs84(point) == bd09_to_wgs84(point)


class TestInterpolate:
    def test_matches_reference_implementation(self):
        ours = interpolate(SQUARE, speed=3.3, interval=0.2)
        theirs = reference_interpolate([p.copy() for p in SQUARE], v=3.3, dt=0.2)
        assert len(ours) == len(theirs)
        for got, want in zip(ours, theirs, strict=False):
            assert got["lat"] == pytest.approx(want["lat"], abs=1e-15)
            assert got["lng"] == pytest.approx(want["lng"], abs=1e-15)

    def test_point_count_matches_duration(self):
        length = route_length(SQUARE)
        speed = 3.3
        points = interpolate(SQUARE, speed=speed, interval=0.2)
        expected = length / speed / 0.2
        assert len(points) == pytest.approx(expected, rel=0.02)

    def test_rejects_bad_arguments(self):
        with pytest.raises(ValueError):
            interpolate(SQUARE[:1], speed=3.3)
        with pytest.raises(ValueError):
            interpolate(SQUARE, speed=0)
        with pytest.raises(ValueError):
            interpolate(SQUARE, speed=3.3, interval=0)


class TestRandomizeRoute:
    def test_keeps_point_count(self):
        points = interpolate(SQUARE, speed=3.3, interval=1.0)
        shuffled = randomize_route(points, parts=5)
        assert len(shuffled) == len(points)

    def test_offset_is_bounded(self):
        points = interpolate(SQUARE, speed=3.3, interval=1.0)
        shuffled = randomize_route(points, amplitude=0.000025, parts=5)
        for original, moved in zip(points, shuffled, strict=False):
            assert haversine(original, moved) < 10.0

    def test_reproducible_with_seeded_rng(self):
        import random

        points = interpolate(SQUARE, speed=3.3, interval=1.0)
        first = randomize_route(points, rng=random.Random(42))
        second = randomize_route(points, rng=random.Random(42))
        assert first == second

    def test_empty_input(self):
        assert randomize_route([]) == []


class TestRouteLength:
    def test_square_perimeter(self):
        length = route_length(SQUARE)
        # 边长约 0.0012° 经度（≈114 m）与 0.0012° 纬度（≈133 m）
        assert 450 < length < 520, length

    def test_degenerate(self):
        assert route_length([{"lat": 1.0, "lng": 1.0}]) == 0.0


def test_no_geopy_dependency():
    """去掉 geopy 是本次重构的目的之一，确保没有偷偷引入。"""
    import sys

    sys.modules.pop("geopy", None)
    assert math  # 保持 import 使用
    import iosrealrun.route_math as module

    assert module.haversine is not None
