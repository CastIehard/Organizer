from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


DEFAULT_MODEL = "google/gemma-4-e4b"
DEFAULT_FORMAT = "YYYY-MM-DD - <Title>"
DEFAULT_INDEX_NAME = ".organizer-renamer-index.json"
DEFAULT_FILE_EXTENSIONS = (".pdf",)
DEFAULT_PROMPT = """You are a careful document naming assistant.
Inspect the provided image and create a concise filename stem.
Prefer meaningful hints from the original filename when they look intentional,
such as names, tax labels, vendors, products, invoice types, or object names."""


@dataclass(frozen=True)
class AppConfig:
    folder: Path
    extra_folders: tuple[Path, ...] = ()
    mode: str = "auto"
    model: str = DEFAULT_MODEL
    api_base_url: str | None = None
    temperature: float = 0.2
    enable_thinking: bool = True
    prompt: str = DEFAULT_PROMPT
    filename_format: str = DEFAULT_FORMAT
    file_extensions: tuple[str, ...] = DEFAULT_FILE_EXTENSIONS
    rerun_failed: bool = False
    exclude_paths: tuple[Path, ...] = ()
    max_image_size: int = 1000
    attempts: int = 3
    index_name: str = DEFAULT_INDEX_NAME

    @property
    def index_path(self) -> Path:
        return self.folder / self.index_name

    @property
    def target_folders(self) -> tuple[Path, ...]:
        return (self.folder, *self.extra_folders)

    def exclude_paths_for(self, folder: Path) -> tuple[Path, ...]:
        return tuple(_resolve_exclude_path(folder, path) for path in self.exclude_paths)


def load_config(config_path: Path) -> AppConfig:
    try:
        import yaml
    except ImportError as exc:  # pragma: no cover - dependency guard
        raise RuntimeError("PyYAML is required to load YAML config files.") from exc

    config_path = config_path.expanduser().resolve()
    with config_path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    if not isinstance(raw, dict):
        raise ValueError("Config must be a YAML mapping.")

    folders = _load_folders(config_path.parent, raw)
    folder = folders[0]

    mode = str(raw.get("mode", "auto")).lower()
    if mode not in {"auto", "manual"}:
        raise ValueError("Config key 'mode' must be either 'auto' or 'manual'.")

    max_image_size = int(raw.get("max_image_size", 1000))
    if max_image_size < 1:
        raise ValueError("Config key 'max_image_size' must be greater than 0.")

    attempts = int(raw.get("attempts", 3))
    if attempts < 1:
        raise ValueError("Config key 'attempts' must be greater than 0.")

    exclude_paths = tuple(
        Path(str(path)).expanduser() for path in raw.get("exclude_paths", [])
    )

    return AppConfig(
        folder=folder,
        extra_folders=folders[1:],
        mode=mode,
        model=str(raw.get("model", DEFAULT_MODEL)),
        api_base_url=_optional_str(raw.get("api_base_url")),
        temperature=float(raw.get("temperature", 0.2)),
        enable_thinking=bool(raw.get("enable_thinking", True)),
        prompt=str(raw.get("prompt", DEFAULT_PROMPT)),
        filename_format=str(raw.get("filename_format", DEFAULT_FORMAT)),
        file_extensions=_load_file_extensions(raw),
        rerun_failed=_load_bool(raw.get("rerun_failed", False)),
        exclude_paths=exclude_paths,
        max_image_size=max_image_size,
        attempts=attempts,
        index_name=str(raw.get("index_name", DEFAULT_INDEX_NAME)),
    )


def _resolve_config_path(base: Path, path: Path) -> Path:
    path = path.expanduser()
    if not path.is_absolute():
        path = base / path
    return path.resolve(strict=False)


def _load_folders(config_dir: Path, raw: dict[object, object]) -> tuple[Path, ...]:
    folder_values: list[object] = []
    if "folder" in raw:
        folder_values.append(raw["folder"])

    if "folders" in raw:
        folders_value = raw["folders"]
        if not isinstance(folders_value, list):
            raise ValueError("Config key 'folders' must be a list.")
        folder_values.extend(folders_value)

    if not folder_values:
        raise ValueError("Config is missing required key: folder or folders")

    return tuple(
        _resolve_config_path(config_dir, Path(str(folder_value)))
        for folder_value in folder_values
    )


def _load_file_extensions(raw: dict[object, object]) -> tuple[str, ...]:
    raw_value = raw.get(
        "file_extensions",
        raw.get("file_endings", DEFAULT_FILE_EXTENSIONS),
    )
    if isinstance(raw_value, str):
        values = [raw_value]
    elif isinstance(raw_value, (list, tuple)):
        values = [str(value) for value in raw_value]
    else:
        raise ValueError("Config key 'file_extensions' must be a string or list.")

    normalized: list[str] = []
    for value in values:
        extension = value.strip().lower()
        if not extension:
            continue
        if not extension.startswith("."):
            extension = f".{extension}"
        normalized.append(extension)

    if not normalized:
        raise ValueError("Config key 'file_extensions' must contain at least one extension.")

    return tuple(dict.fromkeys(normalized))


def _resolve_exclude_path(folder: Path, path: Path) -> Path:
    path = path.expanduser()
    if path.is_absolute():
        return path.resolve(strict=False)

    if path.parts and path.parts[0] == folder.name:
        return (folder.parent / path).resolve(strict=False)

    return (folder / path).resolve(strict=False)


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _load_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "yes", "1", "on"}:
            return True
        if normalized in {"false", "no", "0", "off"}:
            return False
    return bool(value)
