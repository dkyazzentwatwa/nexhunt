# NetHunter Nexus 5 — Beginner's Field Guide

Everything installed on your phone, explained in plain language, with copy-paste examples. Start here.

> ⚠️ **Authorized use only.** Everything in these guides is for testing **networks and devices you own**, or that you have **explicit written permission** to test. Capturing handshakes, deauthenticating clients, or cracking passwords on other people's networks is **illegal** in most countries. You are responsible for what you do. When an example uses a target, it means *your own* network.

## What's on your phone

**Your own tools**
- **nexhunt** — menu-driven Wi-Fi toolkit (scan / capture handshake / deauth / crack), built for this phone's Nexmon chip. See [finding-networks](finding-networks.md) and [capturing-handshakes](capturing-handshakes.md).
- **wifimon** — quick monitor-mode helper (scan/capture/deauth from one command).

**Kali command-line tools** (in the NetHunter Terminal)
- **Wi-Fi:** `wifite`, `aircrack-ng`, `hcxdumptool`, `hcxtools`, `reaver`, `bully`, `kismet`
- **Network:** `nmap`, `bettercap`
- **Cracking:** `hashcat`, `hydra`, `aircrack-ng`
- **Exploitation:** `metasploit` (`msfconsole`)

**Android apps** (in your app drawer)
- **Hijacker** — GUI for Wi-Fi attacks
- **PCAPdroid** — capture your phone's own network traffic
- **WiFiAnalyzer** — see nearby Wi-Fi channels and signal strength

## The two "places" you work

Your phone has **two environments**, and it matters which one you're in:

1. **Android** — your normal phone, the app drawer, Quick Settings. The Android apps (Hijacker, PCAPdroid, WiFiAnalyzer) live here.
2. **Kali (the chroot)** — a full Linux system inside your phone. This is where all the command-line tools live. You get to it through the **NetHunter Terminal** app → **Kali**.

Almost everything powerful happens in **Kali**. [getting-started](getting-started.md) shows you how to open it.

## Read these in order

1. **[getting-started.md](getting-started.md)** — open the Kali terminal, turn on monitor mode, the golden rules for this phone. **Read this first.**
2. **[finding-networks.md](finding-networks.md)** — see what Wi-Fi is around you (nexhunt, kismet, WiFiAnalyzer, Hijacker).
3. **[capturing-handshakes.md](capturing-handshakes.md)** — grab a WPA handshake (nexhunt, wifite, hcxdumptool).
4. **[cracking-passwords.md](cracking-passwords.md)** — test the handshake against a wordlist (aircrack-ng, hashcat).
5. **[more-tools.md](more-tools.md)** — nmap, bettercap, metasploit, hydra, reaver/bully, kismet.
6. **[android-apps.md](android-apps.md)** — the three phone apps.
7. **[cheatsheet.md](cheatsheet.md)** — one-page command reference. Keep this handy.

## The single most important habit

Wi-Fi monitor mode **disconnects your normal Wi-Fi** while it runs. That's expected. When you're done, your Wi-Fi comes back on its own in a minute or two — or **toggle Wi-Fi off/on in Quick Settings** to get it back instantly. Don't panic when your internet drops during a scan; it's supposed to.
