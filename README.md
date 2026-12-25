# nexhunt

**A menu-driven Wi-Fi security toolkit for rooted phones with a Nexmon-patched Broadcom chip — no external adapter needed.**

<p align="center">
  <img src="docs/img/dashboard.png" width="180" align="top" alt="Dashboard: device readiness checks"/>
  <img src="docs/img/scan.png" width="180" align="top" alt="Scan: active scan summary"/>
  <img src="docs/img/passive.png" width="180" align="top" alt="Passive capture: live channel park"/>
  <img src="docs/img/captures.png" width="180" align="top" alt="Captures: saved handshakes"/>
  <img src="docs/img/reports.png" width="180" align="top" alt="Reports: export"/>
</p>

nexhunt turns the phone's *internal* Wi-Fi card into a monitor-mode + packet-injection rig, so you can scan networks, capture WPA handshakes, send deauth frames, and crack captures — all from a simple numbered menu, no dongle required.

It exists because the standard tools (`airodump-ng`, `aireplay-ng`, `mdk3`) **don't work out of the box** on these chips: run from a plain shell they fail with `ioctl(SIOCSIWMODE) failed`. nexhunt captures with `tcpdump` + `nexutil` (no `osdep`), and — the part that took real digging — deauthenticates through the **Nexmon injection shim** (`aireplay-ng` under `LD_PRELOAD=libfakeioctl.so`, the same path the Hijacker app uses), because raw-socket injection is silently swallowed by this firmware. See [How it works](docs/how-it-works.md) and [Deauth / injection](docs/deauth-injection.md).

> ⚠️ **Authorized use only.** Deauthenticating clients and capturing handshakes on networks you don't own or aren't explicitly authorized to test is illegal in most places. This is a tool for testing **your own** network and for learning. You are responsible for how you use it. See [SECURITY.md](SECURITY.md).

---

## Is my phone supported?

**Tested and verified:** Google **Nexus 5** (`hammerhead`), Broadcom **BCM4339**, running Kali NetHunter.

Other Nexmon-capable Broadcom chips *should* work but are **untested** by this project. See the [compatibility table](docs/compatibility.md) before you rely on it.

You need, before nexhunt:
- A rooted phone (Magisk) with **Kali NetHunter** and its Kali chroot installed.
- The **Nexmon** firmware + `nexutil` (NetHunter for the Nexus 5 ships these).

Never done any of that? Start here: **[Full install from a stock phone →](docs/install-from-stock.md)** (bootloader unlock → root → NetHunter → nexhunt).

Already have NetHunter running? Skip to **[Installing nexhunt →](docs/installing-nexhunt.md)**.

---

## Quickstart

On a phone that already has NetHunter + the Kali chroot:

```bash
# in the NetHunter Terminal (Kali chroot), as root:
curl -O https://raw.githubusercontent.com/dkyazzentwatwa/nexhunt/main/nexhunt.py   # or copy it over
install -m755 nexhunt.py /usr/local/bin/nexhunt
python3 /usr/local/bin/nexhunt
```

(Full copy/verify steps, and a no-internet method, are in [Installing nexhunt](docs/installing-nexhunt.md).)

You'll get a menu:

```
-- main --
  1) Scan networks           - see who's out there + their channels
  2) Passive capture   [best] - park on a channel, grab handshakes
  3) Active capture           - deauth a target to force a handshake
  4) Crack a capture
  0) Back
> 2
```

The interactive terminal UI also provides grouped **System**, **Discovery**,
**Passive handshake**, **Evidence**, and **Targeted testing** areas. From the
phone, use **System → Field check** before leaving for a field session, then
**Discovery → Scan networks**. The scan is saved as
`/root/nexhunt/reports/latest-scan.json` and can be exported from **Evidence**.

For receive-only join/leave testing, use **Discovery → Management capture**.
It saves converted pcaps under `/root/nexhunt/captures/` and reports observed
disassociation and deauthentication management frames. This mode does not
transmit. The Android app currently remains focused on the handshake workflow;
the terminal UI is the richer reference surface.

Long passive sessions use a small rotating tcpdump ring so live `tshark`
analysis remains bounded. A temporary analysis timeout is logged and skipped
instead of terminating the capture; the next rotation is analyzed normally.

