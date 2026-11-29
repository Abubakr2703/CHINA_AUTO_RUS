"""Разбор вывода adb для выгрузки APK пакета.

Только чистые функции: adb здесь не запускается, файлы не копируются.
Запуск процессов и запись на диск — в ``tools/pull_apk.py``.

Вывод ``pm path`` выглядит так::

    package:/system/priv-app/MegaSettings/MegaSettings.apk
    package:/system/priv-app/MegaSettings/split_config.arm64_v8a.apk
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# Имя пакета: хотя бы одна точка, только буквы, цифры и подчёркивания.
_PACKAGE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+$")
_PATH_PREFIX = "package:"


class AdbError(Exception):
    """Данные от adb не разбираются."""


@dataclass(frozen=True, slots=True)
class RemoteApk:
    """APK на устройстве: к какому пакету относится и где лежит."""

    package: str
    path: str

    @property
    def filename(self) -> str:
        """Имя файла без каталога: ``base.apk``, ``split_config.arm64_v8a.apk``."""
        return self.path.rsplit("/", 1)[-1]


def validate_package(name: str) -> str:
    """Проверяет имя пакета до подстановки в команду adb."""
    if not _PACKAGE.fullmatch(name):
        raise AdbError(f"некорректное имя пакета: {name!r}")
    return name


def parse_pm_path(output: str, package: str) -> tuple[RemoteApk, ...]:
    """Разбирает вывод ``pm path`` и возвращает APK пакета.

    Служебные строки, пустой вывод и повторы отбрасываются. Пустой кортеж
    означает, что пакет не установлен либо у процесса нет к нему доступа.
    """
    validate_package(package)
    found: dict[str, RemoteApk] = {}
    for line in output.splitlines():
        text = line.strip()
        if not text.startswith(_PATH_PREFIX):
            continue
        path = text[len(_PATH_PREFIX) :].strip()
        if not path.startswith("/") or not path.endswith(".apk"):
            continue
        apk = RemoteApk(package=package, path=path)
        found.setdefault(apk.filename, apk)
    return tuple(found.values())


def parse_devices(output: str) -> tuple[str, ...]:
    """Серийники устройств в состоянии ``device``.

    Строка заголовка ``List of devices attached`` и устройства в состояниях
    ``offline``/``unauthorized`` не попадают в результат.
    """
    serials: list[str] = []
    for line in output.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            serials.append(parts[0])
    return tuple(serials)
