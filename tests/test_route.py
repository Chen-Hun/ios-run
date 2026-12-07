# SPDX-License-Identifier: MPL-2.0

"""路线解析测试。"""

from __future__ import annotations

from pathlib import Path

import pytest

from iosrealrun.route import (
    Route,
    RouteError,
    discover_routes,
    loop_length,
    parse_route,
    resolve_route_path,
)

VALID = (
    '{"lng":"120.7335575167566","lat":"30.52802386594508"},'
    '{"lng":"120.7335664998117","lat":"30.527949984828833"},'
    '{"lng":"120.73357997439435","lat":"30.527887769107984"}'
)


class TestParseRoute:
    def test_parses_string_coordinates(self):
        points = parse_route(VALID)
        assert len(points) == 3
        assert points[0]["lng"] == pytest.approx(120.7335575167566)
        assert isinstance(points[0]["lat"], float)

    def test_parses_numeric_coordinates(self):
        text = '{"lng":120.1,"lat":30.1},{"lng":120.2,"lat":30.2},{"lng":120.3,"lat":30.3}'
        assert len(parse_route(text)) == 3

    def test_tolerates_newlines_and_trailing_comma(self):
        text = '\n  {"lng":120.1,"lat":30.1},\n{"lng":120.2,"lat":30.2},\n{"lng":120.3,"lat":30.3},\n'
        assert len(parse_route(text)) == 3

    def test_rejects_too_few_points(self):
        with pytest.raises(RouteError, match="at least 3"):
            parse_route('{"lng":120.1,"lat":30.1},{"lng":120.2,"lat":30.2}')

    def test_rejects_empty(self):
        with pytest.raises(RouteError):
            parse_route("   ")

    def test_rejects_malformed(self):
        with pytest.raises(RouteError):
            parse_route("not a route at all")

    def test_rejects_missing_key(self):
        with pytest.raises(RouteError, match="missing"):
            parse_route('{"lng":120.1},{"lng":120.2,"lat":30.2},{"lng":120.3,"lat":30.3}')

    def test_rejects_out_of_range(self):
        with pytest.raises(RouteError, match="out of range"):
            parse_route('{"lng":999,"lat":30.1},{"lng":120.2,"lat":30.2},{"lng":120.3,"lat":30.3}')


class TestRoute:
    def test_from_text_and_length(self):
        route = Route.from_text(VALID)
        assert len(route) == 3
        assert route.length > 0
        assert route.source == "<memory>"

    def test_iteration(self):
        route = Route.from_text(VALID)
        assert [p["lng"] for p in route] == [p["lng"] for p in parse_route(VALID)]

    def test_center_and_bounds(self):
        route = Route.from_text(VALID)
        min_lng, min_lat, max_lng, max_lat = route.bounds
        assert min_lng <= route.center["lng"] <= max_lng
        assert min_lat <= route.center["lat"] <= max_lat

    def test_from_file(self, tmp_path):
        path = tmp_path / "route.txt"
        path.write_text(VALID, encoding="utf-8")
        route = Route.from_file(path)
        assert route.source == str(path)
        assert len(route) == 3

    def test_from_file_handles_bom(self, tmp_path):
        path = tmp_path / "route.txt"
        path.write_text(VALID, encoding="utf-8-sig")
        assert len(Route.from_file(path)) == 3

    def test_from_missing_file(self, tmp_path):
        with pytest.raises(RouteError, match="not found"):
            Route.from_file(tmp_path / "nope.txt")

    def test_loop_length_wrapper(self):
        route = Route.from_text(VALID)
        assert loop_length(route.points) == pytest.approx(route.length)


class TestResolveRoutePath:
    """--route 支持省略 routes/ 前缀与 .txt 后缀。"""

    @pytest.fixture
    def routes_dir(self, tmp_path):
        folder = tmp_path / "routes"
        folder.mkdir()
        (folder / "myroute.txt").write_text(VALID, encoding="utf-8")
        return folder

    def test_plain_name_with_extension(self, routes_dir):
        assert resolve_route_path("myroute.txt", routes_dir) == routes_dir / "myroute.txt"

    def test_name_without_extension(self, routes_dir):
        assert resolve_route_path("myroute", routes_dir) == routes_dir / "myroute.txt"

    def test_absolute_path_wins(self, tmp_path, routes_dir):
        other = tmp_path / "elsewhere.txt"
        other.write_text(VALID, encoding="utf-8")
        assert resolve_route_path(other, routes_dir) == other

    def test_unknown_name_is_returned_as_is(self, routes_dir):
        assert resolve_route_path("nope", routes_dir) == Path("nope")


class TestDiscoverRoutes:
    def test_lists_txt_files_sorted(self, tmp_path):
        folder = tmp_path / "routes"
        folder.mkdir()
        for name in ("c.txt", "a.txt", "b.txt"):
            (folder / name).write_text(VALID, encoding="utf-8")
        (folder / "notes.md").write_text("ignore me", encoding="utf-8")

        assert [p.name for p in discover_routes(folder)] == ["a.txt", "b.txt", "c.txt"]

    def test_missing_directory_returns_empty(self, tmp_path):
        assert discover_routes(tmp_path / "nope") == []


class TestBundledRoutesFolder:
    """仓库自带的 routes/ 与示例路线必须存在，避免文档与实际不符。"""

    def test_folder_and_sample_exist(self):
        repo = Path(__file__).resolve().parent.parent
        assert (repo / "routes").is_dir()
        assert (repo / "routes" / "README.md").is_file()
        assert (repo / "routes" / "swust-track.txt").is_file()

    def test_sample_route_is_valid_and_matches_readme(self):
        repo = Path(__file__).resolve().parent.parent
        route = Route.from_file(repo / "routes" / "swust-track.txt")
        assert len(route) == 44
        assert route.length == pytest.approx(418.9, abs=1.0)

    def test_config_example_points_at_the_sample(self):
        repo = Path(__file__).resolve().parent.parent
        text = (repo / "config.example.yaml").read_text(encoding="utf-8")
        assert "routes/swust-track.txt" in text
