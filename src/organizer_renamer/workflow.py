from __future__ import annotations

from dataclasses import dataclass
import builtins
from pathlib import Path
import tempfile
from typing import Callable, Iterable, Protocol, TypeVar

from .ai import LmStudioRenamer
from .config import AppConfig
from .index import IndexDocument, IndexEntry
from .manual import open_with_system_viewer
from .preview import make_preview, visual_kind
from .scanner import ensure_backup, is_system_metadata_file, scan_files
from .validation import (
    MANUAL_REQUIRED,
    normalize_filename_stem,
    validate_filename_stem,
)


InputFunc = Callable[[str], str]
PrintFunc = Callable[[str], None]
OpenPreviewFunc = Callable[[Path], None]
T = TypeVar("T")


class RenamerClient(Protocol):
    def suggest(
        self,
        *,
        preview_path: Path,
        entry: IndexEntry,
        last_error: str | None = None,
    ) -> str:
        ...


@dataclass
class RunStats:
    indexed: int = 0
    renamed: int = 0
    manual_required: int = 0
    unsupported: int = 0
    conflicts: int = 0
    skipped: int = 0
    errors: int = 0

    def add(self, other: "RunStats") -> None:
        self.indexed += other.indexed
        self.renamed += other.renamed
        self.manual_required += other.manual_required
        self.unsupported += other.unsupported
        self.conflicts += other.conflicts
        self.skipped += other.skipped
        self.errors += other.errors


def run(
    config: AppConfig,
    *,
    config_path: Path,
    ai_client: RenamerClient | None = None,
    input_func: InputFunc = input,
    print_func: PrintFunc = print,
    open_preview_func: OpenPreviewFunc = open_with_system_viewer,
    show_progress: bool = True,
) -> RunStats:
    status_func = _status_writer(print_func, show_progress)
    stats = RunStats()
    target_folders = config.target_folders
    status_func(f"folders queued: {len(target_folders)}")

    ai = ai_client or LmStudioRenamer(
        config.model,
        config.prompt,
        config.filename_format,
        api_base_url=config.api_base_url,
        temperature=config.temperature,
        enable_thinking=config.enable_thinking,
    )

    for folder in target_folders:
        status_func(f"working on folder: {folder}")
        folder_stats = _run_folder(
            config,
            folder,
            config_path=config_path,
            ai_client=ai,
            input_func=input_func,
            print_func=status_func,
            open_preview_func=open_preview_func,
            show_progress=show_progress,
        )
        stats.add(folder_stats)

    return stats


def _run_folder(
    config: AppConfig,
    folder: Path,
    *,
    config_path: Path,
    ai_client: RenamerClient,
    input_func: InputFunc,
    print_func: PrintFunc,
    open_preview_func: OpenPreviewFunc,
    show_progress: bool,
) -> RunStats:
    if not folder.is_dir():
        raise ValueError(f"Configured folder does not exist: {folder}")

    ensure_backup(folder)

    index_path = folder / config.index_name
    index = IndexDocument.load(index_path, folder)
    scanned = scan_files(
        folder,
        index_path=index_path,
        config_path=config_path,
        exclude_paths=config.exclude_paths_for(folder),
    )
    stats = RunStats(indexed=index.append_new_files(scanned))
    index.save(index_path)
    print_func(f"indexed new files: {stats.indexed}")

    with tempfile.TemporaryDirectory(prefix="organizer-renamer-") as preview_dir:
        preview_root = Path(preview_dir)
        if config.mode == "manual":
            _run_manual(
                config,
                folder,
                index_path,
                index,
                stats,
                preview_root=preview_root,
                input_func=input_func,
                print_func=print_func,
                open_preview_func=open_preview_func,
                show_progress=show_progress,
            )
        else:
            _run_auto(
                config,
                folder,
                index_path,
                index,
                stats,
                preview_root=preview_root,
                ai_client=ai_client,
                print_func=print_func,
                show_progress=show_progress,
            )
        index.save(index_path)

    return stats


