# Ping Check

[![build](https://github.com/XJIV/Ping-Check/actions/workflows/build.yml/badge.svg)](https://github.com/XJIV/Ping-Check/actions/workflows/build.yml)

**Is the lag from your Wi-Fi, your internet or the game server?** Ping Check tests all three at the same time and tells you in plain words where the problem is.

It pings, once a second:

1. **Your own router.**
2. **Two big public servers** (Cloudflare 1.1.1.1 and Google 8.8.8.8).

If your router AND the public servers are bad, the problem is inside your home, usually the Wi-Fi. If the router is fine but the public servers are bad, the problem is your internet line or provider.

You can also add **a game server** by typing its address. If everything else is fine but that's bad, the problem is the server, or it's far away.

You see the ping, lowest, highest, **jitter** (how much the ping jumps around) and **lost packets** for each. **Copy results** puts it all in plain text you can paste into Discord or a support chat.

## Two versions

| | **Light** | **MED** |
|---|---|---|
| Download | [PingCheck.exe](https://github.com/XJIV/Ping-Check/releases/latest/download/PingCheck.exe) | [PingCheck-MED.exe](https://github.com/XJIV/Ping-Check/releases/latest/download/PingCheck-MED.exe) |
| Size | about 12 MB | about 50 MB |
| Look | A simple window. | A retro green-screen terminal look, with PHOSPHOR and VOID themes. |
| Features | Tests your router, two public servers and an optional game server. A test length (30 seconds, 1 minute, 5 minutes or until you stop it). Verdict, copy results. | The same tests, plus: a ping graph of the last 60 answers, a history of your last 50 tests, save the results as an image, export and import of your settings, DEFAULTS (F5), and an option to start with Windows. |
| Best for | Very weak PCs and the smallest possible download. | People who want more options and the look. |

![Ping Check MED, PHOSPHOR theme](docs/screenshots/pingcheck-med-phosphor.png)

MED also has a darker **VOID** theme. Use the `THEME` button at the top right to switch.

## How to use Light

1. **[Download PingCheck.exe](https://github.com/XJIV/Ping-Check/releases/latest/download/PingCheck.exe)** (always the latest version).
2. Double-click it.
   - If Windows shows **"Windows protected your PC"**, click **More info**, then **Run anyway**. This appears for any new program that isn't from a big company and isn't code-signed.
3. Optional: type a game server's IP or address (`1.2.3.4`, `1.2.3.4:27015` or `eu.example.com`). A port after `:` is ignored, because ping doesn't use ports. IPv4 only.
4. Click **Start**. For the best answer, run it **while the lag happens**, for example with the game open.

**Have Python?** You can run the code directly instead: download the repo and double-click `PingCheck.pyw` (Python 3.10 or newer, standard library only).

## How to use MED

1. **[Download PingCheck-MED.exe](https://github.com/XJIV/Ping-Check/releases/latest/download/PingCheck-MED.exe)** and double-click it. The same Windows warning as above can appear. Click **More info**, then **Run anyway**.
2. Optional: type a game server in **GAME SERVER**, and pick how long to test in **TEST FOR**.
3. Press **START**. Nothing is pinged until you do. Run it while the lag happens.
4. Read the **VERDICT** line. The graph shows the game server if you added one, or the best public server if not.
5. Press **COPY FOR DISCORD** to copy the results as text, or **SAVE AS IMAGE** to save a picture.

Hotkey: **F5** puts the settings back to defaults. MED has no tray icon.

## Good to know

- It uses the normal Windows ping (ICMP), the same as the `ping` command. It needs no admin rights and installs nothing.
- **Some routers and many game servers don't answer pings** on purpose, and many routers answer their own pings slowly. Ping Check says so instead of calling them broken.
- **Using a VPN?** Then "your router" is the VPN's server, not the box in your home. Turn the VPN off for the test.
- It tests the network only. If your ping is fine but the game still stutters, the cause is probably the PC itself (low FPS).
- The advice is a rule of thumb from the numbers: losing 2–3% of packets or a jitter above about 15–25 ms is enough to feel in fast games.
- **MED settings** are saved in `%APPDATA%\PingCheck-MED\`. Tip: paste that into the File Explorer address bar to open it. It also holds your test history.
- **Start with Windows** in MED is off by default. It only starts the window. It still pings nothing until you press START.
- MED needs no admin rights and has no telemetry. It uses the network only when you press START.

## Antivirus and SHA256

`PingCheck.exe` and `PingCheck-MED.exe` are Python programs packed with PyInstaller. Some antivirus programs are suspicious of packed programs in general. Both `.exe` files are built by GitHub Actions directly from the code in this repo (see the build log of each release). Each release has a `SHA256.txt` that lists the hash of both files, so you can check your download:

```powershell
Get-FileHash .\PingCheck.exe -Algorithm SHA256
Get-FileHash .\PingCheck-MED.exe -Algorithm SHA256
```

## XV Toolkit

Want all 5 tools in one app? See [XV Toolkit](https://github.com/XJIV/XV-Toolkit).

## For developers

```
pingcheck.py          the whole app: numbers, verdict, Windows ping, window
PingCheck.pyw         double-click launcher for Python users (no console window)
tests/                offline tests (the only ping goes to 127.0.0.1, this PC itself)
med/                  the MED edition
  pingcheck_page.py   the MED page (a Qt widget, reuses pingcheck.py for pinging and the verdict)
  pingcheck_med.py    the MED window and start-up
  pingcheck_history.py  the last 50 test results
  xvkit/              shared UI kit (copied in, do not edit here)
  requirements-med.txt  PySide6 version
  tests/              MED tests
```

```powershell
python -m unittest discover -s tests
```

MED tests (they run without a screen):

```powershell
pip install -r med/requirements-med.txt
$env:QT_QPA_PLATFORM = "offscreen"
python -m unittest discover -s med/tests
```

Pushing a tag like `v1.1.0` makes GitHub build `PingCheck.exe`, `PingCheck-MED.exe` and `SHA256.txt` and publish them as a release.

## License

MIT. See [LICENSE](LICENSE).

The MED edition bundles the fonts VT323 and IBM Plex Mono under the SIL Open Font License (license files in `med/xvkit/fonts/`).

The MED and XV Toolkit exes bundle Qt for Python (PySide6 6.12.1), used unchanged under the GNU LGPL v3. Source: https://code.qt.io/cgit/pyside/pyside-setup.git/ . You can also run the MED code from source with your own copy of PySide6 (`pip install -r med/requirements-med.txt`).
