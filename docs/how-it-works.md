# How it works

This explains *why* nexhunt exists and how it does what the normal tools can't. If you just want to use it, the [User guide](user-guide.md) is enough — but understanding this makes troubleshooting much easier, and it's genuinely interesting.

## The setup: monitor mode on an internal chip

Normally, capturing raw Wi-Fi frames ("monitor mode") and sending arbitrary frames ("injection") requires a special USB adapter. **Nexmon** changes that: it's a firmware patch for certain Broadcom/Cypress chips that unlocks monitor mode + injection on the chip *already inside your phone*. On the Nexus 5's **BCM4339**, the patched firmware lives at `/system/vendor/firmware/fw_bcmdhd.bin`, and a small tool called **`nexutil`** flips the chip between normal and monitor mode.

So the raw capability is there. The problem is the software on top of it.

## The problem: standard tools fail

Try to run the usual aircrack-ng suite against the Nexmon interface and every tool dies the same way:

```
ioctl(SIOCSIWMODE) failed: Operation not supported
Failed to allocate generic netlink cache
Error setting monitor mode on wlan0
```

`airodump-ng`, `aireplay-ng`, and `mdk3` **all** do this — and so does Hijacker's bundled copy of them when you run it from a plain shell. Why?

They share a compatibility layer inside aircrack-ng called **`osdep`** (OS-dependent layer). Before capturing, `osdep` tries to *put the interface into monitor mode itself*, using the standard Linux Wireless Extensions call **`SIOCSIWMODE`** (and, failing that, nl80211/netlink). But the Nexmon `bcmdhd` driver **doesn't implement those interfaces** — monitor mode is a firmware-level thing you toggle with `nexutil`, invisible to the wireless-extensions API. So `osdep` asks the driver "please switch to monitor mode," the driver says "not supported," and the tool gives up before it ever captures a packet.

Crucially, the *chip* is perfectly capable — it's already in monitor mode via `nexutil`. It's `osdep`'s insistence on doing the switch *its* way that fails.

## The fix: skip osdep, use raw sockets

nexhunt never goes through `osdep`. It talks to the interface at the lowest level Linux offers: a **raw packet socket** (`AF_PACKET` / `SOCK_RAW`). Raw sockets don't try to configure monitor mode — they just read and write bytes on an interface that's *already* in monitor mode (courtesy of `nexutil -m2`). No `SIOCSIWMODE`, no failure.

This works for both directions:

- **Capture:** with monitor mode on, `tcpdump` (also a raw-socket reader) captures real 802.11 frames. nexhunt uses this for scanning and handshake capture.
- **Injection:** nexhunt builds an 802.11 frame in memory and `send()`s it on a raw socket. We verified this concretely — **200 out of 200 injected deauth frames were captured back on the air.** Injection genuinely transmits.

So nexhunt's job is: use `nexutil` to control the radio, raw sockets to move frames, and standard parsers (`tshark`) and crackers (`aircrack-ng`, which is offline and file-based, so it never touches `osdep`) for the rest.

## A wrinkle: the frames look like Ethernet

When you capture on the Nexmon interface, the kernel reports the link type as **`EN10MB` (Ethernet)** rather than the expected `radiotap`. The frames *are* radiotap-wrapped 802.11 — the label is just wrong. If you hand them straight to `tshark` it misreads them.

nexhunt fixes this the same way you would by hand: it re-tags the capture with **`editcap -T ieee-802-11-radiotap`** before parsing. After that, `tshark` decodes beacons, data frames, and EAPOL handshakes perfectly.

## Putting it together

Here's the whole pipeline for a scan:

```
nexutil -m2                     enable monitor mode (firmware)
nexutil -s0x1001 -v0x1006       set channel 6 (chanspec = 0x1000 + channel)
tcpdump -i wlan0 -Z root ...    capture raw frames to a pcap
editcap -T ieee-802-11-radiotap re-tag as radiotap
tshark -T fields ...            extract BSSID/SSID/channel/signal/clients
                                → nexhunt parses into a numbered table
```

For a deauth:

```
nexutil -m2 ; set channel
build 34-byte frame: radiotap + 802.11 deauth (addr1=client, addr2/3=AP)
raw AF_PACKET socket .send(frame) × N
```

## The bytes of a deauth frame

For the curious, here's exactly what nexhunt injects (34 bytes):

```
00 00 08 00 00 00 00 00   radiotap header (version 0, length 8, no fields)
c0 00                     frame control: type=management, subtype=deauth(12)
00 00                     duration
ff ff ff ff ff ff         addr1 = receiver (broadcast, or a specific client)
94 6a 77 49 d5 65         addr2 = source (the AP's BSSID)
94 6a 77 49 d5 65         addr3 = BSSID (the AP again)
00 00                     sequence
07 00                     reason code 7 ("class 3 frame from nonassociated STA")
```

Spoofing the AP as the source is what makes the client believe the network kicked it off.

## Why Wi-Fi restore is awkward

nexhunt runs **inside the Kali chroot**, because that's where `tshark`/`aircrack-ng` live. But the fast way to bounce Wi-Fi — Android's `svc wifi` command — **aborts inside the chroot** (it needs Android's app runtime, which the chroot's Linux environment can't provide). The lower-level `setprop` *does* work from the chroot, so nexhunt restarts the Wi-Fi supplicant that way; but Android then reconnects on its own slow schedule (~1–2 min), which can't be hurried from the chroot. That's the whole reason the "toggle Wi-Fi in Quick Settings to reconnect faster" advice exists. See [Troubleshooting](troubleshooting.md#wi-fi-doesnt-reconnect-after-using-nexhunt).

## Further reading

- [Nexmon project](https://github.com/seemoo-lab/nexmon) — the firmware-patching framework that makes all of this possible.
- [aircrack-ng](https://www.aircrack-ng.org/) — the suite whose `osdep` layer we route around, and whose offline `aircrack-ng` we use for cracking.
- nexhunt's own [design notes](dev/design.md) and [session findings](dev/session-findings.md) for the blow-by-blow of how this was figured out.