def _run_auto(
    config: AppConfig,
    folder: Path,
    index_path: Path,
    index: IndexDocument,
    stats: RunStats,
    *,
    preview_root: Path,
    ai_client: RenamerClient,
    print_func: PrintFunc,
    show_progress: bool,
) -> None:
    for entry in _progress(index.entries, enabled=show_progress, description="Files"):
        if not _should_auto_process_entry(config, entry):
            stats.skipped += 1
            print_func(
                f"skipping already indexed file: {_format_entry_path(entry.current_path)} "
                f"status={entry.status}"
            )
            continue

        print_func(f"working on file: {_format_entry_path(entry.current_path)}")
        path = folder / entry.current_path
        if not path.exists():
            _mark_error(entry, "Current file no longer exists.")
            stats.errors += 1
            index.save(index_path)
            print_func(
                f"error: {_format_entry_path(entry.current_path)} "
                "current file no longer exists"
            )
            continue

        if is_system_metadata_file(path):
            entry.status = "skipped"
            entry.source = None
            entry.error = "System metadata file."
            stats.skipped += 1
            index.save(index_path)
            print_func(
                f"skipping system metadata file: {_format_entry_path(entry.current_path)}"
            )
            continue

        if _is_already_named(path):
            _mark_skipped(entry, "Already matches filename format.")
            stats.skipped += 1
            index.save(index_path)
            print_func(
                f"skipping already named file: {_format_entry_path(entry.current_path)}"
            )
            continue

        path = _ensure_pdf_extension_for_extensionless_file(
            folder,
            entry,
            stats,
            print_func=print_func,
        )
        if entry.status == "conflict":
            index.save(index_path)
            continue
        index.save(index_path)

        if not _is_allowed_extension(path, config.file_extensions):
            _mark_skipped(entry, "File extension is not configured for renaming.")
            stats.skipped += 1
            index.save(index_path)
            print_func(f"skipping file extension: {_format_entry_path(entry.current_path)}")
            continue

        if visual_kind(path) is None:
            entry.status = "unsupported"
            entry.source = None
            entry.error = "File is not a PDF or supported image."
            stats.unsupported += 1
            index.save(index_path)
            print_func(f"unsupported: {_format_entry_path(entry.current_path)}")
            continue

        try:
            preview_path = make_preview(path, preview_root, config.max_image_size)
        except Exception as exc:  # pragma: no cover - depends on corrupt inputs
            entry.status = "manual_required"
            entry.source = "ai"
            entry.error = f"Could not create preview: {exc}"
            stats.manual_required += 1
            index.save(index_path)
            print_func(
                f"manual required: {_format_entry_path(entry.current_path)} "
                f"preview failed: {exc}"
            )
            continue

        last_error: str | None = None
        for attempt in range(1, config.attempts + 1):
            entry.attempts = attempt
            print_func(
                f"calling ai for file: {_format_entry_path(entry.current_path)} "
                f"attempt {attempt}/{config.attempts}"
            )
            try:
                suggestion = ai_client.suggest(
                    preview_path=preview_path,
                    entry=entry,
                    last_error=last_error,
                )
            except Exception as exc:  # pragma: no cover - concrete clients vary
                entry.status = "manual_required"
                entry.source = "ai"
                entry.error = f"AI request failed: {exc}"
                stats.manual_required += 1
                print_func(
                    f"manual required: {_format_entry_path(entry.current_path)} "
                    f"ai failed: {exc}"
                )
                break

            suggestion = normalize_filename_stem(suggestion.strip())
            print_func(
                f"ai output for file: {_format_entry_path(entry.current_path)} "
                f"-> {suggestion}"
            )

            if suggestion == MANUAL_REQUIRED:
                entry.status = "manual_required"
                entry.source = "ai"
                entry.error = "Model returned MANUAL_REQUIRED."
                stats.manual_required += 1
                print_func(f"manual required: {_format_entry_path(entry.current_path)}")
                break

            validation = validate_filename_stem(suggestion)
            if not validation.ok:
                last_error = validation.error
                entry.error = validation.error
                print_func(
                    f"invalid ai output for file: "
                    f"{_format_entry_path(entry.current_path)}: "
                    f"{validation.error}"
                )
                continue

            result = _rename_entry(folder, entry, suggestion, source="ai")
            if result == "renamed":
                stats.renamed += 1
                print_func(f"renamed to: {_format_entry_path(entry.current_path)}")
            elif result == "conflict":
                stats.conflicts += 1
                print_func(
                    f"conflict: {_format_entry_path(entry.current_path)} "
                    f"-> {entry.new_name}"
                )
            break
        else:
            entry.status = "manual_required"
            entry.source = "ai"
            entry.error = last_error or "Model did not return a valid name."
            stats.manual_required += 1
            print_func(
                f"manual required: {_format_entry_path(entry.current_path)} "
                f"{entry.error}"
            )

        index.save(index_path)


