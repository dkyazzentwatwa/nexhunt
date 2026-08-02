# Nexus 5 NetHunter — Session Findings & Research

**Date:** 2026-08-01
**Device:** Nexus 5 (hammerhead), Android 6.0.1 (`M4B30Z`), Magisk root, Kali armhf chroot, BCM4339 Wi-Fi with Nexmon-patched firmware.
**Access:** USB adb from a Mac. Serial `039f0baf437dda8f` (always pin `-s`; other devices have appeared on the bus mid-session).

This document captures everything learned this session that isn't obvious from the device itself. Companion docs: [nexhunt design](2026-08-01-nexhunt-design.md), [nexhunt plan](2026-08-01-nexhunt-plan.md).

---

## 1. Device baseline

- ARMv7 32-bit only (`ro.product.cpu.abilist64` empty). **arm64 is physically impossible** on this hardware (Snapdragon 800 / msm8974). armhf only.
- Root via Magisk: `su -c id` → uid 0, context `u:r:magisk:s0`.
- adb + fastboot at `/Users/cypher/Library/Android/sdk/platform-tools/`.
- No SD card slot — all storage is internal 16 GB eMMC; `/data` = 12.6 GB usable.

## 2. Disk cleanup (79 MB → 1.4 GB free)

Reclaimed in order of impact:

1. **F-Droid stalled SQLite WAL — ~2.5 GB (the big one).** `org.fdroid.fdroid` had a `fdroid_db-wal` of **2.68 GB** against a 68 MB DB — a write-ahead log that never checkpointed since 2025-03. The phone was at 79 MB free (0.6%), which causes real flash-controller slowdowns (no free blocks for wear-leveling). Fixed with `pm clear org.fdroid.fdroid`. **This freed-space win is very likely the biggest real-world speedup available to this device.**
2. **Old Kali chroot swap** — replaced the 2019-era chroot (glibc 2.30) with current Kali rolling (glibc 2.42). See §3.
3. **Removed unused Google apps** — Gmail, Magazines, Google Camera fully removed (~390 MB). See §5 for the launcher trap.

**Not worth touching:**
- `dalvik-cache` (~580 MB) — clears but rebuilds on next boot with a slow first boot. Temporary.
- GMS `app_chimera/m` (~630 MB stale module generations) — this is **live executable code**, not cache. Clearing risks breaking Play Services on an unsupported-old GMS/Android combo with a hard recovery. Leave it.
- chroot `/usr/share/doc` + apt lists (~330 MB) — removing docs breaks `man`; lists regenerate.

**Measurement gotcha:** `du` of the chroot path over-counts by ~1 GB because `/system` is bind-mounted *inside* the chroot; du traverses into it. Real chroot size ~7 GB.

## 3. Chroot swap (Kali armhf refresh)

- **Kali did NOT drop armhf.** The 2025.3 removal was **ARMel** (soft-float ARMv4/v5, e.g. Pi 1 / Pi Zero W) — a different arch. Current armhf NetHunter rootfs exists (`kali-nethunter-rootfs-full-armhf.tar.xz`, dated 2026-06-29).
- glibc 2.42 (2026 userland) runs fine on the old kernel **3.4.0** (Re4son) — glibc's floor is kernel 3.2, so no `FATAL: kernel too old`.
- **Transfer method that worked:** `xz -dc rootfs.tar.xz | adb exec-in "su -c 'busybox tar xf - -C /data/local/nhsystem'"` — decompress on the Mac (don't make the phone do xz; ~20 min otherwise). Verify by **file count vs `tar tf`**, not exit code (pipe exit status is misleading — a truncated USB transfer still exited 0).
- **Extraction path trap:** the tarball's root dir is `kali-armhf/`, so extract into the **parent** `/data/local/nhsystem`, not into `.../kali-armhf` (that double-nests).
- **Unmount before removing the old chroot:** NetHunter bind-mounts `/dev /proc /sys /system` AND fuse-mounts `/sdcard` into the chroot. `rm -rf` with those live would wipe host device nodes / internal storage. Use `killkali` then verify `mount | grep -c nhsystem` is 0.
- **Non-interactive chroot:** use `chroot <path> /bin/bash -c "export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin; ..."`. **Must set PATH** or Kali binaries don't resolve (inherits Android's PATH). `bootkali_bash` drops to an interactive shell and hangs non-interactive sessions.
- **Disk is tight (~1.4 GB free):** do NOT `apt upgrade` (500+ pkgs breaks dpkg mid-transaction). Install tools individually.

