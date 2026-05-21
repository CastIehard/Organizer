from __future__ import annotations

from pathlib import Path

from organizer_renamer.index import IndexDocument


def test_index_append_new_files_skips_original_and_current_paths(tmp_path: Path) -> None:
    index = IndexDocument(folder=tmp_path)
    assert index.append_new_files(["old.pdf"]) == 1
    index.entries[0].current_path = "2026-01-12 - Bill.pdf"
    index.entries[0].status = "renamed"

    added = index.append_new_files(["old.pdf", "2026-01-12 - Bill.pdf", "new.pdf"])

    assert added == 1
    assert [entry.original_path for entry in index.entries] == ["old.pdf", "new.pdf"]


def test_index_save_and_load_json(tmp_path: Path) -> None:
    path = tmp_path / ".organizer-renamer-index.json"
    index = IndexDocument(folder=tmp_path)
    index.append_new_files(["a.pdf"])
    index.entries[0].status = "manual_required"
    index.save(path)

    loaded = IndexDocument.load(path, tmp_path)

    assert loaded.entries[0].original_path == "a.pdf"
    assert loaded.entries[0].status == "manual_required"
