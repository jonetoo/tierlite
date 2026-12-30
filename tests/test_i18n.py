"""Testes de internacionalização (pt_BR, en, es)."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tierlite.core import i18n, preferences  # noqa: E402
from tierlite.core.zerotier import (  # noqa: E402
    SUDO_PROMPT,
    InvalidNetworkId,
    Network,
    interpret_action,
    normalize_network_id,
)

try:
    from PySide6.QtWidgets import QApplication

    from tierlite.ui.askpass import AskpassDialog, _dialog_message

    HAS_QT = True
except ImportError:  # pragma: no cover - ambiente sem PySide6
    HAS_QT = False


class I18nTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._old_env = os.environ.copy()
        self.addCleanup(self._restore_env)
        self._tmp = tempfile.TemporaryDirectory(prefix="ztgui-i18n-")
        self.addCleanup(self._tmp.cleanup)
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        for key in (
            "TIERLITE_LANG",
            "TIERLITE_THEME",
            "ZEROTIER_GUI_LANG",
            "ZEROTIER_GUI_THEME",
            "LC_ALL",
            "LC_MESSAGES",
            "LANGUAGE",
            "LANG",
        ):
            os.environ.pop(key, None)
        i18n.reset_language()

    def _restore_env(self) -> None:
        os.environ.clear()
        os.environ.update(self._old_env)
        i18n.reset_language()


class CatalogTests(unittest.TestCase):
    def test_catalogs_share_keys_and_placeholders(self) -> None:
        english = i18n.CATALOGS["en"]
        self.assertEqual(set(i18n.CATALOGS), {"pt_BR", "en", "es"})
        for language, catalog in i18n.CATALOGS.items():
            with self.subTest(language=language):
                self.assertEqual(set(catalog), set(english))
                for key, value in catalog.items():
                    self.assertTrue(value.strip(), key)
                    self.assertEqual(
                        i18n.field_names(value),
                        i18n.field_names(english[key]),
                        key,
                    )

    def test_native_names_and_short_codes(self) -> None:
        self.assertEqual(
            i18n.LANGUAGE_NAMES,
            {"pt_BR": "Português (Brasil)", "en": "English", "es": "Español"},
        )
        self.assertEqual(
            i18n.LANGUAGE_SHORT_CODES, {"pt_BR": "PT", "en": "EN", "es": "ES"}
        )

    def test_missing_key_falls_back_to_key(self) -> None:
        i18n.set_language("en")
        self.assertEqual(i18n.t("nao.existe"), "nao.existe")
        self.assertEqual(
            i18n.t("theme.button", label="Test"), "Theme: Test"
        )


class LanguageDetectionTests(I18nTestBase):
    def test_parse_language_aliases_and_locales(self) -> None:
        for value, expected in (
            ("pt", "pt_BR"),
            ("pt_BR", "pt_BR"),
            ("pt-BR", "pt_BR"),
            ("pt_BR.UTF-8", "pt_BR"),
            ("pt_BR@euro", "pt_BR"),
            ("Português", "pt_BR"),
            ("en", "en"),
            ("en_US.UTF-8", "en"),
            ("English", "en"),
            ("es", "es"),
            ("es_ES.UTF-8", "es"),
            ("español", "es"),
        ):
            with self.subTest(value=value):
                self.assertEqual(i18n.parse_language(value), expected)
        for value in (None, "", "C", "POSIX", "fr_FR.UTF-8", "de"):
            with self.subTest(value=value):
                self.assertIsNone(i18n.parse_language(value))

    def test_parse_language_mode(self) -> None:
        self.assertEqual(i18n.parse_language_mode("system"), "system")
        self.assertEqual(i18n.parse_language_mode("Sistema"), "system")
        self.assertEqual(i18n.parse_language_mode("auto"), "system")
        self.assertEqual(i18n.parse_language_mode("pt"), "pt_BR")
        self.assertEqual(i18n.parse_language_mode("en_US"), "en")
        self.assertEqual(i18n.parse_language_mode("es"), "es")
        self.assertIsNone(i18n.parse_language_mode("klingon"))
        self.assertIsNone(i18n.parse_language_mode(None))

    def test_system_language_locale_precedence(self) -> None:
        self.assertEqual(i18n.system_language({}), "en")
        self.assertEqual(i18n.system_language({"LANG": "pt_BR.UTF-8"}), "pt_BR")
        self.assertEqual(i18n.system_language({"LANG": "es_MX.UTF-8"}), "es")
        self.assertEqual(
            i18n.system_language(
                {"LC_ALL": "es_ES.UTF-8", "LANG": "pt_BR.UTF-8"}
            ),
            "es",
        )
        self.assertEqual(
            i18n.system_language(
                {"LC_MESSAGES": "pt_BR.UTF-8", "LANG": "en_US.UTF-8"}
            ),
            "pt_BR",
        )
        self.assertEqual(
            i18n.system_language(
                {
                    "LANG": "fr_FR.UTF-8",
                    "LANGUAGE": "pt_BR:en",
                }
            ),
            "pt_BR",
        )
        self.assertEqual(
            i18n.system_language({"LANG": "fr_FR.UTF-8", "LC_ALL": "C.UTF-8"}),
            "en",
        )

    def test_initial_language_mode_priority(self) -> None:
        self.assertEqual(i18n.initial_language_mode(), "system")
        os.environ["LANG"] = "es_ES.UTF-8"
        self.assertEqual(i18n.initial_language(), "es")

        preferences.save_language_mode("en")
        self.assertEqual(i18n.initial_language_mode(), "en")
        self.assertEqual(i18n.initial_language(), "en")

        os.environ["TIERLITE_LANG"] = "pt"
        self.assertEqual(i18n.initial_language_mode(), "pt_BR")
        self.assertEqual(i18n.initial_language(), "pt_BR")

        os.environ["TIERLITE_LANG"] = "invalid"
        self.assertEqual(i18n.initial_language_mode(), "en")

        os.environ["TIERLITE_LANG"] = "system"
        self.assertEqual(i18n.initial_language_mode(), "system")
        self.assertEqual(i18n.initial_language(), "es")

    def test_legacy_language_env_is_fallback_and_new_value_wins(self) -> None:
        os.environ["ZEROTIER_GUI_LANG"] = "es"
        self.assertEqual(i18n.initial_language_mode(), "es")
        os.environ["TIERLITE_LANG"] = "pt"
        self.assertEqual(i18n.initial_language_mode(), "pt_BR")

    def test_language_and_theme_preferences_do_not_overwrite_each_other(self) -> None:
        preferences.save_theme_mode("dark")
        preferences.save_language_mode("es")
        self.assertEqual(preferences.load_theme_mode(), "dark")
        self.assertEqual(preferences.load_language_mode(), "es")
        content = preferences.settings_path().read_text(encoding="utf-8")
        self.assertIn("theme = dark", content)
        self.assertIn("language = es", content)

        preferences.save_theme_mode("light")
        self.assertEqual(preferences.load_theme_mode(), "light")
        self.assertEqual(preferences.load_language_mode(), "es")
        content = preferences.settings_path().read_text(encoding="utf-8")
        self.assertIn("theme = light", content)
        self.assertIn("language = es", content)

        preferences.save_language_mode("pt_BR")
        self.assertEqual(preferences.load_theme_mode(), "light")
        self.assertEqual(preferences.load_language_mode(), "pt_BR")

        preferences.save_language_mode("invalid")
        self.assertEqual(preferences.load_language_mode(), "pt_BR")
        preferences.save_language_mode("system")
        self.assertEqual(preferences.load_language_mode(), "system")

        preferences.settings_path().write_text(
            "[ui]\nlanguage = klingon\ntheme = dark\n", encoding="utf-8"
        )
        self.assertEqual(preferences.load_language_mode(), "system")
        self.assertEqual(preferences.load_theme_mode(), "dark")


class LocalizedTextTests(I18nTestBase):
    def test_t_and_localized_text_follow_language_switch(self) -> None:
        i18n.set_language("pt_BR")
        text = i18n.msg(
            "banner.start_failed", error=i18n.msg("error.service_not_running")
        )
        self.assertIn("Não foi possível iniciar o serviço", str(text))
        self.assertIn("não está em execução", str(text))

        i18n.set_language("en")
        self.assertEqual(
            str(text),
            "Could not start the service: The ZeroTier service is not running.",
        )
        i18n.set_language("es")
        self.assertEqual(
            str(text),
            "No se pudo iniciar el servicio: El servicio de ZeroTier no está en ejecución.",
        )

    def test_core_labels_exceptions_and_outcomes_translate_live(self) -> None:
        network = Network(id="8056c2e21c000001", status="ACCESS_DENIED", type="PRIVATE")
        unnamed = Network(id="8056c2e21c000001")
        outcome = interpret_action("start", 0, "", "")
        with self.assertRaises(InvalidNetworkId) as ctx:
            normalize_network_id("bad")

        i18n.set_language("pt_BR")
        self.assertEqual(network.status_label, "Acesso negado")
        self.assertEqual(network.type_label, "Privada")
        self.assertEqual(unnamed.display_name, "Rede sem nome")
        self.assertEqual(str(outcome.message), "Serviço iniciado.")
        self.assertIn("16 caracteres", str(ctx.exception))

        i18n.set_language("en")
        self.assertEqual(network.status_label, "Access denied")
        self.assertEqual(network.type_label, "Private")
        self.assertEqual(unnamed.display_name, "Unnamed network")
        self.assertEqual(str(outcome.message), "Service started.")
        self.assertIn("16 hexadecimal characters", str(ctx.exception))

        i18n.set_language("es")
        self.assertEqual(network.status_label, "Acceso denegado")
        self.assertEqual(network.type_label, "Privada")
        self.assertEqual(unnamed.display_name, "Red sin nombre")
        self.assertEqual(str(outcome.message), "Servicio iniciado.")
        self.assertIn("16 caracteres hexadecimales", str(ctx.exception))


@unittest.skipUnless(HAS_QT, "PySide6 não instalado")
class AskpassI18nTests(I18nTestBase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication(["tierlite-test"])

    def test_askpass_dialog_texts_and_live_retranslate(self) -> None:
        i18n.set_language("pt_BR")
        self.assertEqual(
            _dialog_message(SUDO_PROMPT),
            "Digite sua senha para autorizar a operação no ZeroTier.",
        )
        dialog = AskpassDialog(SUDO_PROMPT)
        self.addCleanup(dialog.deleteLater)
        self.assertEqual(dialog.windowTitle(), "Autenticação necessária")
        self.assertEqual(dialog._title_label.text(), "Senha de administrador")
        self.assertEqual(dialog.password_edit.placeholderText(), "Digite sua senha")
        self.assertEqual(dialog._cancel_button.text(), "Cancelar")
        self.assertEqual(dialog._ok_button.text(), "Continuar")
        self.assertIn("autorizar a operação", dialog._message_label.text())

        i18n.set_language("en")
        dialog.retranslate()
        self.assertEqual(dialog.windowTitle(), "Authentication required")
        self.assertEqual(dialog._title_label.text(), "Administrator password")
        self.assertEqual(dialog.password_edit.placeholderText(), "Enter your password")
        self.assertEqual(dialog._cancel_button.text(), "Cancel")
        self.assertEqual(dialog._ok_button.text(), "Continue")
        self.assertIn("authorize the ZeroTier operation", dialog._message_label.text())

        i18n.set_language("es")
        dialog.retranslate()
        self.assertEqual(dialog.windowTitle(), "Autenticación requerida")
        self.assertEqual(dialog._title_label.text(), "Contraseña de administrador")
        self.assertEqual(
            dialog.password_edit.placeholderText(), "Introduce tu contraseña"
        )
        self.assertEqual(dialog._cancel_button.text(), "Cancelar")
        self.assertEqual(dialog._ok_button.text(), "Continuar")
        self.assertIn("autorizar la operación", dialog._message_label.text())
        self.assertEqual(_dialog_message("Custom prompt"), "Custom prompt")
        self.assertEqual(
            _dialog_message(""), i18n.t("askpass.default_message")
        )
        self.assertEqual(
            _dialog_message(SUDO_PROMPT), i18n.t("askpass.prompt_message")
        )
        self.assertEqual(
            _dialog_message("Senha de administrador:"),
            i18n.t("askpass.prompt_message"),
        )


if __name__ == "__main__":
    unittest.main()