## 4. Wi-Fi / Nexmon (BCM4339)

- Chip: `sdio:...d4335` = BCM4339. Firmware `/system/vendor/firmware/fw_bcmdhd.bin` is **already Nexmon-patched** (`nexmon (Oct 7 2016)` build string). `nexutil` lives Android-side at `/system/xbin/nexutil`, reachable in the chroot via the `/system` bind mount.
- Kali 2025.3's Nexmon refresh targeted the **Pi 5 and Galaxy S10**, *not* BCM4339 — the release notes reference the Nexus 5 as the predecessor. So the 2016 patched firmware is still state-of-the-art for this chip; nothing newer to gain.

### Monitor-mode rules (the hard-won recipe)
- Enable: `nexutil -m2` (with radiotap). Disable: `nexutil -m0`. Read: `nexutil -m`, `nexutil -k`.
- **Set channel BEFORE enabling monitor.** Channel via raw chanspec: `nexutil -s0x1001 -v0x<chanspec>`, where chanspec = `0x1000 + channel` (ch1=`0x1001`, ch6=`0x1006`). The `-k6/20` short form did **not** work.
- **Never bounce the interface while in monitor** (`ip link set wlan0 down/up`) — throws `__nex_driver_io: error` and resets monitor to 0. (That error string appears constantly and is otherwise harmless noise.)
- **The interface reports link-type `EN10MB`, not radiotap** — a Nexmon quirk, not a fault. `tcpdump` misparses the radiotap header as fake Ethernet MACs. Fix: capture to pcap, then `editcap -T ieee-802-11-radiotap in.pcap out.pcap` before decoding with `tshark`.
- `tcpdump` needs `-Z root` in the fresh rootfs (no `tcpdump` user exists).
- Capture is fully proven: beacons, data frames, EAPOL all captured with valid radiotap.

