"""Paleta e folha de estilo da interface."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from string import Template

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QWidget

from ..core.preferences import initial_theme_mode

_UI_FONT_CANDIDATES = (
    "Inter",
    "Open Sans",
    "Noto Sans",
    "Cantarell",
    "DejaVu Sans",
    "Liberation Sans",
    "Adwaita Sans",
    "FreeSans",
)
_MONO_FONT_CANDIDATES = (
    "JetBrains Mono",
    "Noto Sans Mono",
    "DejaVu Sans Mono",
    "Liberation Mono",
    "Adwaita Mono",
    "FreeMono",
)


@dataclass(frozen=True)
class Palette:
    window: str
    surface: str
    surface_alt: str
    border: str
    border_strong: str
    text: str
    muted: str
    accent: str
    accent_hover: str
    accent_pressed: str
    on_accent: str
    accent_soft: str
    on_accent_soft: str
    success: str
    success_bg: str
    warning: str
    warning_bg: str
    error: str
    error_bg: str
    neutral: str
    neutral_bg: str
    input_bg: str
    disabled_bg: str
    disabled_text: str


LIGHT = Palette(
    window="#F3F5F9",
    surface="#FFFFFF",
    surface_alt="#F8FAFC",
    border="#E2E8F0",
    border_strong="#CBD5E1",
    text="#0F172A",
    muted="#64748B",
    accent="#2563EB",
    accent_hover="#1D4ED8",
    accent_pressed="#1E40AF",
    on_accent="#FFFFFF",
    accent_soft="#EFF6FF",
    on_accent_soft="#1D4ED8",
    success="#15803D",
    success_bg="#DCFCE7",
    warning="#B45309",
    warning_bg="#FEF3C7",
    error="#B91C1C",
    error_bg="#FEE2E2",
    neutral="#475569",
    neutral_bg="#E2E8F0",
    input_bg="#FFFFFF",
    disabled_bg="#F1F5F9",
    disabled_text="#94A3B8",
)

DARK = Palette(
    window="#0F141B",
    surface="#171E28",
    surface_alt="#1D2632",
    border="#2A3646",
    border_strong="#3A4A5F",
    text="#E6EDF5",
    muted="#93A4B8",
    accent="#5B9BFF",
    accent_hover="#79AEFF",
    accent_pressed="#4688F5",
    on_accent="#0B1220",
    accent_soft="#172B4D",
    on_accent_soft="#8AB8FF",
    success="#6EE7A8",
    success_bg="#123326",
    warning="#FCD34D",
    warning_bg="#3A2B0B",
    error="#FCA5A5",
    error_bg="#3B1A1E",
    neutral="#B8C4D4",
    neutral_bg="#263241",
    input_bg="#111923",
    disabled_bg="#1B2430",
    disabled_text="#5E6F84",
)

_STYLESHEET = Template(
    """
