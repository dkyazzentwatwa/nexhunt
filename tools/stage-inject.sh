#!/system/bin/sh
# Stage the Nexmon frame-injection toolchain into the Kali chroot so nexhunt's
# deauth works. Run ONCE, as root, from the ANDROID side (adb shell su -c ...):
#
#     adb push tools/stage-inject.sh /data/local/tmp/stage-inject.sh
#     adb shell su -c 'sh /data/local/tmp/stage-inject.sh'
#
# Why a separate step: raw AF_PACKET injection does not radiate on the Nexmon
# bcmdhd driver, so nexhunt deauths via aireplay-ng under the libfakeioctl shim
# (the method the Hijacker app uses). Those binaries live in Hijacker's app data,
# which the chroot cannot see — so we copy them in from the Android side here.
#
# Arg 1 (optional): chroot path. Default /data/local/nhsystem/kali-armhf.
K=${1:-/data/local/nhsystem/kali-armhf}
HJ=/data/data/com.hijacker/files
DEST=$K/root/nexinj

if [ ! -d "$HJ/bin" ]; then
  echo "ERROR: Nexmon toolchain not found at $HJ"
  echo "Install the Hijacker app (chrisk44) — it bundles the Nexmon aireplay-ng"
  echo "and the libfakeioctl/libnexmon shim — open it once so it unpacks its"
  echo "binaries, then re-run this script."
  exit 1
fi

mkdir -p "$DEST"
for f in aireplay-ng iwconfig iwlist iwpriv iw; do
  cp "$HJ/bin/$f" "$DEST/" 2>/dev/null || echo "warn: missing $HJ/bin/$f"
done
cp "$HJ/lib/libfakeioctl.so" "$DEST/" 2>/dev/null || echo "warn: missing libfakeioctl.so"
cp "$HJ/lib/libnexmon.so"   "$DEST/" 2>/dev/null || echo "warn: missing libnexmon.so"
chmod 755 "$DEST"/* 2>/dev/null

# aireplay-ng probes standard sbin paths for the wireless tools -> stage there too
for d in sbin usr/sbin usr/local/sbin; do
  for t in iwconfig iwlist iwpriv iw; do
    cp "$DEST/$t" "$K/$d/$t" 2>/dev/null && chmod 755 "$K/$d/$t" 2>/dev/null
  done
done

echo "staged Nexmon inject toolchain -> $DEST:"
ls "$DEST"
echo "done. nexhunt deauth/handshake will now use the shim."
