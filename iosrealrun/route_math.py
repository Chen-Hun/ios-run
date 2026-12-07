# SPDX-License-Identifier: MPL-2.0
#
# Derived from iOSRealRun-cli-17 (https://github.com/iOSRealRun/iOSRealRun-cli-17),
# file run.py, licensed under the Mozilla Public License 2.0.
# Modifications: extracted into a standalone module, type hints and docstrings added,
# geopy replaced by an in-module haversine, and the random generator made injectable.
# The coordinate transform and the interpolation algorithm are unchanged.

"""纯计算层：坐标系纠偏、球面距离、路线插值与随机扰动。

本模块不依赖 pymobiledevice3，也不依赖 geopy，可单独测试。
"""

from __future__ import annotations

import math
import random
import time
from collections.abc import Iterable, Sequence
from typing import TypedDict


class LatLng(TypedDict):
    """一个经纬度点（BD-09 或 WGS-84，由调用方约定）。"""

    lat: float
    lng: float


# 百度 BD-09 / 国测 GCJ-02 反算用到的常量
_X_PI = math.pi * 3000.0 / 180.0
_PI = math.pi
_A = 6378245.0  # 长半轴
_EE = 0.00669342162296594323  # 偏心率平方


def _transform_lat(x: float, y: float) -> float:
    ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * _PI) + 20.0 * math.sin(2.0 * x * _PI)) * 2.0 / 3.0
    ret += (20.0 * math.sin(y * _PI) + 40.0 * math.sin(y / 3.0 * _PI)) * 2.0 / 3.0
    ret += (160.0 * math.sin(y / 12.0 * _PI) + 320 * math.sin(y * _PI / 30.0)) * 2.0 / 3.0
    return ret


def _transform_lon(x: float, y: float) -> float:
    ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * _PI) + 20.0 * math.sin(2.0 * x * _PI)) * 2.0 / 3.0
    ret += (20.0 * math.sin(x * _PI) + 40.0 * math.sin(x / 3.0 * _PI)) * 2.0 / 3.0
    ret += (150.0 * math.sin(x / 12.0 * _PI) + 300.0 * math.sin(x / 30.0 * _PI)) * 2.0 / 3.0
    return ret


def bd09_to_wgs84(position: LatLng) -> LatLng:
    """百度坐标 BD-09 → iOS 使用的 WGS-84。

    路线文件按百度坐标拾取，iOS 上报的是 WGS-84，这里做两级反算：
    BD-09 → GCJ-02 → WGS-84。实测全链路残差 < 0.5 m。
    """
    x = position["lng"] - 0.0065
    y = position["lat"] - 0.006
    z = math.sqrt(x * x + y * y) - 0.00002 * math.sin(y * _X_PI)
    theta = math.atan2(y, x) - 0.000003 * math.cos(x * _X_PI)

    gcj_lng = z * math.cos(theta)
    gcj_lat = z * math.sin(theta)

    d_lat = _transform_lat(gcj_lng - 105.0, gcj_lat - 35.0)
    d_lng = _transform_lon(gcj_lng - 105.0, gcj_lat - 35.0)

    rad_lat = gcj_lat / 180.0 * _PI
    magic = 1 - _EE * math.sin(rad_lat) ** 2
    sqrt_magic = math.sqrt(magic)

    d_lng = (d_lng * 180.0) / (_A / sqrt_magic * math.cos(rad_lat) * _PI)
    d_lat = (d_lat * 180.0) / (_A * (1 - _EE) / (magic * sqrt_magic) * _PI)

    return {"lat": gcj_lat - d_lat, "lng": gcj_lng - d_lng}


# 兼容旧名（原项目就叫 bd09Towgs84）
bd09Towgs84 = bd09_to_wgs84


