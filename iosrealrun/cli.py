# SPDX-License-Identifier: MPL-2.0
#
# New file for iOSRealRun Modern.

"""命令行入口。"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import signal
import sys
import threading
import traceback
from collections.abc import Sequence
from pathlib import Path

from .config import DEFAULT_CONFIG_FILE, AppConfig, ConfigError
from .picker import choose_route, is_interactive, scan_routes
from .route import ROUTES_DIR, Route, RouteError, discover_routes, resolve_route_path

PROG = "iosrealrun"

DESCRIPTION = """\
用 iPhone / iPad（iOS 17+，需开启开发者模式）模拟跑步定位，沿一条闭合路线反复跑圈。
路线文件用百度 BD-09 坐标拾取，程序会自动换算成 iOS 上报用的 WGS-84。"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description=DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-c", "--config", default=DEFAULT_CONFIG_FILE, help="配置文件（默认 config.yaml）")
    parser.add_argument("-r", "--route", help="路线文件，覆盖配置里的 routeConfig")
    parser.add_argument("-s", "--speed", type=float, help="速度 m/s，覆盖配置里的 v")
    parser.add_argument("-d", "--duration", type=float, default=0.0, help="只运行这么多秒后自动停止")
    parser.add_argument("-n", "--laps", type=int, default=0, help="只跑这么多圈后停止（0=不限）")
    parser.add_argument("-u", "--udid", help="指定设备 UDID（默认取唯一连接的设备）")
    parser.add_argument(
        "--connect-timeout",
        type=float,
        default=60.0,
        metavar="SEC",
        help="建立隧道的超时时间，默认 60 秒（设备较慢或首次配对时可调大）",
    )
    parser.add_argument(
        "--no-prompt",
        action="store_true",
        help="不弹出路线选择菜单，直接用 --route 或 config.yaml 里指定的路线",
    )
    parser.add_argument("--dry-run", action="store_true", help="只解析路线并打印统计，不连接设备")
    parser.add_argument("--diagnose", action="store_true", help="只做设备链路自检，不跑圈")
    parser.add_argument("-q", "--quiet", action="store_true", help="不打印每 5 秒的进度")
    parser.add_argument("-V", "--version", action="store_true", help="显示版本号")
    return parser


