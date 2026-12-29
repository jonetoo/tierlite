"""Regras do ZeroTier usadas pela interface.

Este módulo não depende de Qt: valida entradas, monta os comandos que serão
executados via sudo e interpreta a saída do ``zerotier-cli``.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import dataclass
from enum import Enum

from . import i18n
from .i18n import LocalizedText, msg

SERVICE_NAME = "zerotier-one"
SERVICE_UNIT = "zerotier-one.service"
# Mantido estável porque é passado ao sudo via ``-p``; o diálogo gráfico
# traduz o texto amigável a partir dele.
SUDO_PROMPT = "Senha de administrador para o ZeroTier:"
NETWORK_ID_PATTERN = re.compile(r"^[0-9a-fA-F]{16}$")

_MAC_PATTERN = r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}"
_TABLE_LINE = re.compile(
    rf"^200\s+listnetworks\s+(?P<nwid>[0-9a-fA-F]{{16}})\s+"
    rf"(?P<name>.*?)\s+(?P<mac>{_MAC_PATTERN})\s+"
    rf"(?P<status>\S+)\s+(?P<type>\S+)\s+(?P<dev>\S+)"
    rf"(?:\s+(?P<ips>.*))?$"
)

STATUS_LABELS: dict[str, LocalizedText] = {
    "OK": msg("network.status.ok"),
    "REQUESTING_CONFIGURATION": msg("network.status.requesting_configuration"),
    "ACCESS_DENIED": msg("network.status.access_denied"),
    "NOT_FOUND": msg("network.status.not_found"),
    "PORT_ERROR": msg("network.status.port_error"),
    "CLIENT_TOO_OLD": msg("network.status.client_too_old"),
    "AUTHENTICATION_REQUIRED": msg("network.status.authentication_required"),
    "INITIALIZING": msg("network.status.initializing"),
}

TYPE_LABELS: dict[str, LocalizedText] = {
    "PRIVATE": msg("network.type.private"),
    "PUBLIC": msg("network.type.public"),
}


class ServiceState(str, Enum):
    RUNNING = "running"
    STARTING = "starting"
    STOPPED = "stopped"
    UNKNOWN = "unknown"


class ErrorKind(str, Enum):
    AUTH = "auth"
    SERVICE = "service"
    PERMISSION = "permission"
    NOT_FOUND = "not_found"
    INVALID = "invalid"
    OTHER = "other"


class _LocalizedError:
    """Erro que guarda chave/parâmetros para poder ser traduzido ao vivo."""

    def __init__(self, key: str, **params: object) -> None:
        self.localized = msg(key, **params)
        super().__init__()

    def __str__(self) -> str:
        return self.localized.render()


class InvalidNetworkId(_LocalizedError, ValueError):
    """O texto informado não é um ID de rede ZeroTier válido."""


class MissingToolError(_LocalizedError, RuntimeError):
    """Algum programa necessário não foi encontrado no sistema."""


class NetworkParseError(_LocalizedError, ValueError):
    """A saída do ``zerotier-cli listnetworks`` não pôde ser interpretada."""


@dataclass(frozen=True)
class Tools:
    """Caminhos absolutos dos programas usados pelo aplicativo."""

    zerotier_cli: str | None
    systemctl: str | None
    pgrep: str | None
    sudo: str | None


@dataclass(frozen=True)
class Network:
    id: str
    name: str = ""
    status: str = ""
    type: str = ""
    assigned_addresses: tuple[str, ...] = ()
    port_device: str = ""
    mac: str = ""

    @property
    def display_name(self) -> str:
        return self.name.strip() or i18n.t("network.unnamed")

    @property
    def status_label(self) -> str:
        raw = self.status.strip()
        if not raw:
            return i18n.t("network.status.unknown")
        labeled = STATUS_LABELS.get(raw.upper())
        if labeled is not None:
            return labeled.render()
        return raw.replace("_", " ").capitalize()

    @property
    def type_label(self) -> str:
        raw = self.type.strip()
        if not raw:
            return "—"
        labeled = TYPE_LABELS.get(raw.upper())
        if labeled is not None:
            return labeled.render()
        return raw.capitalize()

    @property
    def status_tone(self) -> str:
        raw = self.status.strip().upper()
        if raw == "OK":
            return "ok"
        if raw in {"REQUESTING_CONFIGURATION", "INITIALIZING"}:
            return "warn"
        if raw:
            return "error"
        return "neutral"


@dataclass(frozen=True)
class CommandOutcome:
    ok: bool
    message: str | LocalizedText
    error_kind: ErrorKind | None = None


def discover_tools() -> Tools:
    return Tools(
        zerotier_cli=shutil.which("zerotier-cli"),
        systemctl=shutil.which("systemctl"),
        pgrep=shutil.which("pgrep"),
        sudo=shutil.which("sudo"),
    )


def normalize_network_id(raw: str) -> str:
    """Valida e normaliza um ID de rede (16 dígitos hexadecimais)."""

    value = raw.strip().lower()
    if not NETWORK_ID_PATTERN.fullmatch(value):
        raise InvalidNetworkId("error.invalid_network_id")
    return value


def is_valid_network_id(raw: str) -> bool:
    return bool(NETWORK_ID_PATTERN.fullmatch(raw.strip()))


def _effective_euid(euid: int | None) -> int:
    return os.geteuid() if euid is None else euid


def _require(path: str | None, message_key: str) -> str:
    if not path:
        raise MissingToolError(message_key)
    return path


def _privileged_prefix(tools: Tools, *, interactive: bool, euid: int) -> list[str]:
    if euid == 0:
        return []
    sudo = _require(tools.sudo, "error.missing_sudo")
    if interactive:
        return [sudo, "-A", "-p", SUDO_PROMPT, "--"]
    return [sudo, "-n", "--"]


def _zerotier_cli(tools: Tools) -> str:
    return _require(tools.zerotier_cli, "error.missing_zerotier_cli")


def service_status_command(
    tools: Tools, *, euid: int | None = None
) -> tuple[list[str], str] | None:
    """Comando sem privilégios para detectar se o serviço está ativo."""

    del euid  # mantido por simetria com os demais construtores
    if tools.systemctl:
        return [tools.systemctl, "is-active", SERVICE_UNIT], "systemctl"
    if tools.pgrep:
        return [tools.pgrep, "-x", "zerotier-one"], "pgrep"
    return None


def start_service_command(
    tools: Tools, *, interactive: bool = True, euid: int | None = None
) -> list[str]:
    prefix = _privileged_prefix(
        tools, interactive=interactive, euid=_effective_euid(euid)
    )
    systemctl = _require(tools.systemctl, "error.missing_systemctl")
    return prefix + [systemctl, "start", SERVICE_UNIT]


def list_networks_command(
    tools: Tools, *, interactive: bool = True, euid: int | None = None
) -> list[str]:
    prefix = _privileged_prefix(
        tools, interactive=interactive, euid=_effective_euid(euid)
    )
    return prefix + [_zerotier_cli(tools), "-j", "listnetworks"]


def join_network_command(
    tools: Tools,
    network_id: str,
    *,
    interactive: bool = True,
    euid: int | None = None,
) -> list[str]:
    normalized = normalize_network_id(network_id)
    prefix = _privileged_prefix(
        tools, interactive=interactive, euid=_effective_euid(euid)
    )
    return prefix + [_zerotier_cli(tools), "join", normalized]


def leave_network_command(
    tools: Tools,
    network_id: str,
    *,
    interactive: bool = True,
    euid: int | None = None,
) -> list[str]:
    normalized = normalize_network_id(network_id)
    prefix = _privileged_prefix(
        tools, interactive=interactive, euid=_effective_euid(euid)
    )
    return prefix + [_zerotier_cli(tools), "leave", normalized]


def parse_service_status(kind: str, returncode: int, stdout: str) -> ServiceState:
    if kind == "pgrep":
        return ServiceState.RUNNING if returncode == 0 else ServiceState.STOPPED
    if kind != "systemctl":
        return ServiceState.UNKNOWN
    value = ""
    if stdout.strip():
        value = stdout.strip().splitlines()[0].strip().lower()
    if value == "active":
        return ServiceState.RUNNING
    if value in {"activating", "reloading"}:
        return ServiceState.STARTING
    if value in {"inactive", "failed", "deactivating", "maintenance"}:
        return ServiceState.STOPPED
    return ServiceState.UNKNOWN


def _parse_json_networks(data: object) -> list[Network]:
    if isinstance(data, dict):
        if not (data.get("nwid") or data.get("id")):
            raise NetworkParseError("error.parse.unexpected_response")
        data = [data]
    if not isinstance(data, list):
        raise NetworkParseError("error.parse.unexpected_response")
    networks: list[Network] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        raw_id = item.get("nwid") or item.get("id") or ""
        network_id = str(raw_id).strip().lower()
        if not network_id:
            continue
        raw_addresses = item.get("assignedAddresses") or []
        if isinstance(raw_addresses, str):
            raw_addresses = [raw_addresses]
        if not isinstance(raw_addresses, list):
            raw_addresses = []
        addresses = tuple(
            str(address).strip() for address in raw_addresses if str(address).strip()
        )
        networks.append(
            Network(
                id=network_id,
                name=str(item.get("name") or "").strip(),
                status=str(item.get("status") or "").strip(),
                type=str(item.get("type") or "").strip(),
                assigned_addresses=addresses,
                port_device=str(item.get("portDeviceName") or "").strip(),
                mac=str(item.get("mac") or "").strip(),
            )
        )
    return sorted(networks, key=lambda net: (net.display_name.casefold(), net.id))


def _parse_table_networks(text: str) -> list[Network]:
    networks: list[Network] = []
    saw_line = False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line == "200 listnetworks":
            saw_line = True
            continue
        match = _TABLE_LINE.match(line)
        if not match:
            continue
        saw_line = True
        ips = tuple((match.group("ips") or "").split())
        networks.append(
            Network(
                id=match.group("nwid").lower(),
                name=match.group("name").strip(),
                status=match.group("status"),
                type=match.group("type"),
                assigned_addresses=ips,
                port_device=match.group("dev"),
                mac=match.group("mac"),
            )
        )
    if not saw_line:
        raise NetworkParseError("error.parse.networks")
    return sorted(networks, key=lambda net: (net.display_name.casefold(), net.id))


def parse_networks(output: str) -> list[Network]:
    """Interpreta a saída JSON (preferida) ou em texto de ``listnetworks``."""

    text = output.strip()
    if not text:
        return []
    if text[0] in "[{":
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise NetworkParseError("error.parse.invalid_json", detail=exc.msg) from exc
        return _parse_json_networks(data)
    return _parse_table_networks(text)


def _combined_output(stdout: str, stderr: str) -> str:
    return f"{stdout}\n{stderr}".lower()


def classify_failure(stdout: str, stderr: str, returncode: int) -> ErrorKind:
    text = _combined_output(stdout, stderr)

    auth_markers = (
        "no password was provided",
        "a password is required",
        "no askpass program specified",
        "sorry, try again",
        "incorrect password",
        "3 incorrect password attempts",
        "authentication failure",
    )
    if any(marker in text for marker in auth_markers):
        return ErrorKind.AUTH

    if any(
        marker in text
        for marker in (
            "is not in the sudoers file",
            "not allowed to execute",
            "a terminal is required",
            "askpass program",
        )
    ):
        return ErrorKind.PERMISSION

    if any(
        marker in text
        for marker in (
            "cannot connect to the local service",
            "failed to connect to the local service",
            "could not connect to the local service",
            "is zerotier-one running",
            "connection refused",
        )
    ):
        return ErrorKind.SERVICE

    if "network not found" in text or "404" in text:
        return ErrorKind.NOT_FOUND

    if any(
        marker in text
        for marker in ("401", "not authorized", "authentication required", "access denied")
    ):
        return ErrorKind.PERMISSION

    if "invalid network" in text or "invalid id" in text:
        return ErrorKind.INVALID

    del returncode
    return ErrorKind.OTHER


def _first_detail_line(
    stdout: str, stderr: str, returncode: int
) -> str | LocalizedText:
    for text in (stderr, stdout):
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line or line.lower() in {"sorry, try again.", "sorry, try again"}:
                continue
            if line.lower().startswith("usage:"):
                continue
            if len(line) > 180:
                line = line[:177] + "..."
            return line
    return msg("error.exit_code", returncode=returncode)


def describe_failure(
    stdout: str, stderr: str, returncode: int
) -> tuple[ErrorKind, LocalizedText]:
    kind = classify_failure(stdout, stderr, returncode)
    text = _combined_output(stdout, stderr)

    if kind is ErrorKind.AUTH:
        return kind, msg("error.auth_dialog")
    if kind is ErrorKind.SERVICE:
        return kind, msg("error.service_not_running")
    if kind is ErrorKind.NOT_FOUND:
        return kind, msg("error.network_not_found")
    if kind is ErrorKind.INVALID:
        detail = _first_detail_line(stdout, stderr, returncode)
        return kind, msg("error.invalid_network_id_detail", detail=detail)
    if kind is ErrorKind.PERMISSION:
        if "sudoers" in text or "not allowed to execute" in text:
            return kind, msg("error.permission_sudo")
        if "terminal is required" in text or "askpass" in text:
            return kind, msg("error.askpass_failed")
        return kind, msg("error.operation_not_authorized")

    detail = _first_detail_line(stdout, stderr, returncode)
    return kind, msg("error.command_failed", detail=detail)


def interpret_failure(returncode: int, stdout: str, stderr: str) -> CommandOutcome:
    kind, message = describe_failure(stdout, stderr, returncode)
    return CommandOutcome(ok=False, message=message, error_kind=kind)


def interpret_action(
    action: str, returncode: int, stdout: str, stderr: str
) -> CommandOutcome:
    """Interpreta o resultado de ``join``, ``leave`` ou ``start``."""

    first_line = next(
        (line.strip() for line in stdout.splitlines() if line.strip()), ""
    )
    ok = returncode == 0
    if ok and action in {"join", "leave"} and first_line[:3].isdigit():
        ok = first_line.startswith("200")
    if ok:
        messages = {
            "join": msg("action_result.join"),
            "leave": msg("action_result.leave"),
            "start": msg("action_result.start"),
        }
        return CommandOutcome(
            ok=True, message=messages.get(action, msg("action_result.generic"))
        )
    return interpret_failure(returncode, stdout, stderr)
