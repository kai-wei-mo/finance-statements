"""Serve the Vite production build when FINANCES_STATIC_DIR is set."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles


def mount_spa(app: FastAPI) -> None:
    raw = os.environ.get("FINANCES_STATIC_DIR", "").strip()
    if not raw:
        return
    root = Path(raw)
    if not root.is_dir():
        return
    app.mount("/", StaticFiles(directory=root, html=True), name="spa")
