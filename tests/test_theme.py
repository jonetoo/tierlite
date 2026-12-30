"""Testes de preferências e detecção do tema claro/escuro."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tierlite.core import preferences  # noqa: E402

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication

    from tierlite.ui import theme

    HAS_QT = True
except ImportError:  # pragma: no cover - ambiente sem PySide6
    HAS_QT = False


class PreferencesTests(unittest.TestCase):
    def setUp(self) -> None:
        self._old_env = os.environ.copy()
        self.addCleanup(self._restore_env)
        self._tmp = tempfile.TemporaryDirectory(prefix="ztgui-prefs-")
        self.addCleanup(self._tmp.cleanup)
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        os.environ.pop("TIERLITE_THEME", None)
        os.environ.pop("ZEROTIER_GUI_THEME", None)
        self.base = Path(self._tmp.name)

    def _restore_env(self) -> None:
        os.environ.clear()
        os.environ.update(self._old_env)

    def test_default_is_system_and_path_is_xdg(self) -> None:
        self.assertEqual(preferences.load_theme_mode(), "system")
        self.assertEqual(preferences.initial_theme_mode(), "system")
        self.assertEqual(
            preferences.settings_path(),
            self.base / "tierlite" / "settings.ini",
        )

    def test_save_and_load_roundtrip(self) -> None:
        for mode in ("dark", "light", "system"):
            preferences.save_theme_mode(mode)
            self.assertEqual(preferences.load_theme_mode(), mode)
            content = preferences.settings_path().read_text(encoding="utf-8")
            self.assertIn(f"theme = {mode}", content)
        self.assertTrue(preferences.settings_path().is_file())

    def test_invalid_saved_value_falls_back_to_system(self) -> None:
        path = preferences.settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("[ui]\ntheme = neon\n", encoding="utf-8")
        self.assertEqual(preferences.load_theme_mode(), "system")
        path.write_text("isto não é ini válido\n===\n", encoding="utf-8")
        self.assertEqual(preferences.load_theme_mode(), "system")

    def test_aliases_and_cycle(self) -> None:
        self.assertEqual(preferences.parse_theme_mode("ESCURO"), "dark")
        self.assertEqual(preferences.parse_theme_mode(" claro "), "light")
        self.assertEqual(preferences.parse_theme_mode("Sistema"), "system")
        self.assertEqual(preferences.parse_theme_mode("auto"), "system")
        self.assertIsNone(preferences.parse_theme_mode("roxo"))
        self.assertIsNone(preferences.parse_theme_mode(None))
        self.assertEqual(preferences.next_theme_mode("system"), "light")
        self.assertEqual(preferences.next_theme_mode("light"), "dark")
        self.assertEqual(preferences.next_theme_mode("dark"), "system")
        self.assertEqual(preferences.next_theme_mode("desconhecido"), "system")

    def test_env_override_beats_saved_mode(self) -> None:
        preferences.save_theme_mode("dark")
        os.environ["TIERLITE_THEME"] = "claro"
        self.assertEqual(preferences.env_theme_mode(), "light")
        self.assertEqual(preferences.initial_theme_mode(), "light")
        os.environ["TIERLITE_THEME"] = "escuro"
        self.assertEqual(preferences.initial_theme_mode(), "dark")

    def test_legacy_env_theme_is_fallback_and_new_value_wins(self) -> None:
        os.environ["ZEROTIER_GUI_THEME"] = "light"
        self.assertEqual(preferences.initial_theme_mode(), "light")
        os.environ["TIERLITE_THEME"] = "dark"
        self.assertEqual(preferences.initial_theme_mode(), "dark")

    def test_legacy_settings_are_migrated_and_new_file_wins(self) -> None:
        legacy = self.base / "zerotier-gui"
        legacy.mkdir()
        (legacy / "settings.ini").write_text(
            "[ui]\ntheme = dark\n", encoding="utf-8"
        )
        self.assertEqual(preferences.load_theme_mode(), "dark")
        migrated = self.base / "tierlite" / "settings.ini"
        self.assertTrue(migrated.is_file())
        self.assertEqual(
            migrated.read_text(encoding="utf-8"), "[ui]\ntheme = dark\n"
        )
        self.assertEqual(migrated.stat().st_mode & 0o777, 0o600)
        self.assertTrue((legacy / "settings.ini").is_file())

        preferences.save_theme_mode("light")
        self.assertEqual(preferences.load_theme_mode(), "light")

    def test_save_ignores_invalid_mode(self) -> None:
        preferences.save_theme_mode("dark")
        preferences.save_theme_mode("invalid")
        self.assertEqual(preferences.load_theme_mode(), "dark")


@unittest.skipUnless(HAS_QT, "PySide6 não instalado")
class DetectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._old_env = os.environ.copy()
        self.addCleanup(self._restore_env)
        self._tmp = tempfile.TemporaryDirectory(prefix="ztgui-theme-")
        self.addCleanup(self._tmp.cleanup)
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        os.environ["HOME"] = self._tmp.name
        for key in ("TIERLITE_THEME", "ZEROTIER_GUI_THEME", "GTK_THEME"):
            os.environ.pop(key, None)

    def _restore_env(self) -> None:
        os.environ.clear()
        os.environ.update(self._old_env)

    def _detect(
        self,
        *,
        qt_scheme: str | None = None,
        color_scheme: str | None = None,
        gtk_theme: str | None = None,
        gtk_file: bool | None = None,
        palette_dark: bool = False,
    ) -> bool:
        gsettings = {
            ("org.gnome.desktop.interface", "color-scheme"): color_scheme,
            ("org.gnome.desktop.interface", "gtk-theme"): gtk_theme,
        }
        with (
            patch.object(theme, "_qt_color_scheme", return_value=qt_scheme),
            patch.object(
                theme,
                "_run_gsettings",
                side_effect=lambda schema, key: gsettings[(schema, key)],
            ),
            patch.object(theme, "_gtk_settings_file_dark", return_value=gtk_file),
            patch.object(theme, "_qt_palette_is_dark", return_value=palette_dark),
        ):
            return theme.detect_system_dark()

    def test_qt_platform_scheme_has_priority(self) -> None:
        self.assertTrue(self._detect(qt_scheme="dark", color_scheme="prefer-light"))
        self.assertFalse(self._detect(qt_scheme="light", color_scheme="prefer-dark"))

    def test_gsettings_color_scheme(self) -> None:
        self.assertTrue(self._detect(color_scheme="'prefer-dark'"))
        self.assertFalse(self._detect(color_scheme="'prefer-light'", gtk_theme="Adwaita-dark"))
        self.assertTrue(self._detect(color_scheme="'default'", gtk_theme="'Adwaita-dark'"))
        self.assertFalse(
            self._detect(color_scheme="'default'", gtk_theme="'HighContrastInverse'")
        )

    def test_gtk_theme_env_and_settings_file(self) -> None:
        os.environ["GTK_THEME"] = "Adwaita:dark"
        self.assertTrue(self._detect(color_scheme="'default'"))
        os.environ["GTK_THEME"] = "Adwaita"
        self.assertTrue(self._detect(gtk_file=True))
        self.assertFalse(self._detect(gtk_file=False))

    def test_palette_fallback(self) -> None:
        self.assertTrue(self._detect(palette_dark=True))
        self.assertFalse(self._detect(palette_dark=False))

    def test_gtk_settings_file_parsing(self) -> None:
        base = Path(self._tmp.name) / "gtk-3.0"
        base.mkdir(parents=True)
        ini = base / "settings.ini"
        ini.write_text("[Settings]\ngtk-application-prefer-dark-theme=1\n", encoding="utf-8")
        self.assertTrue(theme._gtk_settings_file_dark())
        ini.write_text(
            "[Settings]\ngtk-application-prefer-dark-theme=0\n"
            "gtk-theme-name=Adwaita-dark\n",
            encoding="utf-8",
        )
        self.assertTrue(theme._gtk_settings_file_dark())
        ini.write_text(
            "[Settings]\ngtk-application-prefer-dark-theme=0\n"
            "gtk-theme-name=Adwaita\n",
            encoding="utf-8",
        )
        self.assertFalse(theme._gtk_settings_file_dark())
        ini.unlink()
        self.assertIsNone(theme._gtk_settings_file_dark())

    def test_resolve_dark_modes_and_env_override(self) -> None:
        with patch.object(theme, "detect_system_dark", return_value=True):
            self.assertTrue(theme.resolve_dark("system"))
            self.assertTrue(theme.resolve_dark("dark"))
            self.assertFalse(theme.resolve_dark("light"))
        with patch.object(theme, "detect_system_dark", return_value=False):
            self.assertTrue(theme.resolve_dark("dark"))
            self.assertEqual(theme.palette_for_mode("dark"), theme.DARK)
            self.assertEqual(theme.palette_for_mode("light"), theme.LIGHT)

        # Sem env, usa o modo salvo; com env, o override manda.
        preferences.save_theme_mode("dark")
        with patch.object(theme, "detect_system_dark", return_value=False):
            self.assertTrue(theme.detect_dark())
        os.environ["TIERLITE_THEME"] = "claro"
        with patch.object(theme, "detect_system_dark", return_value=True):
            self.assertFalse(theme.detect_dark())
        os.environ["TIERLITE_THEME"] = "escuro"
        self.assertTrue(theme.detect_dark())

    def test_gsettings_env_drops_pyinstaller_library_path(self) -> None:
        from unittest.mock import Mock

        with patch.dict(
            os.environ,
            {"LD_LIBRARY_PATH": "/tmp/bundle/libs"},
            clear=False,
        ):
            os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
            env = theme._system_tool_env()
            self.assertNotIn("LD_LIBRARY_PATH", env)

            captured: dict[str, object] = {}

            def fake_run(argv, **kwargs):
                captured["argv"] = argv
                captured["env"] = kwargs["env"]
                result = Mock(returncode=0, stdout="'prefer-dark'\n")
                return result

            with patch.object(theme.subprocess, "run", side_effect=fake_run):
                self.assertEqual(
                    theme._run_gsettings(
                        "org.gnome.desktop.interface", "color-scheme"
                    ),
                    "prefer-dark",
                )
            self.assertNotIn("LD_LIBRARY_PATH", captured["env"])

        with patch.dict(
            os.environ,
            {
                "LD_LIBRARY_PATH": "/tmp/bundle/libs",
                "LD_LIBRARY_PATH_ORIG": "/opt/original/libs",
            },
            clear=False,
        ):
            env = theme._system_tool_env()
            self.assertEqual(env.get("LD_LIBRARY_PATH"), "/opt/original/libs")

    def test_dark_stylesheet_uses_dark_palette(self) -> None:
        dark_qss = theme.build_stylesheet(theme.DARK, "Open Sans", "DejaVu Sans Mono")
        light_qss = theme.build_stylesheet(theme.LIGHT, "Open Sans", "DejaVu Sans Mono")
        self.assertIn(theme.DARK.window, dark_qss)
        self.assertIn(theme.DARK.surface, dark_qss)
        self.assertIn("QPushButton#themeButton", dark_qss)
        self.assertNotIn(theme.LIGHT.window, dark_qss)
        self.assertIn(theme.LIGHT.window, light_qss)
        self.assertNotIn(theme.DARK.window, light_qss)

    def test_apply_app_theme_with_explicit_mode(self) -> None:
        app = QApplication.instance() or QApplication(["theme-test"])
        os.environ["TIERLITE_THEME"] = "light"
        colors = theme.apply_app_theme(app, "dark")
        self.assertIs(colors, theme.DARK)
        self.assertIn(theme.DARK.window, app.styleSheet())
        colors = theme.apply_app_theme(app, "light")
        self.assertIs(colors, theme.LIGHT)
        self.assertIn(theme.LIGHT.window, app.styleSheet())


if __name__ == "__main__":
    unittest.main()
