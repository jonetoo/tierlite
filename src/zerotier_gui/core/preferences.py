"""Preferências persistentes do usuário (tema da interface)."""

from __future__ import annotations

import configparser
import os
from pathlib import Path

THEME_MODES = ("system", "light", "dark")
THEME_LABELS = {"system": "Sistema", "light": "Claro", "dark": "Escuro"}
_THEME_CYCLE = ("system", "light", "dark")
_THEME_ALIASES = {
    "system": "system",
    "sistema": "system",
    "auto": "system",
    "automatico": "system",
    "automático": "system",
    "light": "light",
    "claro": "light",
    "dark": "dark",
    "escuro": "dark",
}
_SECTION = "ui"
_OPTION = "theme"


def parse_theme_mode(value: str | None) -> str | None:
    if value is None:
        return None
    return _THEME_ALIASES.get(value.strip().lower())


def next_theme_mode(mode: str) -> str:
    try:
        return _THEME_CYCLE[(_THEME_CYCLE.index(mode) + 1) % len(_THEME_CYCLE)]
    except ValueError:
        return "system"


def config_dir() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "zerotier-gui"


def settings_path() -> Path:
    return config_dir() / "settings.ini"


def env_theme_mode() -> str | None:
    return parse_theme_mode(os.environ.get("ZEROTIER_GUI_THEME"))


def load_theme_mode() -> str:
    parser = configparser.ConfigParser()
    try:
        parser.read(settings_path(), encoding="utf-8")
    except (OSError, configparser.Error):
        return "system"
    value = parser.get(_SECTION, _OPTION, fallback=None)
    return parse_theme_mode(value) or "system"


def save_theme_mode(mode: str) -> None:
    parsed = parse_theme_mode(mode)
    if parsed is None:
        return
    parser = configparser.ConfigParser()
    parser[_SECTION] = {_OPTION: parsed}
    path = settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            parser.write(handle)
    except OSError:
        pass


def initial_theme_mode() -> str:
    """Modo inicial: ``ZEROTIER_GUI_THEME`` tem prioridade sobre o salvo."""

    return env_theme_mode() or load_theme_mode()
