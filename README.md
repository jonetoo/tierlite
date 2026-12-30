# TierLite

A lightweight graphical interface for managing **ZeroTier One** on Linux.

With TierLite you can start the ZeroTier service, join a network by its ID, view all connected networks (name, ID, type, IP addresses and status) and disconnect from networks when you want. Networks joined manually are also saved locally as **servers**, so you can reconnect with one click or remove them from the list at any time. The interface is available in **Portuguese (Brazil), English and Spanish**, with automatic detection and a language menu in the header. It also includes automatic light/dark theme support.

[![Release](https://img.shields.io/github/v/release/jonetoo/zerotier-gui)](https://github.com/jonetoo/zerotier-gui/releases/latest)

## Images

<details>
<summary><strong>Light theme</strong></summary>

![light theme](image/light.png)

</details>

<details>
<summary><strong>Dark theme</strong></summary>

![dark theme](image/dark.png)

</details>

## Requirements

To run the application you need:

- Linux x86_64.
- **ZeroTier One** installed and configured on the system.
- `systemd` and `systemctl` to start the service.
- `sudo` for operations that require administrator privileges.
- FUSE (`libfuse2` or `fuse2`) to run the AppImage normally.

> **Important:** the AppImage contains only the graphical interface. ZeroTier One is not bundled and must be installed separately.

## Download

Download the latest release from the releases page:

**[Download TierLite](https://github.com/jonetoo/zerotier-gui/releases/latest)**

On the release page, download `tierlite-x86_64.AppImage`. A `.sha256` file is also published so you can verify the download:

```bash
curl -LO https://github.com/jonetoo/zerotier-gui/releases/latest/download/tierlite-x86_64.AppImage
curl -LO https://github.com/jonetoo/zerotier-gui/releases/latest/download/tierlite-x86_64.AppImage.sha256
sha256sum -c tierlite-x86_64.AppImage.sha256
```

## Running the application

The application is distributed as an AppImage, so there is no traditional installation.

1. Open a terminal in the folder where you downloaded the file.
2. Make it executable:

   ```bash
   chmod +x tierlite-x86_64.AppImage
   ```

3. Run it:

   ```bash
   ./tierlite-x86_64.AppImage
   ```

If you see an error related to FUSE and the application does not start, run it with:

```bash
APPIMAGE_EXTRACT_AND_RUN=1 ./tierlite-x86_64.AppImage
```

## How to use

1. Open TierLite.
2. If the ZeroTier service is stopped, the window shows a warning and the **Start service** button. Click it to start the service.
3. Enter the network ID you want to join (16 hexadecimal characters, for example `8056c2e21c000001`).
4. Click **Connect**. The network will appear in the list below and will also be saved under **Saved servers**, inside the **Connected networks** card.
5. To reconnect later, click **Connect** next to the saved server. If it is already active, it is shown as connected instead.
6. To remove a saved server from the list, click **Remove** and then confirm when the button changes to **Confirm removal?**.
7. To leave a network, click **Disconnect** and confirm.

Removing a saved server only removes it from the saved list; it does **not** disconnect the network if it is currently active. Use **Disconnect** on the connected network for that.

Use **Refresh** to query the networks again. The list is also updated automatically every 5 seconds while the service is running.

## Saved servers

- Only networks joined manually through the application are saved. Networks that were already connected before are not imported automatically.
- Saved servers are listed from most recently used to oldest, without duplicates, and their names are updated as they become known.
- Data is stored locally in `~/.config/tierlite/servers.json` (respecting `XDG_CONFIG_HOME`). The file contains only the network ID, the last known name and the last-used time; no passwords or `sudo` data are stored.
- A removed server is not added back by automatic refreshes. It is saved again only if you connect to it manually.
- Settings and saved servers from older installations are migrated automatically to `~/.config/tierlite`.
- Saved servers remain visible and can be removed even while the ZeroTier service is stopped; connecting is disabled until the service is running.

## Language

TierLite is available in:

- **Português (Brasil)**
- **English**
- **Español**

The language is detected automatically on startup, in this order:

1. The `TIERLITE_LANG` environment variable, if set (`pt_BR`, `en`, `es` or `system`).
2. The language saved in the application settings.
3. The system locale (`pt*` selects Portuguese, `es*` selects Spanish, and any other locale selects English).

The legacy `ZEROTIER_GUI_LANG` and `ZEROTIER_GUI_THEME` names are still accepted as fallbacks when the new names are not set.

You can change the language at any time from the menu in the header (button showing `PT ▾`, `EN ▾` or `ES ▾`). The change is applied immediately, without restarting, and is saved in `~/.config/tierlite/settings.ini` (respecting `XDG_CONFIG_HOME`). The menu also includes **Automatic (system)** to follow the system locale again.

To force a language for a single run:

```bash
TIERLITE_LANG=es ./tierlite-x86_64.AppImage
```

## Light and dark theme

Use the **Theme** button in the header to cycle between **System**, **Light** and **Dark**. The choice is saved in the same settings file. In **System** mode, the application follows the desktop's light/dark preference, including changes made while it is running, and applies the theme to the password dialog as well.

To force a theme for a single run, set `TIERLITE_THEME` to `light`, `dark` or `system`.

## Password and permissions

Some ZeroTier operations (starting the service, joining, leaving and listing networks) require administrator privileges. The application uses `sudo` and shows its own password dialog when needed.

- The password is requested in a window from the application and is **never stored on disk**.
- If your account is already authorized by `sudo` (for example, with a cached session or a `NOPASSWD` rule), no password dialog is shown.
- Automatic background refreshes use passwordless `sudo`. If the administrator session expires, automatic refresh pauses; click **Refresh** to authenticate again.
- If you run the application as `root`, `sudo` is not used.

## Troubleshooting

**The application does not open**

- Check that the AppImage has execute permission (`chmod +x tierlite-x86_64.AppImage`).
- If there is a FUSE-related error, run it with `APPIMAGE_EXTRACT_AND_RUN=1 ./tierlite-x86_64.AppImage`.

**The ZeroTier service does not start**

- Make sure ZeroTier One is installed.
- Check that your user account is allowed to run administrative commands with `sudo`.
- Check the service status on your Linux distribution:

  ```bash
  systemctl status zerotier-one
  ```

**I cannot connect to a network**

- Check that the network ID has exactly 16 hexadecimal characters.
- Make sure the ZeroTier service is running.
- Some private networks require an administrator to authorize your device before access is granted.

**The window colors do not match the desktop theme**

- Try selecting **Light** or **Dark** explicitly with the **Theme** button.
- Make sure your desktop exposes its color scheme through the Qt platform theme, `gsettings` or GTK settings.

## Compatibility and limitations

- This release targets Linux x86_64.
- ZeroTier One must be installed separately.
- Service detection uses `systemctl` and falls back to `pgrep`; starting the service uses `systemctl`.
- If the system has no FUSE support, use `APPIMAGE_EXTRACT_AND_RUN=1`.
- Appearance and behavior may vary depending on the Linux distribution, desktop environment and installed libraries.

## Contributing

Development, tests and release/build instructions are in [`CONTRIBUTING.md`](CONTRIBUTING.md).

## License

This project is distributed under the **MIT** license. See [`LICENSE`](LICENSE) for the full terms.

# Support this project

If you find this project useful, consider supporting its development.

- **Bitcoin**: bc1qkwcjtehpxcemyxctvqw39s3nt9eww20pkersqp
- **Pix**: f998f89a-435d-4b40-a4b8-a90acd36a0b3
