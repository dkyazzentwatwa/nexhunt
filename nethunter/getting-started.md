# Getting Started

Read this before anything else. It shows you how to open the Kali terminal, turn on monitor mode, and the few rules that keep things working on this specific phone.

## 1. Open the Kali terminal

1. Open the **NetHunter** app once and tap **START KALI CHROOT** (in the Kali Chroot Manager). This "boots" the Linux environment. You only need to do this after a reboot.
2. Open the **NetHunter Terminal** app.
3. Choose **Kali**.

You're now in a full Kali Linux shell, running as **root** (the `#` prompt). Everything in these guides is typed here unless it says "Android app."

Quick test — this should print a Kali version:

```
cat /etc/os-release
```

## 2. What is "monitor mode"?

Normally your Wi-Fi chip only listens for traffic meant for *your* phone. **Monitor mode** makes it listen to **all** Wi-Fi traffic in the air around you — every network's beacons, and the data frames between other devices and their routers. This is what makes scanning, handshake capture, and injection possible.

Your Nexus 5 is special: it can do monitor mode **on its built-in Wi-Fi chip**, with no USB adapter. That's thanks to "Nexmon" firmware.

The tool that switches it on is `nexutil`. But you rarely call it directly — **nexhunt and wifimon do it for you**.

## 3. Turn monitor mode on and off (by hand)

Usually you let nexhunt/wifimon handle this, but here's how it works underneath:

```
# turn monitor mode ON
nexutil -m2

# check it (should say: monitor: 2)
nexutil -m

# set a channel (this phone needs this exact form)
nexutil -s30 -i -v6      # channel 6

# turn monitor mode OFF (back to normal Wi-Fi)
nexutil -m0
```

## 4. The golden rules for THIS phone

These are quirks specific to the Nexus 5 + Nexmon. Knowing them saves hours of confusion:

- **Your Wi-Fi disconnects during monitor mode.** Normal. It reconnects in ~1–2 minutes, or toggle Wi-Fi in Quick Settings to force it.
- **`__nex_driver_io: error` is harmless noise.** You'll see it a lot. Ignore it as long as `nexutil -m` says `monitor: 2`.
- **Set the channel with `nexutil -s30 -i -v<channel>`.** The older `chanspec` form doesn't work on this build. (nexhunt already does this correctly.)
- **If your phone is connected to a 5 GHz network, monitor mode can get "stuck" on that channel.** If a scan finds nothing, **turn Wi-Fi off first**, then scan. (Monitor mode disconnects you anyway.)
- **Don't run `apt upgrade`** casually — install tools one at a time (`apt install <tool>`) so you don't run the phone out of disk.

## 5. Your first real action

The easiest way to see it all working — launch nexhunt and do a scan:

```
python3 /usr/local/bin/nexhunt
```

Pick **1) Scan for networks**. It hops through the channels and lists what's around you. Full walkthrough in [finding-networks.md](finding-networks.md).

## 6. When you're done

- In nexhunt, choose **0** to quit — it turns monitor mode off and restores Wi-Fi.
- If you used tools by hand, run `nexutil -m0` and then toggle Wi-Fi in Quick Settings.

That's the whole rhythm: open Kali → do your thing (monitor mode on) → quit (monitor mode off) → Wi-Fi back. Now pick a guide.
