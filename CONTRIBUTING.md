# Contributing to nexhunt

Thanks for wanting to help! nexhunt is a small, readable project and contributions of all sizes are welcome — especially **compatibility reports for other Nexmon devices**, which is the single most useful thing right now.

## Ways to contribute

- **Report a device.** Tried nexhunt on something other than a Nexus 5? Open an issue with your phone, chip (`cat /sys/class/net/wlan0/device/modalias`), Android/NetHunter version, and what worked/didn't. We'll update the [compatibility table](docs/compatibility.md).
- **Report a bug.** Include your device, the exact command, and the **full output** (including the `preflight`/`--selftest` result).
- **Improve the docs.** Beginner confusion is a bug. If a doc tripped you up, a PR fixing it is very welcome.
- **Add a feature.** Open an issue to discuss first for anything non-trivial, so we agree on scope before you build.

## Project shape

nexhunt is deliberately **one file** (`nexhunt.py`, standard-library Python 3 only — no pip installs) so it's trivial to read, audit, and copy onto a phone. Please keep it that way unless there's a strong reason not to.

The code is organized into clear sections: radio control (`nexutil`), capture, injection, handshake, crack, preflight/safety, and the menu UI. Pure functions (frame building, parsing) are separated from device I/O so they can be tested off-device.

## Development setup

You do **not** need a phone to work on the pure logic.

```bash
git clone https://github.com/dkyazzentwatwa/nexhunt
cd nexhunt
python3 -m unittest test_nexhunt -v      # runs off-device, no hardware needed
```

The tests cover the correctness-critical pure functions: channel→chanspec encoding, the deauth frame bytes, the `tshark` output parsers, and the EAPOL-completeness check. **Add a test for any pure function you change**, and run the suite before submitting.

### Testing on a device

For device-touching changes you'll need a Nexmon phone with NetHunter. Push your working copy with:

```bash
ANDROID_SERIAL=<your-serial> ./deploy.sh    # pushes to the chroot + a /sdcard backup
```

Then run `python3 /usr/local/bin/nexhunt --selftest` on the phone. Remember: monitor mode disconnects Wi-Fi, and restore is slow from the chroot — toggle Wi-Fi in Quick Settings when you're done.

### Building the Android app

The app lives in `android/`. Build, test, and lint it with:

```bash
cd android && ./gradlew test assembleDebug lintDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

**Use a JDK 17–21 (21 LTS recommended).** This project pins Gradle 8.11.1 / AGP
8.7.3, which don't yet support JDK 25 — and recent Android Studio ships a JDK 25
JBR, so a CLI build picks it up and fails with a cryptic `IllegalArgumentException`
while compiling the build scripts. Point Gradle at a supported JDK, e.g.:

```bash
JAVA_HOME="$(/usr/libexec/java_home -v 21)" ./gradlew assembleDebug
```

(or set the Gradle JDK to 21 under Android Studio → Settings → Build Tools → Gradle).

## Style

- Match the existing style: clear names, short functions, comments that explain *why* (especially the Nexmon quirks).
- No new third-party dependencies in `nexhunt.py`.
- Keep device-specific constants (paths, interface, supplicant service) near the top of the file and documented in [compatibility](docs/compatibility.md).

## Pull requests

1. Keep PRs focused — one change per PR.
2. Make sure `python3 -m unittest test_nexhunt` passes.
3. Describe what you changed and how you tested it (including device, if relevant).

## A note on responsible use

nexhunt is for testing networks you own or are authorized to test. Please don't submit features whose primary purpose is covert, mass, or unauthorized attacks. See [SECURITY.md](SECURITY.md).

## Code of conduct

Be kind and constructive. Assume good faith. Harassment isn't welcome. Maintainers may remove comments or contributions that don't meet this bar.
