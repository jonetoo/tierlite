"""Diálogo gráfico usado pelo sudo como SUDO_ASKPASS."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from ..core.zerotier import SUDO_PROMPT
from .theme import apply_app_theme


def _dialog_message(prompt: str) -> str:
    text = prompt.strip()
    if not text:
        return "O ZeroTier precisa de privilégios de administrador para continuar."
    normalized = text.rstrip(":").strip().casefold()
    if normalized == SUDO_PROMPT.rstrip(":").strip().casefold():
        return "Digite sua senha para autorizar a operação no ZeroTier."
    return text


class AskpassDialog(QDialog):
    def __init__(self, prompt: str, parent=None) -> None:
        super().__init__(parent)
        self._password = ""
        self.setObjectName("askpassDialog")
        self.setWindowTitle("Autenticação necessária")
        self.setModal(True)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setMinimumWidth(420)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)

        title = QLabel("Senha de administrador")
        title.setObjectName("askpassTitle")
        message = QLabel(_dialog_message(prompt))
        message.setObjectName("askpassPrompt")
        message.setWordWrap(True)

        self.password_edit = QLineEdit()
        self.password_edit.setObjectName("askpassInput")
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("Digite sua senha")
        self.password_edit.setClearButtonEnabled(False)
        self.password_edit.returnPressed.connect(self.accept)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        cancel_button = QPushButton("Cancelar")
        cancel_button.setObjectName("secondaryButton")
        cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_button.setAutoDefault(False)
        cancel_button.clicked.connect(self.reject)
        ok_button = QPushButton("Continuar")
        ok_button.setObjectName("primaryButton")
        ok_button.setCursor(Qt.CursorShape.PointingHandCursor)
        ok_button.setDefault(True)
        ok_button.clicked.connect(self.accept)
        buttons.addWidget(cancel_button)
        buttons.addWidget(ok_button)

        layout.addWidget(title)
        layout.addWidget(message)
        layout.addWidget(self.password_edit)
        layout.addSpacing(4)
        layout.addLayout(buttons)

        self.password_edit.setFocus(Qt.FocusReason.OtherFocusReason)

    def accept(self) -> None:
        self._password = self.password_edit.text()
        super().accept()

    def password(self) -> str:
        return self._password


def run_askpass(prompt: str) -> int:
    app = QApplication.instance()
    if app is None:
        app = QApplication([sys.argv[0] or "zerotier-gui"])
    app.setApplicationName("ZeroTier")
    app.setApplicationDisplayName("ZeroTier")
    app.setDesktopFileName("zerotier-gui")
    apply_app_theme(app)

    dialog = AskpassDialog(prompt)
    dialog.adjustSize()
    screen = QGuiApplication.primaryScreen()
    if screen is not None:
        geometry = screen.availableGeometry()
        dialog.move(geometry.center() - dialog.rect().center())
    dialog.raise_()
    dialog.activateWindow()

    if dialog.exec() == QDialog.DialogCode.Accepted:
        # O sudo lê a senha da saída padrão do askpass; nada é gravado em disco.
        sys.stdout.write(dialog.password() + "\n")
        sys.stdout.flush()
        return 0
    return 1
