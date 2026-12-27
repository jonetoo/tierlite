"""Servidor local de askpass: recebe pedidos de senha do processo do sudo.

O wrapper gerado por :class:`AskpassHelper` executa o aplicativo com
``--askpass``; esse processo auxiliar não abre janela própria: ele envia o
texto do prompt por um socket Unix privado e imprime a senha recebida na saída
padrão (como o sudo espera).  O diálogo é exibido pelo processo principal,
como filho modal da janela, o que funciona bem em compositores tiling.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal, Slot
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from .askpass import cleanup_stale_askpass_files

PasswordResponder = Callable[[str | None], None]

_MAX_REQUEST_BYTES = 32 * 1024
_SOCKET_STALE_MS = 5000


class AskpassServer(QObject):
    """Escuta pedidos de senha em um socket Unix acessível só pelo usuário."""

    #: prompt, respond(password | None)
    passwordRequested = Signal(str, object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._server: QLocalServer | None = None
        self._socket_path: str | None = None
        self._base_dir: Path | None = None
        self._owned_dir = False
        self._buffers: dict[QLocalSocket, bytearray] = {}
        self._pending: set[QLocalSocket] = set()
        self._sockets: set[QLocalSocket] = set()
        self._closed = False

    def socket_path(self) -> str | None:
        return self._socket_path

    def start(self) -> str | None:
        """Inicia o servidor e devolve o caminho do socket (ou ``None``)."""

        if self._server is not None:
            return self._socket_path
        created = self._make_base_dir()
        if created is None:
            return None
        base, owned = created
        cleanup_stale_askpass_files(base, ".sock")
        path = base / f"askpass-{os.getpid()}.sock"
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
        server = QLocalServer(self)
        if not server.listen(str(path)):
            self._remove_base(base, owned)
            return None
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        server.newConnection.connect(self._accept_connections)
        self._server = server
        self._socket_path = str(path)
        self._base_dir = base
        self._owned_dir = owned
        return self._socket_path

    def stop(self) -> None:
        self._closed = True
        self._pending.clear()

        for sock in list(self._sockets):
            try:
                sock.readyRead.disconnect()
                sock.disconnected.disconnect()
            except (RuntimeError, TypeError):
                pass
            try:
                if sock.state() == QLocalSocket.LocalSocketState.ConnectedState:
                    sock.write(b'{"ok": false, "password": ""}\n')
                    sock.flush()
                sock.abort()
                sock.deleteLater()
            except RuntimeError:
                pass
        self._sockets.clear()
        self._buffers.clear()

        server, self._server = self._server, None
        if server is not None:
            try:
                server.close()
                server.deleteLater()
            except RuntimeError:
                pass
        path, self._socket_path = self._socket_path, None
        if path:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                pass
        base, self._base_dir = self._base_dir, None
        owned, self._owned_dir = self._owned_dir, False
        if base is not None:
            self._remove_base(base, owned)

    # ------------------------------------------------------------- interno

    @staticmethod
    def _remove_base(base: Path, owned: bool) -> None:
        if not owned:
            return
        try:
            base.rmdir()
        except OSError:
            pass

    @staticmethod
    def _make_base_dir() -> tuple[Path, bool] | None:
        runtime = os.environ.get("XDG_RUNTIME_DIR")
        if runtime and Path(runtime).is_dir():
            base = Path(runtime) / "zerotier-gui"
            try:
                base.mkdir(mode=0o700, parents=True, exist_ok=True)
                os.chmod(base, 0o700)
            except OSError:
                pass
            else:
                probe = str(base / "askpass-0000000.sock")
                if len(probe.encode("utf-8")) <= 100:
                    return base, False
        try:
            fallback = Path(tempfile.mkdtemp(prefix="zerotier-gui-"))
        except OSError:
            return None
        return fallback, True

    @Slot()
    def _accept_connections(self) -> None:
        if self._closed or self._server is None:
            return
        while self._server.hasPendingConnections():
            sock = self._server.nextPendingConnection()
            if sock is None:
                break
            self._sockets.add(sock)
            self._buffers[sock] = bytearray()
            sock.readyRead.connect(lambda s=sock: self._on_ready_read(s))
            sock.disconnected.connect(lambda s=sock: self._discard(s))
            if sock.bytesAvailable() > 0:
                self._on_ready_read(sock)

    def _on_ready_read(self, sock: QLocalSocket) -> None:
        buf = self._buffers.get(sock)
        if buf is None:
            return
        try:
            buf.extend(bytes(sock.readAll()))
        except RuntimeError:
            self._discard(sock)
            return
        if b"\n" not in buf:
            if len(buf) > _MAX_REQUEST_BYTES:
                self._discard(sock)
            return
        if len(buf) > _MAX_REQUEST_BYTES:
            self._discard(sock)
            return
        line, _, _ = bytes(buf).partition(b"\n")
        self._buffers.pop(sock, None)
        prompt = ""
        try:
            request = json.loads(line.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            request = None
        if isinstance(request, dict):
            prompt = str(request.get("prompt") or "")
        self._pending.add(sock)

        def respond(password: str | None, s: QLocalSocket = sock) -> None:
            self._reply(s, password)

        if self._closed:
            self._reply(sock, None)
            return
        self.passwordRequested.emit(prompt, respond)

    def _reply(self, sock: QLocalSocket, password: str | None) -> None:
        if self._closed:
            password = None
        if sock not in self._pending:
            return
        self._pending.discard(sock)
        if sock not in self._sockets:
            return
        try:
            connected = sock.state() == QLocalSocket.LocalSocketState.ConnectedState
        except RuntimeError:
            connected = False
        if not connected:
            self._discard(sock)
            return
        response = {"ok": password is not None, "password": password or ""}
        try:
            sock.write((json.dumps(response) + "\n").encode("utf-8"))
            sock.flush()
        except RuntimeError:
            self._discard(sock)
            return
        QTimer.singleShot(_SOCKET_STALE_MS, lambda s=sock: self._discard(s))

    def _discard(self, sock: QLocalSocket) -> None:
        self._buffers.pop(sock, None)
        self._pending.discard(sock)
        if sock not in self._sockets:
            return
        self._sockets.discard(sock)
        try:
            sock.abort()
            sock.deleteLater()
        except RuntimeError:
            pass
