# Deauth / frame injection on Nexmon

## The short version

nexhunt's deauth runs **`aireplay-ng` under the Nexmon shim** (`LD_PRELOAD=libfakeioctl.so`), staged into the chroot by a one-time deploy step. This is the same method the **Hijacker** app uses, and it's the *only* thing that actually radiates frames on this hardware.

## Why not raw sockets?

nexhunt originally injected deauth frames with a raw `AF_PACKET` socket to bypass aircrack's `osdep` layer (which fails `ioctl(SIOCSIWMODE)` on the Nexmon `bcmdhd` driver). **That approach does not work.** Verified on two Nexus 5s: the kernel's `tx_packets` counter increments, but the frames never reach the air — no client is ever kicked, no handshake appears. Every variation was tried (minimal radiotap, full radiotap with rate + TX flags, plain 802.11, unicast both directions, broadcast, paced) — all zero effect.

## What actually works

The Nexmon project ships a shim, `libfakeioctl.so` (plus `libnexmon.so`), that intercepts the `ioctl` calls aircrack makes and routes injection through the Nexmon firmware. Run an **Android-built** `aireplay-ng` with it preloaded and injection works — confirmed with aireplay's own test:

```
## nexmon ioctl hook active
## sa_family = ARPHRD_IEEE80211_RADIOTAP
Injection is working!
```

The chroot's *own* (current Kali) aireplay does **not** pair with these shims — it's newer and netlink-first, while the shims target the older WEXT path. So nexhunt uses the **Android** aireplay + shim, staged into the chroot and run via the bionic loader.

## Staging (one-time, per phone)

The toolchain lives in the Hijacker app's private data, which the chroot can't see, so it's copied in from the Android side:

```bash
adb push tools/stage-inject.sh /data/local/tmp/stage-inject.sh
adb shell su -c 'sh /data/local/tmp/stage-inject.sh'
```

This copies `aireplay-ng` + `iwconfig/iwlist/iwpriv/iw` + `libfakeioctl.so` + `libnexmon.so` into `/root/nexinj` (and the wireless tools into the chroot's `sbin` paths, which aireplay probes). Requires the **Hijacker app** (chrisk44) installed and opened once so it unpacks those binaries. If `deauth()` reports *"nexmon inject toolchain not staged"*, run this.

## Prerequisites for a handshake

A 4-way handshake only crosses the air when a device **connects or reconnects** to the AP. So:

- **A client must be connected** to the target network. With no client, deauth has nothing to kick and no handshake is ever exchanged — this is the most common "it didn't work."
- The radio must be on the AP's channel. nexhunt handles this automatically (`ensure_monitor` disassociates to free the channel lock, then tunes).

## Per-phone note

Injection reliability varies by Nexmon build. One Nexus 5 here injects cleanly (100% in aireplay's test); another shows interface instability (`Network is down`) under sustained injection. If deauth is flaky on a given phone, that phone's firmware/build is the variable — reflash it to match a known-good one.
