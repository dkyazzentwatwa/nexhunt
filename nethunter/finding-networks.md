# Finding Networks (Recon)

The first step of any Wi-Fi work is seeing what's around you: which networks exist, what channel they're on, how they're secured, and which devices ("clients") are connected. This guide covers the tools for that.

> Reminder: only act on **your own** networks. Looking (scanning) is generally passive, but stay in your lane.

## nexhunt scan — the easy start

The simplest, most beginner-friendly option. In the Kali terminal:

```
python3 /usr/local/bin/nexhunt
```

Choose **1) Scan for networks**. It sweeps channels 1–11 (~40s) and shows a numbered list:

```
  #  SSID                  CH  PWR  ENC
  1  my home network        6  -30  WPA2
  2  Neighbor-2G           11  -71  WPA2
  3  <hidden>               1  -80  WPA2
```

- **SSID** = network name (`<hidden>` = it doesn't broadcast its name)
- **CH** = channel · **PWR** = signal (closer to 0 = stronger) · **ENC** = security

Then choose **2) Targets** to pick a network by number and see its options (show clients, capture handshake, deauth). You never type a MAC address — everything is a number.

> On this phone, signal (**PWR**) may show as unknown/`-100`. That's a hardware limitation of its Nexmon build (no signal info in the raw frames) — the network list is still accurate.

## kismet — the serious recon tool

`kismet` is a full wireless-monitoring system with a web dashboard. Great for watching an area over time, logging everything, and wardriving with GPS.

Start it on a channel-hopping capture:

```
kismet -c wlan0
```

Then open a browser (on the phone or a laptop on the same network) to **http://localhost:2501** — you'll get a live dashboard of every network and device it sees. First run asks you to set a login.

- Kismet logs to `.kismet` files you can review later.
- With a GPS source it records locations → this is proper **wardriving** (and you can upload results to wigle.net's website).
- Press `Ctrl-C` in the terminal to stop.

> Kismet takes over the Wi-Fi interface (monitor mode), so your normal Wi-Fi is down while it runs — same as everything else here.

## wifimon scan — quick one-liner

If you just want a fast look at one channel without the full menu:

```
wifimon scan 6
```

That scans channel 6 for ~12 seconds and lists the access points it heard. Change `6` to any channel 1–11.

## WiFiAnalyzer (Android app) — no monitor mode needed

Open **WiFiAnalyzer** from your app drawer. It's the quickest way to **see channels and signal strength** without disconnecting your Wi-Fi:

- **Channel graph** — see which channels are crowded (useful for picking a clear channel, or finding where a target lives).
- **Signal meter** — point-and-move to find where a network is strongest.

This runs as a normal app (no monitor mode), so it won't drop your connection. It **can't** capture handshakes or do attacks — it's purely for *seeing* the Wi-Fi landscape. Great companion to the command-line tools.

## Hijacker (Android app) — GUI recon + attacks

Open **Hijacker**. It's a graphical front-end that shows a live list of networks and clients, and lets you tap to deauth or capture. It uses the same monitor mode.

**First-time setup (do this once):**
- Menu → Settings → **Interface**: set to `wlan0`
- **Enable Monitor Mode**: `nexutil -m2`
- **Disable Monitor Mode**: `nexutil -m0`

Then it will scan and show APs/clients. (Note: Hijacker's *scanning* works well on this phone; its channel-hopping and some attacks can be finicky because of the Nexmon quirks — nexhunt/wifite are often more reliable for the actual capture.)

## Which should I use?

| Goal | Best tool |
|---|---|
| "Just show me what's around" | **nexhunt scan** or **WiFiAnalyzer** app |
| Watch an area over time / wardrive | **kismet** |
| Quick single-channel look | **wifimon scan** |
| See channel congestion & signal | **WiFiAnalyzer** app |
| Tap-to-attack GUI | **Hijacker** |

Once you've found your target network, move on to **[capturing-handshakes.md](capturing-handshakes.md)**.
