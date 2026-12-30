"""Teste de fluxo da interface com ferramentas ZeroTier/sudo simuladas.

Precisa de PySide6 (use ``.venv/bin/python -m unittest discover -s tests``).
Roda em modo offscreen, sem tocar no serviço real nem pedir senha.
"""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("TIERLITE_THEME", "light")
os.environ["TIERLITE_LANG"] = "pt_BR"

try:
    from PySide6.QtCore import QEventLoop, QTimer, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLabel, QMessageBox

    HAS_QT = True
except ImportError:  # pragma: no cover - ambiente sem PySide6
    HAS_QT = False

if HAS_QT:
    from tierlite.app import create_application
    from tierlite.core.servers import SavedServer, save_servers
    from tierlite.core.zerotier import ServiceState, Tools
    from tierlite.ui.askpass import AskpassDialog
    from tierlite.ui.main_window import MainWindow

FAKE_SYSTEMCTL = """#!/usr/bin/env python3
import os, sys
from pathlib import Path
state = Path(os.environ["FAKE_ZT_STATE"])
active = state / "active"
args = sys.argv[1:]
if args[:1] == ["is-active"]:
    if active.exists():
        print("active")
        sys.exit(0)
    print("inactive")
    sys.exit(3)
if args[:1] == ["start"]:
    active.write_text("1", encoding="utf-8")
    sys.exit(0)
print(f"systemctl inesperado: {args}", file=sys.stderr)
sys.exit(2)
"""

FAKE_ZEROTIER_CLI = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
state = Path(os.environ["FAKE_ZT_STATE"])
networks_file = state / "networks.json"
counter_file = state / "polls_since_join"
if not networks_file.exists():
    networks_file.write_text("[]", encoding="utf-8")
networks = json.loads(networks_file.read_text(encoding="utf-8"))
args = [arg for arg in sys.argv[1:] if arg != "-j"]
command = args[0] if args else ""
if command == "listnetworks":
    if counter_file.exists():
        polls = int(counter_file.read_text(encoding="utf-8") or "0")
        if polls >= 1 and any(n.get("status") == "REQUESTING_CONFIGURATION" for n in networks):
            for network in networks:
                if network.get("status") == "REQUESTING_CONFIGURATION":
                    network["status"] = "OK"
                    network["assignedAddresses"] = ["10.147.17.5/24"]
            networks_file.write_text(json.dumps(networks), encoding="utf-8")
        counter_file.write_text(str(polls + 1), encoding="utf-8")
    print(json.dumps(networks))
    sys.exit(0)
if command == "join":
    nid = args[1]
    if nid == "deadbeefdeadbeef":
        print("401 join failed")
        sys.exit(1)
    if not any(n.get("nwid") == nid for n in networks):
        networks.append({
            "nwid": nid,
            "name": f"Rede {nid[:4]}",
            "status": "REQUESTING_CONFIGURATION",
            "type": "PRIVATE",
            "assignedAddresses": [],
        })
        networks_file.write_text(json.dumps(networks), encoding="utf-8")
    counter_file.write_text("0", encoding="utf-8")
    print("200 join OK")
    sys.exit(0)
if command == "leave":
    nid = args[1]
    networks = [n for n in networks if n.get("nwid") != nid]
    networks_file.write_text(json.dumps(networks), encoding="utf-8")
    counter_file.unlink(missing_ok=True)
    print("200 leave OK")
    sys.exit(0)
print(f"zerotier-cli inesperado: {args}", file=sys.stderr)
sys.exit(2)
"""

FAKE_SUDO = """#!/usr/bin/env python3
import os, subprocess, sys
from pathlib import Path
args = sys.argv[1:]
non_interactive = False
index = 0
while index < len(args):
    if args[index] == "--":
        index += 1
        break
    if args[index] == "-p":
        index += 2
        continue
    if args[index] == "-n":
        non_interactive = True
        index += 1
        continue
    if args[index] == "-A":
        index += 1
        continue
    break
command = args[index:]
if not command:
    sys.exit(2)
expected = os.environ.get("FAKE_SUDO_PASSWORD")
if expected is not None:
    timestamp = Path(os.environ["FAKE_ZT_STATE"]) / "sudo_timestamp"
    if non_interactive:
        if not timestamp.exists():
            print("sudo: a password is required", file=sys.stderr)
            sys.exit(1)
    else:
        askpass = os.environ.get("SUDO_ASKPASS")
        if not askpass:
            print("sudo: no askpass program specified, try setting SUDO_ASKPASS", file=sys.stderr)
            sys.exit(1)
        proc = subprocess.run(
            [askpass, "Senha de administrador para o ZeroTier:"],
            capture_output=True,
            text=True,
            env=os.environ,
        )
        if proc.returncode != 0:
            print("sudo: no password was provided", file=sys.stderr)
            print("sudo: 1 incorrect password attempt", file=sys.stderr)
            sys.exit(1)
        if proc.stdout.rstrip("\\n") != expected:
            print("sudo: 1 incorrect password attempt", file=sys.stderr)
            sys.exit(1)
        timestamp.write_text("1", encoding="utf-8")
