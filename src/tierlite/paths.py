"""Caminhos de recursos compatíveis com execução via PyInstaller/AppImage."""

from __future__ import annotations

from pathlib import Path


def resource_path(name: str) -> Path:
    return Path(__file__).resolve().parent / "resources" / name
