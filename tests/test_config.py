# SPDX-License-Identifier: MPL-2.0

"""配置加载测试（兼容原项目的字段名）。"""

from __future__ import annotations

import pytest

from iosrealrun.config import AppConfig, ConfigError


class TestDefaults:
    def test_defaults_when_file_missing(self, tmp_path):
        config = AppConfig.load(tmp_path / "nope.yaml")
        assert config.speed == pytest.approx(3.3)
        assert config.route_file == "routes/route.txt"

    def test_pace_calculation(self):
        config = AppConfig(speed=3.3)
        minutes, seconds = config.pace_per_km()
        assert minutes == 5
        assert 0 <= seconds < 60


class TestOriginalKeyNames:
    def test_reads_v_and_routeConfig(self, tmp_path):
        path = tmp_path / "config.yaml"
        path.write_text('v: 2.78\nrouteConfig: "myroute.txt"\n', encoding="utf-8")
        config = AppConfig.load(path)
        assert config.speed == pytest.approx(2.78)
        assert config.route_file == "myroute.txt"

    def test_ignores_legacy_keys(self, tmp_path):
        path = tmp_path / "config.yaml"
        path.write_text(
            'v: 3.3\nrouteConfig: "r.txt"\nlibimobiledeviceDir: "lib"\nimageDir: "img"\n',
            encoding="utf-8",
        )
        config = AppConfig.load(path)
        assert config.route_file == "r.txt"

    def test_prefers_new_key_when_both_present(self, tmp_path):
        path = tmp_path / "config.yaml"
        path.write_text('speed: 4.0\nv: 3.3\nroute: "new.txt"\nrouteConfig: "old.txt"\n', encoding="utf-8")
        config = AppConfig.load(path)
        assert config.speed == pytest.approx(4.0)
        assert config.route_file == "new.txt"


class TestValidation:
    def test_rejects_speed_out_of_range(self):
        with pytest.raises(ConfigError, match="speed"):
            AppConfig(speed=99.0)

    def test_rejects_negative_speed(self):
        with pytest.raises(ConfigError):
            AppConfig(speed=-1)

    def test_rejects_non_numeric_speed(self):
        with pytest.raises(ConfigError, match="not a number"):
            AppConfig.from_mapping({"v": "quick"})

    def test_rejects_bad_interval(self):
        with pytest.raises(ConfigError, match="interval"):
            AppConfig(interval=0)

    def test_rejects_empty_yaml_mapping_type(self, tmp_path):
        path = tmp_path / "config.yaml"
        path.write_text("- a\n- b\n", encoding="utf-8")
        with pytest.raises(ConfigError, match="mapping"):
            AppConfig.load(path)

    def test_empty_file_uses_defaults(self, tmp_path):
        path = tmp_path / "config.yaml"
        path.write_text("", encoding="utf-8")
        assert AppConfig.load(path).speed == pytest.approx(3.3)
