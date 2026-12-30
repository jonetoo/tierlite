"""Inicialização do QApplication e ponto de entrada principal."""

from __future__ import annotations

import os
import sys


def create_application(argv: list[str] | None = None):
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from . import APP_ID, APP_NAME, __version__
    from .paths import resource_path
    from .ui.theme import apply_app_theme

    from .core import i18n

    i18n.init_language()
    app = QApplication.instance()
    if app is None:
        app = QApplication(
            list(argv) if argv is not None else [sys.argv[0] or APP_ID]
        )
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(APP_ID)
    app.setDesktopFileName(APP_ID)
    icon_path = resource_path("icon.png")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    apply_app_theme(app)
    return app


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)

    if args and args[0] == "--askpass":
        # Caminho leve: sem Qt, apenas conversa com o servidor do app principal.
        from .core import i18n

        i18n.init_language()
        prompt = (
            args[1]
            if len(args) > 1 and args[1].strip()
            else i18n.t("askpass.default_prompt")
        )
        from .core.askpass_client import (
            ASKPASS_SOCKET_ENV,
            request_password_via_socket,
        )

        socket_path = os.environ.get(ASKPASS_SOCKET_ENV, "").strip()
        if socket_path:
            result = request_password_via_socket(socket_path, prompt)
            if result is not None:
                ok, password = result
                if not ok:
                    return 1
                sys.stdout.write(password + "\n")
                sys.stdout.flush()
                return 0
        from .ui.askpass import run_askpass

        return run_askpass(prompt)

    if "--version" in args or "-v" in args:
        from . import __version__

        print(__version__)
        return 0

    from . import APP_ID

    app = create_application([sys.argv[0] or APP_ID])
    from .ui.main_window import MainWindow

    window = MainWindow()
    window.show()
    return app.exec()
