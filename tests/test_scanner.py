from __future__ import annotations

from pathlib import Path

from organizer_renamer.scanner import scan_files


def test_scan_files_excludes_config_index_temp_and_excluded_paths(tmp_path: Path) -> None:
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "keep.pdf").write_bytes(b"%PDF")
    (folder / "file.tmp").write_text("tmp", encoding="utf-8")
    (folder / ".DS_Store").write_text("metadata", encoding="utf-8")
    (folder / ".DS_Store.pdf").write_text("metadata", encoding="utf-8")
    (folder / ".localized").write_text("metadata", encoding="utf-8")
    (folder / ".localized.pdf").write_text("metadata", encoding="utf-8")
    (folder / "._keep.pdf").write_text("metadata", encoding="utf-8")
    (folder / "Thumbs.db").write_text("metadata", encoding="utf-8")
    (folder / "Thumbs.db.pdf").write_text("metadata", encoding="utf-8")
    (folder / "desktop.ini").write_text("metadata", encoding="utf-8")
    (folder / "desktop.ini.pdf").write_text("metadata", encoding="utf-8")
    (folder / "Icon\r").write_text("metadata", encoding="utf-8")
    (folder / "Icon\r.pdf").write_text("metadata", encoding="utf-8")
    (folder / ".organizer-renamer-index.json").write_text("{}", encoding="utf-8")
    config_path = folder / "config.yaml"
    config_path.write_text("folder: .", encoding="utf-8")
    excluded = folder / "Temp"
    excluded.mkdir()
    (excluded / "skip.pdf").write_bytes(b"%PDF")

    result = scan_files(
        folder,
        index_path=folder / ".organizer-renamer-index.json",
        config_path=config_path,
        exclude_paths=(excluded,),
    )

    assert result == ["keep.pdf"]
