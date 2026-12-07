# SPDX-License-Identifier: MPL-2.0
#
# Derived from iOSRealRun-cli-17 (https://github.com/iOSRealRun/iOSRealRun-cli-17),
# file config.py, licensed under the Mozilla Public License 2.0.
# Modifications: dataclass with defaults and validation, accepts both the original
# key names (v / routeConfig) and the readable ones (speed / route).

"""配置加载。

兼容原项目的 ``config.yaml`` 字段名::

    v: 3.3                 # 速度 m/s（也接受 speed）
    routeConfig: "route.txt"   # 路线文件（也接受 route）

原项目里的 ``libimobiledeviceDir`` / ``imageDir`` 已不再使用，存在也会被忽略。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_FILE = "config.yaml"
DEFAULT_SPEED = 3.3
DEFAULT_ROUTE_FILE = "routes/route.txt"

#: 合理速度区间（m/s），超出视为配置错误：0.5 m/s ≈ 33 分钟/公里，12 m/s ≈ 2'23"/km
MIN_SPEED = 0.5
MAX_SPEED = 12.0


class ConfigError(ValueError):
    """配置文件无法读取或取值非法。"""


@dataclass
class AppConfig:
    """运行配置。"""

    speed: float = DEFAULT_SPEED
    route_file: str = DEFAULT_ROUTE_FILE
    #: 每圈速度随机幅度（±m/s），对应原项目 run.py 里的 d=15
    speed_jitter: float = 15.0
    #: 每个定位点的发送间隔（秒）
    interval: float = 0.2
    #: 路线随机扰动的分段数
    random_parts: int = 5
    source: str = field(default=DEFAULT_CONFIG_FILE, compare=False)

    def __post_init__(self) -> None:
        if not (MIN_SPEED <= self.speed <= MAX_SPEED):
            raise ConfigError(f"speed must be between {MIN_SPEED} and {MAX_SPEED} m/s, got {self.speed}")
        if self.interval <= 0:
            raise ConfigError(f"interval must be positive, got {self.interval}")
        if self.random_parts < 1:
            raise ConfigError(f"random_parts must be >= 1, got {self.random_parts}")
        if not self.route_file:
            raise ConfigError("route file must be set")

    def pace_per_km(self) -> tuple[int, int]:
        """配速（分, 秒）每公里。秒数四舍五入到 60 时向分钟进位。"""
        total = 1000.0 / self.speed
        minutes = int(total // 60)
        seconds = int(round(total - minutes * 60))
        if seconds == 60:
            minutes += 1
            seconds = 0
        return minutes, seconds

    @classmethod
    def from_mapping(cls, data: Mapping[str, Any], source: str = "<mapping>") -> AppConfig:
        def _pick(*names: str, default: Any) -> Any:
            for name in names:
                if name in data and data[name] is not None:
                    return data[name]
            return default

        speed_raw = _pick("speed", "v", default=DEFAULT_SPEED)
        route_raw = _pick("route", "routeConfig", default=DEFAULT_ROUTE_FILE)

        try:
            speed = float(speed_raw)
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"speed is not a number: {speed_raw!r}") from exc
        if not isinstance(route_raw, str):
            raise ConfigError(f"route file name must be a string, got {route_raw!r}")

        return cls(
            speed=speed,
            route_file=route_raw,
            speed_jitter=float(_pick("speed_jitter", default=15.0)),
            interval=float(_pick("interval", default=0.2)),
            random_parts=int(_pick("random_parts", default=5)),
            source=source,
        )

    @classmethod
    def load(cls, path: str | Path = DEFAULT_CONFIG_FILE) -> AppConfig:
        """从 YAML 读取；文件不存在时返回默认配置。"""
        config_path = Path(path)
        if not config_path.exists():
            return cls()

        try:
            import yaml
        except ImportError as exc:  # pragma: no cover - 依赖缺失时给出明确提示
            raise ConfigError("PyYAML is required to read the config file: pip install pyyaml") from exc

        try:
            raw = yaml.safe_load(config_path.read_text(encoding="utf-8-sig"))
        except OSError as exc:
            raise ConfigError(f"cannot read {config_path}: {exc}") from exc
        except yaml.YAMLError as exc:
            raise ConfigError(f"invalid YAML in {config_path}: {exc}") from exc

        if raw is None:
            return cls(source=str(config_path))
        if not isinstance(raw, dict):
            raise ConfigError(f"{config_path} must contain a mapping, got {type(raw).__name__}")
        return cls.from_mapping(raw, source=str(config_path))
