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


def _write_minimal_pdf(path: Path) -> None:
    import fitz

    document = fitz.open()
    page = document.new_page(width=200, height=200)
    page.insert_text((20, 50), "Scanned document")
    document.save(path)
    document.close()


def test_auto_renames_image_with_mock_ai(tmp_path: Path) -> None:
    pytest = __import__("pytest")
    pytest.importorskip("PIL")
    folder = tmp_path / "docs"
    folder.mkdir()
    _write_minimal_jpeg(folder / "steuer taro.jpg")
    config = AppConfig(folder=folder, file_extensions=(".jpg",), exclude_paths=())
    messages: list[str] = []

    stats = run(
        config,
        config_path=tmp_path / "config.yaml",
        ai_client=FakeAi(["2026-01-12 - Steuer Taro"]),
        print_func=messages.append,
        show_progress=False,
    )

    assert stats.renamed == 1
    assert (folder / "2026-01-12 - Steuer Taro.jpg").exists()
    index = IndexDocument.load(config.index_path, folder)
    assert index.entries[0].old_name == "steuer taro.jpg"
    assert index.entries[0].source == "ai"
    assert "working on file: steuer taro.jpg" in messages
    assert "renamed to: 2026-01-12 - Steuer Taro.jpg" in messages


def test_auto_adds_pdf_extension_to_extensionless_scan(tmp_path: Path) -> None:
    pytest = __import__("pytest")
    pytest.importorskip("fitz")
    folder = tmp_path / "docs"
    folder.mkdir()
    _write_minimal_pdf(folder / "scan")
    messages: list[str] = []

    stats = run(
        AppConfig(folder=folder),
        config_path=tmp_path / "config.yaml",
        ai_client=FakeAi(["2026-01-12 - Scanned Document"]),
        print_func=messages.append,
        show_progress=False,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    assert stats.renamed == 1
    assert not (folder / "scan").exists()
    assert (folder / "2026-01-12 - Scanned Document.pdf").exists()
    assert index.entries[0].original_path == "scan"
    assert index.entries[0].current_path == "2026-01-12 - Scanned Document.pdf"
    assert "added pdf extension: scan -> scan.pdf" in messages


def test_auto_normalizes_german_umlauts_from_ai_output(tmp_path: Path) -> None:
    pytest = __import__("pytest")
    pytest.importorskip("fitz")
    folder = tmp_path / "docs"
    folder.mkdir()
    _write_minimal_pdf(folder / "rechnung.pdf")

    stats = run(
        AppConfig(folder=folder),
        config_path=tmp_path / "config.yaml",
        ai_client=FakeAi(["2026-01-12 - Rechnung für Weiß"]),
        print_func=lambda _: None,
        show_progress=False,
    )

    assert stats.renamed == 1
    assert (folder / "2026-01-12 - Rechnung fuer Weiss.pdf").exists()


def test_auto_marks_conflict_if_extensionless_pdf_target_exists(tmp_path: Path) -> None:
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "scan").write_text("extensionless", encoding="utf-8")
    (folder / "scan.pdf").write_text("existing", encoding="utf-8")
    messages: list[str] = []
    fake = FakeAi([])

    stats = run(
        AppConfig(folder=folder, exclude_paths=(folder / "scan.pdf",)),
        config_path=tmp_path / "config.yaml",
        ai_client=fake,
        print_func=messages.append,
        show_progress=False,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    assert stats.conflicts == 1
    assert fake.calls == []
    assert index.entries[0].status == "conflict"
    assert index.entries[0].current_path == "scan"
    assert index.entries[0].new_name == "scan.pdf"
    assert (folder / "scan").read_text(encoding="utf-8") == "extensionless"
    assert (folder / "scan.pdf").read_text(encoding="utf-8") == "existing"
    assert "conflict adding pdf extension: scan -> scan.pdf" in messages


def test_auto_retries_invalid_output_then_renames(tmp_path: Path) -> None:
    pytest = __import__("pytest")
    pytest.importorskip("PIL")
    folder = tmp_path / "docs"
    folder.mkdir()
    _write_minimal_jpeg(folder / "bill.jpg")
    fake = FakeAi(["bad name", "2026-01-12 - Bill Cube"])

    stats = run(
        AppConfig(folder=folder, file_extensions=(".jpg",), attempts=3),
        config_path=tmp_path / "config.yaml",
        ai_client=fake,
        print_func=lambda _: None,
        show_progress=False,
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
        AppConfig(folder=folder, file_extensions=(".jpg",), attempts=2),
        config_path=tmp_path / "config.yaml",
        ai_client=FakeAi(["bad", "also bad"]),
        print_func=lambda _: None,
        show_progress=False,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    assert stats.manual_required == 1
    assert index.entries[0].status == "manual_required"
    assert (folder / "bill.jpg").exists()


def test_auto_reruns_manual_required_pdfs_only_when_enabled(tmp_path: Path) -> None:
    pytest = __import__("pytest")
    pytest.importorskip("fitz")
    folder = tmp_path / "docs"
    folder.mkdir()
    _write_minimal_pdf(folder / "bill.pdf")

    first_stats = run(
        AppConfig(folder=folder, attempts=1),
        config_path=tmp_path / "config.yaml",
        ai_client=FakeAi(["bad"]),
        print_func=lambda _: None,
        show_progress=False,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    assert first_stats.manual_required == 1
    assert index.entries[0].status == "manual_required"

    no_rerun_ai = FakeAi([])
    second_stats = run(
        AppConfig(folder=folder),
        config_path=tmp_path / "config.yaml",
        ai_client=no_rerun_ai,
        print_func=lambda _: None,
        show_progress=False,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    assert second_stats.skipped == 1
    assert no_rerun_ai.calls == []
    assert index.entries[0].status == "manual_required"

    rerun_stats = run(
        AppConfig(folder=folder, rerun_failed=True),
        config_path=tmp_path / "config.yaml",
        ai_client=FakeAi(["2026-01-12 - Bill Cube"]),
        print_func=lambda _: None,
        show_progress=False,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    assert rerun_stats.renamed == 1
    assert index.entries[0].status == "renamed"
    assert (folder / "2026-01-12 - Bill Cube.pdf").exists()


def test_auto_marks_manual_required_when_ai_raises(tmp_path: Path) -> None:
    pytest = __import__("pytest")
    pytest.importorskip("PIL")
    folder = tmp_path / "docs"
    folder.mkdir()
    _write_minimal_jpeg(folder / "bill.jpg")

    stats = run(
        AppConfig(folder=folder, file_extensions=(".jpg",)),
        config_path=tmp_path / "config.yaml",
        ai_client=RaisingAi(),
        print_func=lambda _: None,
        show_progress=False,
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
        AppConfig(folder=folder, file_extensions=(".jpg",)),
        config_path=tmp_path / "config.yaml",
        ai_client=FakeAi(["2026-01-12 - Bill Cube"]),
        print_func=lambda _: None,
        show_progress=False,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    bill_entry = next(entry for entry in index.entries if entry.old_name == "bill.jpg")
    assert stats.conflicts == 1
    assert bill_entry.status == "conflict"
    assert (folder / "bill.jpg").exists()
    assert (folder / "2026-01-12 - Bill Cube.jpg").read_text(encoding="utf-8") == "existing"


def test_auto_skips_non_configured_file_extension_by_default(tmp_path: Path) -> None:
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "notes.txt").write_text("hello", encoding="utf-8")
    fake = FakeAi([])

    stats = run(
        AppConfig(folder=folder),
        config_path=tmp_path / "config.yaml",
        ai_client=fake,
        print_func=lambda _: None,
        show_progress=False,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    assert stats.skipped == 1
    assert fake.calls == []
    assert index.entries[0].status == "skipped"
    assert index.entries[0].error == "File extension is not configured for renaming."


def test_auto_skips_already_formatted_file(tmp_path: Path) -> None:
    folder = tmp_path / "docs"
    folder.mkdir()
    _write_minimal_pdf(folder / "2026-01-12 - Bill Cube.pdf")
    fake = FakeAi([])

    stats = run(
        AppConfig(folder=folder),
        config_path=tmp_path / "config.yaml",
        ai_client=fake,
        print_func=lambda _: None,
        show_progress=False,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    assert stats.skipped == 1
    assert fake.calls == []
    assert index.entries[0].status == "skipped"
    assert index.entries[0].current_path == "2026-01-12 - Bill Cube.pdf"
    assert index.entries[0].error == "Already matches filename format."


def test_auto_processes_multiple_folders_sequentially(tmp_path: Path) -> None:
    folder_a = tmp_path / "a"
    folder_b = tmp_path / "b"
    folder_a.mkdir()
    folder_b.mkdir()
    (folder_a / "notes-a.txt").write_text("a", encoding="utf-8")
    (folder_b / "notes-b.txt").write_text("b", encoding="utf-8")
    messages: list[str] = []

    stats = run(
        AppConfig(folder=folder_a, extra_folders=(folder_b,)),
        config_path=tmp_path / "config.yaml",
        ai_client=FakeAi([]),
        print_func=messages.append,
        show_progress=False,
    )

    assert stats.indexed == 2
    assert stats.skipped == 2
    assert (folder_a / ".organizer-renamer-index.json").exists()
    assert (folder_b / ".organizer-renamer-index.json").exists()
    assert f"working on folder: {folder_a}" in messages
    assert f"working on folder: {folder_b}" in messages


def test_manual_mode_renames_unsupported_file(tmp_path: Path) -> None:
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "notes.txt").write_text("hello", encoding="utf-8")
    inputs = iter(["2026-01-12 - Notizen für Täß"])

    stats = run(
        AppConfig(folder=folder, mode="manual", file_extensions=(".txt",)),
        config_path=tmp_path / "config.yaml",
        input_func=lambda _: next(inputs),
        print_func=lambda _: None,
        open_preview_func=lambda _: None,
        show_progress=False,
    )

    assert stats.renamed == 1
    assert (folder / "2026-01-12 - Notizen fuer Taess.txt").exists()


def test_manual_mode_skips_already_formatted_file(tmp_path: Path) -> None:
    folder = tmp_path / "docs"
    folder.mkdir()
    _write_minimal_pdf(folder / "2026-01-12 - Bill Cube.pdf")
    inputs = iter(["2026-01-13 - Different Name"])

    stats = run(
        AppConfig(folder=folder, mode="manual"),
        config_path=tmp_path / "config.yaml",
        input_func=lambda _: next(inputs),
        print_func=lambda _: None,
        open_preview_func=lambda _: None,
        show_progress=False,
    )

    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    assert stats.skipped == 1
    assert index.entries[0].status == "skipped"
    assert (folder / "2026-01-12 - Bill Cube.pdf").exists()


def test_manual_output_labels_subfolder_separately_and_enter_skips(
    tmp_path: Path,
) -> None:
    pytest = __import__("pytest")
    pytest.importorskip("fitz")
    folder = tmp_path / "docs"
    subfolder = folder / "Raimund Huber"
    subfolder.mkdir(parents=True)
    _write_minimal_pdf(subfolder / "20240930 Meldebestätigung Landau.pdf")
    inputs = iter([""])
    messages: list[str] = []

    stats = run(
        AppConfig(folder=folder, mode="manual"),
        config_path=tmp_path / "config.yaml",
        input_func=lambda prompt: next(inputs),
        print_func=messages.append,
        open_preview_func=lambda _: None,
        show_progress=False,
    )

    display = "20240930 Meldebestätigung Landau.pdf (folder: Raimund Huber)"
    assert stats.skipped == 1
    index = IndexDocument.load(folder / ".organizer-renamer-index.json", folder)
    assert index.entries[0].status == "finished"
    assert index.entries[0].source == "manual"
    assert index.entries[0].new_name == "20240930 Meldebestätigung Landau.pdf"
    assert f"working on file: {display}" in messages
    assert f"manual: {display}" in messages
    assert f"skipped: {display}" in messages
    assert all("Raimund Huber/" not in message for message in messages)

    second_messages: list[str] = []
    second_stats = run(
        AppConfig(folder=folder, mode="manual"),
        config_path=tmp_path / "config.yaml",
        input_func=lambda prompt: (_ for _ in ()).throw(
            AssertionError(f"unexpected input prompt: {prompt}")
        ),
        print_func=second_messages.append,
        open_preview_func=lambda _: None,
        show_progress=False,
    )

    assert second_stats.skipped == 1
    assert f"skipping already indexed file: {display} status=finished" in second_messages


def test_run_requires_existing_folder(tmp_path: Path) -> None:
    pytest = __import__("pytest")
    missing = tmp_path / "missing"

    with pytest.raises(ValueError, match="does not exist"):
        run(
            AppConfig(folder=missing),
            config_path=tmp_path / "config.yaml",
            ai_client=FakeAi([]),
            print_func=lambda _: None,
            show_progress=False,
        )
