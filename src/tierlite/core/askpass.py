"""Cria o wrapper usado por ``sudo -A`` (SUDO_ASKPASS)."""

from __future__ import annotations

import os
import shlex
import sys
import tempfile
from pathlib import Path

# Variáveis necessárias para o diálogo Qt aparecer corretamente quando o
# sudo chama o askpass como o usuário comum, possivelmente com ambiente limpo.
_PASSTHROUGH_ENV = (
    "HOME",
    "USER",
    "LOGNAME",
    "WAYLAND_DISPLAY",
    "DISPLAY",
    "XAUTHORITY",
    "XDG_RUNTIME_DIR",
    "XDG_CONFIG_HOME",
    "XDG_CACHE_HOME",
    "XDG_DATA_HOME",
    "XDG_SESSION_TYPE",
    "XDG_SESSION_DESKTOP",
    "XDG_CURRENT_DESKTOP",
    "DBUS_SESSION_BUS_ADDRESS",
    "QT_QPA_PLATFORM",
    "QT_QPA_PLATFORMTHEME",
    "QT_STYLE_OVERRIDE",
    "QT_SCALE_FACTOR",
    "QT_FONT_DPI",
    "QT_LINUX_ACCESSIBILITY_ALWAYS_ON",
    "LANG",
    "LC_ALL",
    "LC_MESSAGES",
    "TIERLITE_LANG",
    "TIERLITE_THEME",
    "ZEROTIER_GUI_LANG",
    "ZEROTIER_GUI_THEME",
)


def _process_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def cleanup_stale_askpass_files(base: Path, suffix: str) -> None:
    """Remove ``askpass-<pid><suffix>`` deixados por processos já encerrados."""

    for candidate in base.glob(f"askpass-*{suffix}"):
        stem = candidate.name[len("askpass-") : -len(suffix)]
        if not stem.isdigit() or int(stem) == os.getpid():
            continue
        if not _process_alive(int(stem)):
            try:
                candidate.unlink()
            except OSError:
                pass


class AskpassHelper:
    """Gera sob demanda um script temporário que abre o diálogo de senha."""

    def __init__(self, language: str | None = None) -> None:
        self._wrapper: Path | None = None
        self._base_dir: Path | None = None
        self._owned_dir = False
        self._socket_path: str | None = None
        self._language = language

    def _discard_wrapper(self) -> None:
        wrapper, self._wrapper = self._wrapper, None
        if wrapper is not None:
            try:
                wrapper.unlink(missing_ok=True)
            except OSError:
                pass

    def set_socket_path(self, path: str | None) -> None:
        """Define o socket do servidor de askpass; regenera o wrapper se mudar."""

        if path == self._socket_path:
            return
        self._socket_path = path
        self._discard_wrapper()

    def set_language(self, language: str | None) -> None:
        """Define o idioma usado no fallback do wrapper; regenera se mudar."""

        if language == self._language:
            return
        self._language = language
        self._discard_wrapper()

    def ensure(self) -> Path:
        if self._wrapper is not None and self._wrapper.exists():
            return self._wrapper

        runtime = os.environ.get("XDG_RUNTIME_DIR")
        if runtime and Path(runtime).is_dir():
            base = Path(runtime) / "tierlite"
            base.mkdir(mode=0o700, parents=True, exist_ok=True)
            try:
                os.chmod(base, 0o700)
            except OSError:
                pass
        else:
            base = Path(tempfile.mkdtemp(prefix="tierlite-"))
            self._owned_dir = True
        cleanup_stale_askpass_files(base, ".sh")
        self._base_dir = base
        wrapper = base / f"askpass-{os.getpid()}.sh"

        lines = ["#!/bin/sh"]
        for key in _PASSTHROUGH_ENV:
            value = os.environ.get(key)
            if value is not None:
                lines.append(f"export {key}={shlex.quote(value)}")
        if self._language:
            lines.append(
                f"export TIERLITE_LANG={shlex.quote(self._language)}"
            )
        if self._socket_path:
            lines.append(
                f"export TIERLITE_ASKPASS_SOCKET={shlex.quote(self._socket_path)}"
            )
        else:
            lines.append("unset TIERLITE_ASKPASS_SOCKET")

        if getattr(sys, "frozen", False):
            exec_parts = [sys.executable, "--askpass"]
        else:
            src_dir = str(Path(__file__).resolve().parents[2])
            lines.append(f"export PYTHONPATH={shlex.quote(src_dir)}")
            exec_parts = [sys.executable, "-m", "tierlite", "--askpass"]

        command = " ".join(shlex.quote(part) for part in exec_parts)
        lines.append(f'exec {command} "$@"')
        content = "\n".join(lines) + "\n"

        fd = os.open(wrapper, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o700)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.chmod(wrapper, 0o700)
        self._wrapper = wrapper
        return wrapper

    def environment(self, base: dict[str, str] | None = None) -> dict[str, str]:
        env = dict(os.environ if base is None else base)
        env["SUDO_ASKPASS"] = str(self.ensure())
        return env

    def cleanup(self) -> None:
        self._discard_wrapper()
        base, self._base_dir = self._base_dir, None
        if self._owned_dir and base is not None:
            try:
                base.rmdir()
            except OSError:
                pass
        self._owned_dir = False
