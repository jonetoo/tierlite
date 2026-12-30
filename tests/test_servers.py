"""Testes da persistência local dos servidores ZeroTier salvos."""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tierlite.core import servers  # noqa: E402
from tierlite.core.servers import SavedServer  # noqa: E402
from tierlite.core.zerotier import InvalidNetworkId  # noqa: E402

ID_A = "8056c2e21c000001"
ID_B = "8056c2e21c000002"
ID_C = "8056c2e21c000003"


class ServersStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self._old_env = os.environ.copy()
        self.addCleanup(self._restore_env)
        self._tmp = tempfile.TemporaryDirectory(prefix="ztgui-servers-")
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        os.environ["XDG_CONFIG_HOME"] = str(self.base)
        self.path = self.base / "tierlite" / "servers.json"

    def _restore_env(self) -> None:
        os.environ.clear()
        os.environ.update(self._old_env)

    def test_path_respects_xdg_config_home(self) -> None:
        self.assertEqual(servers.servers_path(), self.path)

    def test_roundtrip_is_atomic_and_private(self) -> None:
        records = [
            SavedServer(
                id=ID_B,
                name="Rede Ação",
                last_used="2026-12-29T12:00:00.000000Z",
            ),
            SavedServer(
                id=ID_A,
                name="",
                last_used="2026-12-28T12:00:00.000000Z",
            ),
        ]
        self.assertTrue(servers.save_servers(records))
        self.assertEqual(servers.load_servers(), records)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(
            [entry.name for entry in self.path.parent.iterdir()],
            ["servers.json"],
        )
        content = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(content["version"], 1)
        self.assertEqual(
            content["servers"],
            [
                {
                    "id": ID_B,
                    "name": "Rede Ação",
                    "last_used": "2026-12-29T12:00:00.000000Z",
                },
                {
                    "id": ID_A,
                    "name": "",
                    "last_used": "2026-12-28T12:00:00.000000Z",
                },
            ],
        )

    def test_load_tolerates_missing_or_corrupt_files(self) -> None:
        self.assertEqual(servers.load_servers(), [])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for content in (
            "{not json",
            '"texto"',
            '{"servers": "não é lista"}',
            "[1, 2, 3]",
            '{"servers": [{"id": "curto", "name": "x"}]}',
        ):
            with self.subTest(content=content):
                self.path.write_text(content, encoding="utf-8")
                self.assertEqual(servers.load_servers(), [])
        self.path.write_bytes(b"\xff\xfe\x00")
        self.assertEqual(servers.load_servers(), [])

    def test_load_sorts_recent_first_dedupes_and_ignores_invalid(self) -> None:
        payload = {
            "version": 1,
            "servers": [
                {"id": ID_A, "name": "Antiga", "last_used": "2026-12-27T10:00:00Z"},
                {"id": "nao-e-id", "name": "Inválida", "last_used": "2026-12-30T10:00:00Z"},
                {"id": ID_B, "name": "Sem data", "last_used": "data inválida"},
                {"id": ID_A, "name": "Recente", "last_used": "2026-12-29T10:00:00Z"},
                {"id": ID_C.upper(), "name": "  Com espaços  ", "last_used": "2026-12-28T10:00:00+00:00"},
                "item inválido",
            ],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(payload), encoding="utf-8")
        loaded = servers.load_servers()
        self.assertEqual([server.id for server in loaded], [ID_A, ID_C, ID_B])
        self.assertEqual(loaded[0].name, "Recente")
        self.assertEqual(loaded[1].name, "Com espaços")
        self.assertEqual(loaded[2].name, "Sem data")

    def test_save_skips_invalid_and_duplicate_entries(self) -> None:
        records = [
            SavedServer(id=ID_A.upper(), name=" Primeira ", last_used="1"),
            SavedServer(id="invalido", name="Ignorada", last_used="2"),
            SavedServer(id=ID_A, name="Duplicada", last_used="3"),
            SavedServer(id=ID_B, last_used=""),
        ]
        self.assertTrue(servers.save_servers(records))
        loaded = servers.load_servers()
        self.assertEqual([server.id for server in loaded], [ID_A, ID_B])
        self.assertEqual(loaded[0].name, "Primeira")
        self.assertEqual(loaded[1].name, "")

    def test_save_failure_returns_false_without_raising(self) -> None:
        blocked = self.base / "arquivo"
        blocked.write_text("não é diretório", encoding="utf-8")
        self.assertFalse(
            servers.save_servers([SavedServer(id=ID_A)], blocked / "servers.json")
        )

    def test_remember_moves_to_front_preserves_name_and_dedupes(self) -> None:
        t1 = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)
        t2 = datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc)
        t3 = datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc)

        items = servers.remember_server([], ID_A, name="Rede A", now=t1)
        items = servers.remember_server(items, ID_B, name="Rede B", now=t2)
        self.assertEqual([server.id for server in items], [ID_B, ID_A])

        items = servers.remember_server(items, ID_A.upper(), name="", now=t3)
        self.assertEqual([server.id for server in items], [ID_A, ID_B])
        self.assertEqual(items[0].name, "Rede A")
        self.assertEqual(items[0].last_used, "2026-12-29T10:00:00.000000Z")
        self.assertEqual(len(items), 2)

        items = servers.remember_server(items, ID_A, name="Nome novo", now=t3)
        self.assertEqual(items[0].name, "Nome novo")
        self.assertEqual(len(items), 2)

    def test_remember_rejects_invalid_id(self) -> None:
        with self.assertRaises(InvalidNetworkId):
            servers.remember_server([], "1234")

    def test_update_name_keeps_order_and_ignores_empty(self) -> None:
        items = [
            SavedServer(id=ID_B, name="Rede B", last_used="2026-12-29T10:00:00Z"),
            SavedServer(id=ID_A, name="", last_used="2026-12-28T10:00:00Z"),
        ]
        updated, changed = servers.update_server_name(items, ID_A, "  Rede A  ")
        self.assertTrue(changed)
        self.assertEqual([server.id for server in updated], [ID_B, ID_A])
        self.assertEqual(updated[1].name, "Rede A")

        same, changed = servers.update_server_name(updated, ID_A, "Rede A")
        self.assertFalse(changed)
        self.assertEqual(same, updated)

        unchanged, changed = servers.update_server_name(updated, ID_B, "   ")
        self.assertFalse(changed)
        self.assertEqual(unchanged, updated)

        unknown, changed = servers.update_server_name(updated, ID_C, "Outra")
        self.assertFalse(changed)
        self.assertEqual(unknown, updated)

    def test_forget_removes_only_the_selected_server(self) -> None:
        items = [
            SavedServer(id=ID_C),
            SavedServer(id=ID_B),
            SavedServer(id=ID_A),
        ]
        remaining = servers.forget_server(items, ID_B.upper())
        self.assertEqual([server.id for server in remaining], [ID_C, ID_A])
        self.assertEqual(servers.forget_server(remaining, "inexistente"), remaining)

    def test_legacy_servers_file_is_migrated_privately(self) -> None:
        legacy = self.base / "zerotier-gui"
        legacy.mkdir()
        legacy_file = legacy / "servers.json"
        legacy_file.write_text(
            json.dumps(
                {
                    "version": 1,
                    "servers": [
                        {
                            "id": ID_A,
                            "name": "Rede antiga",
                            "last_used": "2026-12-29T12:00:00.000000Z",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        loaded = servers.load_servers()
        self.assertEqual([server.id for server in loaded], [ID_A])
        self.assertEqual(loaded[0].name, "Rede antiga")
        self.assertTrue(self.path.is_file())
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertTrue(legacy_file.is_file())


if __name__ == "__main__":
    unittest.main()
