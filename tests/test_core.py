"""Testes unitários do núcleo (sem Qt)."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ["ZEROTIER_GUI_LANG"] = "pt_BR"

from zerotier_gui.core import i18n  # noqa: E402
from zerotier_gui.core.zerotier import (  # noqa: E402
    SUDO_PROMPT,
    CommandOutcome,
    ErrorKind,
    InvalidNetworkId,
    MissingToolError,
    Network,
    NetworkParseError,
    ServiceState,
    Tools,
    classify_failure,
    describe_failure,
    interpret_action,
    interpret_failure,
    is_valid_network_id,
    join_network_command,
    leave_network_command,
    list_networks_command,
    normalize_network_id,
    parse_networks,
    parse_service_status,
    service_status_command,
    start_service_command,
)

def setUpModule() -> None:
    i18n.set_language("pt_BR")


TOOLS = Tools(
    zerotier_cli="/usr/bin/zerotier-cli",
    systemctl="/usr/bin/systemctl",
    pgrep="/usr/bin/pgrep",
    sudo="/usr/bin/sudo",
)

JSON_NETWORKS = """[
  {
    "nwid": "8056c2e21c000001",
    "name": "Minha Rede",
    "status": "OK",
    "type": "PRIVATE",
    "mac": "aa:bb:cc:dd:ee:ff",
    "portDeviceName": "zt0",
    "assignedAddresses": ["10.147.17.5/24"]
  },
  {
    "nwid": "0123456789ABCDEF",
    "name": "",
    "status": "REQUESTING_CONFIGURATION",
    "type": "PUBLIC",
    "assignedAddresses": []
  }
]"""

TABLE_NETWORKS = """200 listnetworks 8056c2e21c000001 Minha Rede aa:bb:cc:dd:ee:ff OK PRIVATE zt0 10.147.17.5/24 10.147.17.6/24
200 listnetworks 0123456789abcdef OutraRede 11:22:33:44:55:66 REQUESTING_CONFIGURATION PUBLIC zt1
"""


class NetworkIdTests(unittest.TestCase):
    def test_accepts_and_normalizes_valid_id(self) -> None:
        self.assertEqual(normalize_network_id("  8056C2E21C000001\n"), "8056c2e21c000001")
        self.assertTrue(is_valid_network_id("0123456789abcdef"))

    def test_rejects_invalid_ids(self) -> None:
        for value in ("", "123", "zzzzzzzzzzzzzzzz", "8056c2e21c0000011", "8056-c2e2-1c00-0001"):
            with self.subTest(value=value):
                with self.assertRaises(InvalidNetworkId):
                    normalize_network_id(value)
                self.assertFalse(is_valid_network_id(value))


class CommandBuilderTests(unittest.TestCase):
    def test_service_status_prefers_systemctl(self) -> None:
        command = service_status_command(TOOLS)
        self.assertEqual(
            command, (["/usr/bin/systemctl", "is-active", "zerotier-one.service"], "systemctl")
        )

    def test_service_status_falls_back_to_pgrep(self) -> None:
        tools = Tools(None, None, "/usr/bin/pgrep", "/usr/bin/sudo")
        command = service_status_command(tools)
        self.assertEqual(command, (["/usr/bin/pgrep", "-x", "zerotier-one"], "pgrep"))
        self.assertIsNone(service_status_command(Tools(None, None, None, "/usr/bin/sudo")))

    def test_interactive_join_uses_sudo_askpass(self) -> None:
        command = join_network_command(TOOLS, "8056C2E21C000001", euid=1000)
        self.assertEqual(
            command,
            [
                "/usr/bin/sudo",
                "-A",
                "-p",
                SUDO_PROMPT,
                "--",
                "/usr/bin/zerotier-cli",
                "join",
                "8056c2e21c000001",
            ],
        )

    def test_root_commands_do_not_use_sudo(self) -> None:
        tools = Tools("/usr/bin/zerotier-cli", "/usr/bin/systemctl", None, None)
        self.assertEqual(
            join_network_command(tools, "8056c2e21c000001", euid=0),
            ["/usr/bin/zerotier-cli", "join", "8056c2e21c000001"],
        )
        self.assertEqual(
            list_networks_command(tools, interactive=False, euid=0),
            ["/usr/bin/zerotier-cli", "-j", "listnetworks"],
        )

    def test_noninteractive_list_is_passwordless(self) -> None:
        command = list_networks_command(TOOLS, interactive=False, euid=1000)
        self.assertEqual(
            command,
            [
                "/usr/bin/sudo",
                "-n",
                "--",
                "/usr/bin/zerotier-cli",
                "-j",
                "listnetworks",
            ],
        )

    def test_leave_command(self) -> None:
        command = leave_network_command(TOOLS, "0123456789abcdef", euid=1000)
        self.assertEqual(command[-3:], ["/usr/bin/zerotier-cli", "leave", "0123456789abcdef"])
        self.assertIn("-A", command)

    def test_start_service_command(self) -> None:
        command = start_service_command(TOOLS, interactive=True, euid=1000)
        self.assertEqual(
            command,
            ["/usr/bin/sudo", "-A", "-p", SUDO_PROMPT, "--", "/usr/bin/systemctl", "start", "zerotier-one.service"],
        )

    def test_missing_tools(self) -> None:
        no_cli = Tools(None, "/usr/bin/systemctl", "/usr/bin/pgrep", "/usr/bin/sudo")
        with self.assertRaises(MissingToolError):
            list_networks_command(no_cli, euid=1000)
        no_sudo = Tools("/usr/bin/zerotier-cli", "/usr/bin/systemctl", None, None)
        with self.assertRaises(MissingToolError):
            join_network_command(no_sudo, "8056c2e21c000001", euid=1000)
        with self.assertRaises(MissingToolError):
            start_service_command(Tools("/usr/bin/zerotier-cli", None, None, "/usr/bin/sudo"), euid=1000)

    def test_invalid_id_is_rejected_before_building_command(self) -> None:
        with self.assertRaises(InvalidNetworkId):
            join_network_command(TOOLS, "abc", euid=1000)


class ServiceParsingTests(unittest.TestCase):
    def test_systemctl_states(self) -> None:
        self.assertIs(parse_service_status("systemctl", 0, "active\n"), ServiceState.RUNNING)
        self.assertIs(parse_service_status("systemctl", 3, "activating\n"), ServiceState.STARTING)
        self.assertIs(parse_service_status("systemctl", 3, "reloading\n"), ServiceState.STARTING)
        self.assertIs(parse_service_status("systemctl", 3, "inactive\n"), ServiceState.STOPPED)
        self.assertIs(parse_service_status("systemctl", 3, "failed\n"), ServiceState.STOPPED)
        self.assertIs(parse_service_status("systemctl", 1, ""), ServiceState.UNKNOWN)
        self.assertIs(parse_service_status("systemctl", 4, "unknown\n"), ServiceState.UNKNOWN)

    def test_pgrep_states(self) -> None:
        self.assertIs(parse_service_status("pgrep", 0, "1234\n"), ServiceState.RUNNING)
        self.assertIs(parse_service_status("pgrep", 1, ""), ServiceState.STOPPED)


class NetworkParsingTests(unittest.TestCase):
    def test_empty_output(self) -> None:
        self.assertEqual(parse_networks(""), [])
        self.assertEqual(parse_networks("[]"), [])

    def test_json_output(self) -> None:
        networks = parse_networks(JSON_NETWORKS)
        self.assertEqual([net.display_name for net in networks], ["Minha Rede", "Rede sem nome"])
        by_id = {net.id: net for net in networks}

        first = by_id["8056c2e21c000001"]
        self.assertEqual(first.name, "Minha Rede")
        self.assertEqual(first.status_label, "Conectado")
        self.assertEqual(first.type_label, "Privada")
        self.assertEqual(first.status_tone, "ok")
        self.assertEqual(first.assigned_addresses, ("10.147.17.5/24",))
        self.assertEqual(first.port_device, "zt0")

        second = by_id["0123456789abcdef"]
        self.assertEqual(second.display_name, "Rede sem nome")
        self.assertEqual(second.status_label, "Solicitando configuração")
        self.assertEqual(second.type_label, "Pública")
        self.assertEqual(second.status_tone, "warn")
        self.assertEqual(second.assigned_addresses, ())

    def test_table_output(self) -> None:
        networks = parse_networks(TABLE_NETWORKS)
        self.assertEqual(len(networks), 2)
        names = [net.name for net in networks]
        self.assertIn("Minha Rede", names)
        minha = next(net for net in networks if net.id == "8056c2e21c000001")
        self.assertEqual(minha.name, "Minha Rede")
        self.assertEqual(minha.assigned_addresses, ("10.147.17.5/24", "10.147.17.6/24"))
        outra = next(net for net in networks if net.id == "0123456789abcdef")
        self.assertEqual(outra.status, "REQUESTING_CONFIGURATION")
        self.assertEqual(outra.port_device, "zt1")

    def test_unknown_status_and_type_are_friendly(self) -> None:
        net = Network(id="8056c2e21c000001", status="ACCESS_DENIED", type="CUSTOM")
        self.assertEqual(net.status_label, "Acesso negado")
        self.assertEqual(net.status_tone, "error")
        self.assertEqual(net.type_label, "Custom")
        self.assertEqual(Network(id="8056c2e21c000001").type_label, "—")

    def test_invalid_outputs_raise(self) -> None:
        with self.assertRaises(NetworkParseError):
            parse_networks("[{quebrado]")
        with self.assertRaises(NetworkParseError):
            parse_networks("saida que nao e do zerotier")
        with self.assertRaises(NetworkParseError):
            parse_networks('{"nao": "e uma lista"}')


class FailureInterpretationTests(unittest.TestCase):
    def test_successful_actions(self) -> None:
        join = interpret_action("join", 0, "200 join OK\n", "")
        self.assertTrue(join.ok)
        self.assertIsNone(join.error_kind)
        self.assertEqual(str(join.message), "Solicitação de conexão enviada.")
        leave = interpret_action("leave", 0, "200 leave OK\n", "")
        self.assertTrue(leave.ok)
        self.assertEqual(str(leave.message), "Rede desconectada.")
        start = interpret_action("start", 0, "", "")
        self.assertTrue(start.ok)
        self.assertEqual(str(start.message), "Serviço iniciado.")
        self.assertIsInstance(join, CommandOutcome)

    def test_join_error_with_zero_exit_code(self) -> None:
        outcome = interpret_action("join", 0, "401 join failed\n", "")
        self.assertFalse(outcome.ok)
        self.assertIs(outcome.error_kind, ErrorKind.PERMISSION)

    def test_sudo_cancel_is_auth(self) -> None:
        stderr = "sudo: no password was provided\nsudo: a password is required\n"
        self.assertIs(classify_failure("", stderr, 1), ErrorKind.AUTH)
        outcome = interpret_action("join", 1, "", stderr)
        self.assertFalse(outcome.ok)
        self.assertIs(outcome.error_kind, ErrorKind.AUTH)
        self.assertIn("Autenticação", str(outcome.message))

    def test_service_unreachable(self) -> None:
        stderr = "Error connecting to the ZeroTier service: Is zerotier-one running?\n"
        self.assertIs(classify_failure("", stderr, 1), ErrorKind.SERVICE)
        self.assertIn(
            "não está em execução", str(describe_failure("", stderr, 1)[1])
        )

    def test_network_not_found(self) -> None:
        self.assertIs(classify_failure("404 network not found", "", 1), ErrorKind.NOT_FOUND)
        outcome = interpret_failure(1, "404 network not found", "")
        self.assertEqual(str(outcome.message), "Rede não encontrada.")

    def test_other_error_includes_detail(self) -> None:
        stderr = "Failed to start zerotier-one.service: Unit zerotier-one.service not found.\n"
        outcome = interpret_failure(5, "", stderr)
        self.assertFalse(outcome.ok)
        self.assertIs(outcome.error_kind, ErrorKind.OTHER)
        self.assertIn("Unit zerotier-one.service not found", str(outcome.message))


if __name__ == "__main__":
    unittest.main()
