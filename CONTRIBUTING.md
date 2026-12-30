# Contributing to TierLite

This document covers development, tests, build, release and implementation details. For end-user documentation, see [`README.md`](README.md).

## Project structure

```
.
├── .github/workflows/release.yml       # tests + build + release on v* tags
├── dist/tierlite-x86_64.AppImage       # generated package (ignored by git)
├── scripts/build_appimage.sh           # full build (venv + PyInstaller + AppImage)
├── packaging/
│   ├── tierlite.spec                   # PyInstaller spec (onedir)
│   ├── launcher.py                     # PyInstaller entry point
│   ├── AppRun                          # AppImage entry point
│   ├── tierlite.desktop                # freedesktop shortcut
│   └── tierlite.metainfo.xml           # AppStream metadata
├── src/tierlite/
│   ├── app.py                          # QApplication, i18n init and entry point
│   ├── paths.py                        # resource lookup (source/frozen)
│   ├── core/
│   │   ├── zerotier.py                 # commands, parsing and failure classification
│   │   ├── i18n.py                     # pt_BR/en/es catalogs, detection and formatting
│   │   ├── preferences.py              # theme/language settings in settings.ini
│   │   ├── servers.py                  # saved ZeroTier servers in servers.json
│   │   ├── askpass.py                  # SUDO_ASKPASS wrapper and cleanup
│   │   ├── askpass_server.py           # local socket server for password dialog
│   │   └── askpass_client.py           # socket client (--askpass process)
│   ├── ui/
│   │   ├── main_window.py              # main window and operation flow
│   │   ├── askpass.py                  # password dialog
│   │   └── theme.py                    # palettes, dark detection and stylesheet
│   └── resources/                      # icon.svg / icon.png
├── tests/                              # unit and UI flow tests
├── requirements.txt                    # PySide6
├── requirements-build.txt              # PyInstaller
└── LICENSE                             # MIT
```

## Development

Requirements: Python 3.10+ with `python3-venv`/`pip` (on Arch: `python-pip`). Network access is needed the first time to download PySide6, PyInstaller and `appimagetool`; `curl` or `wget` is used for downloads.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt -r requirements-build.txt

# Run from source
PYTHONPATH=src .venv/bin/python -m tierlite

