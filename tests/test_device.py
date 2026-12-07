# SPDX-License-Identifier: MPL-2.0

"""设备链路的失败路径测试。

这些用例在没装 pymobiledevice3 的环境（如 CI）里会自动跳过，
装了的环境（本机）会真正跑一遍 —— 只需要替换掉建立隧道的那个函数，
不需要真机。
"""

from __future__ import annotations

import asyncio

import pytest

pytest.importorskip("pymobiledevice3", reason="device tests need pymobiledevice3 installed")

from iosrealrun.device import DeviceError, DeviceLink  # noqa: E402


class _NoDeviceConnectedError(Exception):
    """与 pymobiledevice3.exceptions.NoDeviceConnectedError 同名即可触发提示分支。"""


NoDeviceConnectedError = _NoDeviceConnectedError
NoDeviceConnectedError.__name__ = "NoDeviceConnectedError"


@pytest.fixture
def tunnel_module(monkeypatch):
    """替换 establish_userspace_rsd，返回一个可注入行为的安装器。"""
    import pymobiledevice3.remote.userspace_tunnel as module

    def install(behaviour):
        monkeypatch.setattr(module, "establish_userspace_rsd", behaviour)

    return install


class _FakeRsd:
    def __init__(self, services=None):
        self.peer_info = {"Services": services or {}}


async def test_timeout_produces_actionable_error(tunnel_module):
    async def hang(serial=None):
        await asyncio.sleep(3600)

    tunnel_module(hang)
    link = DeviceLink(connect_timeout=0.05)

    with pytest.raises(DeviceError, match="timed out"):
        await link.connect()


async def test_missing_device_adds_trust_hint(tunnel_module):
    async def no_device(serial=None):
        raise NoDeviceConnectedError()

    tunnel_module(no_device)
    link = DeviceLink()

    with pytest.raises(DeviceError) as excinfo:
        await link.connect()

    message = str(excinfo.value)
    assert "not connected" in message
    assert "Trust" in message


async def test_generic_tunnel_error_is_wrapped(tunnel_module):
    async def boom(serial=None):
        raise RuntimeError("quic handshake failed")

    tunnel_module(boom)

    with pytest.raises(DeviceError, match="quic handshake failed"):
        await DeviceLink().connect()


async def test_missing_dvt_service_is_reported(tunnel_module):
    async def only_other_services(serial=None):
        return _FakeRsd({"com.apple.mobile.lockdown.remote.untrusted": {}})

    tunnel_module(only_other_services)

    with pytest.raises(DeviceError, match="dtservicehub"):
        await DeviceLink().connect()


async def test_missing_dvt_service_mentions_developer_mode(tunnel_module):
    async def only_other_services(serial=None):
        return _FakeRsd({"com.apple.mobile.lockdown.remote.untrusted": {}})

    tunnel_module(only_other_services)

    with pytest.raises(DeviceError) as excinfo:
        await DeviceLink().connect()

    assert "developer mode" in str(excinfo.value).lower()


async def test_clear_is_safe_when_not_connected():
    """未连接时调用 clear 不应抛异常（退出清理路径会用到）。"""
    await DeviceLink().clear()


def test_is_connected_defaults_to_false():
    link = DeviceLink()
    assert link.is_connected is False
    assert link.description == "not connected"
