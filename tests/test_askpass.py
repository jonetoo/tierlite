"""Testes do wrapper SUDO_ASKPASS e do servidor local de askpass."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ["ZEROTIER_GUI_LANG"] = "pt_BR"

from zerotier_gui.core.askpass import AskpassHelper  # noqa: E402
from zerotier_gui.core.askpass_client import (  # noqa: E402
    request_password_via_socket,
)

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication

    from zerotier_gui.core.askpass_server import AskpassServer

    HAS_QT = True
except ImportError:  # pragma: no cover - ambiente sem PySide6
    HAS_QT = False


class AskpassHelperTests(unittest.TestCase):
    def setUp(self) -> None:
        self._old_env = os.environ.copy()

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self._old_env)

    def test_wrapper_uses_runtime_dir_and_is_private(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ztgui-askpass-") as tmp:
            os.environ["XDG_RUNTIME_DIR"] = tmp
            os.environ["WAYLAND_DISPLAY"] = "wayland-teste"
            os.environ.pop("DISPLAY", None)
            helper = AskpassHelper()
            helper.set_socket_path(str(Path(tmp) / "si'ntese.sock"))
            env = helper.environment({"EXTRA": "1"})
            wrapper = Path(env["SUDO_ASKPASS"])

            self.assertEqual(env["EXTRA"], "1")
            self.assertTrue(wrapper.is_file())
            self.assertEqual(wrapper.parent, Path(tmp) / "zerotier-gui")
            self.assertEqual(stat.S_IMODE(wrapper.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(wrapper.parent.stat().st_mode), 0o700)

            script = wrapper.read_text(encoding="utf-8")
            self.assertIn("--askpass", script)
            self.assertIn("export WAYLAND_DISPLAY=wayland-teste", script)
            self.assertNotIn("export DISPLAY=", script)
            self.assertIn("export ZEROTIER_GUI_ASKPASS_SOCKET=", script)
            self.assertIn("'\"'\"'", script)  # aspas simples escapadas corretamente
            subprocess.run(["/bin/sh", "-n", str(wrapper)], check=True)

            self.assertEqual(helper.ensure(), wrapper)
            helper.set_socket_path(None)
            self.assertFalse(wrapper.exists())
            new_wrapper = helper.ensure()
            self.assertTrue(new_wrapper.exists())
            self.assertIn(
                "unset ZEROTIER_GUI_ASKPASS_SOCKET", new_wrapper.read_text(encoding="utf-8")
            )
            helper.cleanup()
            self.assertFalse(new_wrapper.exists())

    def test_wrapper_exports_language_and_regenerates_on_change(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ztgui-askpass-") as tmp:
            os.environ["XDG_RUNTIME_DIR"] = tmp
            helper = AskpassHelper("pt_BR")
            self.addCleanup(helper.cleanup)
            wrapper = Path(helper.environment({})["SUDO_ASKPASS"])
            script = wrapper.read_text(encoding="utf-8")
            self.assertIn("export ZEROTIER_GUI_LANG=pt_BR", script)

            helper.set_language("es")
            new_wrapper = Path(helper.environment({})["SUDO_ASKPASS"])
            self.assertEqual(new_wrapper, wrapper)
            self.assertTrue(new_wrapper.exists())
            self.assertIn(
                "export ZEROTIER_GUI_LANG=es",
                new_wrapper.read_text(encoding="utf-8"),
            )
            subprocess.run(["/bin/sh", "-n", str(new_wrapper)], check=True)

    def test_stale_files_of_dead_processes_are_removed(self) -> None:
        from zerotier_gui.core.askpass import cleanup_stale_askpass_files

        dead_proc = subprocess.Popen([sys.executable, "-c", "pass"])
        dead_proc.wait()
        with tempfile.TemporaryDirectory(prefix="ztgui-stale-") as tmp:
            base = Path(tmp)
            dead = base / f"askpass-{dead_proc.pid}.sock"
            own = base / f"askpass-{os.getpid()}.sock"
            other = base / "outro-arquivo.sock"
            for path in (dead, own, other):
                path.write_text("", encoding="utf-8")
            cleanup_stale_askpass_files(base, ".sock")
            self.assertFalse(dead.exists())
            self.assertTrue(own.exists())
            self.assertTrue(other.exists())

    def test_fallback_temp_dir_is_removed_on_cleanup(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ztgui-askpass-") as tmp:
            os.environ["XDG_RUNTIME_DIR"] = str(Path(tmp) / "nao-existe")
            helper = AskpassHelper()
            wrapper = helper.ensure()
            self.assertTrue(wrapper.is_file())
            self.assertNotEqual(wrapper.parent.parent, Path(tmp))
            parent = wrapper.parent
            helper.cleanup()
            self.assertFalse(wrapper.exists())
            self.assertFalse(parent.exists())


@unittest.skipUnless(HAS_QT, "PySide6 não instalado")
class AskpassServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(["zerotier-gui-test"])

    def setUp(self) -> None:
        self._old_env = os.environ.copy()
        self._tmp = tempfile.TemporaryDirectory(prefix="ztgui-srv-")
        self.addCleanup(self._tmp.cleanup)
        self.addCleanup(self._restore_env)
        os.environ["XDG_RUNTIME_DIR"] = str(Path(self._tmp.name) / "run")
        Path(os.environ["XDG_RUNTIME_DIR"]).mkdir(mode=0o700)

    def _restore_env(self) -> None:
        os.environ.clear()
        os.environ.update(self._old_env)

    def _run_client(self, socket_path: str, prompt: str, timeout: float = 5.0):
        result: dict[str, object] = {}

        def worker() -> None:
            result["value"] = request_password_via_socket(socket_path, prompt)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        deadline = time.monotonic() + timeout
        while thread.is_alive() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        thread.join(0.5)
        return result.get("value")

    def test_server_replies_with_password(self) -> None:
        server = AskpassServer()
        self.addCleanup(server.stop)
        path = server.start()
        self.assertIsNotNone(path)
        assert path is not None
        self.assertTrue(Path(path).is_socket())
        self.assertEqual(stat.S_IMODE(Path(path).stat().st_mode), 0o600)
        self.assertEqual(Path(path).parent, Path(os.environ["XDG_RUNTIME_DIR"]) / "zerotier-gui")

        prompts: list[str] = []

        def on_request(prompt: str, respond) -> None:
            prompts.append(prompt)
            respond("senha-secreta")

        server.passwordRequested.connect(on_request)
        value = self._run_client(path, "Senha de administrador para o ZeroTier:")
        self.assertEqual(value, (True, "senha-secreta"))
        self.assertEqual(prompts, ["Senha de administrador para o ZeroTier:"])

        server.stop()
        self.assertFalse(Path(path).exists())

    def test_server_cancel_and_double_reply_is_ignored(self) -> None:
        server = AskpassServer()
        self.addCleanup(server.stop)
        path = server.start()
        assert path is not None
        responders: list = []

        def on_request(_prompt: str, respond) -> None:
            responders.append(respond)
            respond(None)
            respond("não deve ser enviada")  # segunda resposta é ignorada

        server.passwordRequested.connect(on_request)
        value = self._run_client(path, "Senha:")
        self.assertEqual(value, (False, ""))
        self.assertEqual(len(responders), 1)

    def test_client_without_server_returns_none(self) -> None:
        missing = str(Path(self._tmp.name) / "inexistente.sock")
        self.assertIsNone(request_password_via_socket(missing, "Senha:"))

    def test_closing_window_cancels_pending_request(self) -> None:
        from PySide6.QtCore import QTimer

        from zerotier_gui.core.zerotier import Tools
        from zerotier_gui.ui.askpass import AskpassDialog
        from zerotier_gui.ui.main_window import MainWindow

        tmp = Path(self._tmp.name)
        bin_dir = tmp / "bin"
        bin_dir.mkdir()
        # Ferramentas falsas mínimas só para construir a janela sem tocar no sistema.
        systemctl = bin_dir / "systemctl"
        systemctl.write_text("#!/bin/sh\necho inactive\nexit 3\n", encoding="utf-8")
        systemctl.chmod(0o755)
        cli = bin_dir / "zerotier-cli"
        cli.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        cli.chmod(0o755)
        tools = Tools(
            zerotier_cli=str(cli), systemctl=str(systemctl), pgrep=None, sudo=None
        )
        win = MainWindow(tools=tools)
        win.show()
        self.app.processEvents()

        seen: list[bool] = []
        close_timer = QTimer(win)
        close_timer.setInterval(20)

        def close_when_dialog_visible() -> None:
            dialogs = [d for d in win.findChildren(AskpassDialog) if d.isVisible()]
            if dialogs:
                close_timer.stop()
                seen.append(dialogs[0].parent() is win)
                win.close()  # deve cancelar o pedido pendente

        close_timer.timeout.connect(close_when_dialog_visible)
        close_timer.start()
        value = self._run_client(win._askpass_server.socket_path() or "", "Senha:")
        self.assertEqual(value, (False, ""))
        self.assertEqual(seen, [True])
        self.assertIsNone(win._askpass_server.socket_path())
        self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