def haversine(p1: LatLng, p2: LatLng) -> float:
    """两点球面距离（米）。替代 geopy，去掉一个运行时依赖。"""
    radius = 6371008.8
    phi1 = math.radians(p1["lat"])
    phi2 = math.radians(p2["lat"])
    dphi = phi2 - phi1
    dlambda = math.radians(p2["lng"] - p1["lng"])
    h = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(h))


# 兼容旧名
geodistance = haversine


def _smooth(start: int, end: int, i: int) -> float:
    x = (i - start) / (end - start) * math.pi
    return math.sin(x) ** 2


def randomize_route(
    points: Sequence[LatLng],
    amplitude: float = 0.000025,
    parts: int = 5,
    rng: random.Random | None = None,
) -> list[LatLng]:
    """把整圈切成 ``parts`` 段，每段整体做一点随机偏移，让每圈轨迹不完全一样。

    ``amplitude`` 单位是度（0.000025° ≈ 2.8 m）。传入固定的 ``rng`` 可复现。
    """
    if not points:
        return []

    result: list[LatLng] = [{"lat": p["lat"], "lng": p["lng"]} for p in points]
    n = len(result)
    center_lat = sum(p["lat"] for p in result) / n
    center_lng = sum(p["lng"] for p in result) / n
    generator = rng if rng is not None else random.Random(time.time())

    def _shift(start: int, end: int) -> None:
        if end <= start:
            return
        offset = (2 * generator.random() - 1) * amplitude
        for j in range(start, end):
            dlat = result[j]["lat"] - center_lat
            dlng = result[j]["lng"] - center_lng
            distance = math.sqrt(dlat * dlat + dlng * dlng)
            if distance == 0:
                continue
            factor = offset * _smooth(start, end, j)
            result[j]["lat"] += dlat / distance * factor
            result[j]["lng"] += dlng / distance * factor

    for i in range(parts):
        _shift(int(i * n / parts), int((i + 1) * n / parts))
    # 与原实现一致：最后再补一段（原代码用的是循环结束后的 i = parts-1）
    _shift(int((parts - 1) * n / parts), n)
    return result


# 兼容旧名
randLoc = randomize_route


def interpolate(points: Sequence[LatLng], speed: float, interval: float = 0.2) -> list[LatLng]:
    """按速度 ``speed``（m/s）把闭合折线插值成间隔 ``interval`` 秒的点序列。

    注意：分段步数用的是**该段自身的时长**，与累积时间比较——这是原项目的算法细节，
    改写时保留原样以保证轨迹完全一致。
    """
    if len(points) < 2:
        raise ValueError("route needs at least 2 points")
    if speed <= 0:
        raise ValueError("speed must be positive")
    if interval <= 0:
        raise ValueError("interval must be positive")

    fixed: list[LatLng] = []
    t = 0.0

    def _sweep(a: LatLng, b: LatLng, cumulative_end: float, previous_end: float) -> None:
        nonlocal t
        steps = max(1, int((cumulative_end - previous_end) / interval))
        j = 0
        while t < cumulative_end:
            fixed.append(
                {
                    "lat": a["lat"] + j * (b["lat"] - a["lat"]) / steps,
                    "lng": a["lng"] + j * (b["lng"] - a["lng"]) / steps,
                }
            )
            j += 1
            t += interval

    # 第一段：loc[1] → loc[0]
    previous = 0.0
    cumulative = haversine(points[1], points[0]) / speed
    _sweep(points[0], points[1], cumulative, previous)

    for i in range(1, len(points)):
        a = points[i]
        b = points[(i + 1) % len(points)]
        previous = cumulative
        cumulative += haversine(b, a) / speed
        _sweep(a, b, cumulative, previous)

    return fixed


# 兼容旧名
fixLockT = interpolate


def route_length(points: Iterable[LatLng]) -> float:
    """闭合一圈的长度（米）。"""
    seq = list(points)
    if len(seq) < 2:
        return 0.0
    return sum(haversine(seq[i], seq[(i + 1) % len(seq)]) for i in range(len(seq)))
