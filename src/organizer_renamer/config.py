from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


DEFAULT_MODEL = "google/gemma-4-e4b"
DEFAULT_FORMAT = "YYYY-MM-DD - <Title>"
DEFAULT_INDEX_NAME = ".organizer-renamer-index.json"
DEFAULT_PROMPT = """You are a careful document naming assistant.
Inspect the provided image and create a concise filename stem.
Prefer meaningful hints from the original filename when they look intentional,
such as names, tax labels, vendors, products, invoice types, or object names."""


@dataclass(frozen=True)
class AppConfig:
    folder: Path
    mode: str = "auto"
    model: str = DEFAULT_MODEL
    api_base_url: str | None = None
    temperature: float = 0.2
    enable_thinking: bool = True
    prompt: str = DEFAULT_PROMPT
    filename_format: str = DEFAULT_FORMAT
    exclude_paths: tuple[Path, ...] = ()
    max_image_size: int = 500
    attempts: int = 3
    index_name: str = DEFAULT_INDEX_NAME

    @property
    def index_path(self) -> Path:
        return self.folder / self.index_name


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

    if "folder" not in raw:
        raise ValueError("Config is missing required key: folder")

    folder = _resolve_config_path(config_path.parent, Path(str(raw["folder"])))
    mode = str(raw.get("mode", "auto")).lower()
    if mode not in {"auto", "manual"}:
        raise ValueError("Config key 'mode' must be either 'auto' or 'manual'.")

    max_image_size = int(raw.get("max_image_size", 500))
    if max_image_size < 1:
        raise ValueError("Config key 'max_image_size' must be greater than 0.")

    attempts = int(raw.get("attempts", 3))
    if attempts < 1:
        raise ValueError("Config key 'attempts' must be greater than 0.")

    exclude_paths = tuple(
        _resolve_exclude_path(config_path.parent, folder, Path(str(path)))
        for path in raw.get("exclude_paths", [])
    )

    return AppConfig(
        folder=folder,
        mode=mode,
        model=str(raw.get("model", DEFAULT_MODEL)),
        api_base_url=_optional_str(raw.get("api_base_url")),
        temperature=float(raw.get("temperature", 0.2)),
        enable_thinking=bool(raw.get("enable_thinking", True)),
        prompt=str(raw.get("prompt", DEFAULT_PROMPT)),
        filename_format=str(raw.get("filename_format", DEFAULT_FORMAT)),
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


def _resolve_exclude_path(config_dir: Path, folder: Path, path: Path) -> Path:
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
