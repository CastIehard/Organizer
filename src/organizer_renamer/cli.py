from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .config import load_config
from .workflow import run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rename files with LM Studio vision AI.")
    parser.add_argument("--config", required=True, help="Path to config.yaml")
    args = parser.parse_args(argv)

    config_path = Path(args.config)
    try:
        config = load_config(config_path)
        stats = run(config, config_path=config_path)
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(
        "done: "
        f"indexed={stats.indexed} renamed={stats.renamed} "
        f"manual_required={stats.manual_required} unsupported={stats.unsupported} "
        f"conflicts={stats.conflicts} skipped={stats.skipped} errors={stats.errors}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
