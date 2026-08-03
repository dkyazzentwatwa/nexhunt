---
name: nexus5-nethunter
description: Operate a rooted Nexus 5 (hammerhead) NetHunter phone with a Nexmon BCM4339 radio for Wi-Fi security research over adb — monitor mode, passive handshake capture, deauth/injection, the Kali chroot, and Wi-Fi restore. Use this whenever the user works with a Nexus 5, hammerhead, NetHunter, Nexmon, nexutil, monitor mode, dongle-less Wi-Fi capture, or the nexhunt / wifimon tools on their phones, or asks to flash, root, or set one up. Encodes the hard-won per-build and per-unit quirks (channel-first monitor, the shim-based injection that actually radiates, passive-by-default, chroot PATH, slow Wi-Fi restore) so they don't get relearned each time.
---

# Working with the Nexus 5 (NetHunter / Nexmon)

Operating rooted Nexus 5 (hammerhead) phones for dongle-less Wi-Fi research: a
Nexmon-patched BCM4339 does monitor mode and (on some units) injection without an
external adapter. Everything runs through a Kali armhf chroot, driven over adb
from the Mac. This playbook is the distilled operational knowledge; current
per-device state lives in the auto-memory (`nethunter-nexus5*`).

## Fleet reality — injection is per-unit, capture is universal

Three hammerhead units, all Android 6.0.1, ARMv7 **armhf only** (no arm64), same
Nexmon firmware. The one fact that drives every workflow decision:

- **RX (monitor, scan, passive capture) works on ALL units.**
- **TX injection (deauth) is reliable only on phone 1.** Phones 2 and 3 increment
  `tx_packets` but frames don't radiate, and sustained injection flaps the
  interface ("Network is down") — proven to be **hardware/power on those units**,
  not software (they fail even with phone 1's exact kernel+firmware).

**→ Default to passive.** Only reach for deauth/active on the known-good injector,
or plan for an external USB adapter (which uses the standard aircrack osdep path,
no Nexmon shim, and injects reliably). Never assume injection works — verify with
`aireplay-ng -9` ("Injection is working! 100%") first.

## Access & recovery (adb)

- `export PATH="$PATH:$HOME/Library/Android/sdk/platform-tools"`. **Pin the serial**
  (`adb -s <serial> …`) — multiple devices appear on the bus mid-session.
- Root is Magisk `su -c`. If adb shell is denied root, the user toggles the Shell
  entry in Magisk → Superuser.
- **adb drops mid Wi-Fi/monitor ops** — the supplicant restart during restore
  knocks adb off the bus. `adb kill-server && adb start-server` recovers it. It
  can also SIGHUP the chroot process before a final log write, so judge a feature
  by direct testing, not by a selftest that got cut off.

## The Kali chroot

- Path `/data/local/nhsystem/kali-armhf`. Invoke non-interactively with
  `chroot <path> /bin/bash -c "…"` — **not** `bootkali_bash` (drops to an
  interactive shell and hangs non-interactive calls).
- **Always set PATH** inside the chroot
  (`/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin`) or Kali
  binaries won't resolve — a bare `chroot` inherits Android's PATH. (Tools that
  front the backend should self-heal this; see the `nexus5-security-app` skill.)
- **`svc` / `cmd` / `settings` / `am` abort inside the chroot** (need the Android
  runtime). `setprop` **does** work (only needs the `/dev` property socket). So
  fast Wi-Fi toggling is Android-context only; from the chroot the best you can do
  is `nexutil -m0` + `setprop ctl.restart p2p_supplicant`.
- Disk is tight (~770 MB free typical). **Never `apt upgrade`** (500+ pkgs, breaks
  dpkg mid-transaction) — install tools one at a time.

## Monitor mode (the core RX path)

The reliable recipe, encoded in `nexhunt` and `wifimon`:

1. **Set channel BEFORE enabling monitor.** `nexutil -m2` first would miss it.
   Channel-set syntax is **per-build** — phone 1: `nexutil -s0x1001 -v<chanspec>`;
   the 2020.2 build (phone 2): `nexutil -s30 -i -v<ch>`. Send both to be portable.
2. `nexutil -m2` → expect `monitor: 2`. `__nex_driver_io: error` noise is normal.
3. **Never bounce the interface while in monitor** (`ip link set wlan0 down/up`) —
   it resets monitor, and a hard `down` leaves marginal units unrecoverable.
4. **Channel-lock when associated (esp. 5GHz):** the firmware pins monitor to the
   assoc channel. Free it by **disassociating gently** — `setprop ctl.stop
   p2p_supplicant; setprop ctl.stop wpa_supplicant; ip link set wlan0 up` (NO
   `down`). Then monitor holds on any 2.4GHz channel.
5. Frames may be **radiotap or plain 802.11** depending on build; detect by
   peeking the first byte (radiotap starts `00 00`). Capture with `tcpdump -Z root`
   (no tcpdump user). **`editcap -F pcap`** to a classic pcap — the default pcapng
   is unreadable by aircrack ("Read 0 packets").

See `references/monitor-and-injection.md` for the full per-build matrix.

## Passive capture (the default workflow)

Park one 2.4GHz channel and record the 4-way handshake of every AP on it as
devices naturally (re)connect — **transmit nothing**. Works on every unit.
`nexhunt passive <ch>` (Ctrl-C to stop). For a multi-phone rig, park
`passive 1` / `passive 6` / `passive 11` to blanket 2.4GHz. A handshake only
crosses the air on a (re)connect, so trigger one by toggling Wi-Fi on a client
you own. Each network's handshake is saved as its own crackable pcap.

## Injection / deauth (only when you must, and only where it works)

**Raw AF_PACKET injection does NOT radiate on Nexmon** — `tx_packets` climbs but
nothing hits the air. The method that works (what Hijacker uses) is the **Nexmon
shim**: Android `aireplay-ng` run under `LD_PRELOAD=libfakeioctl.so`
(+`libnexmon.so`), which fakes the `SIOCSIWMODE` ioctl the driver doesn't
implement. The chroot's own Kali aireplay does NOT pair with the shim (netlink vs
old WEXT); stage Hijacker's bionic aireplay + tools + shim into the chroot and run
via the bionic loader. `nexhunt active <ch> <bssid> [client]` does this; deauth
needs a **client connected** to the target (kick → reconnect → 4-way). Full
staging details in `references/monitor-and-injection.md`.

