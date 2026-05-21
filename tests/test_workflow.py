from __future__ import annotations

from pathlib import Path

from organizer_renamer.config import AppConfig
from organizer_renamer.index import IndexDocument
from organizer_renamer.workflow import run


class FakeAi:
    def __init__(self, outputs: list[str]) -> None:
        self.outputs = outputs
        self.calls: list[object] = []

    def suggest(self, **kwargs: object) -> str:
        self.calls.append(kwargs)
        return self.outputs.pop(0)


class RaisingAi:
    def suggest(self, **kwargs: object) -> str:
        raise RuntimeError("LM Studio is unavailable")


def _write_minimal_jpeg(path: Path) -> None:
    from PIL import Image

    image = Image.new("RGB", (20, 20), "white")
    image.save(path, "JPEG")


def test_auto_renames_image_with_mock_ai(tmp_path: Path) -> None:
    pytest = __import__("pytest")
    pytest.importorskip("PIL")
    folder = tmp_path / "docs"
    folder.mkdir()
    _write_minimal_jpeg(folder / "steuer taro.jpg")
    config = AppConfig(folder=folder, exclude_paths=())

    stats = run(
        config,
        config_path=tmp_path / "config.yaml",
        ai_client=FakeAi(["2026-01-12 - Steuer Taro"]),
        print_func=lambda _: None,
    )

    assert stats.renamed == 1
    assert (folder / "2026-01-12 - Steuer Taro.jpg").exists()
    index = IndexDocument.load(config.index_path, folder)
    assert index.entries[0].old_name == "steuer taro.jpg"
    assert index.entries[0].source == "ai"


def test_auto_retries_invalid_output_then_renames(tmp_path: Path) -> None:
    pytest = __import__("pytest")
    pytest.importorskip("PIL")
    folder = tmp_path / "docs"
    folder.mkdir()
    _write_minimal_jpeg(folder / "bill.jpg")
    fake = FakeAi(["bad name", "2026-01-12 - Bill Cube"])

    stats = run(
        AppConfig(folder=folder, attempts=3),
        config_path=tmp_path / "config.yaml",
        ai_client=fake,
        print_func=lambda _: None,
    )

    assert stats.renamed == 1
    assert len(fake.calls) == 2


def test_auto_marks_manual_required_after_invalid_attempts(tmp_path: Path) -> None:
    pytest = __import__("pytest")
    pytest.importorskip("PIL")
    folder = tmp_path / "docs"
    folder.mkdir()
    _write_minimal_jpeg(folder / "bill.jpg")

    stats = run(
        AppConfig(folder=folder, attempts=2),
        config_path=tmp_path / "config.yaml",
        ai_client=FakeAi(["bad", "also bad"]),
        print_func=lambda _: None,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    assert stats.manual_required == 1
    assert index.entries[0].status == "manual_required"
    assert (folder / "bill.jpg").exists()


def test_auto_marks_manual_required_when_ai_raises(tmp_path: Path) -> None:
    pytest = __import__("pytest")
    pytest.importorskip("PIL")
    folder = tmp_path / "docs"
    folder.mkdir()
    _write_minimal_jpeg(folder / "bill.jpg")

    stats = run(
        AppConfig(folder=folder),
        config_path=tmp_path / "config.yaml",
        ai_client=RaisingAi(),
        print_func=lambda _: None,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    assert stats.manual_required == 1
    assert index.entries[0].status == "manual_required"
    assert "LM Studio is unavailable" in index.entries[0].error


def test_auto_marks_conflict_without_overwriting(tmp_path: Path) -> None:
    pytest = __import__("pytest")
    pytest.importorskip("PIL")
    folder = tmp_path / "docs"
    folder.mkdir()
    _write_minimal_jpeg(folder / "bill.jpg")
    (folder / "2026-01-12 - Bill Cube.jpg").write_text("existing", encoding="utf-8")

    stats = run(
        AppConfig(folder=folder),
        config_path=tmp_path / "config.yaml",
        ai_client=FakeAi(["2026-01-12 - Bill Cube"]),
        print_func=lambda _: None,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    bill_entry = next(entry for entry in index.entries if entry.old_name == "bill.jpg")
    assert stats.conflicts == 1
    assert bill_entry.status == "conflict"
    assert (folder / "bill.jpg").exists()
    assert (folder / "2026-01-12 - Bill Cube.jpg").read_text(encoding="utf-8") == "existing"


def test_auto_marks_unsupported_non_visual_file(tmp_path: Path) -> None:
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "notes.txt").write_text("hello", encoding="utf-8")

    stats = run(
        AppConfig(folder=folder),
        config_path=tmp_path / "config.yaml",
        ai_client=FakeAi([]),
        print_func=lambda _: None,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    assert stats.unsupported == 1
    assert index.entries[0].status == "unsupported"


def test_manual_mode_renames_unsupported_file(tmp_path: Path) -> None:
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "notes.txt").write_text("hello", encoding="utf-8")
    inputs = iter(["2026-01-12 - Notes Taro"])

    stats = run(
        AppConfig(folder=folder, mode="manual"),
        config_path=tmp_path / "config.yaml",
        input_func=lambda _: next(inputs),
        print_func=lambda _: None,
        open_preview_func=lambda _: None,
    )

    assert stats.renamed == 1
    assert (folder / "2026-01-12 - Notes Taro.txt").exists()


def test_run_requires_existing_folder(tmp_path: Path) -> None:
    pytest = __import__("pytest")
    missing = tmp_path / "missing"

    with pytest.raises(ValueError, match="does not exist"):
        run(
            AppConfig(folder=missing),
            config_path=tmp_path / "config.yaml",
            ai_client=FakeAi([]),
            print_func=lambda _: None,
        )