QWidget {
    color: $text;
    font-family: "$font_family";
    font-size: 14px;
}
QFrame#root, QDialog#askpassDialog {
    background-color: $window;
}
QLabel {
    background: transparent;
    color: $text;
}
QLabel#appTitle {
    font-size: 24px;
    font-weight: 700;
}
QLabel#appSubtitle {
    color: $muted;
    font-size: 13px;
}
QLabel#sectionTitle {
    font-size: 15px;
    font-weight: 600;
}
QLabel#mutedText, QLabel#placeholderText {
    color: $muted;
    font-size: 13px;
}
QLabel#fieldError {
    color: $error;
    font-size: 12px;
}
QLabel#networkName {
    font-size: 14px;
    font-weight: 600;
}
QLabel#savedServerName {
    font-size: 13px;
    font-weight: 600;
}
QLabel#savedTitle {
    color: $muted;
    font-size: 12px;
    font-weight: 700;
}
QLabel#networkId {
    color: $muted;
    font-family: "$mono_font_family";
    font-size: 12px;
}
QLabel#networkMeta {
    color: $muted;
    font-size: 12px;
}
QLabel#statusBadge {
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: 600;
}
QLabel#statusBadge[tone="ok"] {
    color: $success;
    background-color: $success_bg;
}
QLabel#statusBadge[tone="warn"] {
    color: $warning;
    background-color: $warning_bg;
}
QLabel#statusBadge[tone="error"] {
    color: $error;
    background-color: $error_bg;
}
QLabel#statusBadge[tone="neutral"] {
    color: $neutral;
    background-color: $neutral_bg;
}
QLabel#savedStatusBadge {
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: 600;
    color: $success;
    background-color: $success_bg;
}
QLabel#servicePill {
    border-radius: 12px;
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 600;
}
QLabel#servicePill[state="ok"] {
    color: $success;
    background-color: $success_bg;
}
QLabel#servicePill[state="warn"] {
    color: $warning;
    background-color: $warning_bg;
}
QLabel#servicePill[state="error"] {
    color: $error;
    background-color: $error_bg;
}
QLabel#servicePill[state="neutral"] {
    color: $neutral;
    background-color: $neutral_bg;
}
QFrame#card {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 14px;
}
QFrame#networkRow {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: 10px;
}
QFrame#networkRow:hover {
    border-color: $border_strong;
}
QFrame#savedServerRow {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: 9px;
}
QFrame#savedServerRow:hover {
    border-color: $border_strong;
}
QFrame#savedDivider {
    background-color: $border;
    border: none;
    max-height: 1px;
}
QFrame#placeholder {
    background-color: $surface_alt;
    border: 1px dashed $border_strong;
    border-radius: 10px;
}
QLabel#placeholderTitle {
    font-size: 14px;
    font-weight: 600;
}
QFrame#banner {
    border-radius: 12px;
    border: none;
}
QFrame#banner[tone="warn"] {
    background-color: $warning_bg;
}
QFrame#banner[tone="error"] {
    background-color: $error_bg;
}
QFrame#banner[tone="info"] {
    background-color: $accent_soft;
}
QLabel#bannerText {
    font-size: 13px;
    font-weight: 600;
}
QLabel#messageLabel {
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 13px;
    font-weight: 500;
}
QLabel#messageLabel[tone="info"] {
    color: $on_accent_soft;
    background-color: $accent_soft;
}
QLabel#messageLabel[tone="success"] {
    color: $success;
    background-color: $success_bg;
}
QLabel#messageLabel[tone="error"] {
    color: $error;
    background-color: $error_bg;
}
QLineEdit {
    background-color: $input_bg;
    color: $text;
    border: 1px solid $border_strong;
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 14px;
    selection-background-color: $accent;
    selection-color: $on_accent;
}
QLineEdit:focus {
    border: 1px solid $accent;
}
QLineEdit:disabled {
    background-color: $disabled_bg;
    color: $disabled_text;
}
QLineEdit#networkInput {
    font-family: "$mono_font_family";
    letter-spacing: 1px;
}
QPushButton {
    border-radius: 8px;
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 600;
    min-height: 20px;
}
QPushButton:disabled {
    background-color: $disabled_bg;
    color: $disabled_text;
    border: 1px solid $border;
}
QPushButton#primaryButton {
    background-color: $accent;
    color: $on_accent;
    border: 1px solid $accent;
}
QPushButton#primaryButton:hover {
    background-color: $accent_hover;
    border-color: $accent_hover;
}
QPushButton#primaryButton:pressed {
    background-color: $accent_pressed;
    border-color: $accent_pressed;
}
QPushButton#primaryButton:disabled {
    background-color: $disabled_bg;
    color: $disabled_text;
    border: 1px solid $border;
}
QPushButton#secondaryButton {
    background-color: $surface;
    color: $text;
    border: 1px solid $border_strong;
}
QPushButton#secondaryButton:hover {
    background-color: $surface_alt;
    border-color: $accent;
    color: $accent;
}
QPushButton#secondaryButton:pressed {
    background-color: $accent_soft;
}
QPushButton#secondaryButton:disabled {
    background-color: $disabled_bg;
    color: $disabled_text;
    border: 1px solid $border;
}
QPushButton#dangerButton {
    background-color: transparent;
    color: $error;
    border: 1px solid $error;
    padding: 6px 12px;
    font-size: 12px;
}
QPushButton#dangerButton:hover {
    background-color: $error_bg;
}
QPushButton#dangerButton:disabled {
    background-color: $disabled_bg;
    color: $disabled_text;
    border: 1px solid $border;
}
QPushButton#savedRemoveButton {
    background-color: transparent;
    color: $muted;
    border: 1px solid $border;
    padding: 6px 10px;
    font-size: 12px;
}
QPushButton#savedRemoveButton:hover {
    color: $error;
    border-color: $error;
    background-color: $error_bg;
}
QPushButton#savedRemoveButton:pressed {
    background-color: $error_bg;
    border-color: $error;
}
QPushButton#savedRemoveButton[armed="true"] {
    background-color: $error;
    color: $on_accent;
    border: 1px solid $error;
}
QPushButton#savedRemoveButton[armed="true"]:hover {
    background-color: $error;
    color: $on_accent;
    border-color: $error;
}
QPushButton[small="true"] {
    padding: 6px 12px;
    font-size: 12px;
}
QPushButton#themeButton, QPushButton#languageButton {
    background-color: transparent;
    color: $muted;
    border: 1px solid $border;
    border-radius: 14px;
    padding: 5px 11px;
    min-height: 0;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#themeButton:hover, QPushButton#languageButton:hover {
    color: $accent;
    border-color: $accent;
    background-color: $surface;
}
QPushButton#themeButton:pressed, QPushButton#languageButton:pressed {
    background-color: $accent_soft;
}
QPushButton#languageButton::menu-indicator {
    image: none;
    width: 0px;
}
QMenu {
    background-color: $surface;
    color: $text;
    border: 1px solid $border_strong;
    border-radius: 10px;
    padding: 6px;
}
QMenu::item {
    background-color: transparent;
    color: $text;
    padding: 7px 20px 7px 30px;
    border-radius: 6px;
    font-size: 13px;
}
QMenu::item:selected {
    background-color: $accent_soft;
    color: $on_accent_soft;
}
QMenu::item:disabled {
    color: $disabled_text;
}
QMenu::separator {
    height: 1px;
    background: $border;
    margin: 4px 8px;
}
QMenu::indicator {
    width: 12px;
    height: 12px;
    border: 1px solid $border_strong;
    border-radius: 3px;
    background-color: $input_bg;
}
QMenu::indicator:checked {
    background-color: $accent;
    border-color: $accent;
}
QScrollArea {
    background: transparent;
    border: none;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
}
QWidget#networksContainer {
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: $border_strong;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: $muted;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
    background: transparent;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
