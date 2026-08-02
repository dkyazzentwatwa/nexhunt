# Compatibility

**Short version:** nexhunt is tested on the **Nexus 5 (BCM4339)**. Other Nexmon-capable Broadcom chips *should* work because nexhunt only depends on Nexmon monitor mode + raw sockets — but nobody has verified them yet. If you try one, please [open an issue](../CONTRIBUTING.md) and tell us how it went so we can fill in this table.

## What nexhunt actually requires

nexhunt doesn't care about your exact phone model. It requires four things to be true:

1. A **Nexmon-patched firmware** for your Broadcom/Cypress Wi-Fi chip, so the internal card can do monitor mode + injection.
2. **`nexutil`** available on the device (it ships with Nexmon / NetHunter).
3. A **Linux userland** with `python3`, `tcpdump`, `tshark`, `editcap`, `aircrack-ng` — i.e. the Kali NetHunter chroot.
4. **Root**.

If all four hold, nexhunt has a good chance of working, because it bypasses the driver limitation that breaks the normal tools (see [How it works](how-it-works.md)).

## Device table

| Device | Chip | Status | Notes |
|---|---|---|---|
| Nexus 5 (`hammerhead`) | BCM4339 | ✅ **Tested** | The reference device. Scan, deauth injection, offline crack all verified on-air. |
| Nexus 6P (`angler`) | BCM4358 | ❓ Untested | Nexmon supports BCM4358; likely works. Report back. |
| Nexus 6 (`shamu`) | BCM4356 | ❓ Untested | Nexmon support exists. Unverified with nexhunt. |
| Sony Xperia Z1/Z2 | BCM4339 | ❓ Untested | Same chip as Nexus 5 — good odds. |
| LG G2 / G Flex | BCM4339 | ❓ Untested | Same chip family. |
| Samsung Galaxy Note 3 | BCM4339 | ❓ Untested | Same chip family. |
| Raspberry Pi 3/4 (built-in Wi-Fi) | BCM43430/43455 | ❓ Untested | Nexmon supports these, but it's not a "phone" workflow; `nexhunt`'s Android-specific bits (`setprop ctl.restart p2p_supplicant`, `svc` notes) won't apply. |

Legend: ✅ tested & working · ❓ should work, unverified · ❌ known not to work.

## Chip vs device

The thing that matters is the **Wi-Fi chip**, not the phone name. To find yours from a root shell:

```bash
# the modalias encodes the chip; d4335 == BCM4339
cat /sys/class/net/wlan0/device/modalias
```

Chips Nexmon is known to support include BCM4339, BCM4358, BCM4356, BCM43430, BCM43455, BCM4366c0, and others — see the [Nexmon project](https://github.com/seemoo-lab/nexmon) for the authoritative list.

## Nexmon builds vary — nexhunt adapts automatically

Even two Nexus 5s can run different Nexmon/`nexutil` builds that behave differently. nexhunt was hardened against this after being brought up on a second Nexus 5 whose build differed from the first in four ways — all handled automatically now, no config needed:

| Behavior | Build A | Build B | How nexhunt copes |
|---|---|---|---|
| Channel set | raw chanspec write | `WLC_SET_CHANNEL` ioctl (`nexutil -s30 -i -v<ch>`) | sends both; the wrong one is a no-op |
| Monitor frames | radiotap headers | plain 802.11 (no radiotap) | detects by peeking the first frame's bytes |
| `tshark` SSID output | hex | plain string | `decode_ssid` accepts both |
| No radiotap → no signal | signal present | signal shows as unknown (`-100`) | still lists the AP; only signal strength is missing |

So if scanning finds nothing on one build but the card clearly does monitor mode, it's usually a channel-set or encapsulation quirk — which nexhunt already auto-handles. If you hit a *new* variation, please report it.

## Things that are device-specific in nexhunt

A few defaults are tuned for the Nexus 5 and may need changing on other hardware. They're all near the top of `nexhunt.py`:

| Constant | Default | When to change |
|---|---|---|
| `NEXUTIL` | `/system/xbin/nexutil` | If your Nexmon install puts `nexutil` elsewhere. |
| `SUPPLICANT_SVC` | `p2p_supplicant` | The Android Wi-Fi supplicant init service name; differs across Android versions (`wpa_supplicant` on some). Used only for Wi-Fi restore. |
| interface name | `wlan0` | Almost always `wlan0`, but some devices differ. |
| channels | `1..11` (2.4 GHz) | nexhunt currently does 2.4 GHz only. 5 GHz needs different chanspec math. |

## Known non-goals

- **5 GHz** — v1 is 2.4 GHz only (channels 1–14). The chanspec encoding for 5 GHz is different and untested here.
- **External USB adapters** — if you have an OTG monitor-mode dongle, you don't need nexhunt; use the normal aircrack-ng suite, which works fine with real mac80211 drivers.
