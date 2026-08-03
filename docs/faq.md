# FAQ

### Is this legal?
Using nexhunt against **your own** network, or a network you have **explicit written permission** to test, is generally fine and is how security testing works. Using it against networks you don't own or aren't authorized to test (deauthing strangers, capturing their handshakes) is **illegal** in most countries and can carry serious penalties. See [SECURITY.md](../SECURITY.md). You are responsible for how you use it.

### Do I really not need a USB Wi-Fi adapter?
Correct — that's the whole point. On a Nexmon-patched Broadcom chip, the phone's **internal** Wi-Fi does monitor mode and injection. No OTG dongle. (If you *have* a good USB adapter, you don't need nexhunt at all — just use the normal aircrack-ng suite.)

### Why not just use Hijacker?
Hijacker is a fine GUI and worth having — in fact nexhunt uses the **same** Nexmon injection method Hijacker does (its `aireplay-ng` + `libfakeioctl` shim; nexhunt even stages those binaries from Hijacker — see [Deauth / injection](deauth-injection.md)). The differences: (a) nexhunt is one integrated **scan → deauth → handshake → crack** flow you can script and log, rather than a point-and-tap GUI; (b) it handles the fiddly bits for you (auto-disassociate to free the channel lock, `editcap -F pcap` so aircrack can read the capture, human-readable logs on the phone); and (c) it's a tiny readable Python file you can understand and modify. Use whichever fits — you need Hijacker installed anyway, since that's where the shim binaries come from.

### Why does my Wi-Fi take so long to come back?
Because nexhunt runs inside the Kali chroot, and Android's fast `svc wifi` toggle **can't run there**. It nudges the supplicant instead and Android reconnects on its own (~1–2 min). Toggle Wi-Fi in Quick Settings to force it instantly. Full explanation in [Troubleshooting](troubleshooting.md#wi-fi-doesnt-reconnect-after-using-nexhunt).

### Will this work on my [not-a-Nexus-5] phone?
Maybe — if it has a Nexmon-patched Broadcom chip and Kali NetHunter. Only the Nexus 5 (BCM4339) is *tested*. See [Compatibility](compatibility.md) and please report back if you try another device.

### Does it support 5 GHz?
Not yet. v1 is 2.4 GHz only (channels 1–14). 5 GHz uses different chanspec encoding and hasn't been implemented/tested.

### Can it crack any Wi-Fi password?
No. Cracking only finds passwords that are **in the wordlist you provide**. A strong, random, or long passphrase won't be in any practical wordlist — which is exactly what testing your own network should confirm. Also, WPA3 and enterprise (802.1X) networks aren't the target here; this is classic WPA/WPA2-PSK handshake capture.

### Cracking is painfully slow on the phone. Normal?
Yes — the Nexus 5's 2013 CPU is slow. Capture on the phone, then copy the `.pcap` to a laptop/desktop and crack there with `aircrack-ng` or `hashcat`.

### Do I need internet on the phone to install nexhunt?
No. You can push the single file over USB with adb (Method B in [Installing nexhunt](installing-nexhunt.md)). Internet only helps if you want to `curl` it directly or install missing chroot tools with `apt`.

### It says `missing tool: tshark`. Why isn't it bundled?
nexhunt is intentionally just one small file and relies on tools that already come with Kali (`tshark`, `aircrack-ng`, `tcpdump`, `editcap`). Install any missing ones with `apt-get install`. See [Troubleshooting](troubleshooting.md#missing-tool-tshark-or-tcpdumpeditcapaircrack-ng).

### Is it safe for my phone? Could it brick it?
nexhunt itself just toggles the radio and moves packets — it won't brick anything. The **install-from-stock** process (unlocking, flashing ROM/root/NetHunter) is the risky part, and that risk is inherent to modding any Android phone, not specific to nexhunt. See the warnings in [Install from a stock phone](install-from-stock.md).

### How do I update nexhunt?
Replace the single file: re-download `nexhunt.py` and copy it to `/usr/local/bin/nexhunt` again (see [Installing nexhunt](installing-nexhunt.md)). Your captures in `/root/handshakes/` are untouched.

### Where are captured handshakes stored?
`/root/handshakes/*.pcap` inside the chroot. Copy them out with `cp /root/handshakes/*.pcap /sdcard/`.

### Can I contribute / add my device?
Please do — especially compatibility reports for other Nexmon chips. See [Contributing](../CONTRIBUTING.md).
