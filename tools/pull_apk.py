"""Выгружает APK пакета с головного устройства по ADB. Только чтение.

Скрипт ничего не устанавливает и не меняет на устройстве: спрашивает у
``pm path``, где лежит APK, и копирует файлы в ``dump/<пакет>/``. Рядом
пишется ``manifest.txt`` с путями, размерами и SHA-256.

Пример:

    python tools/pull_apk.py com.mega.carsettings com.mega.media

Нужен ``adb`` в ``PATH`` и включённая отладка по USB на ГУ.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

from china_auto_rus.core.adb import (
    AdbError,
    RemoteApk,
    parse_devices,
    parse_pm_path,
    validate_package,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")


def _require_adb() -> str:
    path = shutil.which("adb")
    if path is None:
        raise SystemExit(
            "adb не найден в PATH. Установи Android platform-tools "
            "(C:\\Android\\platform-tools) и открой новый терминал."
        )
    return path


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8")


def _choose_serial(adb: str, requested: str | None) -> str:
    result = _run([adb, "devices"])
    serials = parse_devices(result.stdout or "")

    if requested:
        if requested not in serials:
            raise SystemExit(
                f"устройство {requested} не в состоянии device. "
                "Проверь кабель и подтверждение отладки на экране ГУ."
            )
        return requested
    if not serials:
        raise SystemExit(
            "ни одного устройства. Проверь кабель, отладку по USB "
            "и подтверждение отпечатка ключа на экране ГУ."
        )
    if len(serials) > 1:
        raise SystemExit(
            "подключено несколько устройств: "
            + ", ".join(serials)
            + ". Укажи нужное через --serial."
        )
    return serials[0]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _pull(adb: str, serial: str, apk: RemoteApk, directory: Path) -> Path:
    local = directory / apk.filename
    result = _run([adb, "-s", serial, "pull", apk.path, str(local)])
    if result.returncode != 0 or not local.is_file() or local.stat().st_size == 0:
        message = (result.stderr or result.stdout or "").strip()
        raise SystemExit(f"{apk.path} не скопирован: {message}")
    return local


def _write_manifest(
    directory: Path, package: str, rows: list[tuple[RemoteApk, Path]]
) -> Path:
    manifest = directory / "manifest.txt"
    lines = [f"# пакет: {package}", "# путь\tфайл\tразмер\tsha256"]
    for apk, local in rows:
        lines.append(
            f"{apk.path}\t{local.name}\t{local.stat().st_size}\t{_sha256(local)}"
        )
    manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packages", nargs="+", metavar="PACKAGE", help="имя пакета")
    parser.add_argument("--serial", help="серийник устройства, если их несколько")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("dump"),
        help="каталог для выгрузки (по умолчанию dump)",
    )
    args = parser.parse_args(argv)

    try:
        packages = [validate_package(name) for name in args.packages]
    except AdbError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1

    adb = _require_adb()
    serial = _choose_serial(adb, args.serial)
    print(f"Устройство: {serial}")

    failures = 0
    for package in packages:
        result = _run([adb, "-s", serial, "shell", "pm", "path", package])
        apks = parse_pm_path(result.stdout or "", package)
        if not apks:
            print(f"{package}: APK не найдены (пакет не установлен?)", file=sys.stderr)
            failures += 1
            continue

        directory = args.out / package
        directory.mkdir(parents=True, exist_ok=True)
        rows: list[tuple[RemoteApk, Path]] = []
        print(f"{package}: {len(apks)} файл(ов)")
        try:
            for apk in apks:
                local = _pull(adb, serial, apk, directory)
                rows.append((apk, local))
                print(f"  {apk.filename}  {local.stat().st_size} байт")
        except SystemExit as error:
            print(f"  {error}", file=sys.stderr)
            failures += 1
            continue

        manifest = _write_manifest(directory, package, rows)
        print(f"  манифест: {manifest}")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
