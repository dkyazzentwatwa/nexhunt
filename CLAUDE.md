# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

nexhunt is the **flagship and shared library** of the `/sandbox` Nexus 5 / NetHunter suite (see
`../CLAUDE.md` for the shared architecture). It is a menu-driven Wi-Fi toolkit for the rooted Nexus 5
(BCM4339): scan, passive capture, active capture, deauth, and crack — plus the Python module every
other backend imports.

## This repo is the shared radio library

`nexhunt.py` owns the Nexmon radio primitives (`ensure_monitor`, `set_channel`, `restore_wifi`,
`_tshark`, `convert`, `parse_aps`, `parse_clients`, `deauth`, `chanspec`, …). `../wardriver` and
`../nexwatch` `import nexhunt` and reuse these directly. **A change to a primitive's signature or
behaviour ripples into those apps** — grep the siblings before changing one. It also means
`nexhunt.py` must be present in the chroot for those apps to run, not just this one.

## Backend (`nexhunt.py`)

Human menu mode is the default; `--json` drives the Android app with NDJSON events. Commands:
`preflight`, `scan`, `passive --channel N` (streaming), `capture`, `deauth`, `captures`, `crack`,
`report`, `restore`. Streaming `passive` is stopped with `pkill -TERM -f 'nexhunt --json passive'`;
the backend traps SIGTERM and runs its Wi-Fi restore in `finally`/`atexit`.

Two behaviours here are the whole reason the project exists — do not "simplify" them away:
- **Capture** uses `tcpdump` + `nexutil` (no `osdep`); the stock `airodump-ng`/`aireplay-ng` fail with `ioctl(SIOCSIWMODE)` on this chip.
- **Injection (deauth)** goes through the **Nexmon shim** — `aireplay-ng` under `LD_PRELOAD=libfakeioctl.so` (`_inject_env`/`_deauth_cmd`). Raw AF_PACKET counts frames but does **not radiate** on this firmware.

## Android app (`android/`, `com.cypher.nexhunt`)

The event contract lives on both sides — keep them in sync when adding/renaming an event or command:
`NetHunterBridge.kt` (runs the `su`/`chroot` process, splits NDJSON), `BackendModels.kt` (event
parsing + `BackendCommand` constants), `ui/state/UiState.kt` (the pure `reduceUi` fold →
`StateFlow<UiState>`), and `NexhuntViewModel.kt`. Five bottom-nav screens; **passive is the promoted
default**, and deauth/active capture sit behind the persisted **Advanced mode** toggle + authorized-use
confirmation. Preserve that gating.

## Commands

```bash
python3 -m unittest -v                 # backend suite (104 tests), from repo root
python3 -m unittest test_nexhunt.ClassName.test_method
python3 nexhunt.py --selftest          # off-device self-check
./deploy.sh                            # push nexhunt.py to the chroot over adb (md5-verified)

cd android && JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home" \
  ./gradlew test assembleDebug lintDebug        # UiStateTest + BackendModelsTest
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Pure functions are unit-tested off-device; anything touching the radio is verified on the physical
phone — don't claim radio behaviour passes from unit tests alone.

## More

`skills/` holds the suite's shared skills (`nexus5-security-app`, `nexus5-nethunter`) — prefer
invoking them over re-deriving the patterns. `docs/`, `docs/dev/`, and `specs/` carry the design
notes, device-quirk reference, and specs for the sibling apps. `android/CLAUDE_HANDOFF.md` has the
full event contract.
