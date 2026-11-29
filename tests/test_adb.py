"""Тесты разбора вывода adb."""

from __future__ import annotations

import pytest

from china_auto_rus.core.adb import (
    AdbError,
    RemoteApk,
    parse_devices,
    parse_pm_path,
    validate_package,
)

PACKAGE = "com.mega.carsettings"


def test_validate_package_accepts_real_name() -> None:
    assert validate_package(PACKAGE) == PACKAGE
    assert validate_package("com.mega.car") == "com.mega.car"
    assert validate_package("com.android.car.settings") == "com.android.car.settings"


@pytest.mark.parametrize(
    "name",
    ["", "android", "com", "com.", ".com.mega", "com.mega car", "com.mega;id", "1com.mega"],
)
def test_validate_package_rejects_garbage(name: str) -> None:
    with pytest.raises(AdbError):
        validate_package(name)


def test_remote_apk_filename() -> None:
    apk = RemoteApk(package=PACKAGE, path="/system/priv-app/Mega/Mega.apk")

    assert apk.filename == "Mega.apk"


def test_parse_pm_path_single() -> None:
    output = "package:/system/priv-app/Mega/Mega.apk\n"

    apks = parse_pm_path(output, PACKAGE)

    assert apks == (RemoteApk(package=PACKAGE, path="/system/priv-app/Mega/Mega.apk"),)


def test_parse_pm_path_split_apks() -> None:
    output = (
        "package:/data/app/~~abc/base.apk\n"
        "package:/data/app/~~abc/split_config.arm64_v8a.apk\n"
        "package:/data/app/~~abc/split_config.ru.apk\n"
    )

    apks = parse_pm_path(output, PACKAGE)

    assert [apk.filename for apk in apks] == [
        "base.apk",
        "split_config.arm64_v8a.apk",
        "split_config.ru.apk",
    ]


def test_parse_pm_path_handles_crlf_and_noise() -> None:
    output = (
        "package:/system/app/Mega/Mega.apk\r\n"
        "\r\n"
        "Warning: something\r\n"
        "package:/system/app/Mega/Mega.apk\r\n"
    )

    apks = parse_pm_path(output, PACKAGE)

    assert len(apks) == 1
    assert apks[0].path == "/system/app/Mega/Mega.apk"


def test_parse_pm_path_ignores_non_apk_paths() -> None:
    output = "package:/system/app/Mega/oat/arm64/Mega.odex\n"

    assert parse_pm_path(output, PACKAGE) == ()


def test_parse_pm_path_empty_means_not_found() -> None:
    assert parse_pm_path("", PACKAGE) == ()


def test_parse_pm_path_rejects_bad_package() -> None:
    with pytest.raises(AdbError):
        parse_pm_path("package:/system/app/Mega/Mega.apk", "com.mega;id")


def test_parse_devices_skips_header_and_inactive() -> None:
    output = (
        "List of devices attached\n"
        "ABC123\tdevice\n"
        "OFFLINE1\toffline\n"
        "UNAUTH1\tunauthorized\n"
    )

    assert parse_devices(output) == ("ABC123",)


def test_parse_devices_empty() -> None:
    assert parse_devices("List of devices attached\n\n") == ()