def _run_manual(
    config: AppConfig,
    folder: Path,
    index_path: Path,
    index: IndexDocument,
    stats: RunStats,
    *,
    preview_root: Path,
    input_func: InputFunc,
    print_func: PrintFunc,
    open_preview_func: OpenPreviewFunc,
    show_progress: bool,
) -> None:
    eligible_statuses = {
        "pending",
        "manual_required",
        "conflict",
        "unsupported",
        "error",
    }
    for entry in _progress(index.entries, enabled=show_progress, description="Files"):
        if entry.status not in eligible_statuses:
            stats.skipped += 1
            print_func(
                f"skipping already indexed file: {_format_entry_path(entry.current_path)} "
                f"status={entry.status}"
            )
            continue

        print_func(f"working on file: {_format_entry_path(entry.current_path)}")
        path = folder / entry.current_path
        if not path.exists():
            _mark_error(entry, "Current file no longer exists.")
            stats.errors += 1
            index.save(index_path)
            print_func(
                f"error: {_format_entry_path(entry.current_path)} "
                "current file no longer exists"
            )
            continue

        if is_system_metadata_file(path):
            entry.status = "skipped"
            entry.source = None
            entry.error = "System metadata file."
            stats.skipped += 1
            index.save(index_path)
            print_func(
                f"skipping system metadata file: {_format_entry_path(entry.current_path)}"
            )
            continue

        if _is_already_named(path):
            _mark_skipped(entry, "Already matches filename format.")
            stats.skipped += 1
            index.save(index_path)
            print_func(
                f"skipping already named file: {_format_entry_path(entry.current_path)}"
            )
            continue

        path = _ensure_pdf_extension_for_extensionless_file(
            folder,
            entry,
            stats,
            print_func=print_func,
        )
        if entry.status == "conflict":
            index.save(index_path)
            continue
        index.save(index_path)

        if not _is_allowed_extension(path, config.file_extensions):
            _mark_skipped(entry, "File extension is not configured for renaming.")
            stats.skipped += 1
            index.save(index_path)
            print_func(f"skipping file extension: {_format_entry_path(entry.current_path)}")
            continue

        if visual_kind(path) is not None:
            try:
                preview_path = make_preview(path, preview_root, config.max_image_size)
                open_preview_func(preview_path)
                print_func(
                    f"opened preview for file: {_format_entry_path(entry.current_path)}"
                )
            except Exception as exc:  # pragma: no cover - depends on corrupt inputs
                print_func(
                    f"preview failed for {_format_entry_path(entry.current_path)}: {exc}"
                )

        print_func(f"manual: {_format_entry_path(entry.current_path)}")
        while True:
            value = input_func(
                "Enter new name stem (YYYY-MM-DD - Title), or press Enter to skip: "
            ).strip()
            if not value:
                _mark_finished(entry, source="manual")
                stats.skipped += 1
                index.save(index_path)
                print_func(f"skipped: {_format_entry_path(entry.current_path)}")
                break
            value = normalize_filename_stem(value)

            validation = validate_filename_stem(value)
            if not validation.ok:
                print_func(f"invalid: {validation.error}")
                continue

            result = _rename_entry(folder, entry, value, source="manual")
            if result == "renamed":
                stats.renamed += 1
                print_func(f"renamed to: {_format_entry_path(entry.current_path)}")
                index.save(index_path)
                break
            elif result == "conflict":
                stats.conflicts += 1
                print_func(f"conflict: {entry.error}")
                index.save(index_path)
                continue


