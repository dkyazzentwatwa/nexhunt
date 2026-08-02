# nexhunt — Nexmon-native Wi-Fi toolkit for Nexus 5

**Date:** 2026-08-01
**Status:** Approved design, ready for implementation planning
**Target device:** Nexus 5 (hammerhead), Android 6.0.1 + Magisk, Kali armhf chroot at `/data/local/nhsystem/kali-armhf`, BCM4339 with Nexmon-patched firmware.

## Problem

Standard Wi-Fi attack tools (`airodump-ng`, `aireplay-ng`, `mdk3`) do not work on this device. They share aircrack-ng's `osdep` layer, which sets monitor mode via `SIOCSIWMODE` (wireless extensions) — a path the Nexmon `bcmdhd` driver does not implement. Every such tool fails with `ioctl(SIOCSIWMODE) failed: Operation not supported`.

However, the **raw-socket path works** and was verified this session:
- **Capture:** `tcpdump`/raw `AF_PACKET` on `wlan0` (monitor enabled via `nexutil -m2`) yields real radiotap frames. The interface reports link-type `EN10MB`, so captures are converted with `editcap -T ieee-802-11-radiotap` before parsing.
- **Injection:** a raw `AF_PACKET` `SOCK_RAW` socket sending radiotap+802.11 frames — **200/200 deauth frames confirmed transmitted on-air** (injected on the operator's own AP, captured back).
- **Crack:** `aircrack-ng` operates on capture files; no card init, works reliably.

The value of a custom tool is to **bypass osdep entirely** and talk to the Nexmon interface directly via raw sockets + `nexutil`.

## Goals

An all-in-one, interactive (menu-driven) CLI toolkit that runs inside the Kali chroot and provides, Nexmon-native:
1. **Scan/recon** — nearby APs and their clients (BSSID, SSID, channel, power, encryption, client MACs).
2. **Handshake capture** — target an AP, capture the WPA 4-way handshake, verify completeness.
3. **Deauth/active** — send deauth frames (targeted client or all clients of one AP).
4. **Crack/analyze** — feed captured handshakes to `aircrack-ng` with a wordlist.

Interaction is by **numbered menu**: the operator never types a BSSID or a flag; targets and clients are selected by number from the live scan. Only free-text input is a wordlist path when cracking.

## Non-goals (v1)

- 5 GHz-specific handling beyond what `nexutil` channel-setting supports (channels 1–14, 2.4 GHz).
- Evil-twin / rogue AP, WPS/Reaver, PMKID, karma — out of scope for v1.
- A daemon / background service. `nexhunt` is a foreground interactive program.
- GUI. This is a terminal tool.

## Architecture

Single `python3` program (`python3` is present in the chroot; no third-party packages — raw `struct`/`socket` only). Installed at `/usr/local/bin/nexhunt`, backed up to `/sdcard/nethunter/nexhunt.py`. Six logical modules within the file:

| Module | Responsibility | Depends on |
|---|---|---|
| `radio` | monitor on/off, set channel, channel-hop, status; thorough wifi-restore | `nexutil` (`/system/xbin/nexutil`) |
| `capture` | timed per-channel captures, radiotap conversion, parse into AP/client table | `tcpdump`, `editcap`, `tshark` |
| `inject` | build radiotap+802.11 deauth frames, send bursts (targeted/broadcast) | raw `AF_PACKET` socket |
| `handshake` | capture on target channel, deauth to force reconnect, detect+verify EAPOL 4-way | `capture` + `inject` + `tshark` |
| `crack` | run `aircrack-ng` vs pcap + wordlist, stream progress, report result | `aircrack-ng` |
| `ui` | numbered-menu TUI; holds last scan in memory; target/client selection by number | stdin/stdout |

Each module is independently testable. `radio` knows nothing about menus; `inject` takes `(bssid, client, count)`; `ui` only calls the other modules. Frame-builders and parsers are pure functions.

### Radio control rules (encoded in `radio`)
- Chanspec for 2.4 GHz 20 MHz channel N = `0x1000 + N` (verified: ch1 = `0x1001`, ch6 = `0x1006`).
- **Set channel BEFORE enabling monitor; never bounce the interface while in monitor** (triggers `__nex_driver_io` and resets monitor).
- Enable monitor with radiotap: `nexutil -m2`. Disable: `nexutil -m0`. Read state: `nexutil -m`, `nexutil -k`.
- **Thorough wifi-restore** (used on every exit path): `nexutil -m0` → `svc wifi disable` → `ip link set wlan0 down` → `nexutil -m0` → `svc wifi enable` → poll `ping 8.8.8.8` until reconnected. A plain toggle leaves a dead data path (associated, 0 throughput).

## Data flow

**Scan (main → 1):** for ch in 1..11: `radio.set_channel(ch)`; `capture.grab(ch, dwell=3s)` → pcap; `editcap` → radiotap; `tshark` parse beacons (subtype 0x08) → APs, data frames → client MACs keyed by BSSID. Merge per-BSSID into an in-memory table, render numbered list. Dwell is configurable (default 3s; ~40s for 1–11).

**Handshake (target → 1):** `radio.set_channel(target.ch)`; start `capture.grab(ch, ≤60s)` in background; `inject.deauth(bssid, client, burst≈30)`; poll pcap every 2s with `tshark -Y eapol`, counting messages M1–M4; when M2+M3 present (crackable) stop, save `/root/handshakes/<ssid>_<ts>.pcap`, report `✓`; on timeout report "no handshake, retry?".

**Deauth (target → 2):** pick client# or "all"; confirmation prompt showing exact SSID+BSSID+client; `inject.deauth(...)` burst; report frames sent.

**Crack (main → 3):** list `/root/handshakes/*.pcap` by number; prompt wordlist path (default to a `/usr/share/wordlists/…` if present); `aircrack-ng <pcap> -w <wordlist>`; stream progress; show `KEY FOUND` or "exhausted".

Storage: captures kept under `/root/handshakes/`; `/tmp` scratch cleaned each run.

## Error handling & safety

- **Guaranteed restore:** whole run wrapped in `try/finally` + `atexit`; every exit (quit, crash, Ctrl-C) runs the thorough wifi-restore. Never leaves the phone offline.
- **Known-noise suppression:** `__nex_driver_io: error` swallowed (harmless on this card); real errors surfaced.
- **FUSE/storage guard:** on exit, check storage; if down ("Transport endpoint not connected"), print/offer `setprop ctl.restart vold`. Data is safe on `/data/media/0`.
- **Deauth safety:** every deauth shows exact target and requires a confirm keystroke; first-launch banner notes authorized-use only; no one-key "deauth everything" — operator picks a client or explicitly "all clients of this AP".
- **Preflight (each run):** monitor-capable interface present, `nexutil` reachable, running as root, `tshark`/`aircrack-ng`/`editcap` present, free-disk check before capture/crack (device ~1.4 GB free). Missing pieces → clear message, not a stack trace.
- **Input validation:** channels clamped 1–14; menu picks validated; bad input re-prompts.

## Testing

**Off-device unit tests (pure functions):** `chanspec(ch)` encoding; deauth frame builder (byte-exact vs known-good frame); `tshark`-output parsers (sample text → expected AP/client structs); EAPOL-completeness (M2+M3 → crackable). Built test-first.

**On-device smoke tests (`--selftest`):** monitor on/off/channel; short scan returns APs; injection count (inject N → capture → count); EAPOL detection; wifi-restore leaves device online.

## Constraints & environment notes

- Runs inside the chroot with `PATH` including `/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin` and `/system` bind-mounted (for `nexutil`). Requires monitor bind mounts present (normal when NetHunter is booted).
- `tcpdump` needs `-Z root` (no `tcpdump` user in the fresh rootfs).
- Disk is tight (~1.4 GB free); do not assume a large wordlist is present — prompt for path.
- 2.4 GHz channels 1–14 only (Nexmon chanspec path used).

## Deliverables

1. `nexhunt` (single `python3` file) installed to chroot `/usr/local/bin/nexhunt` + backup `/sdcard/nethunter/nexhunt.py`.
2. Off-device test suite for the pure functions.
3. Short usage section appended to the on-device `/sdcard/nethunter/README.md`.
