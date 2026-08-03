# User guide

This guide assumes nexhunt is installed and you can run it. If not, see [Installing nexhunt](installing-nexhunt.md).

> ⚖️ **Only use this on networks you own or are explicitly authorized to test.** Deauthing and capturing handshakes on other people's networks is illegal in most countries. The examples below assume you're testing **your own** Wi-Fi.

## Starting nexhunt

In **NetHunter Terminal → Kali**, as root:

```bash
python3 /usr/local/bin/nexhunt
```

You'll see a banner and the main menu:

```
================================================
 nexhunt - Nexmon Wi-Fi toolkit (wlan0/BCM4339)
 For networks you OWN or are authorized to test.
================================================

-- main --
  1) Scan for networks
  2) Targets
  3) Crack a handshake
  0) Back
> 
```

Type a number and press Enter. **`0` always goes back / quits.** You never type MAC addresses — every target and client is picked from a numbered list.

---

## 1. Scan

Choose **1**. nexhunt enables monitor mode and hops channels 1–11 (~40 seconds), then reports what it found:

```
[*] scanning ch 1-11 ...
[+] 9 APs, 3 with clients
```

The results are held in memory for the rest of your session. Scanning again refreshes them.

> While scanning, your normal Wi-Fi is disconnected (that's how monitor mode works). It comes back when you quit — see [Wi-Fi restore](#quitting-and-wi-fi).

## 2. Passive capture (recommended)

This is the main way to use nexhunt. You pick a channel to **park** on, and nexhunt sits silently in monitor mode recording the WPA handshake of **every** network on that channel — captured whenever a device joins or rejoins (a phone waking up, someone walking in, a router reboot). It **transmits nothing**, so it's stealthy and works on any Nexmon phone, including ones whose injection is flaky.

From the menu choose **2**, then enter a channel (the scan tells you which channels are busy). Or launch it straight from the shell:

```bash
nexhunt passive 6
```

You'll see a live tally, and each handshake as it lands:

```
[*] parked on channel 6 - passive capture, Ctrl-C to stop
    ch6 | 25s | 0 handshakes | 7 APs seen
[+] handshake: MyNetwork (94:6a:77:49:d5:65) -> /root/handshakes/MyNetwork_946a7749d565_1785716599.pcap
    ch6 | 33s | 1 handshakes | 7 APs seen
```

Press **Ctrl-C** when you're done — it stops and restores Wi-Fi. Each network's handshake is saved as its own clean `.pcap` in `/root/handshakes/`, ready to [crack](#3-crack-a-handshake).

**Be patient** — a handshake only crosses the air when a device connects, so a busy network yields one in seconds and an idle one can take a while. (If you don't want to wait, [Active capture](#3-active-capture-force-a-handshake) forces it with a deauth — but that needs working injection.)

**Multi-phone rig:** if you have several phones, park each on a different channel — `nexhunt passive 1`, `nexhunt passive 6`, `nexhunt passive 11` — to cover the whole 2.4 GHz band at once.

## 3. Active capture (force a handshake)

Choose **3** to *force* a handshake instead of waiting for one: nexhunt shows the access points, you pick one, and it **deauths** a client to make it reconnect — capturing the handshake right away. This only works if your phone's Nexmon build injects reliably (see [Deauth / injection](deauth-injection.md)); if deauth does nothing, use **passive capture** instead.

You get the access points, strongest signal first:

```
  #  SSID                  CH  PWR  ENC
  1  my home network        1  -30  WPA2
  2  Neighbor-2G            6  -71  WPA2
  3  <hidden>              11  -80  WPA2
target #> 1
```

- **CH** = channel, **PWR** = signal (closer to 0 is stronger), **ENC** = encryption.
- `<hidden>` means the network isn't broadcasting its name.

Pick your network's number. You get its action menu:

```
-- my home network  94:6A:77:49:D5:65  ch1 --
  1) Capture handshake
  2) Deauth
  3) Show clients
  0) Back
> 
```

### Show clients

Choose **3** to list the devices currently talking to that AP (phones, laptops, etc. that nexhunt saw during the scan):

```
clients: aa:bb:cc:dd:ee:ff, 11:22:33:44:55:66
```

If it says `(none seen)`, no client traffic was captured during the scan — try scanning again, or use a broadcast deauth (below).

### Capture handshake

Choose **1**. A WPA "handshake" is the 4-message exchange a device and router do when the device connects. Capturing it lets you test the password offline. To make a handshake happen, nexhunt briefly **deauths** a client so it reconnects, and watches for the exchange.

Flow:

1. nexhunt asks which client to target (or `0` for all clients / broadcast).
2. It sets the channel, starts capturing, sends a short deauth burst, and waits (up to ~60s).
3. On success:
   ```
   [+] saved /root/handshakes/my_home_network_1754063400.pcap
   ```
   On no capture:
   ```
   [!] no handshake, retry
   ```

**Tips for capturing a handshake:**
- There must be a **client connected** to the AP — a handshake only happens when a device (re)connects. If nobody's on the network, there's nothing to capture. Connect a phone/laptop to your own network first.
- If it fails, just try again — deauth timing is a bit random.
- Targeting a **specific client** is more reliable than broadcast.

### Deauth

Choose **2** to send deauth frames without capturing. Pick a client (or `0` for all). nexhunt shows the exact target and asks you to confirm:

```
Deauth my home network / client aa:bb:cc:dd:ee:ff
confirm (y/N)> y
[+] sent 128 deauth frames
```

This knocks the client off the network; it will normally reconnect on its own. Use it to test your network's resilience, or to force a handshake manually before capturing.

## 3. Crack a handshake

Choose **3** from the main menu. nexhunt lists your saved captures:

```
  1) my_home_network_1754063400.pcap
capture #> 1
wordlist path> /usr/share/wordlists/rockyou.txt
```

Enter the path to a wordlist. nexhunt runs `aircrack-ng` and streams its progress. If the password is in the list:

```
KEY FOUND! [ your-password-here ]
[+] KEY: your-password-here
```

Otherwise it reports the list was exhausted.

**About wordlists:**
- Kali often ships `rockyou.txt` at `/usr/share/wordlists/rockyou.txt.gz` — gunzip it first: `gunzip /usr/share/wordlists/rockyou.txt.gz`.
- Cracking on the Nexus 5's old CPU is **slow**. For anything but a weak/known password, copy the `.pcap` to a laptop and crack it there with `aircrack-ng` or `hashcat`.
- Cracking only finds passwords that are **in your wordlist**. A strong random password won't be found — which is the point of testing your own.

---

## Quitting and Wi-Fi

Choose **0** at the main menu (or press Ctrl-C). nexhunt turns monitor mode off and nudges Android to reconnect Wi-Fi.

**Your Wi-Fi will take ~1–2 minutes to come back**, because nexhunt can't force a fast reconnect from inside the chroot (a real device limitation — [why](troubleshooting.md#wi-fi-doesnt-reconnect-after-using-nexhunt)). To get it back instantly, **toggle Wi-Fi off and on in Quick Settings.**

## Where things are saved

- **Handshake captures:** `/root/handshakes/*.pcap` (inside the chroot).
- Copy them out to analyze elsewhere: `cp /root/handshakes/*.pcap /sdcard/`.

## A typical session

```
python3 /usr/local/bin/nexhunt
  1  (scan)                         → wait ~40s
  2  (targets) → 1 (your network)
     3  (show clients)              → note your laptop is connected
     1  (capture handshake) → 1     → wait, "[+] saved ...pcap"
     0  (back)
  0  (back)
  3  (crack) → 1 → /path/to/wordlist.txt
  0  (quit)                         → toggle Wi-Fi in Quick Settings
```
