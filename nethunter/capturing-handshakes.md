# Capturing WPA Handshakes

To test a Wi-Fi password, you first capture the **handshake** — the short exchange a device and router perform when the device connects. Once you have it, you can test passwords against it *offline* (covered in [cracking-passwords.md](cracking-passwords.md)).

> **Your own network only.** To capture a handshake you generally have to **deauthenticate** a device (briefly kick it off so it reconnects). Doing that to devices you don't own is illegal. Test with your own router and your own phone/laptop as the "client."

## How a handshake capture works

1. Put the Wi-Fi card in monitor mode on the **target's channel**.
2. Start capturing.
3. A device must **connect or reconnect** to the network — that's when the 4-message handshake happens.
4. To make that happen on demand, you send a **deauth** frame to kick a connected device; it reconnects automatically, and you catch the handshake.

So you need a **client connected** to the network. If nobody's on it, there's no handshake to catch.

## Option A — nexhunt (easiest)

```
python3 /usr/local/bin/nexhunt
```

- **1) Scan** → **2) Targets** → pick your network
- Choose **1) Capture handshake**
- Pick a client (or "all"), and nexhunt automatically: sets the channel, starts capturing, sends a deauth burst, watches for the handshake, and saves it:

```
[+] saved /root/handshakes/my_home_network_1754063400.pcap
```

If it says "no handshake, retry" — make sure a device is connected to your network, and try again. Captures land in `/root/handshakes/`.

## Option B — wifite (automatic, powerful)

`wifite` is an automated attack tool. It scans, then attacks targets you pick, handling deauth and capture for you.

```
wifite -i wlan0
```

- It lists networks; press `Ctrl-C` when your target appears, then type its number.
- It tries to capture a handshake (WPA) automatically and saves it (in `hs/` by default).
- Great for "just get me a handshake" without fiddling.

> On this phone wifite drives the same Nexmon monitor mode. If it complains about the interface, make sure nothing else is using monitor mode, and that Wi-Fi is off if you were on 5 GHz.

## Option C — hcxdumptool (modern, PMKID + handshakes)

`hcxdumptool` is the modern capture tool. It can grab a **PMKID** (a hash some routers hand out with *no client needed*) as well as full handshakes.

```
# capture to a file for ~60 seconds on your target's channel
hcxdumptool -i wlan0 -w mycapture.pcapng -c 6
# (Ctrl-C to stop)
```

Then convert it into a crackable format with **hcxtools** (see cracking guide):

```
hcxpcapngtool -o hash.hc22000 mycapture.pcapng
```

`hash.hc22000` is what you feed to **hashcat**. PMKID capture is nice because it can work even when no device is actively connecting.

## Deauth by itself

Sometimes you just want to kick a device (e.g., to test your network's resilience). In nexhunt: **Targets → pick AP → 2) Deauth → pick client → confirm**. It shows the exact target and asks you to confirm before sending.

## Verify you got a good handshake

Before spending time cracking, check the capture actually contains a complete handshake:

```
aircrack-ng /root/handshakes/my_home_network_1754063400.pcap
```

If it lists the network with "(1 handshake)", you're good. If not, capture again (a device must reconnect during the capture window).

## Where captures live

- **nexhunt:** `/root/handshakes/*.pcap`
- **wifite:** `hs/` in your current folder
- **hcxdumptool:** wherever you pointed `-w`

Copy a capture off the phone to crack it on a faster computer:

```
cp /root/handshakes/*.pcap /sdcard/
```

Next: **[cracking-passwords.md](cracking-passwords.md)**.
