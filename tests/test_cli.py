# SPDX-License-Identifier: MPL-2.0

"""CLI 相关测试：参数解析与统计输出格式（不连接设备）。"""

from __future__ import annotations

import pytest

from iosrealrun.cli import _split_duration, build_parser, format_stats
from iosrealrun.config import AppConfig
from iosrealrun.route import Route

SQUARE = (
    '{"lng":"120.7000","lat":"31.5400"},'
    '{"lng":"120.7012","lat":"31.5400"},'
    '{"lng":"120.7012","lat":31.5412},'
    '{"lng":"120.7000","lat":31.5412}'
)


class TestSplitDuration:
    @pytest.mark.parametrize(
        ("seconds", "expected"),
        [
            (0, (0, 0)),
            (59, (0, 59)),
            (60, (1, 0)),
            (119.7, (2, 0)),  # 四舍五入到 60 秒必须进位，不能出现 "1 分 60 秒"
            (359.71, (6, 0)),
            (303.03, (5, 3)),
        ],
    )
    def test_normalizes(self, seconds, expected):
        assert _split_duration(seconds) == expected

    def test_never_produces_sixty_seconds(self):
        for total in range(0, 1200):
            _, seconds = _split_duration(total + 0.7)
            assert 0 <= seconds < 60


class TestFormatStats:
    def test_contains_key_fields(self):
        route = Route.from_text(SQUARE)
        text = format_stats(route, AppConfig(speed=3.3))

        assert "点数" in text
        assert "一圈长度" in text
        assert "配速       : 5'03\"/km" in text
        assert route.source in text

    @pytest.mark.parametrize(
        ("speed", "pace"),
        [
            (2.78, "6'00\"/km"),
            (3.33, "5'00\"/km"),
            (4.17, "4'00\"/km"),
            (2.0, "8'20\"/km"),
        ],
    )
    def test_pace_has_no_sixty_seconds_bug(self, speed, pace):
        """回归：v=2.78 曾经显示成 5'60"/km。"""
        text = format_stats(Route.from_text(SQUARE), AppConfig(speed=speed))
        assert pace in text
        assert "'60\"" not in text
        assert " 60 秒" not in text


class TestParser:
    def test_defaults(self):
        args = build_parser().parse_args([])
        assert args.config == "config.yaml"
        assert args.route is None
        assert args.speed is None
        assert args.duration == 0.0
        assert args.laps == 0
        assert args.dry_run is False
        assert args.diagnose is False

    def test_short_flags(self):
        args = build_parser().parse_args(["-r", "a.txt", "-s", "2.78", "-d", "10", "-n", "2", "-q"])
        assert args.route == "a.txt"
        assert args.speed == pytest.approx(2.78)
        assert args.duration == pytest.approx(10)
        assert args.laps == 2
        assert args.quiet is True

    def test_long_flags(self):
        args = build_parser().parse_args(
            ["--route", "b.txt", "--speed", "3.3", "--dry-run", "--diagnose", "--udid", "ABC"]
        )
        assert args.route == "b.txt"
        assert args.dry_run and args.diagnose
        assert args.udid == "ABC"
