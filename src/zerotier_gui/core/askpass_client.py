"""Cliente do socket de askpass (sem Qt), executado pelo wrapper do sudo."""

from __future__ import annotations

import json
import socket

ASKPASS_SOCKET_ENV = "ZEROTIER_GUI_ASKPASS_SOCKET"


def request_password_via_socket(
    socket_path: str, prompt: str
) -> tuple[bool, str] | None:
    """Pede a senha ao aplicativo principal.

    Retorna ``(True, senha)``, ``(False, "")`` se o usuário cancelou/erro de
    protocolo, ou ``None`` se não foi possível conectar ao servidor.
    """

    conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        conn.settimeout(2.0)
        try:
            conn.connect(socket_path)
        except OSError:
            return None
        try:
            payload = json.dumps({"prompt": prompt}) + "\n"
            conn.sendall(payload.encode("utf-8"))
            conn.settimeout(None)  # o usuário pode levar o tempo que precisar
            chunks = bytearray()
            while b"\n" not in chunks:
                data = conn.recv(4096)
                if not data:
                    break
                chunks.extend(data)
            if b"\n" not in chunks:
                return (False, "")
            line, _, _ = bytes(chunks).partition(b"\n")
            try:
                response = json.loads(line.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return (False, "")
            if isinstance(response, dict) and response.get("ok") is True:
                return (True, str(response.get("password", "")))
            return (False, "")
        except OSError:
            return (False, "")
    finally:
        try:
            conn.close()
        except OSError:
            pass