## Wi-Fi restore

Monitor mode disconnects Wi-Fi. From the chroot you can't force a fast reconnect
(`svc` doesn't run there); Android reconnects on its own in ~1–2 min. For an
instant reconnect, from an **Android** shell: `svc wifi disable; sleep 2; svc wifi
enable`, or tell the user to toggle Wi-Fi in Quick Settings. A plain toggle can
leave a dead data path (associated, 0 throughput) — a thorough reset (`nexutil
-m0` + supplicant restart + toggle) fixes it. Toggling can crash the FUSE sdcard
daemon ("Transport endpoint is not connected") — fix with `setprop ctl.restart
vold` (data is safe at `/data/media/0`).

## Safety & practicalities

- **Owned / authorized networks only.** This is research tooling for your own APs.
- The BCM4339 is **2.4GHz only** — a test AP on 5GHz is out of reach. Force your
  test hotspot to 2.4GHz (phones/Pixels love to revert to 5GHz).
- Don't flash firmware or repartition casually; back up `boot` before any `dd`.

## Reference files

- **`references/flashing-from-stock.md`** — the full bone-stock → NetHunter flash
  procedure, per-build Nexmon differences (phone 1 vs 2020.2 vs 2019.4), missing
  `nexutil` recovery, minimal vs full rootfs, and the old-Android-6 fixes (expired
  CA / Let's Encrypt, Kali repo key rotation, the t64 lib transition, launcher).
- **`references/monitor-and-injection.md`** — the deep radio matrix: per-build
  channel-set, radiotap vs plain frames, the gentle-disassociate channel-lock fix,
  and the exact Nexmon-shim injection staging + environment.
- **App compatibility:** Android 6 / API 23. WiGLE and Termux hard-require API 24
  (use Kismet + the chroot terminal instead). Check an APK's floor with
  `aapt dump badging <apk> | grep sdkVersion`. To build a GUI front-end for these
  tools, use the `nexus5-security-app` skill.
