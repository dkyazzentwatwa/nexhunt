# The Android Apps

Three graphical apps are installed in your normal app drawer (the **Android** side, not the Kali terminal). They're friendlier than the command line and good for quick tasks.

> Same rule as everywhere: your own networks/devices only.

## Hijacker — Wi-Fi attacks with a GUI

A graphical front-end for the aircrack-ng tools (airodump, aireplay, mdk3, reaver). Tap networks instead of typing commands.

**One-time setup** (Menu → Settings):
- **Interface:** `wlan0`
- **Enable Monitor Mode:** `nexutil -m2`
- **Disable Monitor Mode:** `nexutil -m0`

**Using it:**
- The main screen scans and shows access points and their clients.
- Tap a network → you get options to deauth clients, capture handshakes, etc.
- It handles monitor mode for you (so your Wi-Fi drops while it's active).

**Good to know on this phone:** Hijacker's *scanning* works well, but its channel-hopping and some attack modes can be flaky because of the Nexus 5's Nexmon quirks. If an attack misbehaves in Hijacker, the command-line **nexhunt** or **wifite** are usually more reliable. Think of Hijacker as the quick, tap-friendly option.

## PCAPdroid — capture YOUR phone's traffic

Different from the others: PCAPdroid captures the network traffic of **apps on your own phone** — no monitor mode, no root tricks, no disconnecting Wi-Fi. It works like a local VPN that records what your apps send.

**Use it to:**
- See what servers an app talks to.
- Inspect your own app traffic for privacy/debugging.
- Export a `.pcap` to analyze in Wireshark/tshark later.

**Using it:**
- Open PCAPdroid → **Start**. Android asks to allow a "VPN" — that's just PCAPdroid capturing locally (nothing leaves your phone).
- Optionally pick a single app to capture.
- Stop when done; export the capture if you want.

This is the safe, always-legal one — it only ever looks at **your own** device's traffic.

## WiFiAnalyzer — see the Wi-Fi landscape

A simple, read-only view of the Wi-Fi around you. **No monitor mode, doesn't disconnect you.**

**Use it to:**
- **Channel graph:** see which Wi-Fi channels are crowded — handy for choosing a clean channel for your own router, or spotting which channel a target uses.
- **Signal meter:** watch a network's strength as you move — find where it's strongest (or where a device is).
- **AP list:** names, security types, channels of nearby networks.

It can only *look*, never attack — which makes it a perfect, low-risk companion for the command-line tools when you just need to understand the airspace.

## When to reach for an app vs the terminal

| Situation | Use |
|---|---|
| Quick tap-to-scan/attack | **Hijacker** |
| Inspect my own phone's app traffic | **PCAPdroid** |
| See channels/signal without disconnecting | **WiFiAnalyzer** |
| Reliable capture/crack, scripting, real power | **the Kali terminal** (nexhunt, wifite, etc.) |

The apps are convenient, but the **terminal tools are where the real capability is**. Use the apps to scout, the terminal to work.
