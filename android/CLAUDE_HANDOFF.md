# Claude Code handoff

## Objective

Polish and finish the Nexhunt Android front end without replacing the proven
Nexmon-native Python radio backend. The APK is Kotlin + XML, package
`com.cypher.nexhunt`, min SDK 23, and currently uses a single activity with
beginner-oriented screens.

## Architecture

- `MainActivity.kt`: first-pass navigation and UI states.
- `BackendModels.kt`: AP/session models, JSON event parser, state reducer,
  shell quoting, and report summary rendering.
- `NetHunterBridge.kt`: fixed command bridge through `su -c` and the NetHunter
  armhf chroot.
- `nexhunt.py`: terminal implementation plus `--json` bridge.

Do not replace raw-socket radio behavior or change firmware handling in the APK
branch. Any backend change needs Python tests and clearly labeled physical
device verification.

## Backend contract

The APK calls:

```text
/usr/bin/python3 /usr/local/bin/nexhunt --json preflight
/usr/bin/python3 /usr/local/bin/nexhunt --json scan --dwell 3
/usr/bin/python3 /usr/local/bin/nexhunt --json capture --bssid BSSID --ssid SSID --channel N --client MAC
/usr/bin/python3 /usr/local/bin/nexhunt --json deauth --bssid BSSID --channel N --client MAC
/usr/bin/python3 /usr/local/bin/nexhunt --json captures
/usr/bin/python3 /usr/local/bin/nexhunt --json report --format json|markdown
/usr/bin/python3 /usr/local/bin/nexhunt --json restore
```

Output is newline-delimited JSON. Important events include `check`,
`device_info`, `channel_started`, `channel_complete`, `scan_result`,
`capture_complete`, `deauth_complete`, `captures`, `report_complete`,
`restore_complete`, and `error`.

## UI polish priorities

1. Replace the first-pass text stream with cards, progress indicators, and
   explicit empty/error states.
2. Add search/filter/sort for APs and clients.
3. Add a real capture picker and wordlist picker.
4. Add report preview and Android share/export of actual files.
5. Improve accessibility, touch targets, contrast, and API 23 behavior.
6. Add screenshot fixtures for ready, missing-tools, scan-results, failed-scan,
   capture-complete, and restore-incomplete states.

## Safety and proof boundaries

Keep the authorized-use warning and explicit deauth confirmation. Do not add
silent background actions, mass-target actions, firmware flashing, or claims of
live radio support based only on a Gradle build. Report build proof, emulator
proof, UI proof, and physical BCM4339 proof separately.
