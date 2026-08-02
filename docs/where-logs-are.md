# Where are the logs?

Every time nexhunt does something (scan, capture a handshake, deauth, crack, restore
Wi-Fi) it writes one line to a log file. Each line is a small JSON object:

```json
{"timestamp": 1785702829.78, "device": "Nexus 5", "firmware": "6.37.32.RC23.34.43 (r639704)", "interface": "wlan0", "channel": 6, "action": "scan", "result": "ok", "failure_reason": "", "path": null}
```

nexhunt writes the log to **two places**, in two formats:

| Copy | Path | Format | Who can see it |
|------|------|--------|----------------|
| Canonical | `/root/nexhunt/nexhunt.log` (inside the Kali chroot) | JSON, one object per line | Only from a chroot shell; for scripts/devs |
| **Phone-visible** | `/sdcard/nethunter/nexhunt-log.txt` | Plain readable text | **The Files app** — Internal storage → `nethunter` → `nexhunt-log.txt` |

The phone-visible copy is the easy one: open your **Files** app, go to **Internal storage → nethunter**, and tap **`nexhunt-log.txt`**. It sits right next to `nexhunt.py`, and looks like this:

```
# nexhunt activity log - one line per action, newest at the bottom.
2026-08-02 13:45:03  scan       ok          ch6
2026-08-02 13:46:10  handshake  saved       /root/handshakes/MyWifi_1785702829.pcap
2026-08-02 13:47:00  restore    incomplete  - connectivity not verified in 24s
```

### Why `.txt` and not `.log`?
Android has **no default app for `.log` files**, so tapping one does nothing ("cannot open file"). A `.txt` opens in Chrome, Google Docs, or any text viewer — so the phone-visible copy is deliberately a `.txt`. (The canonical `.log` inside the chroot stays JSON for scripts.)

> **Note on the timestamp:** the time in each line comes from the *chroot's* clock, which is usually **UTC**, so it may be a few hours off from your phone's displayed time. The order is always correct. To make the chroot match your phone, set its timezone once, e.g. `ln -sf /usr/share/zoneinfo/America/New_York /etc/localtime` inside Kali.

`--selftest` prints exactly where the log ended up, so when in doubt just run:

```bash
python3 /usr/local/bin/nexhunt --selftest
```

## "I don't see nexhunt-log.txt in Internal storage"

The phone-visible copy is **best-effort**. On most phones it just works. On **older Android (6.x)** the chroot can't normally write to `/sdcard` — Android serves internal storage through a FUSE layer that denies writes even to root. If that's your phone, you'll still have the canonical copy inside the chroot, but nothing shows up in Files.

The fix is a one-line bind-mount that exposes the *raw* storage folder (which root **can** write) to the chroot at `/sdcard/nethunter`. Add it to your boot script (Magisk `service.d`) **after** the line that mounts `sdcard`:

```sh
K=/data/local/nhsystem/kali-armhf
mkdir -p /data/media/0/nethunter 2>/dev/null
mkdir -p "$K/sdcard/nethunter" 2>/dev/null
mountpoint -q "$K/sdcard/nethunter" || mount -o bind /data/media/0/nethunter "$K/sdcard/nethunter"
```

Why this works: `/storage/emulated/0` (what the chroot normally sees as `/sdcard`) is the FUSE view with synthetic, un-writable permissions; `/data/media/0` is the *same files* on the raw ext4 filesystem, plain `root`-owned, so root can write there freely. Binding it over `/sdcard/nethunter` gives the chroot a writable window, and because it's the same underlying data, files you write show up in the Files app immediately.

To apply it right now without rebooting, run those `mount` lines once as root from an Android shell (`su`).

> On newer Android (7+ with sdcardfs) the chroot can usually write `/sdcard` directly, so no bind is needed — the phone-visible copy appears on its own.

## Wi-Fi reconnect is slow / restore says `restoration_incomplete`

Related gotcha you'll see in the log. When nexhunt turns monitor mode off it restarts
the Wi-Fi supplicant, then waits ~24 s to confirm the internet is back. On some builds
(notably the 2020.x NetHunter on Nexus 5) the phone takes **1–2 minutes** to
re-associate, which is longer than that window — so the log records
`"result": "incomplete", "failure_reason": "connectivity not verified in 24s"`.

That's honest reporting, not a broken restore: monitor mode **is** off and Wi-Fi **is**
coming back. To reconnect instantly, toggle Wi-Fi in Quick Settings.

## Changing the paths

Both locations are constants near the top of `nexhunt.py`:

```python
LOG_DIR = "/root/nexhunt"
LOG_FILE = "/root/nexhunt/nexhunt.log"
PUBLIC_LOG_DIR = "/sdcard/nethunter"
PUBLIC_LOG_FILE = "/sdcard/nethunter/nexhunt-log.txt"
```

Point `PUBLIC_LOG_*` anywhere your file manager can reach. If a target is unwritable,
nexhunt silently skips it — logging never crashes a scan or capture.