### Injection — WORKS, via raw sockets
- **Confirmed on-air:** a raw `AF_PACKET`/`SOCK_RAW` socket sending `radiotap + 802.11 deauth` frames — **200/200 injected frames captured back on-air** (deauth spoofing the operator's own AP). Injection genuinely transmits.
- The deauth frame is 34 bytes: 8-byte radiotap (`0000 0800 0000 0000`) + FC `c000` + dur `0000` + addr1(receiver) + addr2(AP) + addr3(AP) + seq `0000` + reason `0700`.

### Why standard tools fail — the central discovery
`airodump-ng`, `aireplay-ng`, and `mdk3` **all fail identically** on this card:
```
ioctl(SIOCSIWMODE) failed: Operation not supported
Failed to allocate generic netlink cache
```
They share aircrack-ng's **`osdep`** layer, which sets monitor mode via wireless-extensions `SIOCSIWMODE` (and/or nl80211) — a path the Nexmon `bcmdhd` driver does not implement. This affects **both** the Kali chroot binaries and Hijacker's bundled binaries when invoked from a plain shell. `aircrack-ng` (offline, file-based) works fine — only live-capture/injection card-init is blocked.

**The fix a custom tool provides:** bypass osdep entirely — raw `AF_PACKET` for capture and injection, `nexutil` for radio control. This is what `nexhunt` does.

## 5. The Google-app launcher trap (a real mistake, fixed)

Removing `com.google.android.googlequicksearchbox` (the "Google app", 561 MB) **removed the home launcher** — the stock Google Now Launcher (`com.google.android.launcher`, at `/system/app/GoogleHome`) is a `.StubApp` that redirects HOME to the Google app's `com.google.android.launcher.GEL` activity. No other launcher was installed (only `oat` leftovers of Launcher2).

**Do NOT fully `pm uninstall` the Google app on this ROM** unless a third-party launcher is installed first.

**Restore procedure (keeps the 441 MB update off, costs only the ~52 MB factory version):**
```
pm install -r --user 0 /system/priv-app/Velvet/Velvet.apk
pm enable com.google.android.googlequicksearchbox/com.google.android.launcher.GEL
```
Verify with `am start -a android.intent.action.MAIN -c android.intent.category.HOME` then check `mFocusedApp` in `dumpsys window`.

**Diagnostic caveat on this old build:** `cmd` doesn't exist and `pm resolve-activity` returns "unknown command"; grep counts of `category.HOME` in `dumpsys package` are unreliable. Trust behavioral tests (`am start` → focused app), not those commands.

Gmail / Magazines / GoogleCamera have no launcher dependency and were removed cleanly.

## 6. FUSE / storage fragility

Toggling Wi-Fi (`svc wifi disable/enable`) can crash the sdcard FUSE daemon — a **zombie** child of `vold` — producing `Transport endpoint is not connected` for `/sdcard` and `/storage/emulated/0` system-wide (apps lose storage). User data is safe on real ext4 at `/data/media/0`. **Fix:** `setprop ctl.restart vold` (reaps the zombie, rebuilds the mount).

## 7. Hijacker

- Bundles its own aircrack suite at `/data/data/com.hijacker/files/bin/`.
- **Config bugs found in the operator's install:** `iface` was `wlan1mon` (nonexistent — must be `wlan0`); enable/disable monitor commands were `nexutil -m true`/`-m false` (invalid syntax — "Too many arguments"). Correct: `nexutil -m2` / `nexutil -m0`.
- After fixing those, Hijacker **scans successfully** (its app-layer invocation tolerates the osdep `SIOCSIWMODE` error where a plain CLI call bails). Its active features (deauth) were not separately confirmed working through the app.
- **Alternatives with Nexmon support are thin:** the official Nexmon app (nexmon.org — a firmware/util installer, not an attack suite), Hijacker (chrisk44, or the more-maintained **yesimxev** fork). `bcmon` is BCM4330-only. cSploit/zANTI are managed-mode tools, not monitor-mode. An external USB adapter over OTG sidesteps Nexmon entirely and unlocks the full toolset.

## 8. `svc` does NOT work from the chroot (affects Wi-Fi restore)

- `svc`/`cmd`/`settings`/`am` **abort inside the chroot** (SIGABRT, rc 134) — they need the Android runtime (app_process/ART), which the chroot's linker/libs can't provide, even with `/system` bind-mounted.
- `setprop` **does** work from the chroot (it only needs the `/dev` property socket). Verified: a property set in the chroot reads back on the Android side.
- **Consequence for Wi-Fi restore:** the fast reconnect (`svc wifi disable/enable`, ~6 s) is only available from **Android context**, not the chroot. From the chroot, the best available is `nexutil -m0` + `setprop ctl.restart p2p_supplicant` (the station supplicant service on Android 6), after which Android's framework reconnects on its own — **slow and variable (~1-2 min)** and not forceable faster from the chroot. `nexhunt` kicks the reconnect, checks briefly, and tells the user to toggle Wi-Fi in Quick Settings for an instant restore. (This is the same practical limitation Hijacker has — it just runs `nexutil -m false` and leaves reconnection to the user.)
- A plain Wi-Fi toggle (without the thorough reset) can leave a **dead data path** (associated, has IP, 0 throughput). The reliable Android-context recovery is: `nexutil -m0` → `svc wifi disable` → `ip link set wlan0 down` → `nexutil -m0` → `svc wifi enable`.

## 9. Deliverables produced this session

- **`wifimon`** — bash monitor-mode helper. Chroot `/usr/local/bin/wifimon`; backup `/sdcard/nethunter/wifimon.sh`.
- **`nexhunt`** — Python Nexmon-native toolkit (scan / handshake / deauth / crack). Chroot `/usr/local/bin/nexhunt`; backup `/sdcard/nethunter/nexhunt.py`. Source + tests in the repo at `nexhunt/`.
- **On-device `README.md`** at `/sdcard/nethunter/README.md` — command reference + nexhunt usage.
- Repo docs: this file, the nexhunt design + plan.

Restore a tool after a chroot rebuild:
```
cp /sdcard/nethunter/nexhunt.py /usr/local/bin/nexhunt && chmod 755 /usr/local/bin/nexhunt
```
