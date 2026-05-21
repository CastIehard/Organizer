from __future__ import annotations

from pathlib import Path
import shutil


TEMP_SUFFIXES = (".tmp", ".part", ".crdownload", ".download")
SYSTEM_METADATA_NAMES = {
    ".ds_store",
    ".localized",
    "desktop.ini",
    "thumbs.db",
    "ehthumbs.db",
}
APPLE_ICON_NAME = "Icon\r"


def ensure_backup(folder: Path) -> Path:
    folder = folder.resolve(strict=True)
    backup = folder.with_name(f"{folder.name} (backup)")
    if backup.exists():
        if not backup.is_dir():
            raise ValueError(f"Backup path exists and is not a directory: {backup}")
        return backup

    shutil.copytree(folder, backup)
    return backup


def scan_files(
    folder: Path,
    *,
    index_path: Path,
    config_path: Path,
    exclude_paths: tuple[Path, ...] = (),
) -> list[str]:
    folder = folder.resolve(strict=True)
    index_path = index_path.resolve(strict=False)
    config_path = config_path.resolve(strict=False)
    exclude_paths = tuple(path.resolve(strict=False) for path in exclude_paths)

    relative_paths: list[str] = []
    for path in sorted(folder.rglob("*")):
        if not path.is_file():
            continue
        resolved = path.resolve(strict=False)
        if _is_excluded(resolved, folder, index_path, config_path, exclude_paths):
            continue
        relative_paths.append(path.relative_to(folder).as_posix())

    return relative_paths


def _is_excluded(
    path: Path,
    folder: Path,
    index_path: Path,
    config_path: Path,
    exclude_paths: tuple[Path, ...],
) -> bool:
    if path == index_path or path == config_path:
        return True

    if path.name.endswith(TEMP_SUFFIXES):
        return True

    if is_system_metadata_file(path):
        return True

    for excluded in exclude_paths:
        if path == excluded or _is_relative_to(path, excluded):
            return True

    return not _is_relative_to(path, folder)


def is_system_metadata_file(path: Path) -> bool:
    name = path.name
    candidates = [name]
    if name.lower().endswith(".pdf"):
        candidates.append(name[:-4])

    for candidate in candidates:
        if candidate == APPLE_ICON_NAME:
            return True

        if candidate.startswith("._"):
            return True

        if candidate.lower() in SYSTEM_METADATA_NAMES:
            return True

    return False


def _is_relative_to(path: Path, base: Path) -> bool:
    try:
        path.relative_to(base)
        return True
    except ValueError:
        return False