os.execv(command[0], command)
"""


def _write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


@unittest.skipUnless(HAS_QT, "PySide6 não instalado")
class UIFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = create_application(["tierlite-test"])

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ztgui-test-")
        self.addCleanup(self._tmp.cleanup)
        base = Path(self._tmp.name)
        bin_dir = base / "bin"
        state_dir = base / "state"
        bin_dir.mkdir()
        state_dir.mkdir()
        cli = bin_dir / "zerotier-cli"
        systemctl = bin_dir / "systemctl"
        sudo = bin_dir / "sudo"
        _write_executable(cli, FAKE_ZEROTIER_CLI)
        _write_executable(systemctl, FAKE_SYSTEMCTL)
        _write_executable(sudo, FAKE_SUDO)
        (state_dir / "networks.json").write_text("[]", encoding="utf-8")

        self._old_state = os.environ.get("FAKE_ZT_STATE")
        self._old_sudo_password = os.environ.get("FAKE_SUDO_PASSWORD")
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        os.environ["FAKE_ZT_STATE"] = str(state_dir)
        os.environ.pop("FAKE_SUDO_PASSWORD", None)
        os.environ["XDG_CONFIG_HOME"] = str(base / "config")
        self.addCleanup(self._restore_env)
        self.state_dir = state_dir

        tools = Tools(
            zerotier_cli=str(cli),
            systemctl=str(systemctl),
            pgrep=None,
            sudo=str(sudo),
        )
        self._tools = tools
        self.win = MainWindow(tools=tools)
        self.win._status_timer.setInterval(120)
        self.win._refresh_timer.setInterval(150)
        self.win.show()
        self.addCleanup(self._close_window)

    def _restore_env(self) -> None:
        for key, old in (
            ("FAKE_ZT_STATE", self._old_state),
            ("FAKE_SUDO_PASSWORD", self._old_sudo_password),
            ("XDG_CONFIG_HOME", self._old_xdg),
        ):
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old

    def _close_window(self) -> None:
        if self.win.isVisible():
            self.win.close()
        self.app.processEvents()

    def _wait_until(self, predicate, timeout: float = 5.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 30)
            if predicate():
                return True
            time.sleep(0.01)
        self.app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 30)
        return bool(predicate())

    def _idle_running(self) -> bool:
        return (
            self.win._service_state is ServiceState.RUNNING
            and not self.win._op_in_progress
            and not self.win._waiting_for_running
        )

    def _placeholder_titles(self) -> list[str]:
        return [
            label.text()
            for label in self.win.findChildren(QLabel, "placeholderTitle")
        ]

    def _start_service(self) -> None:
        self.assertTrue(
            self._wait_until(
                lambda: self.win._service_state is ServiceState.STOPPED
                and not self.win._initializing
            )
        )
        self.win.start_button.click()
        self.assertTrue(
            self._wait_until(lambda: self._idle_running() and self.win._networks_loaded)
        )

    def _join_via_input(self, network_id: str) -> None:
        self.win.network_input.setText(network_id)
        self.win.connect_button.click()
        self.assertTrue(
            self._wait_until(
                lambda: self.win._networks_loaded
                and any(n.id == network_id for n in self.win._networks)
                and not self.win._op_in_progress
                and not self.win._joining
            )
        )

    def _saved_servers_path(self) -> Path:
        return Path(os.environ["XDG_CONFIG_HOME"]) / "tierlite" / "servers.json"

    def _stored_saved_servers(self) -> list[dict[str, str]]:
        path = self._saved_servers_path()
        if not path.exists():
            return []
        return json.loads(path.read_text(encoding="utf-8"))["servers"]

    def _saved_titles(self) -> list[str]:
        return [
            label.text()
            for label in self.win.findChildren(QLabel, "savedTitle")
        ]

    def _real_mouse_click(self, widget) -> None:
        """Clica pela QWindow, como o evento real de mouse, com pausa entre press/release."""

        window = self.win.windowHandle()
        self.assertIsNotNone(window)
        pos = widget.mapTo(self.win, widget.rect().center())
        QTest.mousePress(
            window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            pos,
        )
        # Mantém pressionado por tempo suficiente para o timer diferido executar.
        QTest.qWait(10)
        QTest.mouseRelease(
            window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            pos,
        )
        self.app.processEvents()

    def _schedule_modal_click(self, text: str) -> None:
        timer = QTimer(self.win)
        timer.setInterval(25)
        fallback = QTimer(self.win)
        fallback.setSingleShot(True)
        fallback.setInterval(2000)

        def attempt() -> None:
            widget = QApplication.activeModalWidget()
            if isinstance(widget, QMessageBox):
                for button in widget.buttons():
                    if button.text() == text:
                        timer.stop()
                        fallback.stop()
                        button.click()
                        return

        def force_close() -> None:
            timer.stop()
            widget = QApplication.activeModalWidget()
            if isinstance(widget, QMessageBox):
                widget.reject()

        timer.timeout.connect(attempt)
        fallback.timeout.connect(force_close)
        timer.start()
        fallback.start()
        self._modal_timer = timer
        self._modal_fallback = fallback

    def _schedule_askpass(self, password: str | None) -> None:
        for attr in ("_askpass_timer", "_askpass_fallback"):
            previous = getattr(self, attr, None)
            if previous is not None:
                previous.stop()
        timer = QTimer(self.win)
        timer.setInterval(20)
        fallback = QTimer(self.win)
        fallback.setSingleShot(True)
        fallback.setInterval(4000)

        self._askpass_seen: list[tuple[bool, bool]] = []

        def attempt() -> None:
            for dialog in self.win.findChildren(AskpassDialog):
                if dialog.isVisible():
                    fallback.stop()
                    self._askpass_seen.append(
                        (dialog.parent() is self.win, dialog.isModal())
                    )
                    if password is None:
                        dialog.reject()
                    else:
                        dialog.password_edit.setText(password)
                        dialog.accept()
                    return

        def force_close() -> None:
            timer.stop()
            for dialog in self.win.findChildren(AskpassDialog):
                if dialog.isVisible():
                    dialog.reject()

        timer.timeout.connect(attempt)
        fallback.timeout.connect(force_close)
        timer.start()
        fallback.start()
        self._askpass_timer = timer
        self._askpass_fallback = fallback

    def test_external_tools_run_in_c_locale(self) -> None:
        os.environ["LANGUAGE"] = "pt_BR"
        env = self.win._base_env()
        os.environ.pop("LANGUAGE", None)
        self.assertEqual(env["LC_ALL"], "C")
        self.assertNotIn("LANGUAGE", env)

    def test_detects_stopped_service_on_startup(self) -> None:
        self.assertTrue(
            self._wait_until(
                lambda: self.win._service_state is ServiceState.STOPPED
                and not self.win._initializing
            )
        )
        self.assertEqual(self.win.service_pill.text(), "Serviço parado")
        self.assertTrue(self.win.banner.isVisible())
        self.assertIn("está parado", self.win.banner_text.text())
        self.assertTrue(self.win.start_button.isVisible())
        self.assertTrue(self.win.start_button.isEnabled())
        self.assertFalse(self.win.network_input.isEnabled())
        self.assertFalse(self.win.refresh_button.isEnabled())
        self.assertEqual(self.win._disconnect_buttons, [])
        self.assertIn("Serviço parado", self._placeholder_titles())
        self.assertEqual(self.win._active_proc, None)

    def test_start_join_auto_refresh_and_leave(self) -> None:
        self._start_service()
        self.assertEqual(self.win.service_pill.text(), "Serviço ativo")
        self.assertFalse(self.win.banner.isVisible())
        self.assertTrue(self.win.network_input.isEnabled())
        self.assertTrue(self.win.refresh_button.isEnabled())
        self.assertIn("Nenhuma rede conectada", self._placeholder_titles())
        self.assertTrue((self.state_dir / "active").exists())

        # ID inválido: erro inline, nada é executado.
        self.win.network_input.setText("1234")
        self.win.connect_button.click()
        self.assertTrue(self.win.join_error.isVisible())
        self.assertIn("16 caracteres", self.win.join_error.text())
        self.assertFalse(self.win._joining)

        # Conectar rede válida.
        network_id = "8056c2e21c000001"
        self.win.network_input.setText(network_id)
        self.assertFalse(self.win.join_error.isVisible())
        self.win.connect_button.click()
        self.assertTrue(
            self._wait_until(
                lambda: self.win._networks_loaded
                and any(n.id == network_id for n in self.win._networks)
                and not self.win._op_in_progress
                and not self.win._joining
            )
        )
        self.assertEqual(self.win.network_input.text(), "")
        self.assertFalse(self.win.join_error.isVisible())
        self.assertEqual(self.win._networks[0].status, "REQUESTING_CONFIGURATION")
        self.assertEqual(len(self.win._disconnect_buttons), 1)
        self.assertTrue(self.win.message_label.isVisible())
        self.assertIn("Solicitação de conexão enviada", self.win.message_label.text())
        self.assertIn("Solicitando configuração", self.win.findChildren(QLabel, "statusBadge")[0].text())

        # A atualização automática (silenciosa) muda o status para OK.
        self.assertTrue(
            self._wait_until(
                lambda: bool(self.win._networks)
                and self.win._networks[0].status == "OK"
                and self.win._networks[0].assigned_addresses == ("10.147.17.5/24",),
                timeout=5.0,
            )
        )
        badges = self.win.findChildren(QLabel, "statusBadge")
        self.assertEqual(len(badges), 1)
        self.assertIn("Conectado", badges[0].text())

        # Tentar conectar de novo a mesma rede é barrado na interface.
        self.win.network_input.setText(network_id)
        self.win.connect_button.click()
        self.assertTrue(self.win.join_error.isVisible())
        self.assertIn("já está listada", self.win.join_error.text())
        stored = json.loads((self.state_dir / "networks.json").read_text(encoding="utf-8"))
        self.assertEqual([n["nwid"] for n in stored], [network_id])

        # Desconectar com confirmação.
        network = self.win._networks[0]
        self._schedule_modal_click("Desconectar")
        self.win._on_leave_clicked(network)
        self.assertTrue(
            self._wait_until(
                lambda: self.win._networks_loaded
                and not any(n.id == network_id for n in self.win._networks)
                and not self.win._op_in_progress
            )
        )
        self.assertEqual(self.win._disconnect_buttons, [])
        self.assertIn("Nenhuma rede conectada", self._placeholder_titles())
        self.assertTrue(self.win.message_label.isVisible())
        self.assertEqual(self.win.message_label.text(), "Rede desconectada.")
        stored = json.loads((self.state_dir / "networks.json").read_text(encoding="utf-8"))
        self.assertEqual(stored, [])

    def test_password_dialog_over_socket_join_wrong_cancel_ok(self) -> None:
        self._start_service()
        os.environ["FAKE_SUDO_PASSWORD"] = "senha-secreta"
        network_id = "8056c2e21c000001"

        # 1. Senha errada: erro inline e continua sem conectar.
        self._schedule_askpass("senha-errada")
        self.win.network_input.setText(network_id)
        self.win.connect_button.click()
        self.assertTrue(
            self._wait_until(
                lambda: self.win.join_error.isVisible()
                and not self.win._op_in_progress
                and not self.win._joining
            )
        )
        self.assertEqual(
            self.win.join_error.text(), "Autenticação não concluída. Tente novamente."
        )
        self.assertEqual(self.win.network_input.text(), network_id)
        self.assertEqual(self.win._networks, [])

        # 2. Cancelar o diálogo: também não conecta.
        self._schedule_askpass(None)
        self.win.connect_button.click()
        self.assertTrue(
            self._wait_until(
                lambda: self.win.join_error.isVisible()
                and not self.win._op_in_progress
                and not self.win._joining
            )
        )
        self.assertEqual(
            self.win.join_error.text(), "Autenticação não concluída. Tente novamente."
        )
        self.assertEqual(self.win._networks, [])

        # 3. Senha correta: o diálogo é filho modal da janela e a rede entra.
        self._schedule_askpass("senha-secreta")
        self.win.connect_button.click()
        self.assertTrue(
            self._wait_until(
                lambda: self.win._networks_loaded
                and any(n.id == network_id for n in self.win._networks)
                and not self.win._op_in_progress
                and not self.win._joining
            )
        )
        # Diálogo do join e depois o da listagem (Atualizar) — ambos filho modal.
        self.assertGreaterEqual(len(self._askpass_seen), 2)
        self.assertTrue(all(item == (True, True) for item in self._askpass_seen))
        self.assertEqual(self.win.network_input.text(), "")
        self.assertFalse(self.win.join_error.isVisible())
        self.assertIn("Solicitação de conexão enviada", self.win.message_label.text())

    def test_theme_button_cycles_applies_and_persists(self) -> None:
        from unittest.mock import patch

        from PySide6.QtGui import QPalette

        from tierlite.core import preferences
        from tierlite.ui import theme as theme_module

        config_dir = Path(self._tmp.name) / "xdg-config"
        old_xdg = os.environ.get("XDG_CONFIG_HOME")
        old_theme = os.environ.get("TIERLITE_THEME")
        os.environ["XDG_CONFIG_HOME"] = str(config_dir)
        os.environ.pop("TIERLITE_THEME", None)

        def restore() -> None:
            for key, old in (
                ("XDG_CONFIG_HOME", old_xdg),
                ("TIERLITE_THEME", old_theme),
            ):
                if old is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old
            theme_module.apply_app_theme(self.app, "light")

        self.addCleanup(restore)

        with patch.object(theme_module, "detect_system_dark", return_value=False):
            self.win._theme_mode = "system"
            self.win._theme_is_dark = True  # força reaplicação
            self.win._update_theme_button()
            self.win._sync_theme(force=True)
            self.assertEqual(self.win.theme_button.text(), "Tema: Sistema")
            self.assertFalse(self.win._theme_is_dark)
            self.assertIn(theme_module.LIGHT.window, self.app.styleSheet())

            # Sistema → Claro
            self.win.theme_button.click()
            self.assertEqual(self.win._theme_mode, "light")
            self.assertEqual(self.win.theme_button.text(), "Tema: Claro")
            self.assertFalse(self.win._theme_is_dark)
            self.assertEqual(preferences.load_theme_mode(), "light")
            settings_file = config_dir / "tierlite" / "settings.ini"
            self.assertEqual(preferences.settings_path(), settings_file)
            self.assertIn("theme = light", settings_file.read_text(encoding="utf-8"))

            # Claro → Escuro
            self.win.theme_button.click()
            self.assertEqual(self.win._theme_mode, "dark")
            self.assertEqual(self.win.theme_button.text(), "Tema: Escuro")
            self.assertTrue(self.win._theme_is_dark)
            self.assertEqual(preferences.load_theme_mode(), "dark")
            window_color = (
                self.win.palette().color(QPalette.ColorRole.Window).name().upper()
            )
            self.assertEqual(window_color, theme_module.DARK.window.upper())
            self.assertIn(theme_module.DARK.window, self.app.styleSheet())
            self.assertNotIn(theme_module.LIGHT.window, self.app.styleSheet())

            # Escuro → Sistema (segue o sistema: claro no mock)
            self.win.theme_button.click()
            self.assertEqual(self.win._theme_mode, "system")
            self.assertEqual(self.win.theme_button.text(), "Tema: Sistema")
            self.assertFalse(self.win._theme_is_dark)
            self.assertEqual(preferences.load_theme_mode(), "system")

        # Em modo Sistema, mudanças detectadas no sistema são aplicadas sozinhas.
        with patch.object(theme_module, "detect_system_dark", return_value=True):
            self.win._check_system_theme()
            self.assertTrue(self.win._theme_is_dark)
            self.assertEqual(self.win.theme_button.text(), "Tema: Sistema")
            self.assertIn(theme_module.DARK.window, self.app.styleSheet())
        with patch.object(theme_module, "detect_system_dark", return_value=False):
            self.win._check_system_theme()
            self.assertFalse(self.win._theme_is_dark)
            self.assertIn(theme_module.LIGHT.window, self.app.styleSheet())

        # Fora do modo Sistema, o timer não sobrescreve a escolha manual.
        with patch.object(theme_module, "detect_system_dark", return_value=True):
            self.win._theme_mode = "light"
            self.win._check_system_theme()
            self.assertFalse(self.win._theme_is_dark)

    def test_join_error_and_external_service_stop(self) -> None:
        self._start_service()

        # O zerotier-cli simulado recusa este ID.
        self.win.network_input.setText("deadbeefdeadbeef")
        self.win.connect_button.click()
        self.assertTrue(
            self._wait_until(
                lambda: self.win.join_error.isVisible() and not self.win._op_in_progress
            )
        )
        self.assertIn("não autorizada", self.win.join_error.text())
        self.assertEqual(self.win.network_input.text(), "deadbeefdeadbeef")
        self.assertEqual(self.win._networks, [])

        # Serviço parado externamente é detectado pela verificação periódica.
        (self.state_dir / "active").unlink()
        self.assertTrue(
            self._wait_until(
                lambda: self.win._service_state is ServiceState.STOPPED
                and not self.win._initializing
            )
        )
        self.assertEqual(self.win.service_pill.text(), "Serviço parado")
        self.assertTrue(self.win.banner.isVisible())
        self.assertFalse(self.win.network_input.isEnabled())
        self.assertIn("Serviço parado", self._placeholder_titles())

    def test_language_menu_switches_live_and_persists_with_theme(self) -> None:
        from tierlite.core import i18n, preferences

        config_dir = Path(self._tmp.name) / "xdg-config-language"
        old_xdg = os.environ.get("XDG_CONFIG_HOME")
        old_lc_all = os.environ.get("LC_ALL")
        os.environ["XDG_CONFIG_HOME"] = str(config_dir)

        def restore() -> None:
            for key, old in (
                ("XDG_CONFIG_HOME", old_xdg),
                ("LC_ALL", old_lc_all),
            ):
                if old is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old
            i18n.set_language("pt_BR")

        self.addCleanup(restore)

        self.assertTrue(
            self._wait_until(
                lambda: self.win._service_state is ServiceState.STOPPED
                and not self.win._initializing
            )
        )
        self.win._theme_mode = "system"
        self.win._update_theme_button()
        self.assertEqual(self.win.language_button.text(), "PT ▾")
        self.assertEqual(self.win.service_pill.text(), "Serviço parado")
        self.assertEqual(self.win.theme_button.text(), "Tema: Sistema")
        self.assertEqual(
            self.win.subtitle_label.text(), "Controle simples das suas redes"
        )
        self.assertEqual(
            self.win.network_input.placeholderText(), "Ex.: 8056c2e21c000001"
        )
        self.assertEqual(
            [self.win._language_actions[key].text() for key in ("pt_BR", "en", "es")],
            ["Português (Brasil)", "English", "Español"],
        )
        self.assertTrue(self.win._language_actions["pt_BR"].isChecked())
        self.assertFalse(self.win._language_auto_action.isChecked())
        self.assertEqual(
            self.win._language_auto_action.text(), "Automático (sistema)"
        )

        self._start_service()
        self.win.network_input.setText("1234")
        self.win.connect_button.click()
        self.assertTrue(self.win.join_error.isVisible())
        self.assertIn("16 caracteres", self.win.join_error.text())

        preferences.save_theme_mode("dark")
        self.win._language_actions["en"].trigger()
        self.assertEqual(self.win.language_button.text(), "EN ▾")
        self.assertEqual(self.win.service_pill.text(), "Service running")
        self.assertEqual(self.win.theme_button.text(), "Theme: System")
        self.assertEqual(
            self.win.subtitle_label.text(), "Simple control of your networks"
        )
        self.assertEqual(self.win.join_title_label.text(), "Connect to a network")
        self.assertEqual(self.win.connect_button.text(), "Connect")
        self.assertEqual(self.win.refresh_button.text(), "Refresh")
        self.assertEqual(
            self.win.join_error.text(),
            "The network ID must be exactly 16 hexadecimal characters (0-9, a-f).",
        )
        self.assertEqual(
            self.win._language_auto_action.text(), "Automatic (system)"
        )
        self.assertTrue(self.win._language_actions["en"].isChecked())
        self.assertFalse(self.win._language_actions["pt_BR"].isChecked())
        settings = (config_dir / "tierlite" / "settings.ini").read_text(
            encoding="utf-8"
        )
        self.assertIn("language = en", settings)
        self.assertIn("theme = dark", settings)

        self.win._language_actions["es"].trigger()
        self.assertEqual(self.win.language_button.text(), "ES ▾")
        self.assertEqual(self.win.service_pill.text(), "Servicio activo")
        self.assertEqual(self.win.theme_button.text(), "Tema: Sistema")
        self.assertEqual(self.win.connect_button.text(), "Conectar")
        self.assertEqual(self.win.refresh_button.text(), "Actualizar")
        self.assertIn(
            "El ID de la red debe tener exactamente 16 caracteres",
            self.win.join_error.text(),
        )
        self.assertEqual(
            self.win._language_auto_action.text(), "Automático (sistema)"
        )
        settings = (config_dir / "tierlite" / "settings.ini").read_text(
            encoding="utf-8"
        )
        self.assertIn("language = es", settings)
        self.assertIn("theme = dark", settings)

        os.environ["LC_ALL"] = "es_ES.UTF-8"
        self.win._language_auto_action.trigger()
        self.assertEqual(self.win._language_mode, "system")
        self.assertEqual(self.win.language_button.text(), "ES ▾")
        self.assertTrue(self.win._language_auto_action.isChecked())
        self.assertFalse(self.win._language_actions["es"].isChecked())
        settings = (config_dir / "tierlite" / "settings.ini").read_text(
            encoding="utf-8"
        )
        self.assertIn("language = system", settings)
        self.assertIn("theme = dark", settings)

        os.environ["LC_ALL"] = "pt_BR.UTF-8"
        self.win._language_auto_action.trigger()
        self.assertEqual(self.win.language_button.text(), "PT ▾")
        self.assertEqual(self.win.service_pill.text(), "Serviço ativo")

    def test_branding_uses_tierlite_and_keeps_service_name(self) -> None:
        from tierlite.core import i18n

        app = QApplication.instance()
        self.assertIsNotNone(app)
        self.assertEqual(self.win.windowTitle(), "TierLite")
        title = self.win.findChild(QLabel, "appTitle")
        self.assertIsNotNone(title)
        self.assertEqual(title.text(), "TierLite")
        self.assertEqual(app.applicationName(), "TierLite")
        self.assertEqual(app.applicationDisplayName(), "TierLite")
        self.assertEqual(app.desktopFileName(), "tierlite")
        self.assertIn("ZeroTier", i18n.t("banner.service_stopped"))

    def test_manual_join_saves_server_and_saved_connect_reorders(self) -> None:
        self._start_service()
        network_a = "8056c2e21c000001"
        network_b = "a1b2c3d4e5f60002"

        # Um join que falha não entra na lista de salvos.
        self.win.network_input.setText("deadbeefdeadbeef")
        self.win.connect_button.click()
        self.assertTrue(
            self._wait_until(
                lambda: self.win.join_error.isVisible()
                and not self.win._op_in_progress
                and not self.win._joining
            )
        )
        self.assertEqual(self.win._saved_servers, [])
        self.assertFalse(self._saved_servers_path().exists())
        self.assertFalse(self._saved_titles())

        # Join manual bem-sucedido salva a rede e depois atualiza o nome.
        self._join_via_input(network_a)
        self.assertTrue(
            self._wait_until(
                lambda: len(self.win._saved_servers) == 1
                and self.win._saved_servers[0].id == network_a
                and self.win._saved_servers[0].name == "Rede 8056"
            )
        )
        saved_path = self._saved_servers_path()
        self.assertTrue(saved_path.is_file())
        self.assertEqual(stat.S_IMODE(saved_path.stat().st_mode), 0o600)
        self.assertEqual(
            [entry["id"] for entry in self._stored_saved_servers()], [network_a]
        )
        self.assertEqual(self._saved_titles(), ["Servidores salvos"])
        self.assertEqual(
            [
                label.text()
                for label in self.win.findChildren(QLabel, "savedServerName")
            ],
            ["Rede 8056"],
        )
        self.assertEqual(
            [
                label.text()
                for label in self.win.findChildren(QLabel, "savedStatusBadge")
            ],
            ["● Conectado"],
        )
        self.assertNotIn(network_a, self.win._saved_connect_buttons)

        # Desconectar não remove dos servidores salvos; o botão Conectar aparece.
        network = next(n for n in self.win._networks if n.id == network_a)
        self._schedule_modal_click("Desconectar")
        self.win._on_leave_clicked(network)
        self.assertTrue(
            self._wait_until(
                lambda: self.win._networks_loaded
                and not any(n.id == network_a for n in self.win._networks)
                and not self.win._op_in_progress
            )
        )
        self.assertEqual([server.id for server in self.win._saved_servers], [network_a])
        self.assertIn(network_a, self.win._saved_connect_buttons)
        self.assertTrue(self.win._saved_connect_buttons[network_a].isEnabled())
        self.assertEqual(
            self.win.findChildren(QLabel, "savedStatusBadge"), []
        )

        # Conectar outra rede manualmente coloca a mais recente no topo.
        self._join_via_input(network_b)
        self.assertTrue(
            self._wait_until(
                lambda: [server.id for server in self.win._saved_servers]
                == [network_b, network_a]
                and self.win._saved_servers[0].name == "Rede a1b2"
            )
        )
        self.assertEqual(
            [entry["id"] for entry in self._stored_saved_servers()],
            [network_b, network_a],
        )
        self.assertEqual(
            [entry["name"] for entry in self._stored_saved_servers()],
            ["Rede a1b2", "Rede 8056"],
        )

        # Reconectar pela lista de salvos reaproveita o join e move para o topo.
        self.win._saved_connect_buttons[network_a].click()
        self.assertTrue(
            self._wait_until(
                lambda: self.win._networks_loaded
                and {n.id for n in self.win._networks} == {network_a, network_b}
                and [server.id for server in self.win._saved_servers]
                == [network_a, network_b]
                and not self.win._op_in_progress
                and not self.win._joining
            )
        )
        self.assertEqual(
            [entry["id"] for entry in self._stored_saved_servers()],
            [network_a, network_b],
        )
        self.assertEqual(len(self.win.findChildren(QLabel, "savedStatusBadge")), 2)
        self.assertEqual(len(self.win._saved_connect_buttons), 0)

    def test_existing_connected_networks_are_not_imported(self) -> None:
        existing = "1122334455667788"
        (self.state_dir / "networks.json").write_text(
            json.dumps(
                [
                    {
                        "nwid": existing,
                        "name": "Já conectada",
                        "status": "OK",
                        "type": "PRIVATE",
                        "assignedAddresses": ["10.0.0.2/24"],
                    }
                ]
            ),
            encoding="utf-8",
        )
        self._start_service()
        self.assertTrue(
            self._wait_until(
                lambda: any(n.id == existing for n in self.win._networks)
            )
        )
        self.assertEqual(self.win._saved_servers, [])
        self.assertFalse(self._saved_servers_path().exists())
        self.assertFalse(self._saved_titles())

        self._join_via_input("a1b2c3d4e5f60002")
        self.assertTrue(
            self._wait_until(
                lambda: len(self.win._saved_servers) == 1
                and self.win._saved_servers[0].id == "a1b2c3d4e5f60002"
            )
        )
        self.assertEqual(
            [entry["id"] for entry in self._stored_saved_servers()],
            ["a1b2c3d4e5f60002"],
        )

    def test_saved_server_removal_two_steps_timeout_outside_and_no_disconnect(
        self,
    ) -> None:
        self._start_service()
        network_id = "8056c2e21c000001"
        self._join_via_input(network_id)
        self.assertTrue(
            self._wait_until(
                lambda: len(self.win._saved_servers) == 1
                and self.win._saved_servers[0].name == "Rede 8056"
            )
        )
        remove_button = self.win._saved_remove_buttons[network_id]
        self.assertEqual(remove_button.text(), "Remover")
        self.assertFalse(bool(remove_button.property("armed")))

        # Primeiro clique real apenas arma a confirmação.
        self._real_mouse_click(remove_button)
        self.assertEqual(self.win._armed_remove_id, network_id)
        self.assertEqual(remove_button.text(), "Confirmar remoção?")
        self.assertTrue(bool(remove_button.property("armed")))
        self.assertTrue(self.win._remove_confirm_timer.isActive())
        self.assertEqual(len(self.win._saved_servers), 1)
        self.assertEqual(
            [entry["id"] for entry in self._stored_saved_servers()], [network_id]
        )

        # O tempo esgotando cancela a confirmação.
        self.win._remove_confirm_timer.timeout.emit()
        self.app.processEvents()
        self.assertIsNone(self.win._armed_remove_id)
        self.assertEqual(remove_button.text(), "Remover")
        self.assertFalse(bool(remove_button.property("armed")))
        self.assertFalse(self.win._remove_confirm_timer.isActive())
        self.assertEqual(len(self.win._saved_servers), 1)

        # Clicar fora também cancela.
        self._real_mouse_click(remove_button)
        self.assertEqual(self.win._armed_remove_id, network_id)
        self._real_mouse_click(self.win.network_input)
        self.assertIsNone(self.win._armed_remove_id)
        self.assertEqual(remove_button.text(), "Remover")
        self.assertEqual(len(self.win._saved_servers), 1)

        # Dois cliques reais removem apenas dos salvos, sem desconectar a rede ativa.
        self._real_mouse_click(remove_button)
        self.assertEqual(len(self.win._saved_servers), 1)
        self.assertEqual(remove_button.text(), "Confirmar remoção?")
        self._real_mouse_click(remove_button)
        self.assertEqual(self.win._saved_servers, [])
        self.assertEqual(self._stored_saved_servers(), [])
        self.assertEqual(len(self.win._disconnect_buttons), 1)
        self.assertEqual(self.win._disconnect_buttons[0].text(), "Desconectar")
        self.assertTrue(any(n.id == network_id for n in self.win._networks))
        self.assertFalse(self._saved_titles())

        # Atualizar a lista não reimporta a rede removida.
        self.win.refresh_button.click()
        self.assertTrue(
            self._wait_until(
                lambda: not self.win._op_in_progress
                and not self.win._loading_networks
            )
        )
        self.assertEqual(self.win._saved_servers, [])
        self.assertEqual(self._stored_saved_servers(), [])
        self.assertTrue(any(n.id == network_id for n in self.win._networks))

    def test_saved_server_loads_on_startup_and_is_removable_when_stopped(
        self,
    ) -> None:
        network_id = "8056c2e21c000001"
        self.assertTrue(
            save_servers(
                [
                    SavedServer(
                        id=network_id,
                        name="Rede Salva",
                        last_used="2026-12-29T12:00:00.000000Z",
                    )
                ],
                self._saved_servers_path(),
            )
        )
        self.win.close()
        self.app.processEvents()
        self.win = MainWindow(tools=self._tools)
        self.win._status_timer.setInterval(120)
        self.win._refresh_timer.setInterval(150)
        self.win.show()
        self.assertTrue(
            self._wait_until(
                lambda: self.win._service_state is ServiceState.STOPPED
                and not self.win._initializing
            )
        )
        self.assertEqual([server.id for server in self.win._saved_servers], [network_id])
        self.assertEqual([server.name for server in self.win._saved_servers], ["Rede Salva"])
        self.assertEqual(self._saved_titles(), ["Servidores salvos"])
        self.assertEqual(
            [
                label.text()
                for label in self.win.findChildren(QLabel, "savedServerName")
            ],
            ["Rede Salva"],
        )
        self.assertEqual(self.win.findChildren(QLabel, "savedStatusBadge"), [])
        connect_button = self.win._saved_connect_buttons[network_id]
        self.assertFalse(connect_button.isEnabled())
        remove_button = self.win._saved_remove_buttons[network_id]
        self.assertTrue(remove_button.isEnabled())

        remove_button.click()
        self.assertEqual(self.win._armed_remove_id, network_id)
        self.assertEqual(remove_button.text(), "Confirmar remoção?")
        remove_button.click()
        self.app.processEvents()
        self.assertEqual(self.win._saved_servers, [])
        self.assertEqual(self._stored_saved_servers(), [])
        self.assertFalse(self._saved_titles())
        self.assertTrue(self.win.banner.isVisible())

    def test_saved_server_texts_switch_live_and_cancel_armed_removal(self) -> None:
        self._start_service()
        network_id = "8056c2e21c000001"
        unnamed_id = "bbbbbbbbbbbbbbbb"
        self._join_via_input(network_id)
        self.assertTrue(
            self._wait_until(
                lambda: len(self.win._saved_servers) == 1
                and self.win._saved_servers[0].name == "Rede 8056"
            )
        )
        self.win._saved_remove_buttons[network_id].click()
        self.assertEqual(self.win._armed_remove_id, network_id)

        self.win._language_actions["en"].trigger()
        self.app.processEvents()
        self.assertIsNone(self.win._armed_remove_id)
        self.assertEqual(self._saved_titles(), ["Saved servers"])
        remove_en = self.win._saved_remove_buttons[network_id]
        self.assertEqual(remove_en.text(), "Remove")
        self.assertEqual(
            remove_en.toolTip(),
            "Remove from saved servers (does not disconnect the network)",
        )
        self.assertEqual(len(self.win._saved_servers), 1)

        self.win._saved_servers = [SavedServer(id=unnamed_id, name="")]
        self.win._refresh_service_ui()
        self.assertEqual(
            [
                label.text()
                for label in self.win.findChildren(QLabel, "savedServerName")
            ],
            ["Saved server"],
        )

        self.win._language_actions["es"].trigger()
        self.app.processEvents()
        self.assertEqual(self._saved_titles(), ["Servidores guardados"])
        remove_es = self.win._saved_remove_buttons[unnamed_id]
        self.assertEqual(remove_es.text(), "Eliminar")
        self.assertEqual(
            [
                label.text()
                for label in self.win.findChildren(QLabel, "savedServerName")
            ],
            ["Servidor guardado"],
        )
        remove_es.click()
        self.assertEqual(remove_es.text(), "¿Confirmar eliminación?")

        self.win._language_actions["pt_BR"].trigger()
        self.app.processEvents()
        self.assertIsNone(self.win._armed_remove_id)
        self.assertEqual(self._saved_titles(), ["Servidores salvos"])
        self.assertEqual(self.win._saved_remove_buttons[unnamed_id].text(), "Remover")
        self.assertEqual(
            [
                label.text()
                for label in self.win.findChildren(QLabel, "savedServerName")
            ],
            ["Servidor salvo"],
        )


if __name__ == "__main__":
    unittest.main()
