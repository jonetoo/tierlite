"""Servidores ZeroTier salvos localmente (redes usadas manualmente).

Os registros ficam em ``servers.json`` no diretório de configuração do
aplicativo (respeitando ``XDG_CONFIG_HOME``). O arquivo guarda apenas o ID da
rede, o último nome conhecido e a data do último uso; nenhuma senha ou dado do
``sudo`` é armazenado.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from .preferences import config_dir
from .zerotier import InvalidNetworkId, normalize_network_id

_FORMAT_VERSION = 1
_EPOCH = datetime.min.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class SavedServer:
    """Uma rede ZeroTier conectada manualmente pelo usuário."""

    id: str
    name: str = ""
    last_used: str = ""


def servers_path() -> Path:
    return config_dir() / "servers.json"


def _now_iso(now: datetime | None = None) -> str:
    value = now or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    value = value.astimezone(timezone.utc)
    return value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _parse_last_used(value: str) -> datetime:
    text = value.strip()
    if not text:
        return _EPOCH
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return _EPOCH
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _clean_name(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def load_servers(path: Path | None = None) -> list[SavedServer]:
    """Lê os servidores salvos, ignorando entradas inválidas ou corrompidas."""

    target = path or servers_path()
    try:
        raw = target.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return []
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return []
    if isinstance(data, dict):
        items = data.get("servers")
    elif isinstance(data, list):
        items = data
    else:
        return []
    if not isinstance(items, list):
        return []

    records: list[SavedServer] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        raw_id = item.get("id") or item.get("nwid") or ""
        try:
            network_id = normalize_network_id(str(raw_id))
        except InvalidNetworkId:
            continue
        records.append(
            SavedServer(
                id=network_id,
                name=_clean_name(item.get("name")),
                last_used=str(item.get("last_used") or "").strip(),
            )
        )

    # Mais recentes primeiro; entradas sem data válida vão para o fim,
    # preservando a ordem original do arquivo.
    records.sort(key=lambda server: _parse_last_used(server.last_used), reverse=True)
    unique: list[SavedServer] = []
    seen: set[str] = set()
    for server in records:
        if server.id in seen:
            continue
        seen.add(server.id)
        unique.append(server)
    return unique


def save_servers(
    servers: Sequence[SavedServer], path: Path | None = None
) -> bool:
    """Grava os servidores de forma atômica, com permissão restrita (0600)."""

    target = path or servers_path()
    serialized: list[dict[str, str]] = []
    seen: set[str] = set()
    for server in servers:
        try:
            network_id = normalize_network_id(server.id)
        except InvalidNetworkId:
            continue
        if network_id in seen:
            continue
        seen.add(network_id)
        serialized.append(
            {
                "id": network_id,
                "name": _clean_name(server.name),
                "last_used": str(server.last_used or "").strip(),
            }
        )
    payload = {"version": _FORMAT_VERSION, "servers": serialized}
    temp_name: str | None = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, temp_name = tempfile.mkstemp(
            prefix=".servers-", suffix=".tmp", dir=str(target.parent)
        )
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temp_name, 0o600)
        os.replace(temp_name, target)
        temp_name = None
    except OSError:
        if temp_name is not None:
            try:
                os.unlink(temp_name)
            except OSError:
                pass
        return False
    return True


def remember_server(
    servers: Sequence[SavedServer],
    network_id: str,
    *,
    name: str | None = None,
    now: datetime | None = None,
) -> list[SavedServer]:
    """Adiciona ou move a rede para o topo, atualizando data e nome conhecido."""

    normalized = normalize_network_id(network_id)
    existing = next((server for server in servers if server.id == normalized), None)
    cleaned_name = _clean_name(name)
    if not cleaned_name and existing is not None:
        cleaned_name = existing.name
    record = SavedServer(
        id=normalized,
        name=cleaned_name,
        last_used=_now_iso(now),
    )
    return [record] + [
        server for server in servers if server.id != normalized
    ]


def update_server_name(
    servers: Sequence[SavedServer], network_id: str, name: str
) -> tuple[list[SavedServer], bool]:
    """Atualiza o último nome conhecido sem alterar a ordem da lista."""

    cleaned = _clean_name(name)
    if not cleaned:
        return list(servers), False
    normalized = network_id.strip().lower()
    changed = False
    updated: list[SavedServer] = []
    for server in servers:
        if server.id == normalized and server.name != cleaned:
            updated.append(replace(server, name=cleaned))
            changed = True
        else:
            updated.append(server)
    return updated, changed


def forget_server(
    servers: Sequence[SavedServer], network_id: str
) -> list[SavedServer]:
    """Remove a rede da lista, preservando a ordem das demais."""

    normalized = network_id.strip().lower()
    return [server for server in servers if server.id != normalized]
