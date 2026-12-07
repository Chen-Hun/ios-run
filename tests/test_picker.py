# SPDX-License-Identifier: MPL-2.0

"""启动时路线选择器的测试（不需要真机，也不需要真终端）。"""

from __future__ import annotations

import pytest

from iosrealrun.picker import choose_route, scan_routes

VALID = '{"lng":"120.7000","lat":"31.5400"},{"lng":"120.7012","lat":"31.5400"},{"lng":"120.7012","lat":31.5412}'


@pytest.fixture
def routes_dir(tmp_path):
    folder = tmp_path / "routes"
    folder.mkdir()
    (folder / "track.txt").write_text(VALID, encoding="utf-8")
    (folder / "lakeside.txt").write_text(VALID, encoding="utf-8")
    (folder / "broken.txt").write_text("not a route", encoding="utf-8")
    return folder


def make_input(answers):
    """把一串预设答案变成一个 input_fn，并记录调用次数。"""
    queue = list(answers)
    calls: list[str] = []

    def _input(prompt: str) -> str:
        calls.append(prompt)
        if not queue:
            raise EOFError
        return queue.pop(0)

    _input.calls = calls  # type: ignore[attr-defined]
    return _input


def silent(_msg: str) -> None:
    pass


class TestScanRoutes:
    def test_lists_valid_and_broken(self, routes_dir):
        choices = scan_routes(routes_dir)

        names = [c.name for c in choices]
        assert names == ["broken", "lakeside", "track"]

        usable = [c for c in choices if c.usable]
        assert len(usable) == 2
        assert all(c.points == 3 for c in usable)
        assert all(c.length > 0 for c in usable)

        broken = next(c for c in choices if c.name == "broken")
        assert not broken.usable
        assert "不可用" in broken.describe()

    def test_missing_directory(self, tmp_path):
        assert scan_routes(tmp_path / "nope") == []

    def test_ignores_non_txt(self, routes_dir):
        (routes_dir / "notes.md").write_text("x", encoding="utf-8")
        assert "notes" not in [c.name for c in scan_routes(routes_dir)]


class TestChooseRoute:
    def test_select_by_index(self, routes_dir):
        # 排序后可用路线是 [lakeside, track]
        choices = [c for c in scan_routes(routes_dir) if c.usable]
        picked = choose_route(choices, input_fn=make_input(["2"]), print_fn=silent)
        assert picked is not None
        assert picked.name == "track"

    def test_select_by_name(self, routes_dir):
        choices = [c for c in scan_routes(routes_dir) if c.usable]
        picked = choose_route(choices, input_fn=make_input(["track"]), print_fn=silent)
        assert picked is not None
        assert picked.name == "track"

    def test_select_by_unique_prefix(self, routes_dir):
        choices = [c for c in scan_routes(routes_dir) if c.usable]
        picked = choose_route(choices, input_fn=make_input(["lake"]), print_fn=silent)
        assert picked is not None
        assert picked.name == "lakeside"

    def test_enter_uses_default(self, routes_dir):
        choices = [c for c in scan_routes(routes_dir) if c.usable]
        default = next(c for c in choices if c.name == "track")
        picked = choose_route(choices, default_path=default.path, input_fn=make_input([""]), print_fn=silent)
        assert picked == default

    def test_enter_without_default_reprompts(self, routes_dir):
        choices = [c for c in scan_routes(routes_dir) if c.usable]
        input_fn = make_input(["", "1"])
        picked = choose_route(choices, input_fn=input_fn, print_fn=silent)
        assert picked is not None
        assert picked.name == "lakeside"  # 排序后第一项
        assert len(input_fn.calls) == 2  # 空输入被要求重输

    def test_quit_returns_none(self, routes_dir):
        choices = [c for c in scan_routes(routes_dir) if c.usable]
        assert choose_route(choices, input_fn=make_input(["q"]), print_fn=silent) is None

    def test_eof_returns_none(self, routes_dir):
        choices = [c for c in scan_routes(routes_dir) if c.usable]
        assert choose_route(choices, input_fn=make_input([]), print_fn=silent) is None

    def test_invalid_then_valid(self, routes_dir):
        choices = [c for c in scan_routes(routes_dir) if c.usable]
        input_fn = make_input(["99", "nope", "track"])
        picked = choose_route(choices, input_fn=input_fn, print_fn=silent)
        assert picked is not None
        assert picked.name == "track"
        assert len(input_fn.calls) == 3

    def test_rejects_unusable_choice(self, routes_dir):
        all_choices = scan_routes(routes_dir)
        broken = next(c for c in all_choices if not c.usable)
        usable = [c for c in all_choices if c.usable]

        picked = choose_route(usable, input_fn=make_input([broken.name, "track"]), print_fn=silent)
        assert picked is not None
        assert picked.name == "track"

    def test_empty_choices_returns_none(self):
        assert choose_route([], input_fn=make_input(["1"]), print_fn=silent) is None

    def test_out_of_range_index_rejected(self, routes_dir):
        choices = [c for c in scan_routes(routes_dir) if c.usable]
        input_fn = make_input(["7", "1"])
        picked = choose_route(choices, input_fn=input_fn, print_fn=silent)
        assert picked is not None
        assert len(input_fn.calls) == 2


class TestMenuOutput:
    def test_menu_lists_every_choice_and_marks_default(self, routes_dir):
        choices = [c for c in scan_routes(routes_dir) if c.usable]
        default = next(c for c in choices if c.name == "track")
        lines: list[str] = []

        choose_route(
            choices,
            default_path=default.path,
            input_fn=make_input([""]),
            print_fn=lines.append,
        )

        text = "\n".join(lines)
        assert "检测到 2 条路线" in text
        for choice in choices:
            assert choice.name in text
        assert "← 默认" in text

    def test_prompt_mentions_default_name(self, routes_dir):
        choices = [c for c in scan_routes(routes_dir) if c.usable]
        default = next(c for c in choices if c.name == "track")
        input_fn = make_input([""])

        choose_route(choices, default_path=default.path, input_fn=input_fn, print_fn=silent)

        assert "track" in input_fn.calls[0]
