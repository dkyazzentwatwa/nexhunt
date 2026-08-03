# Troubleshooting

Every problem here is one we actually ran into (or that the design specifically guards against). Find your symptom.

## Quick diagnosis

Run the built-in self-test first — it checks the common failure points:

```bash
python3 /usr/local/bin/nexhunt --selftest
```

A healthy result:

```
preflight: OK
monitor: 2
[*] restoring wifi
restore states: monitor_disabled -> interface_up -> supplicant_restarted -> connectivity_verified
log: Files app > Internal storage > nethunter > nexhunt-log.txt (tap to open; /sdcard/nethunter/nexhunt-log.txt)
```

(On some phones the last restore state is `restoration_incomplete` — see [Where are the logs? / Wi-Fi reconnect is slow](#where-are-the-logs) below; that's usually just a slow reconnect, not a failure.)

If preflight lists problems, fix those first (each is explained below).

---

## Preflight failures

### `must run as root`
You're not root. Open **NetHunter Terminal → Kali** (which gives a root shell), or run `su` first. nexhunt needs root to open raw sockets and control the radio.

### `nexutil not found at /system/xbin/nexutil (is /system mounted?)`
Two possibilities:
- Your Nexmon install puts `nexutil` somewhere else. Find it: `find /system -name nexutil 2>/dev/null`, then edit the `NEXUTIL` constant near the top of `nexhunt.py`.
- You're in a chroot where `/system` isn't bind-mounted. Launch the chroot the normal NetHunter way (the app's terminal) so `/system` is mounted. Check with `mount | grep system`.

### `missing tool: tshark` (or tcpdump/editcap/aircrack-ng)
The tool isn't installed in the chroot. Install it:

```bash
apt-get update && apt-get install -y tshark aircrack-ng wireshark-common tcpdump
```

`editcap` comes with `wireshark-common`. **On a space-tight device, install tools one at a time** — a full `apt upgrade` can run you out of disk mid-transaction and break dpkg.

### `low disk: NN MB free`
The chroot is nearly full. Free space before capturing/cracking. Common culprits and safe cleanups are device-specific, but check `df -h /` and remove old captures in `/root/handshakes/`.

---

## Monitor mode

### `__nex_driver_io: error`
**This is normal noise on this card — ignore it.** It appears constantly when changing radio state. As long as `nexutil -m` prints `monitor: 2` after you enable it, monitor mode is working. nexhunt already suppresses this internally.

### `nexutil -m2` doesn't give `monitor: 2`
- Make sure the Nexmon firmware is actually installed (that's a NetHunter/Nexmon thing, not nexhunt). Verify: `nexutil -V` should print your platform and firmware version.
- Don't bounce the interface (`ip link set wlan0 down/up`) while trying to enable monitor — that resets it. Set the channel first, then enable monitor.

### `nexutil -m true` → `Too many arguments`
Wrong syntax (some guides and Hijacker defaults use this). This build wants a number: **`nexutil -m2`** to enable, **`nexutil -m0`** to disable. (If you're configuring Hijacker, use `nexutil -m2` / `nexutil -m0` and set the interface to `wlan0`.)

---

## Scanning finds nothing / few networks

- Give it the full channel sweep — scanning is ~40s for channels 1–11. Don't interrupt it.
- Weak antenna: the Nexus 5's internal antenna is modest. Move closer to the AP.
- Some networks only appear intermittently in beacons; scan again.
- If **zero** networks ever show, monitor mode probably isn't actually engaging — run `--selftest` and confirm `monitor: 2`.

## Handshake capture keeps failing (`no handshake, retry`)

A handshake only crosses the air when a device **connects or reconnects** to the AP. If it's not being captured:

- **There must be a client connected** to the target AP. Connect a phone or laptop to your own network, then try again.
- Target a **specific client** (not broadcast) — it's more reliable.
- Just retry — deauth/reconnect timing is inherently a bit random.
- Make sure you're capturing on the **AP's real channel** (nexhunt handles this automatically from the scan; if you script it manually, the channel must match).
- **You don't actually need deauth.** A handshake is captured whenever a device connects on its own. Just start the capture and toggle Wi-Fi off/on on a device you own that uses the network — you'll get a clean 4-way with no deauth at all.

### Deauth runs but no client ever disconnects (injection not supported on your build)

Some NetHunter/Nexmon builds do **monitor/capture but not frame injection**. Symptom: deauth "sends" (no error), but no device is ever kicked and no handshake appears. We confirmed this on a Nexus 5 running the **2020.2** build: `tx_packets` increments but frames don't radiate, and sustained injection even flaps the interface — while the **same nexhunt code injects fine on a different build** (200/200 frames on-air). So this is a **firmware/build limitation, not a nexhunt bug**, and no amount of retrying, header tweaking, or pacing fixes it from user space.

What still works on such a build: **scan, passive handshake capture (wait for a natural reconnect), and cracking.** If you need working deauth, reflash the phone to a build whose Nexmon firmware supports injection (match a phone where 200/200 is confirmed). To check quickly whether *your* phone injects, run a capture on your AP's channel while deauthing a client you own and watch whether that device actually drops.

## Cracking

### `no such wordlist`
The path you typed doesn't exist. Kali's `rockyou` is usually at `/usr/share/wordlists/rockyou.txt.gz` — unzip it first:

```bash
gunzip /usr/share/wordlists/rockyou.txt.gz
```

### Cracking is extremely slow
Expected — the Nexus 5's 2013 CPU is slow at this. For real wordlists, copy the `.pcap` to a computer and crack with `aircrack-ng` or `hashcat` there:

```bash
cp /root/handshakes/*.pcap /sdcard/     # then pull it off the phone
```

### `aircrack-ng` says "no valid handshake"
Your capture didn't get a complete 4-way handshake. Re-capture (see the handshake section above). nexhunt only saves captures it believes are complete, but edge cases happen — recapturing usually fixes it.

---

## Wi-Fi doesn't reconnect after using nexhunt

**This is expected and not a bug.** Here's the honest explanation:

The fast way to toggle Wi-Fi on Android is the `svc` command — but `svc` (and `cmd`, `settings`, `am`) **cannot run inside the Kali chroot**; they abort because they need the Android app runtime, which the chroot doesn't provide. So from the chroot, nexhunt can't force a fast reconnect. It returns the chip to normal mode and restarts the Wi-Fi supplicant, then Android's framework reconnects **on its own schedule — usually 1–2 minutes.**

To get Wi-Fi back **instantly**, do any one of these:

- **Toggle Wi-Fi off and on in Quick Settings** (easiest).
- From an **Android** shell (NetHunter Terminal → *AndroidSu*, not Kali):
  ```bash
  svc wifi disable; svc wifi enable
  ```
- Just wait a minute or two.

This is the same limitation every internal-chip Nexmon tool has (Hijacker included).

### Wi-Fi connects but has no internet ("dead data path")
Occasionally a toggle leaves the phone associated (it has an IP) but passing no traffic. Fix it with a clean toggle from an **Android** shell:

```bash
nexutil -m0
svc wifi disable
sleep 2
svc wifi enable
```

---

## Storage broke: "Transport endpoint is not connected"

If apps suddenly can't access `/sdcard` (Camera, Gallery, file manager fail) after Wi-Fi toggling, the Android storage (FUSE) daemon crashed. **Your files are safe** — they live on real storage at `/data/media/0`. Fix from an Android root shell:

```bash
setprop ctl.restart vold
```

That restarts the storage service and remounts `/sdcard`.

---

## Other devices (not Nexus 5)

If you're on a different Nexmon phone and Wi-Fi restore never works, the supplicant service name is probably different. Find it:

```bash
getprop | grep init.svc | grep -iE 'wpa|supplicant'
```

Then set `SUPPLICANT_SVC` near the top of `nexhunt.py` to that service name (e.g. `wpa_supplicant`). See [Compatibility](compatibility.md).

---

## Still stuck?

- Re-read the relevant section of the [User guide](user-guide.md) or [How it works](how-it-works.md).
- Check that the basics work outside nexhunt: `nexutil -m2` → `monitor: 2`, and `tcpdump -i wlan0 -Z root -c 5` captures something after monitor is on.
- Open an issue with: your device + chip, the exact command, and the full output. See [Contributing](../CONTRIBUTING.md).