# Tests (do not touch the real service or ask for a password)
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
```

## Internationalization

The application uses a small in-repo Python catalog instead of Qt Linguist/`.qm` files:

- `src/tierlite/core/i18n.py` contains the `pt_BR`, `en` and `es` catalogs and the translation helpers (`t`, `msg`, `LocalizedText`).
- All catalogs must have the same keys and the same format placeholders; `tests/test_i18n.py` enforces this.
- `LocalizedText` stores a key and parameters instead of a rendered string. Dynamic state in `MainWindow` (errors, messages, network labels) keeps `LocalizedText` values so switching languages updates existing text live, without restarting.
- `core/zerotier.py` exceptions and `CommandOutcome.message` carry localized keys; external data (network names and raw `zerotier-cli` output) is not translated.
- `SUDO_PROMPT` is intentionally stable because it is passed to `sudo -p`; only the friendly text shown in the graphical password dialog is localized.
- The `SUDO_ASKPASS` wrapper exports the selected language as `TIERLITE_LANG` so the standalone `--askpass` fallback uses the same language.
- Settings are stored in `~/.config/tierlite/settings.ini` under `[ui]` as `theme` and `language`. Saving one option preserves the other.
- On first access, `settings.ini` and `servers.json` from the legacy `~/.config/zerotier-gui` directory are copied to `~/.config/tierlite` when the destination files do not exist yet. The legacy directory is kept intact.

Language detection order: `TIERLITE_LANG` → saved `language` preference (default `system`) → system locale (`LC_ALL`/`LC_MESSAGES`/`LANG`: `pt*` → `pt_BR`, `es*` → `es`, otherwise `en`). The legacy `ZEROTIER_GUI_LANG` name is accepted only when `TIERLITE_LANG` is unset. The header menu offers **Automatic (system)** plus the three native language names.

To add a new language:

1. Add the locale code and native name to `LANGUAGES`, `LANGUAGE_NAMES` and `LANGUAGE_SHORT_CODES` in `core/i18n.py`.
2. Add a complete catalog to `CATALOGS` with the same keys and placeholders as `en`.
3. Add any aliases to `_LANGUAGE_ALIASES`.
4. Extend `tests/test_i18n.py` expectations for the new catalog and detection.

## Saved servers

Networks joined manually through the application are saved in `~/.config/tierlite/servers.json` (respecting `XDG_CONFIG_HOME`):

- Each entry stores the normalized 16-character network ID, the last known name and an ISO 8601 UTC `last_used` timestamp; no password or `sudo` data is stored.
- Writes are atomic (temporary file in the same directory + `os.replace`) and the file is written with mode `0600`.
- Existing `servers.json` and `settings.ini` files from the legacy `~/.config/zerotier-gui` directory are migrated without overwriting destination files and with mode `0600`.
- The list is ordered from most recently used to oldest and deduplicated by network ID. Invalid entries and corrupted files are ignored on load.
- Only a successful manual join (from the network ID field or from a saved server row) adds or moves an entry to the top. Failed joins and pre-existing connected networks are not saved.
- Names are refreshed from `listnetworks` results without changing the saved order.
- Removal is local: it never runs `leave`/disconnect. The UI uses an inline two-step confirmation (button changes to a red confirmation state for about 4 seconds). Timeout, an outside mouse click, Escape, list re-rendering/refresh and language changes cancel the armed state.
- Saved servers are rendered inside the **Connected networks** card, below a divider and the saved-servers heading, and remain available while the service is stopped (connect disabled, remove enabled).
- New UI strings live in the three catalogs under the `saved.*` keys; styles are in `ui/theme.py` (`savedServerRow`, `savedTitle`, `savedStatusBadge`, `savedRemoveButton`, `savedDivider`).

## Theme

Theme selection is saved in the same settings file. In **System** mode the detection layers, in order, are:

1. `TIERLITE_THEME` (if defined: `light`/`claro` or `dark`/`escuro`); the legacy `ZEROTIER_GUI_THEME` name is accepted as a fallback;
2. Qt/portal color scheme (`colorScheme`);
3. GNOME `gsettings` (`org.gnome.desktop.interface color-scheme`, `prefer-dark`/`prefer-light` and `gtk-theme`);
4. `GTK_THEME` and `gtk-3.0/settings.ini`/`gtk-4.0/settings.ini`;
5. the default Qt palette as a last resort.

The theme is re-evaluated on Qt color-scheme changes and every 5 seconds while in **System** mode, so system changes are applied without restarting, including to the password dialog and confirmation dialogs.

When calling system tools such as `gsettings` from the frozen AppImage, `theme._system_tool_env()` restores `LD_LIBRARY_PATH_ORIG`/removes `LD_LIBRARY_PATH` so PyInstaller's bundled libraries are not loaded into system binaries.

## Tests

The test suite runs offscreen and uses simulated `systemctl`, `zerotier-cli` and `sudo`; it never touches the real service or asks for a real password.

- `test_core.py`: command construction, `listnetworks` parsing (JSON/text), failure classification (authentication, permission, service, network not found, etc.) and localized core messages.
- `test_askpass.py`: `SUDO_ASKPASS` wrapper, permissions, language export, stale-file cleanup and socket protocol (password, cancellation, disconnected client, window close).
- `test_ui_flow.py`: full offscreen UI flow with fake tools (stopped service → start → connect → auto-refresh → disconnect), modal password dialog over the local socket (wrong password, cancel, correct password), theme button cycle with persistence, system-theme automatic updates, and live language switching with persistence; saved servers saving/reordering, manual-only import, two-step removal (timeout, outside click, no disconnect, no re-import on refresh), startup loading and removal while stopped, and live translated labels.
- `test_servers.py`: saved-server path, atomic/private persistence, corrupt-file tolerance, ordering/deduplication, remembering/renaming/forgetting without mutating other entries.
- `test_theme.py`: preference read/write, detection priority (Qt → `gsettings` → GTK → file → palette), `gsettings` environment sanitization and light/dark stylesheet application.
- `test_i18n.py`: catalog completeness/placeholders, locale parsing and detection priority, preferences preserving theme and language, live `LocalizedText` rendering, core labels/exceptions and password dialog texts.

## AppImage build

```bash
./scripts/build_appimage.sh
```

The script:

1. Creates/reuses the `.venv` virtual environment and installs `requirements.txt` + `requirements-build.txt` (PySide6 and PyInstaller);
2. Builds the executable with PyInstaller in `onedir` mode (`packaging/tierlite.spec`);
3. Assembles the `AppDir` with `AppRun`, `.desktop`, icons, metainfo and the executable;
4. Downloads the continuous `appimagetool` (unless `APPIMAGETOOL` is set or a copy exists in `build/tools`), using `APPIMAGE_EXTRACT_AND_RUN=1` to work without FUSE;
5. Generates `dist/tierlite-x86_64.AppImage` and verifies `--version`.

Useful variables: `VENV=/path/to/venv`, `ARCH=x86_64`, `APPIMAGETOOL=/path/to/appimagetool`.

## Automatic release (GitHub Actions)

The workflow [`.github/workflows/release.yml`](.github/workflows/release.yml) runs on every `v*` tag (and manually via **Actions → Run workflow**): it installs dependencies on Ubuntu 22.04, runs the tests offscreen, builds the AppImage, creates the `.sha256` file and publishes both files in a **GitHub Release**.

To publish a new version (for example `0.1.0` → `0.1.1`), update `src/tierlite/__init__.py`, commit and push the tag:

```bash
git tag -a v0.1.1 -m "TierLite 0.1.1"
git push origin v0.1.1
```

## Portability

The embedded executable is linked against the **glibc of the build machine/environment**. The AppImage attached to the release is built on Ubuntu 22.04 (glibc 2.35), so it works on distributions with glibc equal or newer (Ubuntu 22.04+, Debian 12+, Fedora, Arch, etc.). If you build the AppImage locally on current Arch, it will be linked against your newer glibc — prefer the release artifact or build in an older environment (container or Ubuntu 22.04).

The AppImage contains only the interface (Python, PySide6/Qt and resources). It does not include `zerotier-one`/`zerotier-cli`, `systemd` or `sudo`.

## Known limitations

- Linux x86_64 support (the build can be redone for another architecture with `ARCH=...`, provided the Python dependencies are available).
- Service detection uses `systemctl is-active zerotier-one.service` with fallback to `pgrep -x zerotier-one`; starting the service uses `systemctl start zerotier-one.service`.
- `sudo` without credential caching (for example, `timestamp_timeout=0`) makes automatic refresh pause after each operation; click **Refresh** to enter the password again.
- In environments without an XDG portal (for example, Hyprland without xdg-desktop-portal), Qt may log a harmless `Failed to register with host portal` warning to stderr.