**Passive capture is the recommended mode** and the default workflow: pick a 2.4 GHz channel to *park* on, and nexhunt silently records the WPA handshake of **every** network on that channel as devices join or rejoin — no deauth, no transmitting, works on any Nexmon phone (even ones that can't inject). Or drive it straight from the command line:

```bash
nexhunt passive 6      # park on channel 6, Ctrl-C to stop
nexhunt scan           # list networks + channels
nexhunt crack cap.pcap /usr/share/wordlists/rockyou.txt
```

**Multi-phone rig:** got several phones? Run `nexhunt passive 1`, `nexhunt passive 6`, `nexhunt passive 11` — one per phone — to cover the whole 2.4 GHz band in parallel. Full walkthroughs: **[User guide →](docs/user-guide.md)**.

(Prefer to *force* a handshake instead of waiting? **Active capture** deauths a target — but that needs working injection, which is reliable on some Nexmon builds and flaky on others. See [Deauth / injection](docs/deauth-injection.md).)

---

## What it does

| Feature | What happens |
|---|---|
| **Scan** | Hops channels 1–11, lists nearby access points and their clients (SSID, channel, signal, encryption). |
| **Passive capture** ★ | Parks on one channel and records the WPA 4-way handshake of *every* network on it as devices join/rejoin — transmits nothing, works on any Nexmon phone. Runs until you stop it; saves each network to its own capture. |
| **Active capture** | Targets one AP, deauths a client to *force* a reconnect, captures the handshake. Needs working injection (build-dependent). |
| **Crack** | Runs a captured handshake against a wordlist with `aircrack-ng`. |

Captures are saved to `/root/handshakes/`, one clean per-network `.pcap` each. Everything runs from the phone's internal chip.

---

## Why nexhunt instead of Hijacker / airodump?

On a Nexmon internal chip, `airodump-ng`, `aireplay-ng`, and `mdk3` fail from a plain shell — they share aircrack-ng's `osdep` layer, which sets monitor mode through a driver call (`SIOCSIWMODE`) that the Nexmon `bcmdhd` driver doesn't support. nexhunt captures by going *around* `osdep` (raw-socket `tcpdump` + `nexutil`), and for **deauth** it drives `aireplay-ng` through the Nexmon shim that makes injection actually work — so you get one integrated, scriptable **scan → deauth → handshake → crack** flow in a tiny readable Python file, instead of juggling a GUI. (nexhunt and Hijacker use the *same* injection path under the hood; nexhunt just wraps the whole workflow.) The full story is in **[How it works](docs/how-it-works.md)** and **[Deauth / injection](docs/deauth-injection.md)**.

---

## Documentation

| Doc | For |
|---|---|
| [Compatibility](docs/compatibility.md) | Which phones/chips work |
| [Install from a stock phone](docs/install-from-stock.md) | Complete beginner journey: unlock → root → NetHunter |
| [Installing nexhunt](docs/installing-nexhunt.md) | Getting nexhunt onto a NetHunter phone |
| [User guide](docs/user-guide.md) | Using every feature, with walkthroughs |
| [Where are the logs?](docs/where-logs-are.md) | Finding `nexhunt.log` in the Files app |
| [Deauth / injection](docs/deauth-injection.md) | Why deauth needs the Nexmon shim + how to stage it |
| [Nexmon reference](docs/nexmon-reference.md) | `nexutil` cheatsheet, channels, monitor-mode rules |
| [Troubleshooting](docs/troubleshooting.md) | Every error we hit and its fix |
| [FAQ](docs/faq.md) | Common questions |
| [How it works](docs/how-it-works.md) | The technical deep-dive |
| [Contributing](CONTRIBUTING.md) | Adding devices, reporting bugs, dev setup |

---

## Requirements at a glance

- Rooted phone (Magisk) with Kali NetHunter + Kali chroot
- Nexmon firmware + `nexutil` (Android side, e.g. `/system/xbin/nexutil`)
- In the chroot: `python3`, `tcpdump`, `tshark`, `editcap`, `aircrack-ng` (all standard in Kali)
- Run nexhunt **as root, inside the chroot**

## Status & limitations

- Scan, deauth injection, and offline cracking are verified on BCM4339.
- Live handshake capture works but needs a client to (re)connect during the window.
- **Wi-Fi restore is slow from the chroot** (~1–2 min) — a device limitation, not a bug. See the [Wi-Fi won't come back](docs/troubleshooting.md#wi-fi-doesnt-reconnect-after-using-nexhunt) section. Toggle Wi-Fi in Quick Settings to force it.

## License

[MIT](LICENSE). Uses (but does not include) `aircrack-ng`, `tshark`, and `nexutil`, which have their own licenses.
