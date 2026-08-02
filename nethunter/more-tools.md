# More Tools: Scanning, MITM, WPS & Exploitation

Beyond Wi-Fi handshakes, your phone has a full toolkit for network scanning, man-in-the-middle, WPS attacks, and exploitation. Here's what each does and a beginner example.

> **Authorized use only.** Everything below is for your own network/devices or an authorized engagement.

## nmap — see what's on a network

`nmap` maps out a network: which devices are online, what ports (services) they have open, and often what software they run. This is usually your **first move after connecting to a network** you're auditing.

```
# find live devices on your home network
nmap -sn 192.168.1.0/24

# scan one device for open ports + service versions
nmap -sV 192.168.1.10
```

- `-sn` = "ping scan," just discover hosts.
- `-sV` = detect service versions on open ports.
- Add `-A` for aggressive detection (OS, scripts) — slower but detailed.

nmap is safe, standard, and the backbone of network recon.

## bettercap — man-in-the-middle & network attacks

`bettercap` sits between devices on a network and lets you watch or manipulate traffic (ARP spoofing, sniffing, etc.). Powerful — use only on your own LAN.

```
bettercap -iface wlan0
```

That drops you into bettercap's own prompt. Useful starter commands inside it:

```
net.probe on        # discover devices on the LAN
net.show            # list them
```

From there you can enable sniffers and MITM modules. bettercap has a big feature set — start with `help` inside its prompt, and read its docs before running MITM against anything.

> To use bettercap on a LAN, the phone needs to be **connected** to that Wi-Fi (normal mode, not monitor mode). It's a *network* tool, not a monitor-mode tool.

## reaver & bully — WPS PIN attacks

Some routers have **WPS** (the "push button to connect" feature) which uses an 8-digit PIN. `reaver` and `bully` try to brute-force that PIN, which can reveal the Wi-Fi password — *if* WPS is enabled and unprotected.

```
# reaver against a WPS-enabled AP (your own)
reaver -i wlan0 -b AA:BB:CC:DD:EE:FF -vv

# bully does the same job, different engine
bully wlan0 -b AA:BB:CC:DD:EE:FF
```

- `-b` = the target router's MAC (BSSID), from a scan.
- Needs monitor mode (nexhunt/wifite conventions apply).
- Modern routers lock WPS after failed attempts, so this often doesn't work — but it's worth checking whether **your** router leaves WPS exposed (if reaver gets in, disable WPS on your router).

## metasploit — the exploitation framework

`metasploit` is the big one: a framework of exploits, payloads, and tools for testing whether a device/service is vulnerable. It's a deep topic; here's how to open it and look around.

```
msfconsole
```

First launch takes a minute. Inside its prompt:

```
search type:exploit name:smb      # find exploits by keyword
use <exploit/path>                # select one
info                              # read what it does + options
show options                      # see what you must set (RHOSTS, etc.)
```

Metasploit is for testing **your own** machines/VMs or authorized targets. It's the tool to grow into once you're comfortable with recon — start by reading about a specific exploit rather than firing blindly.

## kismet — wireless monitoring & wardriving

Covered in [finding-networks.md](finding-networks.md). Recap:

```
kismet -c wlan0     # then open http://localhost:2501
```

It logs every network/device it sees, supports GPS for wardriving, and gives you a live web dashboard. Best tool for surveying an area over time.

## Which tool for which job?

| I want to… | Tool |
|---|---|
| See devices/ports on a network | **nmap** |
| Intercept/manipulate LAN traffic | **bettercap** |
| Test if my router's WPS is weak | **reaver** / **bully** |
| Test a device/service for known exploits | **metasploit** |
| Survey/log all wireless over time | **kismet** |
| Capture a Wi-Fi handshake | nexhunt / wifite (see other guide) |

Next: **[android-apps.md](android-apps.md)**.
