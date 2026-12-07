"""iOSRealRun Modern — 跨平台 iOS 虚拟定位跑步模拟器（pymobiledevice3 11.x / iOS 17+）。

SPDX-License-Identifier: MPL-2.0
"""

from .config import AppConfig, ConfigError
from .route import Route, RouteError, loop_length, parse_route

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "AppConfig",
    "ConfigError",
    "Route",
    "RouteError",
    "parse_route",
    "loop_length",
]
