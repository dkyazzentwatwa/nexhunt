# Nexhunt Android

A polished **Jetpack Compose + Material 3** front end for the Nexhunt Nexmon
Wi‑Fi backend. It targets the rooted Nexus 5 / BCM4339 research setup and
delegates all radio work to the proven `nexhunt.py` backend over a line-oriented
JSON bridge — it never reimplements raw-socket radio behaviour or touches
firmware.

> ⚖️ For networks you own or are explicitly authorized to test. The app keeps
> the authorized-use banner and an explicit confirmation on any transmitting
> action, and never performs silent or mass actions.

## Design

- **Dark technical** Material 3 theme (`ui/theme`), one amber accent + a cyan
  "live" accent for radio/passive activity, monospace reserved strictly for
  machine data (BSSID / MAC / channel / paths).
- **MVVM**: `NexhuntViewModel` exposes a `StateFlow<UiState>`; every backend
  NDJSON event is folded into the immutable `UiState` by the pure, unit-tested
  `reduceUi` (`ui/state/UiState.kt`). Survives rotation via `ViewModel` +
  `configChanges`.
- **Passive-first**: five bottom-nav destinations — Dashboard · Scan · Passive ·
  Captures · Reports. **Passive capture is the promoted default.** Active
  capture + deauth are hidden behind an **Advanced mode** toggle (persisted),
  because internal-card frame injection is build/hardware-dependent; they surface
  on the network-detail screen behind the authorized-use confirmation with a
  clear "needs a working injector / external adapter" caveat.

## Requirements

- Android 6 / API 23 or newer (built + verified on a Nexus 5, API 23)
- Root access with a working `su`
- Kali NetHunter armhf chroot at `/data/local/nhsystem/kali-armhf`
- Nexhunt installed at `/usr/local/bin/nexhunt` inside that chroot
- Nexmon firmware and `nexutil`
- `tcpdump`, `tshark`, `editcap`, and `aircrack-ng` in the chroot

The Dashboard's **Run checks** surfaces each of these as a pass/fail row. The
backend self-heals `PATH` so tool discovery works even though the app launches it
through a bare `chroot` (which otherwise inherits Android's `PATH`).

## Build

```bash
JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home" \
  ./gradlew test assembleDebug lintDebug
```

Install the debug APK:

```bash
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Toolchain: AGP 8.7.3, Kotlin 2.1.21 (built-in Compose compiler), Gradle 8.11.1,
compileSdk/targetSdk 35, minSdk 23, JVM 17, Compose BOM 2024.12.01.

## Backend bridge

The app invokes fixed, argument-quoted commands through `su` and `chroot`:

```text
chroot /data/local/nhsystem/kali-armhf /usr/bin/python3 /usr/local/bin/nexhunt --json <cmd>
```

Commands: `preflight`, `scan`, `passive --channel N` (streaming), `capture`,
`deauth`, `captures`, `crack`, `report`, `restore`. The backend emits
newline-delimited JSON events; human terminal mode is unchanged. Passive is
stopped with `pkill -TERM -f 'nexhunt --json passive'` (the backend traps SIGTERM
and runs its Wi‑Fi restore). See `CLAUDE_HANDOFF.md` for the full event contract.

## Proof state

- **Python backend tests:** `cd .. && python3 -m unittest -v` (99 tests).
- **Android unit tests:** `reduceUi` transitions + shell-quoting guard
  (`UiStateTest`, `BackendModelsTest` — 16 tests).
- **Build + lint:** `assembleDebug` + `lintDebug` clean.
- **Live BCM4339 (Nexus 5, API 23):** device checks all-green, a 14-network scan,
  passive capture (monitor mode + tcpdump confirmed, live tally), and stop →
  Wi‑Fi restore were all driven through the app on the physical device.
