from __future__ import annotations

from pathlib import Path

from organizer_renamer.config import load_config


def test_load_config_resolves_folder_relative_to_config_and_excludes_to_folder(
    tmp_path: Path,
) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
folder: docs
mode: manual
api_base_url: http://127.0.0.1:1234/v1
temperature: 0.2
enable_thinking: true
rerun_failed: true
file_extensions:
  - pdf
  - .JPG
exclude_paths:
  - Temp
""".strip(),
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.folder == tmp_path / "docs"
    assert config.target_folders == (tmp_path / "docs",)
    assert config.mode == "manual"
    assert config.api_base_url == "http://127.0.0.1:1234/v1"
    assert config.temperature == 0.2
    assert config.enable_thinking is True
    assert config.rerun_failed is True
    assert config.max_image_size == 1000
    assert config.file_extensions == (".pdf", ".jpg")
    assert config.exclude_paths_for(config.folder) == (tmp_path / "docs" / "Temp",)


def test_load_config_accepts_exclude_path_with_folder_name(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
folder: Main Folder
exclude_paths:
  - Main Folder/Temp
""".strip(),
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.exclude_paths_for(config.folder) == (
        tmp_path / "Main Folder" / "Temp",
    )


def test_load_config_accepts_folders_list(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
folders:
  - Folder A
  - Folder B
exclude_paths:
  - Temp
""".strip(),
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.folder == tmp_path / "Folder A"
    assert config.extra_folders == (tmp_path / "Folder B",)
    assert config.target_folders == (tmp_path / "Folder A", tmp_path / "Folder B")
    assert config.exclude_paths_for(tmp_path / "Folder B") == (
        tmp_path / "Folder B" / "Temp",
    )
