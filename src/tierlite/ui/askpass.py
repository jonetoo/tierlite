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

from .. import APP_ID, APP_NAME
from ..core import i18n
from ..core.zerotier import SUDO_PROMPT
from .theme import apply_app_theme


def _dialog_message(prompt: str) -> str:
    text = prompt.strip()
    if not text:
        return i18n.t("askpass.default_message")
    normalized = text.rstrip(":").strip().casefold()
    known = {SUDO_PROMPT.rstrip(":").strip().casefold()}
    for catalog in i18n.CATALOGS.values():
        default_prompt = catalog.get("askpass.default_prompt", "")
        if default_prompt:
            known.add(default_prompt.rstrip(":").strip().casefold())
    if normalized in known:
        return i18n.t("askpass.prompt_message")
    return text


class AskpassDialog(QDialog):
    def __init__(self, prompt: str, parent=None) -> None:
        super().__init__(parent)
        self._prompt = prompt
        self._password = ""
        self.setObjectName("askpassDialog")
        self.setModal(True)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setMinimumWidth(420)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(10)

        self._title_label = QLabel("")
        self._title_label.setObjectName("askpassTitle")
        self._message_label = QLabel("")
        self._message_label.setObjectName("askpassPrompt")
        self._message_label.setWordWrap(True)

        self.password_edit = QLineEdit()
        self.password_edit.setObjectName("askpassInput")
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setClearButtonEnabled(False)
        self.password_edit.returnPressed.connect(self.accept)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        self._cancel_button = QPushButton("")
        self._cancel_button.setObjectName("secondaryButton")
        self._cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cancel_button.setAutoDefault(False)
        self._cancel_button.clicked.connect(self.reject)
        self._ok_button = QPushButton("")
        self._ok_button.setObjectName("primaryButton")
        self._ok_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._ok_button.setDefault(True)
        self._ok_button.clicked.connect(self.accept)
        buttons.addWidget(self._cancel_button)
        buttons.addWidget(self._ok_button)

        layout.addWidget(self._title_label)
        layout.addWidget(self._message_label)
        layout.addWidget(self.password_edit)
        layout.addSpacing(4)
        layout.addLayout(buttons)

        self.retranslate()
        self.password_edit.setFocus(Qt.FocusReason.OtherFocusReason)

    def retranslate(self) -> None:
        self.setWindowTitle(i18n.t("askpass.window_title"))
        self._title_label.setText(i18n.t("askpass.title"))
        self._message_label.setText(_dialog_message(self._prompt))
        self.password_edit.setPlaceholderText(i18n.t("askpass.placeholder"))
        self._cancel_button.setText(i18n.t("action.cancel"))
        self._ok_button.setText(i18n.t("action.continue"))

    def accept(self) -> None:
        self._password = self.password_edit.text()
        super().accept()

    def password(self) -> str:
        return self._password


def run_askpass(prompt: str) -> int:
    app = QApplication.instance()
    if app is None:
        app = QApplication([sys.argv[0] or APP_ID])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName(APP_ID)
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
