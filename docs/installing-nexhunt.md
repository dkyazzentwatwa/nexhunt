# Installing nexhunt

**Prerequisites:** a rooted phone with Kali NetHunter and its chroot installed, and Nexmon monitor mode working (`nexutil -m2` gives `monitor: 2`). If not, do [Install from a stock phone](install-from-stock.md) first, or at least verify [Step 9 there](install-from-stock.md#step-9--verify-nexmon-monitor-mode-works).

nexhunt is a **single Python file**. Installing it just means putting that one file on the phone and marking it executable. There are three ways.

---

## Method A — download in the NetHunter terminal (has internet)

In **NetHunter Terminal → Kali**, as root:

```bash
curl -fsSL -o /usr/local/bin/nexhunt \
  https://raw.githubusercontent.com/dkyazzentwatwa/nexhunt/main/nexhunt.py
chmod 755 /usr/local/bin/nexhunt
```

(Replace `USER` with the real GitHub path once you've pushed the repo.)

Verify it loads:

```bash
python3 /usr/local/bin/nexhunt --selftest
```

You should see `preflight: OK` and `monitor: 2`. (It will then try to restore Wi-Fi — that's expected; see the [Wi-Fi restore note](#a-note-on-wi-fi-after-selftest).)

## Method B — push from your computer over adb (no phone internet needed)

On your computer, with `nexhunt.py` downloaded and the phone connected:

```bash
# find your device serial
adb devices

# push into the chroot (adjust the chroot path if yours differs)
adb exec-in "su -c 'cat > /data/local/nhsystem/kali-armhf/usr/local/bin/nexhunt; chmod 755 /data/local/nhsystem/kali-armhf/usr/local/bin/nexhunt'" < nexhunt.py
```

If you have multiple devices attached, add `-s <serial>` after `adb`.

### `deploy.sh` (for developers)

The repo includes `deploy.sh`, which pushes to the chroot **and** keeps a backup copy on the phone's storage, then verifies the copies match by md5. Set your serial first:

```bash
ANDROID_SERIAL=<your-serial> ./deploy.sh
```

## Method C — copy the file by hand

Copy `nexhunt.py` to the phone's storage (USB, cloud, etc.), then from the NetHunter Kali terminal:

```bash
install -m755 /sdcard/nexhunt.py /usr/local/bin/nexhunt
```

---

## Keep a backup on the phone

So you don't lose it if you rebuild the chroot, keep a copy on the phone's internal storage:

```bash
mkdir -p /sdcard/nethunter
cp /usr/local/bin/nexhunt /sdcard/nethunter/nexhunt.py
```

After a chroot rebuild, restore it with:

```bash
install -m755 /sdcard/nethunter/nexhunt.py /usr/local/bin/nexhunt
```

---

## Run it

```bash
python3 /usr/local/bin/nexhunt
```

You must run it **as root, inside the Kali chroot** (the NetHunter Terminal's "Kali" session). That's where `tshark`, `aircrack-ng`, and friends live.

Next: **[User guide →](user-guide.md)**.

---

## A note on Wi-Fi after `--selftest`

`--selftest` briefly turns on monitor mode, which disconnects your normal Wi-Fi. nexhunt turns monitor back off and nudges Android to reconnect, but **reconnection from the chroot is slow (~1–2 minutes)** — this is a device limitation, not a bug (details in [Troubleshooting](troubleshooting.md#wi-fi-doesnt-reconnect-after-using-nexhunt)). To get Wi-Fi back instantly, toggle Wi-Fi off/on in the phone's Quick Settings.

## Verifying the download (optional but good practice)

If you publish releases with checksums, verify before installing:

```bash
sha256sum nexhunt.py
# compare against the SHA256 published on the release page
```
