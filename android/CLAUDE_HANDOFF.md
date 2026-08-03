# Nexhunt Android — architecture & backend contract

The APK is a Jetpack Compose + Material 3 front end (package `com.cypher.nexhunt`,
minSdk 23) over the proven `nexhunt.py` radio backend. It delegates **all** radio
work to the backend over a JSON bridge and never reimplements raw-socket
behaviour or touches firmware.

## Architecture

- `MainActivity.kt` — a `ComponentActivity` hosting `NexhuntApp` via `setContent`.
- `ui/NexhuntApp.kt` — `Scaffold` + Material 3 `NavigationBar`; routes to the five
  screens, hosts the network-detail overlay and the crack dialog, and wires
  clipboard/share.
- `ui/screens/*` — Dashboard, Scan, NetworkDetail, Passive, Captures, Reports.
- `ui/components/Components.kt` — `NetworkCard`, `SignalMeter`, `EncryptionBadge`,
  `StatusChip`, `EmptyState`, `ConfirmDialog`, `MonoText`, etc.
- `ui/theme/*` — dark-technical Material 3 theme; monospace `DataStyle` for data.
- `ui/state/UiState.kt` — the immutable `UiState` and the **pure** `reduceUi`
  reducer (unit-tested; no Android/Compose types).
- `NexhuntViewModel.kt` — `StateFlow<UiState>`, folds bridge events through
  `reduceUi`, owns the `busy` flag and the persisted Advanced-mode preference,
  and manages the passive lifecycle.
- `NetHunterBridge.kt` — fixed, argument-quoted `su -c "chroot … --json …"`
  invocations; `runJson` streams NDJSON to a listener; `signalStopPassive()` and
  `stop()` tear down a running session.
- `BackendModels.kt` — `AccessPoint`, `BackendEventParser`, `ShellCommand`
  (security-tested single-quote escaping), `BackendCommand` constants.

Do **not** move radio behaviour into the APK or change firmware handling. Any
backend change needs Python tests and separately-labelled physical-device proof.

## Backend contract

```text
/usr/bin/python3 /usr/local/bin/nexhunt --json preflight
/usr/bin/python3 /usr/local/bin/nexhunt --json scan [--channels N …] [--dwell S]
/usr/bin/python3 /usr/local/bin/nexhunt --json passive --channel N [--poll S]   # streaming
/usr/bin/python3 /usr/local/bin/nexhunt --json capture --bssid B --ssid S --channel N --client MAC
/usr/bin/python3 /usr/local/bin/nexhunt --json deauth  --bssid B --channel N --client MAC
/usr/bin/python3 /usr/local/bin/nexhunt --json captures
/usr/bin/python3 /usr/local/bin/nexhunt --json crack   --pcap P --wordlist W
/usr/bin/python3 /usr/local/bin/nexhunt --json report  --format json|markdown
/usr/bin/python3 /usr/local/bin/nexhunt --json restore
```

Output is newline-delimited JSON. Events consumed by `reduceUi`:

`preflight_started`, `check{name,status,detail}`, `device_info`,
`preflight_complete{ok}`, `monitor_check{status}`, `scan_started`,
`channel_started{channel,index,total}`, `channel_complete`, `scan_complete`,
`scan_result{aps[],clients{}}`, `passive_started{channel,poll_seconds}`,
`passive_tick{channel,elapsed,handshakes,aps_seen}`, `handshake{bssid,ssid,path}`,
`passive_complete{handshakes}`, `capture_started`, `capture_complete{path,complete}`,
`deauth_complete{sent}`, `captures{captures[]}`, `crack_started`,
`crack_output{text}`, `crack_complete{found,key}`, `report_complete{format,path,bytes}`,
`restore_complete{connected,states[],failure_reason}`, `error{code,message}`.

### Passive stop / restore

The app stops passive with `su -c "pkill -TERM -f 'nexhunt --json passive'"` —
`Process.destroy()` on the `su` wrapper does not reliably reach the chrooted
child. The backend traps `SIGTERM` → `KeyboardInterrupt`, and its `finally`
streams `passive_complete` then `restore_complete` before exit.

### PATH note

The app launches the backend via a **bare** `chroot`, which inherits Android's
`PATH` (no `/usr/bin`). The backend prepends the standard Kali bin dirs at
startup so `shutil.which()` finds `tshark`/`tcpdump`/`editcap`/`aircrack-ng`.

## Safety boundaries

Keep the authorized-use banner and the deauth/active confirmation. Passive is the
default; active capture + deauth are gated behind Advanced mode. No silent or
mass-target actions, no firmware flashing, no live-radio claims from a build
alone. Report build proof, unit-test proof, and physical-BCM4339 proof
separately.

## Proof achieved

Build + lint clean; 16 Android unit tests + 99 Python tests green. On a physical
Nexus 5 (API 23): all device checks green, a 14-network scan, a live passive
session (monitor mode + `tcpdump` confirmed, tally streaming), and a clean
stop → Wi‑Fi restore were driven through the app.
