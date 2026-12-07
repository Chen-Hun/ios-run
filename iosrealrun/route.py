# SPDX-License-Identifier: MPL-2.0
#
# Derived from iOSRealRun-cli-17 (https://github.com/iOSRealRun/iOSRealRun-cli-17),
# files util/route.py and init/route.py, licensed under the Mozilla Public License 2.0.
# Modifications: wrapped in a Route object with validation, accepts JSON as well as
# Python-literal input, added statistics and bounds helpers.

"""路线文件解析与统计。

路线文件是一行逗号分隔的点，形如::

    {"lng":"120.73","lat":"30.52"},{"lng":"120.74","lat":"30.52"},...

坐标按 **百度 BD-09** 解读（配合 :func:`route_math.bd09_to_wgs84` 转成 iOS 的 WGS-84）。
"""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from .route_math import LatLng, haversine

#: 路线文件的默认存放目录（相对项目根目录）
ROUTES_DIR = "routes"


class RouteError(ValueError):
    """路线内容无法解析或点数不足。"""


_TRAILING_COMMA = re.compile(r",\s*$")


def _parse_items(text: str) -> list[dict]:
    body = text.strip()
    if not body:
        raise RouteError("route file is empty")
    # 容忍换行、制表符和结尾多余的逗号
    body = _TRAILING_COMMA.sub("", body.replace("\n", " ").replace("\r", " ").replace("\t", " "))

    errors: list[str] = []
    try:
        parsed = json.loads("[" + body + "]")
    except json.JSONDecodeError as exc:
        errors.append(f"json: {exc}")
        try:
            parsed = ast.literal_eval("[" + body + "]")
        except (ValueError, SyntaxError) as exc2:
            errors.append(f"literal: {exc2}")
            raise RouteError(
                'cannot parse route; expected a list like {"lng":..,"lat":..},{...} — ' + "; ".join(errors)
            ) from exc2

    if not isinstance(parsed, list) or not parsed:
        raise RouteError("route contains no points")
    return parsed


def parse_route(text: str) -> list[LatLng]:
    """把路线文件内容解析成点列表（保持原始顺序，不闭合）。"""
    points: list[LatLng] = []
    for index, item in enumerate(_parse_items(text)):
        if not isinstance(item, dict):
            raise RouteError(f"point #{index + 1} is not an object")
        try:
            lng = float(item["lng"])
            lat = float(item["lat"])
        except KeyError as exc:
            raise RouteError(f"point #{index + 1} is missing {exc}") from exc
        except (TypeError, ValueError) as exc:
            raise RouteError(f"point #{index + 1} has a non-numeric coordinate") from exc
        if not (-180.0 <= lng <= 180.0 and -90.0 <= lat <= 90.0):
            raise RouteError(f"point #{index + 1} is out of range: lng={lng} lat={lat}")
        points.append({"lng": lng, "lat": lat})

    if len(points) < 3:
        raise RouteError(f"route needs at least 3 points to form a loop, got {len(points)}")
    return points


def loop_length(points: Sequence[LatLng]) -> float:
    """闭合一圈的总长度（米）。"""
    seq = list(points)
    if len(seq) < 2:
        return 0.0
    return sum(haversine(seq[i], seq[(i + 1) % len(seq)]) for i in range(len(seq)))


@dataclass(frozen=True)
class Route:
    """一条闭合路线。"""

    points: tuple[LatLng, ...]
    source: str = "<memory>"

    @classmethod
    def from_text(cls, text: str, source: str = "<memory>") -> Route:
        return cls(points=tuple(parse_route(text)), source=source)

    @classmethod
    def from_file(cls, path: str | Path) -> Route:
        file_path = Path(path)
        try:
            text = file_path.read_text(encoding="utf-8-sig")
        except FileNotFoundError as exc:
            raise RouteError(f"route file not found: {file_path}") from exc
        except OSError as exc:
            raise RouteError(f"cannot read route file {file_path}: {exc}") from exc
        return cls.from_text(text, source=str(file_path))

    def __len__(self) -> int:
        return len(self.points)

    def __iter__(self) -> Iterator[LatLng]:
        return iter(self.points)

    def __getitem__(self, index: int) -> LatLng:
        return self.points[index]

    @property
    def length(self) -> float:
        """一圈长度（米）。"""
        return loop_length(self.points)

    @property
    def center(self) -> LatLng:
        n = len(self.points)
        return {
            "lat": sum(p["lat"] for p in self.points) / n,
            "lng": sum(p["lng"] for p in self.points) / n,
        }

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        """(min_lng, min_lat, max_lng, max_lat)。"""
        lngs = [p["lng"] for p in self.points]
        lats = [p["lat"] for p in self.points]
        return min(lngs), min(lats), max(lngs), max(lats)


def discover_routes(directory: str | Path = ROUTES_DIR) -> list[Path]:
    """列出 ``directory`` 下的路线文件，按文件名排序。目录不存在时返回空列表。"""
    folder = Path(directory)
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".txt")


def resolve_route_path(name: str | Path, directory: str | Path = ROUTES_DIR) -> Path:
    """把用户给的路线名解析成实际路径。

    依次尝试：原样路径 → ``directory/name`` → ``directory/name.txt`` → ``name.txt``。
    因此 ``--route myroute``、``--route myroute.txt``、``--route routes/myroute.txt``
    都能找到同一个文件，不必记住前缀与后缀。
    """
    path = Path(name)
    if path.exists() or path.is_absolute():
        return path

    folder = Path(directory)
    candidates = [folder / path]
    if not path.suffix:
        candidates.append(folder / f"{path}.txt")
        candidates.append(Path(f"{path}.txt"))

    for candidate in candidates:
        if candidate.exists():
            return candidate
    return path  # 交给 Route.from_file 报错，错误信息里会带原始输入
