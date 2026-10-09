"""Repo-root path resolution for data, config, and output directories.

Defaults (relative to repository root)::

    statements/   bank CSV drop-in
    config/       description_renames.json, description_categories.json
    output/       statement.out.csv, visualizations/

Override with environment variables (absolute or relative paths)::

    FINANCES_STATEMENTS_DIR
    FINANCES_CONFIG_DIR
    FINANCES_OUTPUT_DIR
"""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _dir_from_env(name: str, default: Path) -> Path:
    raw = os.environ.get(name)
    if not raw:
        return default
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = (Path.cwd() / path).resolve()
    return path


STATEMENTS_DIR = _dir_from_env("FINANCES_STATEMENTS_DIR", REPO_ROOT / "statements")
CONFIG_DIR = _dir_from_env("FINANCES_CONFIG_DIR", REPO_ROOT / "config")
OUTPUT_DIR = _dir_from_env("FINANCES_OUTPUT_DIR", REPO_ROOT / "output")

REFUNDS_DIR = STATEMENTS_DIR / "refunds"
REPLACEMENTS_DIR = STATEMENTS_DIR / "replacements"
OUTPUT_CSV = OUTPUT_DIR / "statement.out.csv"
VISUALIZATIONS_DIR = OUTPUT_DIR / "visualizations"
RENAME_MAP_PATH = CONFIG_DIR / "description_renames.json"
CATEGORY_MAP_PATH = CONFIG_DIR / "description_categories.json"
