# nexhunt

**A menu-driven Wi-Fi security toolkit for rooted phones with a Nexmon-patched Broadcom chip — no external adapter needed.**

nexhunt turns the phone's *internal* Wi-Fi card into a monitor-mode + packet-injection rig, so you can scan networks, capture WPA handshakes, send deauth frames, and crack captures — all from a simple numbered menu, no dongle required.

It exists because the standard tools (`airodump-ng`, `aireplay-ng`, `mdk3`) **don't work** on these chips: they rely on a driver feature Nexmon doesn't implement, and fail with `ioctl(SIOCSIWMODE) failed`. nexhunt talks to the card directly with raw sockets instead. See [How it works](docs/how-it-works.md).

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
curl -O https://raw.githubusercontent.com/USER/nexhunt/main/nexhunt.py   # or copy it over
install -m755 nexhunt.py /usr/local/bin/nexhunt
python3 /usr/local/bin/nexhunt
```

(Full copy/verify steps, and a no-internet method, are in [Installing nexhunt](docs/installing-nexhunt.md).)

You'll get a menu:

```
================================================
 nexhunt - Nexmon Wi-Fi toolkit (wlan0/BCM4339)
 For networks you OWN or are authorized to test.
================================================

-- main --
  1) Scan for networks
  2) Targets
  3) Crack a handshake
  0) Back
> 1
```

Pick **Scan**, then **Targets**, then pick your own network by number and try Capture handshake / Deauth / Show clients. You never type a MAC address — everything is a numbered choice. Walkthroughs: **[User guide →](docs/user-guide.md)**.

---

## What it does

| Feature | What happens |
|---|---|
| **Scan** | Hops channels 1–11, lists nearby access points and their clients (SSID, channel, signal, encryption). |
| **Handshake capture** | Targets one AP, deauths a client to force a reconnect, captures the WPA 4-way handshake, and verifies it's complete. |
| **Deauth** | Sends deauth frames to a chosen client (or all clients of one AP). |
| **Crack** | Runs a captured handshake against a wordlist with `aircrack-ng`. |

Captures are saved to `/root/handshakes/`. Everything runs from the phone's internal chip.

---

## Why nexhunt instead of Hijacker / airodump?

On a Nexmon internal chip, `airodump-ng`, `aireplay-ng`, and `mdk3` all fail the same way — they share aircrack-ng's `osdep` layer, which sets monitor mode through a driver call (`SIOCSIWMODE`) that the Nexmon `bcmdhd` driver doesn't support. nexhunt sidesteps that entirely by using raw `AF_PACKET` sockets for both capture and injection, plus `nexutil` for the radio. The full story, with the exact errors and the fix, is in **[How it works](docs/how-it-works.md)** — it's worth reading if you want to understand your device.

---

## Documentation

| Doc | For |
|---|---|
| [Compatibility](docs/compatibility.md) | Which phones/chips work |
| [Install from a stock phone](docs/install-from-stock.md) | Complete beginner journey: unlock → root → NetHunter |
| [Installing nexhunt](docs/installing-nexhunt.md) | Getting nexhunt onto a NetHunter phone |
| [User guide](docs/user-guide.md) | Using every feature, with walkthroughs |
| [Where are the logs?](docs/where-logs-are.md) | Finding `nexhunt.log` in the Files app |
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
