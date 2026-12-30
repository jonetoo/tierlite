"""Preferências persistentes do usuário (tema e idioma da interface)."""

from __future__ import annotations

import configparser
import os
import tempfile
from pathlib import Path

APP_DIR_NAME = "tierlite"
LEGACY_APP_DIR_NAME = "zerotier-gui"
LANGUAGE_ENV = "TIERLITE_LANG"
LEGACY_LANGUAGE_ENV = "ZEROTIER_GUI_LANG"
THEME_ENV = "TIERLITE_THEME"
LEGACY_THEME_ENV = "ZEROTIER_GUI_THEME"
_MIGRATED_FILES = ("settings.ini", "servers.json")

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
_THEME_OPTION = "theme"
_LANGUAGE_OPTION = "language"


def parse_theme_mode(value: str | None) -> str | None:
    if value is None:
        return None
    return _THEME_ALIASES.get(value.strip().lower())


def next_theme_mode(mode: str) -> str:
    try:
        return _THEME_CYCLE[(_THEME_CYCLE.index(mode) + 1) % len(_THEME_CYCLE)]
    except ValueError:
        return "system"


def _migrate_legacy_config(base: Path, target: Path) -> None:
    legacy = base / LEGACY_APP_DIR_NAME
    if not legacy.is_dir():
        return
    for name in _MIGRATED_FILES:
        source = legacy / name
        destination = target / name
        if destination.exists() or not source.is_file():
            continue
        try:
            target.mkdir(mode=0o700, parents=True, exist_ok=True)
            data = source.read_bytes()
            fd, temp_name = tempfile.mkstemp(prefix=f".{name}.", dir=target)
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(data)
                os.chmod(temp_name, 0o600)
                os.replace(temp_name, destination)
            except OSError:
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass
        except OSError:
            continue


def config_dir() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(xdg) if xdg else Path.home() / ".config"
    target = base / APP_DIR_NAME
    _migrate_legacy_config(base, target)
    return target


def settings_path() -> Path:
    return config_dir() / "settings.ini"


def _read_parser() -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(settings_path(), encoding="utf-8")
    except (OSError, configparser.Error):
        return configparser.ConfigParser(interpolation=None)
    return parser


def _read_option(option: str) -> str | None:
    parser = _read_parser()
    try:
        return parser.get(_SECTION, option, fallback=None)
    except (configparser.Error, ValueError):
        return None


def _write_option(option: str, value: str) -> None:
    parser = _read_parser()
    if not parser.has_section(_SECTION):
        parser.add_section(_SECTION)
    parser.set(_SECTION, option, value)
    path = settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            parser.write(handle)
    except OSError:
        pass


def _env_with_legacy(primary: str, legacy: str) -> str | None:
    for key in (primary, legacy):
        value = os.environ.get(key)
        if value is not None and value.strip():
            return value
    return None


def env_language_value() -> str | None:
    return _env_with_legacy(LANGUAGE_ENV, LEGACY_LANGUAGE_ENV)


def env_theme_mode() -> str | None:
    return parse_theme_mode(_env_with_legacy(THEME_ENV, LEGACY_THEME_ENV))


def load_theme_mode() -> str:
    return parse_theme_mode(_read_option(_THEME_OPTION)) or "system"


def save_theme_mode(mode: str) -> None:
    parsed = parse_theme_mode(mode)
    if parsed is None:
        return
    _write_option(_THEME_OPTION, parsed)


def initial_theme_mode() -> str:
    """Modo inicial: ``TIERLITE_THEME`` tem prioridade sobre o salvo."""

    return env_theme_mode() or load_theme_mode()


def load_language_mode() -> str:
    """Idioma salvo (``system``, ``pt_BR``, ``en`` ou ``es``)."""

    from .i18n import parse_language_mode

    return parse_language_mode(_read_option(_LANGUAGE_OPTION)) or "system"


def save_language_mode(mode: str) -> None:
    from .i18n import parse_language_mode

    parsed = parse_language_mode(mode)
    if parsed is None:
        return
    _write_option(_LANGUAGE_OPTION, parsed)
