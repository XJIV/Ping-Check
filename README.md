# Ping Check

[![build](https://github.com/XJIV/Ping-Check/actions/workflows/build.yml/badge.svg)](https://github.com/XJIV/Ping-Check/actions/workflows/build.yml)

**Is the lag from your Wi-Fi, your internet or the game server?** Ping Check tests all three at the same time and tells you in plain words where the problem is.

It pings, once a second:

1. **Your own router.**
2. **Two big public servers** (Cloudflare 1.1.1.1 and Google 8.8.8.8).

If your router AND the public servers are bad, the problem is inside your home, usually the Wi-Fi. If the router is fine but the public servers are bad, the problem is your internet line or provider.

You can also add **a game server** by typing its address. If everything else is fine but that's bad, the problem is the server, or it's far away.

You see the ping, lowest, highest, **jitter** (how much the ping jumps around) and **lost packets** for each. **Copy results** puts it all in plain text you can paste into Discord or a support chat.

## How to use

1. **[Download PingCheck.exe](https://github.com/XJIV/Ping-Check/releases/latest/download/PingCheck.exe)** (always the latest version).
2. Double-click it.
   - If Windows shows **"Windows protected your PC"**, click **More info**, then **Run anyway**. This appears for any new program that isn't from a big company and isn't code-signed.
3. Optional: type a game server's IP or address (`1.2.3.4`, `1.2.3.4:27015` or `eu.example.com`). A port after `:` is ignored, because ping doesn't use ports. IPv4 only.
4. Click **Start**. For the best answer, run it **while the lag happens**, for example with the game open.

**Have Python?** You can run the code directly instead: download the repo and double-click `PingCheck.pyw` (Python 3.10 or newer, standard library only).

## Good to know

- It uses the normal Windows ping (ICMP), the same as the `ping` command. It needs no admin rights and installs nothing.
- **Some routers and many game servers don't answer pings** on purpose, and many routers answer their own pings slowly. Ping Check says so instead of calling them broken.
- **Using a VPN?** Then "your router" is the VPN's server, not the box in your home. Turn the VPN off for the test.
- It tests the network only. If your ping is fine but the game still stutters, the cause is probably the PC itself (low FPS).
- The advice is a rule of thumb from the numbers: losing 2–3% of packets or a jitter above about 15–25 ms is enough to feel in fast games.
- **Antivirus:** `PingCheck.exe` is the Python script packed with PyInstaller. Some antivirus programs are suspicious of packed programs in general. The `.exe` is built by GitHub Actions directly from the code in this repo (see the build log of each release), and each release lists its SHA256 hash so you can check your download:

  ```powershell
  Get-FileHash .\PingCheck.exe -Algorithm SHA256
  ```

## For developers

```
pingcheck.py          the whole app: numbers, verdict, Windows ping, window
PingCheck.pyw         double-click launcher for Python users (no console window)
tests/                offline tests (the only ping goes to 127.0.0.1, this PC itself)
```

```powershell
python -m unittest discover -s tests
```

Pushing a tag like `v1.0.1` makes GitHub build `PingCheck.exe` and publish it as a release.

## License

MIT. See [LICENSE](LICENSE).
