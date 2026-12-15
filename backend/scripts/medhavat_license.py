#!/usr/bin/env python3
"""Convenience CLI entrypoint for Medhavat Technologies license signing."""

from pathlib import Path
import sys

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.cli.license_cli import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
