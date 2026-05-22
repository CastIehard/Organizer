# Organizer

Python CLI for renaming PDFs and image files with a local LM Studio
vision-language model. The app creates a backup before renaming, keeps a JSON
index for resumable runs, and supports a manual mode for files the model cannot
name safely. Runs show per-file console status messages and a tqdm progress bar
with an ETA. Files without an extension are treated as Google Drive scan outputs:
the app first renames them to `.pdf`, updates the JSON index, and then processes
them as PDFs.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

Copy and edit the example config:

```bash
cp config.example.yaml config.yaml
```

Use `folders` to process multiple target folders sequentially:

```yaml
folders:
  - /path/to/folder-a
  - /path/to/folder-b
```

By default only `.pdf` files are renamed. Add extensions explicitly if needed:

```yaml
file_extensions:
  - .pdf
```

Set `rerun_failed: true` to retry PDF entries already marked
`manual_required` in the JSON index. Entries skipped by pressing Enter in manual
mode are marked `finished` and are not retried.

Run automatic mode:

```bash
organizer-renamer --config config.yaml
```

LM Studio must be running with a vision-language model available, for example
`google/gemma-4-e4b`. The configured `folder` must already exist; the app will
not create it silently.

Use `mode: manual` in the YAML config to manually process files that are
unsupported, conflicted, or marked `manual_required`.
In manual mode, press Enter on an empty input to skip the current file and mark
it as `finished` in the JSON index.

The JSON index is stored in the target folder as
`.organizer-renamer-index.json`.

Valid filename stems use:

```text
YYYY-MM-DD - Title
```

The app preserves the original extension. Files already named in this format
are always skipped, including in manual mode. The title may contain only ASCII
letters, digits, and single spaces. German umlauts in model or manual output
are converted before validation, for example `ä` to `ae`, `ö` to `oe`, `ü` to
`ue`, and `ß` to `ss`.
