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

## Capture: skip osdep, use raw sockets

For **capture**, nexhunt never goes through `osdep`. It reads at the lowest level Linux offers — `tcpdump` on an interface that's *already* in monitor mode (courtesy of `nexutil -m2`). No `SIOCSIWMODE`, no failure. This is how scanning and handshake capture work, and it's rock-solid.

## Injection: the twist (and the real fix)

Injection is where the obvious approach **fails silently**. You'd think you could build an 802.11 deauth frame and `send()` it on a raw `AF_PACKET` socket — and at first it looks like it works: the kernel's `tx_packets` counter goes up. But the frames **never actually hit the air**. We verified this the hard way on two phones: no client is ever kicked, no handshake ever appears. Every variation (radiotap or not, unicast or broadcast, paced or bursted) does nothing.

What *does* work is the **Nexmon injection shim**: `aireplay-ng` run with `LD_PRELOAD=libfakeioctl.so` (plus `libnexmon.so`). That shim intercepts the `ioctl` calls aircrack makes and routes injection through the Nexmon firmware — the same mechanism the **Hijacker** app uses. So nexhunt's `deauth()` shells out to a staged Android `aireplay-ng` under that shim. Full details, and the one-time staging step, are in **[Deauth / injection](deauth-injection.md)**.

So nexhunt's job is: `nexutil` to control the radio, `tcpdump` (raw sockets) to capture, `aireplay-ng` + the Nexmon shim to inject, and standard `tshark` / `aircrack-ng` (offline, file-based, never touches `osdep`) for parsing and cracking.

## A wrinkle: the frames look like Ethernet

When you capture on the Nexmon interface, the kernel reports the link type as **`EN10MB` (Ethernet)** rather than the expected `radiotap`. The frames *are* radiotap-wrapped 802.11 — the label is just wrong. If you hand them straight to `tshark` it misreads them.

nexhunt fixes this the same way you would by hand: it re-tags the capture with **`editcap -F pcap -T ieee-802-11-radiotap`** before parsing. After that, `tshark` decodes beacons, data frames, and EAPOL handshakes perfectly.

## Putting it together

Here's the whole pipeline for a scan:

```
nexutil -m2                     enable monitor mode (firmware)
nexutil -s0x1001 -v0x1006       set channel 6 (chanspec = 0x1000 + channel)
tcpdump -i wlan0 -Z root ...    capture raw frames to a pcap
editcap -F pcap -T ieee-802-11-radiotap re-tag as radiotap
tshark -T fields ...            extract BSSID/SSID/channel/signal/clients
                                → nexhunt parses into a numbered table
```

For a deauth:

```
disassociate (stop supplicant + bounce wlan0)   free the channel lock
nexutil -m2 ; set channel                        monitor on the AP's channel
LD_PRELOAD=/root/nexinj/libfakeioctl.so \        Nexmon injection shim
  aireplay-ng --deauth N -a <AP> [-c <client>] wlan0
```

## A deauth frame, for the curious

aireplay builds and sends the deauth frames; here's what one looks like on the air (26 bytes of 802.11, after any radiotap header):

```
c0 00                     frame control: type=management, subtype=deauth(12)
00 00                     duration
ff ff ff ff ff ff         addr1 = receiver (broadcast, or a specific client)
94 6a 77 49 d5 65         addr2 = source (the AP's BSSID)
94 6a 77 49 d5 65         addr3 = BSSID (the AP again)
00 00                     sequence
07 00                     reason code 7 ("class 3 frame from nonassociated STA")
```

Spoofing the AP as the source is what makes the client believe the network kicked it off. (nexhunt used to build this frame itself and inject it on a raw socket — that's the approach that *looked* right but never radiated. aireplay-under-the-shim is what actually transmits.)

## The channel lock

One more real-world snag: while the phone is **associated** to a Wi-Fi network — especially a 5 GHz one — the firmware pins the monitor channel to that network's channel and ignores channel-set, so 2.4 GHz hopping fails. nexhunt handles this automatically: before the first capture of a session it **disassociates** (stops the supplicant and bounces `wlan0`), which frees the channel; `restore_wifi()` reconnects afterward. You never have to touch Wi-Fi settings. (Note: this card only does reliable monitor/injection on **2.4 GHz** — a 5 GHz target, or a target whose clients are on 5 GHz, is out of reach.)

## Why Wi-Fi restore is awkward

nexhunt runs **inside the Kali chroot**, because that's where `tshark`/`aircrack-ng` live. But the fast way to bounce Wi-Fi — Android's `svc wifi` command — **aborts inside the chroot** (it needs Android's app runtime, which the chroot's Linux environment can't provide). The lower-level `setprop` *does* work from the chroot, so nexhunt restarts the Wi-Fi supplicant that way; but Android then reconnects on its own slow schedule (~1–2 min), which can't be hurried from the chroot. That's the whole reason the "toggle Wi-Fi in Quick Settings to reconnect faster" advice exists. See [Troubleshooting](troubleshooting.md#wi-fi-doesnt-reconnect-after-using-nexhunt).

## Further reading

- [Nexmon project](https://github.com/seemoo-lab/nexmon) — the firmware-patching framework that makes all of this possible.
- [aircrack-ng](https://www.aircrack-ng.org/) — the suite whose `osdep` layer we route around, and whose offline `aircrack-ng` we use for cracking.
- nexhunt's own [design notes](dev/design.md) and [session findings](dev/session-findings.md) for the blow-by-blow of how this was figured out.
