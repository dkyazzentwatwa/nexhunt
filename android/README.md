# Nexhunt Android

This is the beginner-friendly Android front end for Nexhunt. It targets the
rooted Nexus 5 / BCM4339 research setup and delegates radio work to the
existing NetHunter backend rather than reimplementing the proven raw-socket
path in the APK.

## Requirements

- Android 6 / API 23 or newer
- Root access with a working `su`
- Kali NetHunter armhf chroot at `/data/local/nhsystem/kali-armhf`
- Nexhunt installed at `/usr/local/bin/nexhunt` inside that chroot
- Nexmon firmware and `nexutil`
- `tcpdump`, `tshark`, `editcap`, and `aircrack-ng` in the chroot

The app detects missing pieces and explains how to fix them. It does not flash
firmware or modify `/system`.

## Build

From this directory:

```bash
./gradlew test assembleDebug lintDebug
```

If the wrapper has not been generated yet, use a local Gradle installation:

```bash
gradle test assembleDebug lintDebug
```

Install the debug APK with:

```bash
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

## Backend bridge

The app invokes fixed, argument-quoted commands through `su` and `chroot`:

```text
chroot /data/local/nhsystem/kali-armhf /usr/bin/python3 /usr/local/bin/nexhunt --json scan
```

The backend emits newline-delimited JSON events. Human terminal mode remains
unchanged. See `CLAUDE_HANDOFF.md` for the event contract and known proof gaps.

## Proof state

- Python backend tests: run from the parent project with `python3 -m unittest -v`.
- Android build/UI tests: depend on the local SDK and Gradle environment.
- Live BCM4339 scan, capture, injection, and Wi-Fi restoration: must be proven
  on the physical Nexus 5 and are not implied by a successful APK build.
