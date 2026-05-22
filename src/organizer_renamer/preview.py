from __future__ import annotations

from io import BytesIO
from pathlib import Path
import hashlib


IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".bmp",
    ".tif",
    ".tiff",
}
PDF_EXTENSIONS = {".pdf"}


def visual_kind(path: Path) -> str | None:
    suffix = path.suffix.lower()
    if suffix in PDF_EXTENSIONS:
        return "pdf"
    if suffix in IMAGE_EXTENSIONS:
        return "image"
    return None


def make_preview(path: Path, output_dir: Path, max_size: int = 1000) -> Path:
    kind = visual_kind(path)
    if kind == "pdf":
        return _make_pdf_preview(path, output_dir, max_size)
    if kind == "image":
        return _make_image_preview(path, output_dir, max_size)
    raise ValueError(f"Unsupported preview type: {path}")


def _preview_path(path: Path, output_dir: Path) -> Path:
    digest = hashlib.sha256(str(path.resolve(strict=False)).encode("utf-8")).hexdigest()
    return output_dir / f"{digest[:16]}.jpg"


def _make_image_preview(path: Path, output_dir: Path, max_size: int) -> Path:
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:  # pragma: no cover - dependency guard
        raise RuntimeError("Pillow is required to process image files.") from exc

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = _preview_path(path, output_dir)
    with Image.open(path) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        image.thumbnail((max_size, max_size))
        image.save(output_path, format="JPEG", quality=90, optimize=True)
    return output_path


def _make_pdf_preview(path: Path, output_dir: Path, max_size: int) -> Path:
    try:
        import fitz
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - dependency guard
        raise RuntimeError("PyMuPDF and Pillow are required to process PDF files.") from exc

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = _preview_path(path, output_dir)
    document = fitz.open(path)
    try:
        if document.page_count == 0:
            raise ValueError(f"PDF has no pages: {path}")
        page = document.load_page(0)
        pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
        image = Image.open(BytesIO(pixmap.tobytes("png"))).convert("RGB")
        image.thumbnail((max_size, max_size))
        image.save(output_path, format="JPEG", quality=90, optimize=True)
    finally:
        document.close()
    return output_path