def _rename_entry(folder: Path, entry: IndexEntry, stem: str, *, source: str) -> str:
    current_path = folder / entry.current_path
    target_path = current_path.with_name(f"{stem}{current_path.suffix}")

    if target_path != current_path and target_path.exists():
        entry.status = "conflict"
        entry.source = source
        entry.new_name = target_path.name
        entry.error = f"Target already exists: {target_path.name}"
        return "conflict"

    if target_path != current_path:
        current_path.rename(target_path)

    entry.status = "renamed"
    entry.source = source
    entry.current_path = target_path.relative_to(folder).as_posix()
    entry.new_name = target_path.name
    entry.error = None
    return "renamed"


def _ensure_pdf_extension_for_extensionless_file(
    folder: Path,
    entry: IndexEntry,
    stats: RunStats,
    *,
    print_func: PrintFunc,
) -> Path:
    current_path = folder / entry.current_path
    if current_path.suffix:
        return current_path

    target_path = current_path.with_name(f"{current_path.name}.pdf")
    if target_path.exists():
        entry.status = "conflict"
        entry.source = "extension"
        entry.new_name = target_path.name
        entry.error = f"Target already exists: {target_path.name}"
        stats.conflicts += 1
        print_func(
            f"conflict adding pdf extension: "
            f"{_format_entry_path(entry.current_path)} -> {target_path.name}"
        )
        return current_path

    current_path.rename(target_path)
    old_relative_path = entry.current_path
    entry.current_path = target_path.relative_to(folder).as_posix()
    print_func(
        f"added pdf extension: "
        f"{_format_entry_path(old_relative_path)} -> {_format_entry_path(entry.current_path)}"
    )
    return target_path


def _mark_error(entry: IndexEntry, error: str) -> None:
    entry.status = "error"
    entry.error = error


def _mark_skipped(entry: IndexEntry, reason: str) -> None:
    entry.status = "skipped"
    entry.source = None
    entry.error = reason


def _should_auto_process_entry(config: AppConfig, entry: IndexEntry) -> bool:
    if entry.status == "pending":
        return True

    if not config.rerun_failed or entry.status != "manual_required":
        return False

    return Path(entry.current_path).suffix.lower() == ".pdf"


def _mark_finished(entry: IndexEntry, *, source: str) -> None:
    entry.status = "finished"
    entry.source = source
    entry.new_name = Path(entry.current_path).name
    entry.error = None


def _is_already_named(path: Path) -> bool:
    return validate_filename_stem(path.stem).ok


def _is_allowed_extension(path: Path, allowed_extensions: tuple[str, ...]) -> bool:
    return path.suffix.lower() in allowed_extensions


def _format_entry_path(relative_path: str) -> str:
    path = Path(relative_path)
    parent = path.parent.as_posix()
    if parent == ".":
        return path.name
    return f"{path.name} (folder: {parent})"


def _progress(
    entries: list[T],
    *,
    enabled: bool,
    description: str,
) -> Iterable[T]:
    if not enabled:
        return entries

    try:
        from tqdm import tqdm
    except ImportError as exc:  # pragma: no cover - dependency guard
        raise RuntimeError("tqdm is required for progress output.") from exc

    return tqdm(
        entries,
        desc=description,
        unit="file",
        dynamic_ncols=True,
        bar_format=(
            "{l_bar}{bar}| {n_fmt}/{total_fmt} files "
            "[elapsed: {elapsed}, remaining: {remaining}, {rate_fmt}]"
        ),
    )


def _status_writer(print_func: PrintFunc, show_progress: bool) -> PrintFunc:
    if not show_progress or print_func is not builtins.print:
        return print_func

    try:
        from tqdm import tqdm
    except ImportError as exc:  # pragma: no cover - dependency guard
        raise RuntimeError("tqdm is required for progress output.") from exc

    return tqdm.write
