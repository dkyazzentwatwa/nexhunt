# Flashing from stock & old-Android-6 fixes

## Bone-stock → NetHunter (the procedure that worked)

All fastboot from the Mac; TWRP touch steps by the user.

1. `fastboot oem unlock` (KitKat needs no OEM-unlock toggle; confirm on device — **wipes**).
2. Flash Google factory image **6.0.1 M4B30Z** (`hammerhead-m4b30z-factory-*.zip`):
   bootloader, radio, then boot/system/cache/userdata individually.
3. Flash **TWRP 3.7.0_9** to recovery. `fastboot reboot recovery` boots system on
   this bootloader — use `fastboot boot twrp.img` (RAM-boot) instead.
4. In TWRP: Magisk v27.0 → **`nethunter-2020.2-hammerhead-marshmallow-kalifs-full.zip`**
   (Re4son 3.5 kernel + Nexmon + nexutil + Kali chroot) → re-flash Magisk. Drive
   flashes over adb with `adb shell twrp install <zip>` (no touchscreen needed).
5. Boot → setup wizard. **Install Magisk Manager app separately**
   (`adb install Magisk-v27.0.apk`) — the zip installs Magisk core but not the
   manager, so root is denied until it's present.
6. Start the chroot via the NetHunter app "START KALI CHROOT"; deploy nexhunt + wifimon.

**Kernel clone (make a unit match phone 1):** phone 3's firmware+nexutil were
byte-identical to phone 1; only the kernel differed, and that diff broke monitor.
Cloned by `dd`-ing phone 1's `boot` partition onto phone 3's `boot` over adb+root
(no TWRP) — **back up the target's boot first** for fastboot recovery. A ramdisk
mismatch between M4B30Z and MMB29S was harmless; Magisk survived. After a boot
flash the chroot isn't auto-mounted until the NetHunter app / service.d starts it.

## Per-build Nexmon differences (auto-handled by nexhunt/wifimon)

| Concern | Phone 1 (Re4son 3.5) | 2020.2 build (phone 2) | 2019.4 build (phone 3) |
|---|---|---|---|
| Channel set | `nexutil -s0x1001 -v<chanspec>` | `nexutil -s30 -i -v<ch>` (WLC_SET_CHANNEL) | as phone 1 after kernel clone |
| Monitor frames | radiotap | plain 802.11 (no radiotap) | — |
| Signal strength | yes | **none** (no radiotap → −100/unknown) | — |
| tshark SSID | hex | plain text | — |
| Injection | **reliable (200/200)** | broken (HW) | injects after clone, but unstable (HW) |

Send both channel-set forms for portability. Detect radiotap by peeking the first
frame byte (`00 00`). `_tshark` must filter to tab-containing rows (tshark leaks
"Running as user root" to stdout).

## Missing `nexutil`

Some older NetHunter builds ship the Nexmon firmware but not `nexutil`. Extract it
from the NetHunter zip and drop it in:
```bash
unzip -j nethunter-*.zip "*nexutil*"     # -> boot-patcher/system/xbin/nexutil (ARM ELF)
# on device (root): mount -o rw,remount /system
cp nexutil /system/xbin/nexutil && chmod 755 /system/xbin/nexutil
chcon u:object_r:system_file:s0 /system/xbin/nexutil
mount -o ro,remount /system
```

## Minimal vs full rootfs (space-constrained units)

Full rootfs is ~7GB extracted. On a fuller daily phone, use
`kali-nethunter-rootfs-minimal-armhf.tar.xz` (~122MB / ~1GB extracted) + `apt
install` the tool set. Transfer big tarballs without making the phone do xz:
```bash
xz -dc rootfs.tar.xz | adb exec-in "su -c 'busybox tar xf - -C /data/local/nhsystem'"
```
The tarball's root dir is `kali-armhf/`, so extract into the **parent**. Verify by
file count vs `tar tf` (pipe exit status is misleading). The full NetHunter rootfs
already ships nmap/wifite/bettercap/metasploit/reaver/kismet/aircrack-ng.

## Old-Android-6 fixes (reusable for any 2015-era NetHunter)

- **NetHunter Store "error getting f-droid index" / broken HTTPS:** Android 6's
  2015 CA store lacks ISRG Root X1 (Let's Encrypt; DST Root X3 expired 2021-09).
  Install ISRG Root X1 into `/system/etc/security/cacerts/` named `<hash>.0` where
  `hash=$(openssl x509 -subject_hash_old -noout -in isrgrootx1.pem)` (= `6187b673`),
  file = PEM + `openssl x509 -text`; 644/root/`chcon u:object_r:system_file:s0`.
- **`apt` `NO_PUBKEY ED65462EC8D5E4C5`:** Kali rotated its 2025 repo key —
  `curl -fsSL https://archive.kali.org/archive-key.asc | apt-key add -`.
- **Current Kali tools fail on `libpcap0.8t64`/`libcurl4t64`:** the 2024 t64
  (64-bit time_t) transition renamed core libs; a 2020 base can't satisfy them.
  Swap to the current Kali **armhf** rootfs (glibc 2.42, runs fine on the old 3.4
  kernel), then tools install cleanly.
- **Launcher gotcha:** the stock home is the **Google app**
  (`com.google.android.googlequicksearchbox`), not `com.google.android.launcher`
  (a stub redirecting to `…launcher.GEL`). **Do NOT `pm uninstall` the Google app**
  — it removes the only home screen. Install a third-party launcher first if it
  must go. Restore: `pm install -r --user 0 /system/priv-app/Velvet/Velvet.apk`
  then `pm enable com.google.android.googlequicksearchbox/com.google.android.launcher.GEL`.
- **Backgrounded `apt` false-completion:** a backgrounded `adb shell "chroot … apt
  install"` reports the local task "done" while the phone-side apt keeps running.
  Poll `ps | grep [a]pt-get` on the device; don't re-run (dpkg lock collision).
