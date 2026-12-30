"""Janela principal do TierLite."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable

from PySide6.QtCore import QEvent, QProcess, QProcessEnvironment, QSize, QTimer, Qt
from PySide6.QtGui import QAction, QCloseEvent, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME
from ..core import i18n
from ..core.askpass import AskpassHelper
from ..core.askpass_server import AskpassServer
from ..core.i18n import (
    LANGUAGE_NAMES,
    LANGUAGE_SHORT_CODES,
    LANGUAGES,
    LocalizedText,
    display_text,
    initial_language_mode,
    msg,
    resolve_language,
)
from ..core.preferences import (
    initial_theme_mode,
    next_theme_mode,
    save_language_mode,
    save_theme_mode,
)
from ..core.servers import (
    SavedServer,
    forget_server,
    load_servers,
    remember_server,
    save_servers,
    update_server_name,
)
from ..core.zerotier import (
    ErrorKind,
    InvalidNetworkId,
    MissingToolError,
    Network,
    NetworkParseError,
    ServiceState,
    Tools,
    discover_tools,
    interpret_action,
    interpret_failure,
    join_network_command,
    leave_network_command,
    list_networks_command,
    normalize_network_id,
    parse_networks,
    parse_service_status,
    service_status_command,
    start_service_command,
)
from ..paths import resource_path
from .askpass import AskpassDialog
from .theme import apply_app_theme, repolish, resolve_dark

ProcessCallback = Callable[[int, str, str], None]
StatusCallback = Callable[[ServiceState], None]
TextValue = str | LocalizedText

_SERVICE_PILL = {
    ServiceState.RUNNING: ("service.pill.running", "ok"),
    ServiceState.STARTING: ("service.pill.starting", "warn"),
    ServiceState.STOPPED: ("service.pill.stopped", "warn"),
    ServiceState.UNKNOWN: ("service.pill.unknown", "neutral"),
}

_THEME_LABEL_KEYS = {
    "system": "theme.mode.system",
    "light": "theme.mode.light",
    "dark": "theme.mode.dark",
}

_REMOVE_CONFIRM_MS = 4000


class MainWindow(QMainWindow):
    def __init__(self, *, tools: Tools | None = None) -> None:
        super().__init__()
        self._language_mode = initial_language_mode()
        self._language = resolve_language(self._language_mode)
        i18n.set_language(self._language)
        self._tools = tools or discover_tools()
        self._askpass = AskpassHelper(self._language)
        self._askpass_server = AskpassServer(self)
        self._askpass.set_socket_path(self._askpass_server.start())
        self._askpass_server.passwordRequested.connect(self._on_password_requested)
        self._askpass_dialog: AskpassDialog | None = None
        self._theme_mode = initial_theme_mode()
        self._theme_is_dark = resolve_dark(self._theme_mode)

        self._service_state = ServiceState.UNKNOWN
        self._networks: list[Network] = []
        self._networks_loaded = False
        self._loading_networks = False
        self._network_error: TextValue | None = None
        self._fatal_error: TextValue | None = None
        self._start_error: TextValue | None = None
        self._join_error: TextValue | None = None

        self._saved_servers: list[SavedServer] = load_servers()
        self._saved_connect_buttons: dict[str, QPushButton] = {}
        self._saved_remove_buttons: dict[str, QPushButton] = {}
        self._armed_remove_id: str | None = None
        self._remove_filter_installed = False

        self._initializing = True
        self._op_in_progress = False
        self._waiting_for_running = False
        self._joining = False
        self._joining_id: str | None = None
        self._join_from_input = False
        self._passive_refresh_enabled = False
        self._closing = False

        self._active_proc: QProcess | None = None
        self._status_proc: QProcess | None = None
        self._auto_proc: QProcess | None = None
        self._disconnect_buttons: list[QPushButton] = []
        self._message_serial = 0
        self._message_text: TextValue | None = None
        self._message_tone = "info"

        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(720, 580)
        self.resize(800, 680)
        icon_path = resource_path("icon.png")
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self._icon_path = icon_path

        self._remove_confirm_timer = QTimer(self)
        self._remove_confirm_timer.setSingleShot(True)
        self._remove_confirm_timer.setInterval(_REMOVE_CONFIRM_MS)
        self._remove_confirm_timer.timeout.connect(
            self._cancel_remove_confirmation
        )
        self._build_ui()
        self._refresh_service_ui()

        self._status_timer = QTimer(self)
        self._status_timer.setInterval(3000)
        self._status_timer.timeout.connect(self._poll_service)
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(5000)
        self._refresh_timer.timeout.connect(self._auto_refresh)
        self._theme_timer = QTimer(self)
        self._theme_timer.setInterval(5000)
        self._theme_timer.timeout.connect(self._check_system_theme)
        self._status_timer.start()
        self._refresh_timer.start()
        self._theme_timer.start()

        app = QApplication.instance()
        if app is not None:
            try:
                app.styleHints().colorSchemeChanged.connect(
                    self._on_color_scheme_changed
                )
            except AttributeError:
                pass
        QTimer.singleShot(0, self._initial_check)

    # ------------------------------------------------------------------ UI

    @staticmethod
    def _button(text: str, object_name: str, *, small: bool = False) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setAutoDefault(False)
        if small:
            button.setProperty("small", True)
        return button

    def _build_ui(self) -> None:
        central = QFrame()
        central.setObjectName("root")
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(24, 22, 24, 18)
        outer.setSpacing(14)

        # Cabeçalho
        header = QHBoxLayout()
        header.setSpacing(12)
        icon_label = QLabel()
        if self._icon_path.exists():
            icon_label.setPixmap(QIcon(str(self._icon_path)).pixmap(QSize(42, 42)))
            icon_label.setFixedSize(42, 42)
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title = QLabel(APP_NAME)
        title.setObjectName("appTitle")
        self.subtitle_label = QLabel("")
        self.subtitle_label.setObjectName("appSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(self.subtitle_label)
        self.service_pill = QLabel("")
        self.service_pill.setObjectName("servicePill")
        self.service_pill.setProperty("state", "neutral")
        self.service_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.service_pill.setMinimumWidth(150)

        self.language_button = QPushButton("")
        self.language_button.setObjectName("languageButton")
        self.language_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.language_button.setAutoDefault(False)
        self._language_menu = QMenu(self)
        self._language_auto_action = self._language_menu.addAction("")
        self._language_auto_action.setCheckable(True)
        self._language_auto_action.triggered.connect(
            lambda _checked=False: self._set_language_mode("system")
        )
        self._language_menu.addSeparator()
        self._language_actions: dict[str, QAction] = {}
        for language in LANGUAGES:
            action = self._language_menu.addAction(LANGUAGE_NAMES[language])
            action.setCheckable(True)
            action.triggered.connect(
                lambda _checked=False, value=language: self._set_language_mode(value)
            )
            self._language_actions[language] = action
        self.language_button.setMenu(self._language_menu)

        self.theme_button = QPushButton("")
        self.theme_button.setObjectName("themeButton")
        self.theme_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.theme_button.setAutoDefault(False)
        self.theme_button.clicked.connect(self._on_theme_button_clicked)
        self._retranslate_header()
        header.addWidget(icon_label)
        header.addLayout(title_box)
        header.addStretch(1)
        header.addWidget(self.language_button, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.theme_button, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self.service_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        outer.addLayout(header)

        # Aviso do serviço
        self.banner = QFrame()
        self.banner.setObjectName("banner")
        self.banner.setProperty("tone", "info")
        banner_layout = QHBoxLayout(self.banner)
        banner_layout.setContentsMargins(14, 10, 12, 10)
        banner_layout.setSpacing(12)
        self.banner_text = QLabel("")
        self.banner_text.setObjectName("bannerText")
        self.banner_text.setWordWrap(True)
        self.start_button = self._button(i18n.t("service.start"), "primaryButton")
        self.start_button.setMinimumWidth(140)
        self.start_button.clicked.connect(self._on_start_service)
        banner_layout.addWidget(self.banner_text, 1)
        banner_layout.addWidget(self.start_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.banner.hide()
        self.start_button.hide()
        outer.addWidget(self.banner)

        # Conectar a uma rede
        join_card = QFrame()
        join_card.setObjectName("card")
        join_layout = QVBoxLayout(join_card)
        join_layout.setContentsMargins(18, 16, 18, 16)
        join_layout.setSpacing(10)
        self.join_title_label = QLabel("")
        self.join_title_label.setObjectName("sectionTitle")
        self.join_hint_label = QLabel("")
        self.join_hint_label.setObjectName("mutedText")
        self.join_hint_label.setWordWrap(True)
        join_row = QHBoxLayout()
        join_row.setSpacing(10)
        self.network_input = QLineEdit()
        self.network_input.setObjectName("networkInput")
        self.network_input.setMaxLength(24)
        self.network_input.returnPressed.connect(self._on_join_clicked)
        self.network_input.textChanged.connect(self._on_input_changed)
        self.connect_button = self._button(i18n.t("join.button"), "primaryButton")
        self.connect_button.setMinimumWidth(120)
        self.connect_button.clicked.connect(self._on_join_clicked)
        join_row.addWidget(self.network_input, 1)
        join_row.addWidget(self.connect_button)
        self.join_error = QLabel("")
        self.join_error.setObjectName("fieldError")
        self.join_error.setWordWrap(True)
        self.join_error.hide()
        join_layout.addWidget(self.join_title_label)
        join_layout.addWidget(self.join_hint_label)
        join_layout.addLayout(join_row)
        join_layout.addWidget(self.join_error)
        outer.addWidget(join_card)

        # Redes conectadas
        networks_card = QFrame()
        networks_card.setObjectName("card")
        net_layout = QVBoxLayout(networks_card)
        net_layout.setContentsMargins(18, 16, 18, 16)
        net_layout.setSpacing(10)
        net_header = QHBoxLayout()
        net_header.setSpacing(12)
        net_titles = QVBoxLayout()
        net_titles.setSpacing(2)
        self.networks_title_label = QLabel("")
        self.networks_title_label.setObjectName("sectionTitle")
        self.networks_hint_label = QLabel("")
        self.networks_hint_label.setObjectName("mutedText")
        net_titles.addWidget(self.networks_title_label)
        net_titles.addWidget(self.networks_hint_label)
        self.refresh_button = self._button(
            i18n.t("networks.refresh"), "secondaryButton", small=True
        )
        self.refresh_button.clicked.connect(self._on_refresh_clicked)
        net_header.addLayout(net_titles)
        net_header.addStretch(1)
        net_header.addWidget(self.refresh_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self.network_scroll = QScrollArea()
        self.network_scroll.setObjectName("networksScroll")
        self.network_scroll.setWidgetResizable(True)
        self.network_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.network_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.network_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.network_scroll.setMinimumHeight(190)
        self.network_container = QWidget()
        self.network_container.setObjectName("networksContainer")
        self._network_layout = QVBoxLayout(self.network_container)
        self._network_layout.setContentsMargins(0, 0, 4, 0)
        self._network_layout.setSpacing(8)
        self._network_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.network_scroll.setWidget(self.network_container)
        net_layout.addLayout(net_header)
        net_layout.addWidget(self.network_scroll, 1)
        outer.addWidget(networks_card, 1)

        # Mensagens rápidas
        self.message_label = QLabel("")
        self.message_label.setObjectName("messageLabel")
        self.message_label.setProperty("tone", "info")
        self.message_label.setWordWrap(True)
        self.message_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.message_label.hide()
        outer.addWidget(self.message_label)
        self._retranslate_ui()

    # -------------------------------------------------------------- tema

    def _update_theme_button(self) -> None:
        key = _THEME_LABEL_KEYS.get(self._theme_mode, "theme.mode.system")
        label = i18n.t(key)
        self.theme_button.setText(i18n.t("theme.button", label=label))
        self.theme_button.setToolTip(i18n.t("theme.tooltip"))
        self.theme_button.setAccessibleName(i18n.t("theme.accessible", label=label))

    def _on_theme_button_clicked(self) -> None:
        self._theme_mode = next_theme_mode(self._theme_mode)
        save_theme_mode(self._theme_mode)
        self._update_theme_button()
        self._sync_theme(force=True)

    def _on_color_scheme_changed(self, *_args) -> None:
        if not self._closing and self._theme_mode == "system":
            self._sync_theme()

    def _check_system_theme(self) -> None:
        if self._closing or self._theme_mode != "system":
            return
        self._sync_theme()

    def _sync_theme(self, *, force: bool = False) -> None:
        dark = resolve_dark(self._theme_mode)
        if not force and dark == self._theme_is_dark:
            return
        self._theme_is_dark = dark
        app = QApplication.instance()
        if app is None:
            return
        apply_app_theme(app, self._theme_mode)
        for widget in (
            self.service_pill,
            self.banner,
            self.message_label,
            self.theme_button,
            self.language_button,
        ):
            repolish(widget)
        self._refresh_service_ui()

    # ------------------------------------------------------------ idioma

    def _update_language_button(self) -> None:
        code = LANGUAGE_SHORT_CODES.get(self._language, "EN")
        self.language_button.setText(f"{code} ▾")
        name = LANGUAGE_NAMES.get(self._language, "English")
        self.language_button.setToolTip(i18n.t("language.tooltip"))
        self.language_button.setAccessibleName(
            i18n.t("language.accessible", name=name)
        )
        self._language_auto_action.setText(i18n.t("language.system"))
        self._language_auto_action.setChecked(self._language_mode == "system")
        for language, action in self._language_actions.items():
            action.setChecked(language == self._language_mode)

    def _set_language_mode(self, mode: str) -> None:
        parsed = i18n.parse_language_mode(mode)
        if parsed is None:
            return
        self._language_mode = parsed
        save_language_mode(parsed)
        self._apply_language()

    def _apply_language(self) -> None:
        language = resolve_language(self._language_mode)
        self._language = language
        i18n.set_language(language)
        self._askpass.set_language(language)
        self._retranslate_ui()

    def _retranslate_header(self) -> None:
        self.subtitle_label.setText(i18n.t("app.subtitle"))
        self._update_language_button()
        self._update_theme_button()

    def _retranslate_ui(self) -> None:
        if self._closing:
            return
        self._retranslate_header()
        self.join_title_label.setText(i18n.t("join.title"))
        self.join_hint_label.setText(i18n.t("join.hint"))
        self.network_input.setPlaceholderText(i18n.t("join.placeholder"))
        self.network_input.setAccessibleName(i18n.t("join.input_accessible"))
        self.networks_title_label.setText(i18n.t("networks.title"))
        self.networks_hint_label.setText(i18n.t("networks.hint"))
        if self._join_error is not None:
            self.join_error.setText(display_text(self._join_error))
        if self._message_text is not None:
            self.message_label.setText(display_text(self._message_text))
        dialog = self._askpass_dialog
        if dialog is not None:
            try:
                dialog.retranslate()
            except RuntimeError:
                pass
        self._refresh_service_ui()

    # --------------------------------------------------------- processos

    def _base_env(self) -> dict[str, str]:
        env = os.environ.copy()
        if getattr(sys, "frozen", False):
            # Evita que binários do sistema carreguem bibliotecas do AppImage.
            for key in ("LD_LIBRARY_PATH", "PYTHONHOME", "PYTHONPATH"):
                env.pop(key, None)
        # Mantém mensagens de erro das ferramentas externas (sudo, systemctl)
        # em um idioma previsível para classificar falhas; a interface é
        # traduzida separadamente pelo próprio aplicativo.
        env["LC_ALL"] = "C"
        env.pop("LANGUAGE", None)
        return env

    def _spawn(
        self, argv: list[str], env: dict[str, str], on_finish: ProcessCallback
    ) -> QProcess:
        proc = QProcess(self)
        qenv = QProcessEnvironment()
        for key, value in env.items():
            qenv.insert(key, str(value))
        proc.setProcessEnvironment(qenv)
        proc.setProgram(argv[0])
        proc.setArguments(argv[1:])

        finished = False

        def finish(code: int, exit_status: QProcess.ExitStatus) -> None:
            nonlocal finished
            if finished:
                return
            finished = True
            if self._closing:
                return
            try:
                stdout = bytes(proc.readAllStandardOutput()).decode("utf-8", "replace")
                stderr = bytes(proc.readAllStandardError()).decode("utf-8", "replace")
            except RuntimeError:
                return
            if exit_status != QProcess.ExitStatus.NormalExit and not stderr:
                stderr = i18n.t("error.process_terminated")
            proc.deleteLater()
            on_finish(code, stdout, stderr)

        def on_error(error: QProcess.ProcessError) -> None:
            nonlocal finished
            if error == QProcess.ProcessError.FailedToStart and not finished:
                finished = True
                message = i18n.t(
                    "error.launch_failed",
                    command=argv[0],
                    detail=proc.errorString(),
                )
                proc.deleteLater()
                on_finish(127, "", message)

        proc.finished.connect(finish)
        proc.errorOccurred.connect(on_error)
        proc.start()
        return proc

    def _run_main(
        self, argv: list[str], callback: ProcessCallback, *, interactive: bool
    ) -> None:
        if self._active_proc is not None:
            return
        env = self._base_env()
        if interactive:
            env = self._askpass.environment(env)
        self._op_in_progress = True
        self._update_controls()

        def done(code: int, stdout: str, stderr: str) -> None:
            self._active_proc = None
            self._op_in_progress = False
            callback(code, stdout, stderr)
            if not self._closing:
                self._update_controls()

        self._active_proc = self._spawn(argv, env, done)

    def _run_status(self, callback: StatusCallback) -> None:
        if self._closing:
            return
        command = service_status_command(self._tools)
        if command is None:
            callback(ServiceState.UNKNOWN)
            return
        if self._status_proc is not None:
            QTimer.singleShot(120, lambda: self._run_status(callback))
            return
        argv, kind = command

        def done(code: int, stdout: str, stderr: str) -> None:
            self._status_proc = None
            callback(parse_service_status(kind, code, stdout))

        self._status_proc = self._spawn(argv, self._base_env(), done)

    # ------------------------------------------------------------ serviço

    def _initial_check(self) -> None:
        if self._closing:
            return
        fatal: LocalizedText | None = None
        if not self._tools.zerotier_cli:
            fatal = msg("error.zerotier_not_installed")
        elif self._tools.systemctl is None and self._tools.pgrep is None:
            fatal = msg("error.no_service_tools")
        if fatal is not None:
            self._initializing = False
            self._fatal_error = fatal
            self._service_state = ServiceState.UNKNOWN
            self._status_timer.stop()
            self._refresh_timer.stop()
            self._refresh_service_ui()
            return
        self._query_service(initial=True)

    def _query_service(self, *, initial: bool = False) -> None:
        self._run_status(lambda state: self._handle_service_probe(state, initial=initial))

    def _poll_service(self) -> None:
        if self._closing or self._initializing or self._fatal_error is not None:
            return
        if self._op_in_progress or self._waiting_for_running:
            return
        if self._status_proc is not None or self._active_proc is not None:
            return
        self._query_service()

    def _handle_service_probe(
        self, state: ServiceState, *, initial: bool = False
    ) -> None:
        if self._closing:
            return
        if initial:
            self._initializing = False
            if state is ServiceState.RUNNING:
                self._set_state(ServiceState.RUNNING, clear_start_error=True)
                self._refresh_service_ui()
                self._refresh_networks(interactive=True)
            else:
                self._set_state(state, clear_start_error=True)
                self._refresh_service_ui()
            return

        if state is ServiceState.UNKNOWN or state is self._service_state:
            return

        if state is ServiceState.RUNNING:
            self._set_state(ServiceState.RUNNING, clear_start_error=True)
            self._refresh_service_ui()
            if self._networks_loaded and self._passive_refresh_enabled:
                QTimer.singleShot(0, self._auto_refresh)
            elif not self._networks_loaded:
                self._set_message(
                    msg("message.service_running_click_refresh"),
                    "info",
                    0,
                )
        elif state is ServiceState.STOPPED:
            self._passive_refresh_enabled = False
            self._loading_networks = False
            self._set_state(ServiceState.STOPPED, clear_start_error=True)
            self._refresh_service_ui()
            self._set_message("", "info", 0)
        elif state is ServiceState.STARTING:
            self._set_state(ServiceState.STARTING, clear_start_error=True)
            self._refresh_service_ui()

    def _set_state(
        self, state: ServiceState, *, clear_start_error: bool = False
    ) -> None:
        self._service_state = state
        if state is not ServiceState.RUNNING:
            self._passive_refresh_enabled = False
        if clear_start_error:
            self._start_error = None

    def _banner_content(self) -> tuple[str, str, bool]:
        """Retorna (tom, texto, mostrar botão de iniciar)."""

        if self._fatal_error:
            return "error", display_text(self._fatal_error), False
        state = self._service_state
        if state is ServiceState.STOPPED:
            if self._start_error:
                return (
                    "error",
                    i18n.t(
                        "banner.start_failed",
                        error=display_text(self._start_error),
                    ),
                    True,
                )
            return "warn", i18n.t("banner.service_stopped"), True
        if state is ServiceState.STARTING:
            return "info", i18n.t("banner.starting"), False
        if state is ServiceState.UNKNOWN:
            if self._initializing:
                return "info", i18n.t("banner.checking"), False
            if self._start_error:
                return (
                    "error",
                    i18n.t(
                        "banner.start_failed",
                        error=display_text(self._start_error),
                    ),
                    True,
                )
            return "warn", i18n.t("banner.unknown"), True
        return "info", "", False

    def _refresh_service_ui(self) -> None:
        if self._closing:
            return
        if self._fatal_error:
            pill_text, pill_state = i18n.t("service.pill.unavailable"), "error"
        else:
            key, pill_state = _SERVICE_PILL.get(
                self._service_state,
                ("service.pill.unknown", "neutral"),
            )
            pill_text = i18n.t(key)
        self.service_pill.setText(pill_text)
        if self.service_pill.property("state") != pill_state:
            self.service_pill.setProperty("state", pill_state)
            repolish(self.service_pill)

        tone, text, show_start = self._banner_content()
        if not text:
            self.banner.hide()
        else:
            self.banner_text.setText(text)
            if self.banner.property("tone") != tone:
                self.banner.setProperty("tone", tone)
                repolish(self.banner)
            self.banner.show()
        self.start_button.setVisible(bool(text) and show_start)
        self._render_networks()
        self._update_controls()

    # ------------------------------------------------------------ listas

    def _render_networks(self) -> None:
        self._cancel_remove_confirmation(update_ui=False)
        self._disconnect_buttons = []
        self._saved_connect_buttons = {}
        self._saved_remove_buttons = {}
        self._clear_layout(self._network_layout)

        if self._fatal_error:
            self._add_placeholder(
                i18n.t("placeholder.fatal.title"),
                display_text(self._fatal_error),
            )
        elif self._service_state is ServiceState.STOPPED:
            self._add_placeholder(
                i18n.t("placeholder.stopped.title"),
                i18n.t("placeholder.stopped.detail"),
            )
        elif self._service_state is ServiceState.STARTING:
            self._add_placeholder(
                i18n.t("placeholder.starting.title"),
                i18n.t("placeholder.starting.detail"),
            )
        elif self._service_state is ServiceState.UNKNOWN:
            if self._initializing:
                self._add_placeholder(
                    i18n.t("placeholder.checking.title"),
                    i18n.t("placeholder.checking.detail"),
                )
            else:
                self._add_placeholder(
                    i18n.t("placeholder.unknown.title"),
                    i18n.t("placeholder.unknown.detail"),
                )
        elif self._loading_networks and not self._networks_loaded:
            self._add_placeholder(
                i18n.t("placeholder.loading.title"),
                i18n.t("placeholder.loading.detail"),
            )
        elif self._network_error:
            self._add_placeholder(
                i18n.t("placeholder.error.title"),
                display_text(self._network_error),
                action_text=i18n.t("action.retry"),
                action=lambda: self._refresh_networks(interactive=True),
            )
        elif not self._networks_loaded:
            self._add_placeholder(
                i18n.t("placeholder.not_loaded.title"),
                i18n.t("placeholder.not_loaded.detail"),
            )
        elif not self._networks:
            self._add_placeholder(
                i18n.t("placeholder.empty.title"),
                i18n.t("placeholder.empty.detail"),
            )
        else:
            for network in self._networks:
                self._network_layout.addWidget(self._build_network_row(network))
        self._append_saved_servers_section()
        self._network_layout.addStretch(1)
        self._update_controls()

    def _append_saved_servers_section(self) -> None:
        if not self._saved_servers:
            return
        self._network_layout.addSpacing(4)
        divider = QFrame()
        divider.setObjectName("savedDivider")
        divider.setFixedHeight(1)
        self._network_layout.addWidget(divider)
        title = QLabel(i18n.t("saved.title"))
        title.setObjectName("savedTitle")
        self._network_layout.addWidget(title)
        connected = (
            {network.id: network for network in self._networks}
            if self._service_state is ServiceState.RUNNING
            else {}
        )
        for server in self._saved_servers:
            self._network_layout.addWidget(
                self._build_saved_server_row(server, connected.get(server.id))
            )

    def _build_saved_server_row(
        self, server: SavedServer, connected_network: Network | None
    ) -> QFrame:
        row = QFrame()
        row.setObjectName("savedServerRow")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(12, 9, 10, 9)
        layout.setSpacing(8)

        left = QVBoxLayout()
        left.setSpacing(1)
        name_label = QLabel(server.name.strip() or i18n.t("saved.unnamed"))
        name_label.setObjectName("savedServerName")
        name_label.setWordWrap(True)
        name_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        id_label = QLabel(server.id)
        id_label.setObjectName("networkId")
        id_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        left.addWidget(name_label)
        left.addWidget(id_label)
        layout.addLayout(left, 1)

        if connected_network is not None:
            badge = QLabel(f"● {i18n.t('network.status.ok')}")
            badge.setObjectName("savedStatusBadge")
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            connect_button = self._button(
                i18n.t("join.button"), "secondaryButton", small=True
            )
            connect_button.clicked.connect(
                lambda _checked=False, sid=server.id: self._on_saved_connect_clicked(
                    sid
                )
            )
            self._saved_connect_buttons[server.id] = connect_button
            layout.addWidget(connect_button, 0, Qt.AlignmentFlag.AlignVCenter)

        remove_button = self._button(
            i18n.t("saved.remove"), "savedRemoveButton"
        )
        remove_button.clicked.connect(
            lambda _checked=False, sid=server.id: self._on_saved_remove_clicked(sid)
        )
        self._saved_remove_buttons[server.id] = remove_button
        self._apply_saved_remove_button_state(remove_button, armed=False)
        layout.addWidget(remove_button, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    def _build_network_row(self, network: Network) -> QFrame:
        row = QFrame()
        row.setObjectName("networkRow")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(14, 12, 12, 12)
        layout.setSpacing(12)

        left = QVBoxLayout()
        left.setSpacing(2)
        name_label = QLabel(network.display_name)
        name_label.setObjectName("networkName")
        name_label.setWordWrap(True)
        name_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        id_label = QLabel(network.id)
        id_label.setObjectName("networkId")
        id_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        meta_parts: list[str] = []
        if network.type_label and network.type_label != "—":
            meta_parts.append(network.type_label)
        if network.assigned_addresses:
            meta_parts.append(", ".join(network.assigned_addresses))
        else:
            meta_parts.append(i18n.t("network.no_ip"))
        meta_label = QLabel(" · ".join(meta_parts))
        meta_label.setObjectName("networkMeta")
        meta_label.setWordWrap(True)
        meta_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        left.addWidget(name_label)
        left.addWidget(id_label)
        left.addWidget(meta_label)

        badge = QLabel(f"● {network.status_label}")
        badge.setObjectName("statusBadge")
        badge.setProperty("tone", network.status_tone)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        disconnect_button = self._button(i18n.t("action.disconnect"), "dangerButton")
        disconnect_button.clicked.connect(
            lambda _checked=False, net=network: self._on_leave_clicked(net)
        )
        self._disconnect_buttons.append(disconnect_button)

        layout.addLayout(left, 1)
        layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(disconnect_button, 0, Qt.AlignmentFlag.AlignVCenter)
        return row

    def _add_placeholder(
        self,
        title: str,
        detail: str,
        *,
        action_text: str | None = None,
        action: Callable[[], None] | None = None,
    ) -> None:
        frame = QFrame()
        frame.setObjectName("placeholder")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(24, 26, 24, 26)
        layout.setSpacing(6)
        title_label = QLabel(title)
        title_label.setObjectName("placeholderTitle")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_label.setWordWrap(True)
        detail_label = QLabel(detail)
        detail_label.setObjectName("placeholderText")
        detail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        detail_label.setWordWrap(True)
        layout.addWidget(title_label)
        layout.addWidget(detail_label)
        if action_text and action is not None:
            button = self._button(action_text, "secondaryButton", small=True)
            button.clicked.connect(lambda _checked=False, fn=action: fn())
            layout.addSpacing(6)
            layout.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
        self._network_layout.addWidget(frame)

    @staticmethod
    def _clear_layout(layout: QVBoxLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
            else:
                child = item.layout()
                if child is not None:
                    MainWindow._clear_layout(child)

    def _update_controls(self) -> None:
        if self._closing:
            return
        busy = self._initializing or self._op_in_progress or self._waiting_for_running
        has_fatal = self._fatal_error is not None
        can_use = (
            self._service_state is ServiceState.RUNNING and not busy and not has_fatal
        )
        self.network_input.setEnabled(can_use)
        self.connect_button.setEnabled(can_use)
        self.refresh_button.setEnabled(can_use)
        self.connect_button.setText(
            i18n.t("join.connecting")
            if (self._joining and self._op_in_progress)
            else i18n.t("join.button")
        )
        self.refresh_button.setText(
            i18n.t("networks.refreshing")
            if (self._loading_networks and self._op_in_progress)
            else i18n.t("networks.refresh")
        )
        for button in self._disconnect_buttons:
            button.setEnabled(can_use)
        connected_ids = {network.id for network in self._networks}
        for network_id, button in self._saved_connect_buttons.items():
            button.setEnabled(can_use and network_id not in connected_ids)
            button.setText(
                i18n.t("join.connecting")
                if (
                    self._joining
                    and self._op_in_progress
                    and self._joining_id == network_id
                )
                else i18n.t("join.button")
            )
        self.start_button.setEnabled(
            self._service_state in {ServiceState.STOPPED, ServiceState.UNKNOWN}
            and not busy
            and not has_fatal
        )
        self.start_button.setText(
            i18n.t("action.retry") if self._start_error else i18n.t("service.start")
        )

    # ------------------------------------------------------------- ações

    def _on_input_changed(self, _text: str = "") -> None:
        if self.join_error.isVisible():
            self._hide_join_error()

    def _show_join_error(self, message: TextValue) -> None:
        self._join_error = message
        self.join_error.setText(display_text(message))
        self.join_error.show()

    def _hide_join_error(self) -> None:
        self._join_error = None
        self.join_error.hide()
        self.join_error.setText("")

    def _on_start_service(self) -> None:
        if self._op_in_progress or self._initializing or self._waiting_for_running:
            return
        if self._fatal_error or self._service_state not in {
            ServiceState.STOPPED,
            ServiceState.UNKNOWN,
        }:
            return
        try:
            argv = start_service_command(self._tools, interactive=True)
        except MissingToolError as exc:
            self._start_error = exc.localized
            self._refresh_service_ui()
            return
        self._start_error = None
        self._set_state(ServiceState.STARTING, clear_start_error=True)
        self._refresh_service_ui()
        self._run_main(argv, self._on_start_finished, interactive=True)

    def _on_start_finished(self, code: int, stdout: str, stderr: str) -> None:
        outcome = interpret_action("start", code, stdout, stderr)
        if not outcome.ok:
            if outcome.error_kind is ErrorKind.AUTH:
                message = msg("error.auth_not_completed")
            else:
                message = outcome.message
            self._set_state(ServiceState.STOPPED)
            self._start_error = message
            self._refresh_service_ui()
            return
        self._passive_refresh_enabled = True
        self._set_message(msg("message.service_started"), "info", 0)
        self._waiting_for_running = True
        self._wait_for_service(attempts_left=25)

    def _wait_for_service(self, *, attempts_left: int) -> None:
        if self._closing or not self._waiting_for_running:
            return
        if attempts_left <= 0:
            self._waiting_for_running = False
            self._set_state(ServiceState.STOPPED)
            self._start_error = msg("error.service_start_timeout")
            self._set_message("", "info", 0)
            self._refresh_service_ui()
            return

        def on_state(state: ServiceState) -> None:
            if self._closing or not self._waiting_for_running:
                return
            if state is ServiceState.RUNNING:
                self._waiting_for_running = False
                self._set_state(ServiceState.RUNNING, clear_start_error=True)
                self._passive_refresh_enabled = True
                self._set_message("", "info", 0)
                self._refresh_service_ui()
                self._refresh_networks(interactive=True)
                return
            QTimer.singleShot(
                400,
                lambda: self._wait_for_service(attempts_left=attempts_left - 1),
            )

        self._run_status(on_state)

    def _refresh_networks(
        self,
        *,
        interactive: bool,
        on_success: Callable[[], None] | None = None,
    ) -> None:
        if self._closing or self._op_in_progress or self._fatal_error:
            return
        if self._service_state is not ServiceState.RUNNING:
            return
        try:
            argv = list_networks_command(self._tools, interactive=interactive)
        except MissingToolError as exc:
            self._set_network_failure(exc.localized)
            return
        self._loading_networks = True
        if not self._networks_loaded:
            self._network_error = None
            self._refresh_service_ui()
        else:
            self._update_controls()
        self._run_main(
            argv,
            lambda code, stdout, stderr: self._on_networks_result(
                code, stdout, stderr, on_success=on_success
            ),
            interactive=interactive,
        )

    def _on_networks_result(
        self,
        code: int,
        stdout: str,
        stderr: str,
        *,
        on_success: Callable[[], None] | None = None,
    ) -> None:
        self._loading_networks = False
        if code != 0:
            outcome = interpret_failure(code, stdout, stderr)
            if outcome.error_kind is ErrorKind.AUTH:
                self._passive_refresh_enabled = False
                message = msg("error.auth_refresh")
            elif outcome.error_kind is ErrorKind.SERVICE:
                message = msg("error.service_not_running")
                self._query_service()
            else:
                message = outcome.message
            self._set_network_failure(message)
            return
        try:
            networks = parse_networks(stdout)
        except NetworkParseError as exc:
            self._set_network_failure(exc.localized)
            return
        self._networks = networks
        self._networks_loaded = True
        self._network_error = None
        self._passive_refresh_enabled = True
        self._sync_saved_server_names(networks)
        if on_success is not None:
            on_success()
        self._refresh_service_ui()

    def _set_network_failure(self, message: TextValue) -> None:
        self._loading_networks = False
        if self._networks_loaded:
            self._set_message(message, "error", 0)
        else:
            self._network_error = message
            self._refresh_service_ui()
        self._update_controls()

    def _auto_refresh(self) -> None:
        if self._closing or self._initializing or self._fatal_error:
            return
        if self._service_state is not ServiceState.RUNNING:
            return
        if not self._passive_refresh_enabled or not self._networks_loaded:
            return
        if self._op_in_progress or self._waiting_for_running or self._loading_networks:
            return
        if self._active_proc is not None or self._auto_proc is not None:
            return
        if self._status_proc is not None:
            return
        try:
            argv = list_networks_command(self._tools, interactive=False)
        except MissingToolError:
            return
        previous = self._networks

        def done(code: int, stdout: str, stderr: str) -> None:
            self._auto_proc = None
            if self._closing:
                return
            if code != 0:
                outcome = interpret_failure(code, stdout, stderr)
                if outcome.error_kind is ErrorKind.AUTH:
                    self._passive_refresh_enabled = False
                    if self._service_state is ServiceState.RUNNING:
                        self._set_message(
                            msg("message.admin_session_expired"),
                            "info",
                            0,
                        )
                elif outcome.error_kind is ErrorKind.SERVICE:
                    self._query_service()
                return
            try:
                networks = parse_networks(stdout)
            except NetworkParseError:
                return
            if self._closing or self._op_in_progress:
                return
            if self._service_state is not ServiceState.RUNNING:
                return
            saved_changed = self._sync_saved_server_names(networks)
            if (
                networks != previous
                or self._network_error is not None
                or saved_changed
            ):
                self._networks = networks
                self._networks_loaded = True
                self._network_error = None
                self._refresh_service_ui()

        self._auto_proc = self._spawn(argv, self._base_env(), done)

    def _on_refresh_clicked(self) -> None:
        if self._op_in_progress or self._service_state is not ServiceState.RUNNING:
            return
        self._refresh_networks(
            interactive=True,
            on_success=lambda: self._set_message(
                msg("message.networks_refreshed"), "success", 4000
            ),
        )

    def _on_join_clicked(self) -> None:
        if self._op_in_progress or self._joining:
            return
        if self._service_state is not ServiceState.RUNNING or self._fatal_error:
            return
        try:
            network_id = normalize_network_id(self.network_input.text())
        except InvalidNetworkId as exc:
            self._show_join_error(exc.localized)
            self.network_input.setFocus()
            return
        self._start_join(network_id, from_input=True)

    def _on_saved_connect_clicked(self, network_id: str) -> None:
        if self._op_in_progress or self._joining:
            return
        if self._service_state is not ServiceState.RUNNING or self._fatal_error:
            return
        self._cancel_remove_confirmation()
        self._start_join(network_id, from_input=False)

    def _start_join(self, network_id: str, *, from_input: bool) -> None:
        if any(network.id == network_id for network in self._networks):
            self._show_join_error(msg("error.network_already_listed"))
            return
        try:
            argv = join_network_command(self._tools, network_id, interactive=True)
        except MissingToolError as exc:
            self._show_join_error(exc.localized)
            return
        self._hide_join_error()
        self._joining = True
        self._joining_id = network_id
        self._join_from_input = from_input
        self._run_main(argv, self._on_join_finished, interactive=True)

    def _on_join_finished(self, code: int, stdout: str, stderr: str) -> None:
        network_id = self._joining_id or ""
        from_input = self._join_from_input
        self._joining = False
        self._joining_id = None
        self._join_from_input = False
        outcome = interpret_action("join", code, stdout, stderr)
        if not outcome.ok:
            if outcome.error_kind is ErrorKind.AUTH:
                self._passive_refresh_enabled = False
                message = msg("error.auth_not_completed")
            elif outcome.error_kind is ErrorKind.SERVICE:
                message = msg("error.service_not_running")
                self._query_service()
            else:
                message = outcome.message
            self._show_join_error(message)
            return
        self._passive_refresh_enabled = True
        self._hide_join_error()
        if network_id and from_input:
            self.network_input.clear()
        if network_id:
            self._saved_servers = remember_server(
                self._saved_servers, network_id
            )
            save_servers(self._saved_servers)
        self._set_message(
            msg("message.join_requested"),
            "success",
            8000,
        )
        self._refresh_service_ui()
        self._refresh_networks(interactive=True)

    def _sync_saved_server_names(self, networks: list[Network]) -> bool:
        updated = self._saved_servers
        changed_any = False
        for network in networks:
            updated, changed = update_server_name(updated, network.id, network.name)
            changed_any = changed_any or changed
        if changed_any:
            self._saved_servers = updated
            save_servers(self._saved_servers)
        return changed_any

    def _apply_saved_remove_button_state(
        self, button: QPushButton, *, armed: bool
    ) -> None:
        button.setText(i18n.t("saved.remove_confirm" if armed else "saved.remove"))
        button.setToolTip(
            i18n.t(
                "saved.remove_confirm_tooltip"
                if armed
                else "saved.remove_tooltip"
            )
        )
        if button.property("armed") != armed:
            button.setProperty("armed", armed)
            repolish(button)

    def _install_remove_outside_filter(self) -> None:
        if self._remove_filter_installed:
            return
        app = QApplication.instance()
        if app is None:
            return
        app.installEventFilter(self)
        self._remove_filter_installed = True

    def _uninstall_remove_outside_filter(self) -> None:
        if not self._remove_filter_installed:
            return
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        self._remove_filter_installed = False

    def _cancel_remove_confirmation(self, *, update_ui: bool = True) -> None:
        armed_id = self._armed_remove_id
        self._armed_remove_id = None
        self._remove_confirm_timer.stop()
        self._uninstall_remove_outside_filter()
        if armed_id is None or not update_ui:
            return
        button = self._saved_remove_buttons.get(armed_id)
        if button is None:
            return
        try:
            self._apply_saved_remove_button_state(button, armed=False)
        except RuntimeError:
            pass

    def _on_saved_remove_clicked(self, network_id: str) -> None:
        if self._closing:
            return
        if self._armed_remove_id == network_id:
            self._cancel_remove_confirmation(update_ui=False)
            updated = forget_server(self._saved_servers, network_id)
            if len(updated) == len(self._saved_servers):
                return
            self._saved_servers = updated
            save_servers(self._saved_servers)
            self._refresh_service_ui()
            return
        self._cancel_remove_confirmation(update_ui=True)
        button = self._saved_remove_buttons.get(network_id)
        if button is None:
            return
        self._armed_remove_id = network_id
        self._remove_confirm_timer.start()
        self._install_remove_outside_filter()
        self._apply_saved_remove_button_state(button, armed=True)

    def eventFilter(self, watched, event) -> bool:
        if self._armed_remove_id is not None:
            event_type = event.type()
            if event_type == QEvent.Type.MouseButtonPress:
                armed_id = self._armed_remove_id
                button = self._saved_remove_buttons.get(armed_id)
                inside_widget = False
                if button is not None and isinstance(watched, QWidget):
                    try:
                        inside_widget = watched is button or button.isAncestorOf(
                            watched
                        )
                    except RuntimeError:
                        inside_widget = False
                if not inside_widget:
                    # Em cliques reais o evento chega primeiro à QWindow, antes
                    # de ser entregue ao botão. Verifica depois se o botão
                    # armado ficou pressionado para não cancelar o 2º clique.
                    QTimer.singleShot(
                        0,
                        lambda sid=armed_id: self._cancel_remove_after_press(sid),
                    )
            elif (
                event_type == QEvent.Type.KeyPress
                and event.key() == Qt.Key.Key_Escape
            ):
                self._cancel_remove_confirmation()
                return True
        return super().eventFilter(watched, event)

    def _cancel_remove_after_press(self, armed_id: str) -> None:
        if self._closing or self._armed_remove_id != armed_id:
            return
        button = self._saved_remove_buttons.get(armed_id)
        if button is not None:
            try:
                if button.isDown():
                    return
            except RuntimeError:
                pass
        self._cancel_remove_confirmation()

    def _on_leave_clicked(self, network: Network) -> None:
        if self._op_in_progress or self._service_state is not ServiceState.RUNNING:
            return
        box = QMessageBox(self)
        box.setWindowTitle(i18n.t("disconnect.title"))
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(i18n.t("disconnect.text", name=network.display_name))
        box.setInformativeText(
            i18n.t("disconnect.informative", id=network.id)
        )
        disconnect_button = box.addButton(
            i18n.t("action.disconnect"), QMessageBox.ButtonRole.DestructiveRole
        )
        cancel_button = box.addButton(
            i18n.t("action.cancel"), QMessageBox.ButtonRole.RejectRole
        )
        box.setDefaultButton(cancel_button)
        box.setEscapeButton(cancel_button)
        box.exec()
        if box.clickedButton() is not disconnect_button:
            return
        if self._op_in_progress or self._service_state is not ServiceState.RUNNING:
            return
        try:
            argv = leave_network_command(self._tools, network.id, interactive=True)
        except MissingToolError as exc:
            self._set_message(exc.localized, "error", 0)
            return
        self._run_main(argv, self._on_leave_finished, interactive=True)

    def _on_leave_finished(self, code: int, stdout: str, stderr: str) -> None:
        outcome = interpret_action("leave", code, stdout, stderr)
        if not outcome.ok:
            if outcome.error_kind is ErrorKind.AUTH:
                self._passive_refresh_enabled = False
                message = msg("error.auth_not_completed")
            elif outcome.error_kind is ErrorKind.SERVICE:
                message = msg("error.service_not_running")
                self._query_service()
            else:
                message = outcome.message
            self._set_message(message, "error", 0)
            return
        self._passive_refresh_enabled = True
        self._set_message(msg("action_result.leave"), "success", 5000)
        self._refresh_networks(interactive=True)

    # ---------------------------------------------------------- mensagens

    def _set_message(
        self, text: TextValue | None, tone: str = "info", timeout_ms: int = 0
    ) -> None:
        self._message_serial += 1
        serial = self._message_serial
        self._message_text = text or None
        self._message_tone = tone
        if not text:
            self.message_label.hide()
            self.message_label.setText("")
            return
        self.message_label.setText(display_text(text))
        if self.message_label.property("tone") != tone:
            self.message_label.setProperty("tone", tone)
            repolish(self.message_label)
        self.message_label.show()
        if timeout_ms > 0:
            QTimer.singleShot(timeout_ms, lambda: self._clear_message(serial))

    def _clear_message(self, serial: int) -> None:
        if serial == self._message_serial and not self._closing:
            self._set_message("")

    # ------------------------------------------------------------ askpass

    def _on_password_requested(
        self, prompt: str, respond: Callable[[str | None], None]
    ) -> None:
        """Mostra o diálogo de senha como filho modal da janela principal."""

        if self._closing:
            respond(None)
            return
        previous, self._askpass_dialog = self._askpass_dialog, None
        if previous is not None:
            try:
                previous.reject()
            except RuntimeError:
                pass

        dialog = AskpassDialog(prompt, self)
        self._askpass_dialog = dialog
        answered = False

        def finish(result: int) -> None:
            nonlocal answered
            if answered:
                return
            answered = True
            if self._askpass_dialog is dialog:
                self._askpass_dialog = None
            password: str | None = None
            if result == int(QDialog.DialogCode.Accepted) and not self._closing:
                password = dialog.password()
            try:
                dialog.deleteLater()
            except RuntimeError:
                pass
            respond(password)

        dialog.finished.connect(finish)
        dialog.open()
        dialog.raise_()
        dialog.activateWindow()
        dialog.password_edit.setFocus(Qt.FocusReason.OtherFocusReason)

    # ------------------------------------------------------------- janela

    def closeEvent(self, event: QCloseEvent) -> None:
        self._closing = True
        self._cancel_remove_confirmation(update_ui=False)
        dialog, self._askpass_dialog = self._askpass_dialog, None
        if dialog is not None:
            try:
                dialog.reject()
            except RuntimeError:
                pass
        self._askpass_server.stop()
        self._status_timer.stop()
        self._refresh_timer.stop()
        self._theme_timer.stop()
        for attr in ("_active_proc", "_status_proc", "_auto_proc"):
            proc = getattr(self, attr)
            setattr(self, attr, None)
            if proc is None:
                continue
            try:
                proc.blockSignals(True)
                if proc.state() != QProcess.ProcessState.NotRunning:
                    proc.kill()
                    proc.waitForFinished(300)
            except RuntimeError:
                pass
        self._askpass.cleanup()
        super().closeEvent(event)