QToolTip {
    background-color: $surface;
    color: $text;
    border: 1px solid $border_strong;
    padding: 4px 6px;
}
QMessageBox {
    background-color: $surface;
}
QMessageBox QLabel {
    color: $text;
    font-size: 14px;
}
QMessageBox QPushButton {
    background-color: $surface_alt;
    color: $text;
    border: 1px solid $border_strong;
    min-width: 88px;
}
QMessageBox QPushButton:hover {
    border-color: $accent;
    color: $accent;
}
QMessageBox QPushButton:default {
    background-color: $accent;
    color: $on_accent;
    border-color: $accent;
}
QMessageBox QPushButton:default:hover {
    background-color: $accent_hover;
    border-color: $accent_hover;
    color: $on_accent;
}
QLabel#askpassTitle {
    font-size: 18px;
    font-weight: 700;
}
QLabel#askpassPrompt {
    color: $muted;
    font-size: 13px;
}
"""
)


def _qt_color_scheme() -> str | None:
    try:
        scheme = QGuiApplication.styleHints().colorScheme()
    except (AttributeError, TypeError):
        return None
    if scheme == Qt.ColorScheme.Dark:
        return "dark"
    if scheme == Qt.ColorScheme.Light:
        return "light"
    return None


def _qt_palette_is_dark() -> bool:
    try:
        palette = QGuiApplication.palette()
        return palette.color(QPalette.ColorRole.Window).lightness() < 128
    except (AttributeError, TypeError):
        return False


def _system_tool_env() -> dict[str, str]:
    """Ambiente para ferramentas do sistema, sem as bibliotecas do PyInstaller.

    O bootloader do PyInstaller aponta ``LD_LIBRARY_PATH`` para o bundle do
    AppImage. Executáveis do sistema (como ``gsettings``) passariam a carregar
    bibliotecas antigas do bundle em vez das do sistema — em outra distro isso
    pode fazê-los falhar ou retornar valores errados. Restaura-se o valor
    original quando disponível.
    """

    env = os.environ.copy()
    original = env.pop("LD_LIBRARY_PATH_ORIG", None)
    if original:
        env["LD_LIBRARY_PATH"] = original
    else:
        env.pop("LD_LIBRARY_PATH", None)
    if getattr(sys, "frozen", False):
        env.pop("PYTHONHOME", None)
        env.pop("PYTHONPATH", None)
    return env


def _run_gsettings(schema: str, key: str) -> str | None:
    executable = shutil.which("gsettings")
    if executable is None:
        return None
    try:
        result = subprocess.run(
            [executable, "get", schema, key],
            capture_output=True,
            text=True,
            timeout=0.6,
            check=False,
            env=_system_tool_env(),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    value = result.stdout.strip().strip("'\"")
    return value or None


def _gtk_name_is_dark(name: str) -> bool:
    lowered = name.strip().strip("'\"").lower()
    return "dark" in lowered or "escuro" in lowered


def _gtk_settings_file_dark() -> bool | None:
    config_home = os.environ.get("XDG_CONFIG_HOME", "").strip()
    base = Path(config_home) if config_home else Path.home() / ".config"
    for relative in ("gtk-3.0/settings.ini", "gtk-4.0/settings.ini"):
        try:
            content = (base / relative).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        prefer: bool | None = None
        for raw in content.splitlines():
            line = raw.strip()
            if not line or line.startswith(("#", ";")) or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip().lower()
            value = value.strip().strip("'\"")
            if key == "gtk-application-prefer-dark-theme":
                prefer = value.lower() in {"1", "true", "yes", "on"}
            elif key == "gtk-theme-name" and _gtk_name_is_dark(value):
                prefer = True
        if prefer is not None:
            return prefer
    return None


def detect_system_dark() -> bool:
    """Detecta o tema escuro do sistema em ambientes Linux variados.

    Ordem: Qt (portal/plataforma) → gsettings → tema GTK → settings.ini → paleta.
    """

    scheme = _qt_color_scheme()
    if scheme == "dark":
        return True
    if scheme == "light":
        return False

    color_scheme = _run_gsettings("org.gnome.desktop.interface", "color-scheme")
    if color_scheme:
        lowered = color_scheme.lower()
        if "prefer-dark" in lowered:
            return True
        if "prefer-light" in lowered:
            return False

    gtk_theme = _run_gsettings("org.gnome.desktop.interface", "gtk-theme")
    if gtk_theme and _gtk_name_is_dark(gtk_theme):
        return True

    env_theme = os.environ.get("GTK_THEME", "")
    if env_theme and _gtk_name_is_dark(env_theme):
        return True

    file_preference = _gtk_settings_file_dark()
    if file_preference is not None:
        return file_preference
    return _qt_palette_is_dark()


def resolve_dark(mode: str) -> bool:
    if mode == "dark":
        return True
    if mode == "light":
        return False
    return detect_system_dark()


def detect_dark() -> bool:
    return resolve_dark(initial_theme_mode())


def _pick_family(candidates: tuple[str, ...], fallback: str) -> str:
    available = set(QFontDatabase.families())
    for family in candidates:
        if family in available:
            return family
    return fallback


def palette_for_mode(mode: str) -> Palette:
    return DARK if resolve_dark(mode) else LIGHT


def current_palette() -> Palette:
    return palette_for_mode(initial_theme_mode())


def _resolve_fonts() -> tuple[str, str]:
    ui_family = _pick_family(
        _UI_FONT_CANDIDATES, QGuiApplication.font().family() or "Sans Serif"
    )
    fixed = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()
    mono_family = _pick_family(_MONO_FONT_CANDIDATES, fixed or "monospace")
    return ui_family, mono_family


def build_stylesheet(
    colors: Palette, font_family: str = "Sans Serif", mono_family: str = "monospace"
) -> str:
    return _STYLESHEET.substitute(
        asdict(colors), font_family=font_family, mono_font_family=mono_family
    )


def _build_qt_palette(colors: Palette) -> QPalette:
    palette = QPalette()
    window = QColor(colors.window)
    surface = QColor(colors.surface)
    text = QColor(colors.text)
    muted = QColor(colors.muted)
    accent = QColor(colors.accent)
    on_accent = QColor(colors.on_accent)
    disabled_text = QColor(colors.disabled_text)
    roles = QPalette.ColorRole
    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
        palette.setColor(group, roles.Window, window)
        palette.setColor(group, roles.WindowText, text)
        palette.setColor(group, roles.Base, QColor(colors.input_bg))
        palette.setColor(group, roles.AlternateBase, QColor(colors.surface_alt))
        palette.setColor(group, roles.Text, text)
        palette.setColor(group, roles.Button, surface)
        palette.setColor(group, roles.ButtonText, text)
        palette.setColor(group, roles.ToolTipBase, surface)
        palette.setColor(group, roles.ToolTipText, text)
        palette.setColor(group, roles.PlaceholderText, muted)
        palette.setColor(group, roles.Highlight, accent)
        palette.setColor(group, roles.HighlightedText, on_accent)
        palette.setColor(group, roles.Link, accent)
    for role in (roles.WindowText, roles.Text, roles.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, disabled_text)
    return palette


def apply_app_theme(app: QApplication, mode: str | None = None) -> Palette:
    colors = palette_for_mode(mode) if mode is not None else current_palette()
    ui_family, mono_family = _resolve_fonts()
    font = QFont(app.font())
    font.setFamily(ui_family)
    app.setFont(font)
    app.setStyle("Fusion")
    app.setPalette(_build_qt_palette(colors))
    app.setStyleSheet(build_stylesheet(colors, ui_family, mono_family))
    return colors


def repolish(widget: QWidget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()
