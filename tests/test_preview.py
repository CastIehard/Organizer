from __future__ import annotations

from pathlib import Path

import pytest

from organizer_renamer.preview import make_preview


def test_image_preview_is_resized(tmp_path: Path) -> None:
    Image = pytest.importorskip("PIL.Image")
    source = tmp_path / "source.png"
    image = Image.new("RGB", (1200, 900), "white")
    image.save(source)

    preview = make_preview(source, tmp_path / "preview", max_size=500)

    with Image.open(preview) as result:
        assert max(result.size) <= 500


def test_pdf_preview_renders_first_page(tmp_path: Path) -> None:
    pytest.importorskip("PIL.Image")
    fitz = pytest.importorskip("fitz")
    source = tmp_path / "source.pdf"
    document = fitz.open()
    page = document.new_page(width=200, height=200)
    page.insert_text((20, 50), "Invoice")
    document.save(source)
    document.close()

    preview = make_preview(source, tmp_path / "preview", max_size=500)

    assert preview.exists()
    assert preview.suffix == ".jpg"