def _split_duration(seconds_total: float) -> tuple[int, int]:
    """把秒数拆成 (分, 秒)，秒数四舍五入到 60 时向分钟进位。"""
    minutes = int(seconds_total // 60)
    seconds = int(round(seconds_total - minutes * 60))
    if seconds == 60:
        minutes += 1
        seconds = 0
    return minutes, seconds


def format_stats(route: Route, config: AppConfig) -> str:
    pace_min, pace_sec = config.pace_per_km()
    lap_min, lap_sec = _split_duration(route.length / config.speed)
    return "\n".join(
        [
            "=" * 62,
            f"路线文件   : {route.source}",
            f"点数       : {len(route)}",
            f"一圈长度   : {route.length:.1f} m",
            f"速度       : {config.speed:.2f} m/s ({config.speed * 3.6:.1f} km/h)",
            f"单圈用时   : {lap_min} 分 {lap_sec:02d} 秒",
            f"配速       : {pace_min}'{pace_sec:02d}\"/km",
            "=" * 62,
        ]
    )


async def _diagnose(link) -> int:
    print(f"设备       : {link.description}")
    print(f"iOS 版本   : {link.product_version}")
    print("尝试写入一个测试坐标 (31.540412, 104.701102) 并保持 5 秒 ...")
    await link.set_location(31.540412, 104.701102)
    await asyncio.sleep(5)
    await link.clear()
    print("已清除测试坐标，链路正常 ✅")
    return 0


async def run(args: argparse.Namespace) -> int:
    try:
        config = AppConfig.load(args.config)
    except ConfigError as exc:
        print(f"配置错误: {exc}", file=sys.stderr)
        return 2

    if args.speed:
        config.speed = args.speed

    requested = args.route or config.route_file
    route_path = resolve_route_path(requested)

    # 没显式指定路线、且连着终端（不是管道）时，列出 routes/ 里的路线让用户选
    if not args.route and not args.no_prompt and is_interactive():
        choices = [c for c in scan_routes() if c.usable]
        if len(choices) > 1:
            picked = choose_route(choices, default_path=route_path if route_path.is_file() else None)
            if picked is None:
                print("已取消。")
                return 130
            route_path = picked.path
        elif len(choices) == 1 and not route_path.is_file():
            route_path = choices[0].path
            print(f"使用 routes 里唯一的路线：{choices[0].name}（{choices[0].describe().strip()}）")

    try:
        route = Route.from_file(route_path)
    except RouteError as exc:
        print(f"路线错误: {exc}", file=sys.stderr)
        print(_route_help(requested), file=sys.stderr)
        return 2

    print(format_stats(route, config))

    if args.dry_run and not args.diagnose:
        print("--dry-run：不连接设备，退出")
        return 0

    from .device import DeviceError, DeviceLink
    from .simulator import Simulator

    stop = threading.Event()

    def on_sigint(signum, frame):  # noqa: ANN001 - signal handler signature
        if stop.is_set():
            print("\n再次收到 Ctrl+C，强制退出（定位可能未恢复，重启手机即可）", flush=True)
            raise KeyboardInterrupt
        stop.set()
        print("\n收到 Ctrl+C，正在收尾（再按一次强制退出）...", flush=True)

    previous_handler = None
    try:
        previous_handler = signal.signal(signal.SIGINT, on_sigint)
    except (ValueError, OSError):  # pragma: no cover - 非主线程
        logging.debug("could not install SIGINT handler")

    link = DeviceLink(udid=args.udid, connect_timeout=args.connect_timeout)
    cleared = False
    stopped_by = "normal"
    try:
        print()
        print("正在建立无根隧道（不需要管理员权限）...")
        if args.diagnose:
            try:
                await link.connect()
            except DeviceError as exc:
                print(f"链路自检失败: {exc}", file=sys.stderr)
                return 1
            return await _diagnose(link)

        try:
            await link.connect()
        except DeviceError as exc:
            print(f"启动失败: {exc}", file=sys.stderr)
            print("\n请依次确认：", file=sys.stderr)
            print("  1) 只有一台 iPhone/iPad 连着，且已解锁、已在手机上点过「信任」", file=sys.stderr)
            print("  2) iTunes / Apple 设备服务正在运行", file=sys.stderr)
            print("  3) 手机上「开发者模式」已开启", file=sys.stderr)
            print("  4) 需要 pymobiledevice3 >= 11：pip install -r requirements.txt", file=sys.stderr)
            return 1

        print(f"设备已连接 : {link.description}")
        print("定位服务已就绪，开始模拟跑步")
        print("按 Ctrl+C 停止（会自动恢复真实定位）")
        print()

        progress = (lambda _m: None) if args.quiet else print
        simulator = Simulator(
            set_location=link.set_location,
            points=route.points,
            speed=config.speed,
            interval=config.interval,
            speed_jitter=config.speed_jitter,
            random_parts=config.random_parts,
            on_progress=progress,
        )
        await simulator.run(
            stop=asyncio_event(stop),
            max_laps=args.laps or None,
            duration=args.duration or None,
        )
        stopped_by = "stop" if stop.is_set() else "limit"
    finally:
        try:
            if link.is_connected:
                await link.clear()
                cleared = True
        except Exception:
            print("⚠️ 清除模拟定位失败：", file=sys.stderr)
            traceback.print_exc()
        await link.close()
        if previous_handler is not None:
            with contextlib.suppress(ValueError, OSError):
                signal.signal(signal.SIGINT, previous_handler)

    if cleared:
        print("已恢复真实定位 ✅")
    elif stopped_by != "normal":
        print("⚠️ 未能确认已恢复真实定位，若手机定位异常请重启手机", file=sys.stderr)
    return 0


def asyncio_event(thread_event: threading.Event) -> asyncio.Event:
    """把 threading.Event 适配成 asyncio.Event 以便在协程里等待。"""

    class _ThreadEventAdapter:
        __slots__ = ("_event",)

        def __init__(self, event: threading.Event) -> None:
            self._event = event

        def is_set(self) -> bool:
            return self._event.is_set()

        def set(self) -> None:
            self._event.set()

        def clear(self) -> None:
            self._event.clear()

        async def wait(self) -> bool:  # pragma: no cover - 仅兼容 asyncio API
            while not self._event.is_set():
                await asyncio.sleep(0.1)
            return True

    return _ThreadEventAdapter(thread_event)  # type: ignore[return-value]


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.version:
        from . import __version__

        print(f"{PROG} {__version__}")
        return 0

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    try:
        return asyncio.run(run(args))
    except KeyboardInterrupt:
        print("已中断")
        return 130


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())


def _route_help(requested: str) -> str:
    """路线找不到时给出可操作说明，并列出 routes/ 里已有的文件。"""
    project_dir = Path.cwd()
    lines = [
        "",
        "路线文件应该放在 routes 文件夹里（和 config.yaml 同级的那个）：",
        f"  项目目录 : {project_dir}",
        f"  路线目录 : {project_dir / ROUTES_DIR}",
        f"  要找的是 : {requested}",
    ]
    available = discover_routes()
    if available:
        lines.append("")
        lines.append("routes 里现有的路线（--route 只写文件名即可）：")
        lines.extend(f"  - {item.stem}" for item in available)
    else:
        lines.append("")
        lines.append("routes 文件夹里还没有路线文件。")
    lines.extend(
        [
            "",
            "三种做法：",
            "  1) 画一条：浏览器打开 route_editor/index.html → 画一圈 → 存为 .txt → 放进 routes 文件夹",
            "  2) 指定一条：iosrealrun --route swust-track      （可省略 routes/ 前缀和 .txt）",
            "  3) 直接用自带示例：iosrealrun --route swust-track",
        ]
    )
    return "\n".join(lines)
