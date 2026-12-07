# SPDX-License-Identifier: MPL-2.0
#
# New file for iOSRealRun Modern.

"""启动时的路线选择器。

把 ``routes/`` 里的路线列成菜单，让用户启动后直接选，不必每次改 config.yaml。
所有函数都支持注入 ``input_fn`` / ``print_fn``，因此可以在测试里脱离终端验证。
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from .route import ROUTES_DIR, Route, RouteError, resolve_route_path


@dataclass(frozen=True)
class RouteChoice:
    """菜单里的一项。"""

    name: str
    path: Path
    points: int = 0
    length: float = 0.0
    error: str = ""

    @property
    def usable(self) -> bool:
        return not self.error

    def describe(self) -> str:
        """一行摘要，用于菜单显示。"""
        if self.error:
            return f"{self.name:<20}  不可用（{self.error}）"
        return f"{self.name:<20}  {self.points:>3} 点  {self.length:>7.1f} m"


def scan_routes(directory: str | Path = ROUTES_DIR) -> list[RouteChoice]:
    """扫描路线目录，返回按名字排序的可选路线（含解析失败的，便于提示用户）。"""
    folder = Path(directory)
    if not folder.is_dir():
        return []

    choices: list[RouteChoice] = []
    for path in sorted(folder.glob("*.txt")):
        try:
            route = Route.from_file(path)
        except RouteError as exc:
            choices.append(RouteChoice(name=path.stem, path=path, error=str(exc)))
            continue
        choices.append(RouteChoice(name=path.stem, path=path, points=len(route), length=route.length))
    return choices


def _match(choices: Sequence[RouteChoice], token: str) -> RouteChoice | None:
    """按序号或名字匹配；名字匹配支持唯一前缀。"""
    token = token.strip()
    if not token:
        return None

    if token.isdigit():
        index = int(token) - 1
        if 0 <= index < len(choices):
            return choices[index]
        return None

    lowered = token.lower()
    for choice in choices:
        if choice.name.lower() == lowered:
            return choice

    prefix_hits = [c for c in choices if c.name.lower().startswith(lowered)]
    if len(prefix_hits) == 1:
        return prefix_hits[0]
    substring_hits = [c for c in choices if lowered in c.name.lower()]
    if len(substring_hits) == 1:
        return substring_hits[0]
    return None


PROMPT_HELP = "输入序号或名字，q 退出"


def choose_route(
    choices: Sequence[RouteChoice],
    default_path: str | Path | None = None,
    input_fn: Callable[[str], str] = input,
    print_fn: Callable[[str], None] = print,
) -> RouteChoice | None:
    """让用户选择一条路线。

    :param choices: :func:`scan_routes` 的结果
    :param default_path: 配置文件里指定的路线，回车时使用它
    :param input_fn: 注入点（测试用）
    :param print_fn: 注入点（测试用）
    :return: 选中的路线；用户退出或输入 EOF 时返回 ``None``
    """
    if not choices:
        return None

    default_choice: RouteChoice | None = None
    if default_path:
        default_resolved = Path(default_path)
        for choice in choices:
            if choice.path == default_resolved or choice.path.name == default_resolved.name:
                default_choice = choice
                break

    print_fn("")
    print_fn(f"检测到 {len(choices)} 条路线（来自 {ROUTES_DIR}/ 文件夹）：")
    print_fn("")
    for index, choice in enumerate(choices, start=1):
        marker = "  ← 默认" if choice is default_choice else ""
        print_fn(f"  {index}) {choice.describe()}{marker}")
    print_fn("")

    while True:
        hint = f"回车用默认 {default_choice.name}，或{PROMPT_HELP}" if default_choice is not None else PROMPT_HELP
        try:
            answer = input_fn(f"请选择路线（{hint}）：")
        except (EOFError, KeyboardInterrupt):
            print_fn("")
            return None

        answer = (answer or "").strip()

        if not answer:
            if default_choice is not None:
                return default_choice
            print_fn("请先输入一个序号。")
            continue

        if answer.lower() in {"q", "quit", "exit"}:
            return None

        matched = _match(choices, answer)
        if matched is None:
            print_fn(f"没有找到 {answer!r}，请输入序号（1-{len(choices)}）或路线名。")
            continue

        if not matched.usable:
            print_fn(f"{matched.name} 不可用：{matched.error}")
            print_fn("请选择其他路线。")
            continue

        return matched


def resolve_default_route(config_route: str) -> Path | None:
    """配置里的路线能解析成实际文件时返回它。"""
    resolved = resolve_route_path(config_route)
    return resolved if resolved.is_file() else None


def is_interactive() -> bool:
    """当前是否连着终端（管道/重定向时不要弹菜单）。"""
    try:
        return sys.stdin is not None and sys.stdin.isatty()
    except (AttributeError, ValueError):  # pragma: no cover - 极端环境
        return False
