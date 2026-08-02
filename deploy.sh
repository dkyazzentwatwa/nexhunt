#!/bin/bash
# Deploy nexhunt to a NetHunter phone over adb:
#   - installs to the Kali chroot's /usr/local/bin/nexhunt
#   - keeps a backup copy on the phone's storage
#   - verifies the copies match by md5
#
# Usage:
#   ./deploy.sh                       # uses the only attached device
#   ANDROID_SERIAL=<serial> ./deploy.sh   # pick a device when several are attached
#   CHROOT=/data/local/nhsystem/kali-arm64 ./deploy.sh   # non-default chroot path
set -e

# Device selection: honor ANDROID_SERIAL if set, else let adb pick the sole device.
ADB="adb"
[ -n "$ANDROID_SERIAL" ] && ADB="adb -s $ANDROID_SERIAL"

# Kali chroot path (override with CHROOT=... if yours differs).
K="${CHROOT:-/data/local/nhsystem/kali-armhf}"

SRC="$(dirname "$0")/nexhunt.py"
[ -f "$SRC" ] || { echo "cannot find $SRC"; exit 1; }

echo "Deploying $SRC -> $K/usr/local/bin/nexhunt"
$ADB exec-in "su -c 'cat > $K/usr/local/bin/nexhunt; chmod 755 $K/usr/local/bin/nexhunt'" < "$SRC"
$ADB exec-in "su -c 'mkdir -p /data/media/0/nethunter; cat > /data/media/0/nethunter/nexhunt.py; chmod 644 /data/media/0/nethunter/nexhunt.py'" < "$SRC"

sleep 1  # let the writes settle before verifying

# md5 helper: macOS uses `md5 -q`, Linux uses `md5sum`.
if command -v md5 >/dev/null 2>&1; then LOCAL_MD5="$(md5 -q "$SRC")"; else LOCAL_MD5="$(md5sum "$SRC" | cut -d' ' -f1)"; fi
echo "local:  $LOCAL_MD5"
$ADB shell "su -c 'echo -n chroot:; md5sum $K/usr/local/bin/nexhunt | cut -d\" \" -f1; echo -n backup:; md5sum /data/media/0/nethunter/nexhunt.py | cut -d\" \" -f1'"
echo "If all three match, you're deployed. Run: python3 /usr/local/bin/nexhunt --selftest"
