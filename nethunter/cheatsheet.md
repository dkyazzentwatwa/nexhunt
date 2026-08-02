# Cheat Sheet

One-page reference. All commands run in the **NetHunter Terminal → Kali** unless noted. **Your own networks/devices only.**

## Start / stop
```
python3 /usr/local/bin/nexhunt        # launch the menu toolkit
python3 /usr/local/bin/nexhunt --selftest   # quick health check
nexutil -m2        # monitor mode ON      nexutil -m0   # OFF
nexutil -m         # check (want: monitor: 2)
nexutil -s30 -i -v6                     # set channel 6 (this phone's form)
```
> Wi-Fi drops in monitor mode. Toggle Wi-Fi in Quick Settings to get it back fast. `__nex_driver_io: error` = ignore.

## Find networks
```
python3 /usr/local/bin/nexhunt        # menu: 1) Scan, 2) Targets
wifimon scan 6                        # quick scan of channel 6
kismet -c wlan0                       # full recon → http://localhost:2501
```
App: **WiFiAnalyzer** (channels/signal, no disconnect).

## Capture a handshake
```
# easiest: nexhunt menu → Targets → pick AP → Capture handshake
wifite -i wlan0                       # automated: pick target, it captures
hcxdumptool -i wlan0 -w cap.pcapng -c 6   # modern capture (PMKID+handshake)
aircrack-ng /root/handshakes/*.pcap   # verify a capture has a handshake
```
Captures: `/root/handshakes/` (nexhunt). Copy out: `cp /root/handshakes/*.pcap /sdcard/`

## Crack a handshake
```
gunzip /usr/share/wordlists/rockyou.txt.gz     # prepare wordlist (once)
aircrack-ng cap.pcap -w /usr/share/wordlists/rockyou.txt
hcxpcapngtool -o hash.hc22000 cap.pcapng       # convert for hashcat
hashcat -m 22000 hash.hc22000 /usr/share/wordlists/rockyou.txt
```
> Cracking is slow on the phone — copy the capture to a laptop for real work.

## Deauth (kick a device — your own)
```
# nexhunt menu → Targets → pick AP → Deauth → pick client → confirm
```

## Network tools
```
nmap -sn 192.168.1.0/24               # who's on the LAN
nmap -sV 192.168.1.10                 # ports + services on a host
bettercap -iface wlan0                # MITM prompt: net.probe on / net.show
reaver -i wlan0 -b AA:BB:CC:DD:EE:FF -vv   # WPS PIN attack
bully wlan0 -b AA:BB:CC:DD:EE:FF            # WPS PIN attack (alt)
msfconsole                            # exploitation framework
hydra -l admin -P wordlist ssh://192.168.1.1   # crack a login service
```

## Android apps
- **Hijacker** — GUI Wi-Fi attacks (Interface `wlan0`, enable `nexutil -m2`, disable `nexutil -m0`)
- **PCAPdroid** — capture your own phone's app traffic (no monitor mode)
- **WiFiAnalyzer** — channel/signal viewer (no monitor mode)

## Fixing common issues
```
# Wi-Fi won't come back after monitor mode:
#   → toggle Wi-Fi in Quick Settings (fastest)
# Scan finds nothing:
#   → turn Wi-Fi OFF first (5 GHz can lock the channel), then scan
# Storage "Transport endpoint not connected" (from an Android root shell):
setprop ctl.restart vold
# After a reboot: open NetHunter app → START KALI CHROOT before using the terminal
```

## Where things live
- Tools you built: `/usr/local/bin/nexhunt`, `/usr/local/bin/wifimon`
- Backups (survive chroot rebuild): `/sdcard/nethunter/`
- Handshakes: `/root/handshakes/`
- Wordlists: `/usr/share/wordlists/`
