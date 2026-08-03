---
name: nexus5-security-app
description: Build a professional native Android app (Jetpack Compose + Material 3) that fronts a rooted-device backend — NetHunter / Kali chroot / Nexmon / any su-driven CLI or Python tool — for Nexus 5 or similar rooted Android cybersecurity research. Use this whenever the user wants to build, redesign, extend, or "give a real UI" to an Android front-end for a security, radio, recon, Wi-Fi, Bluetooth, NFC, or RF backend on a rooted phone, even if they only say "make an app for X". Covers the dark-technical theme, MVVM with a pure reducer, the su/chroot NDJSON bridge, safety gating, and on-device proof over adb.
---

# Nexus 5 security app — Compose front-end for a rooted-device backend

Building a polished Android GUI over a privileged CLI/Python backend that runs on
a rooted phone (NetHunter, Kali chroot, Nexmon, etc.). The reference
implementation is the `nexhunt` Wi-Fi toolkit's app: a dark-technical Compose +
Material 3 front-end that drives the backend over a line-oriented JSON bridge.

## Core principles

- **Delegate, never reimplement.** The app is a front-end. All privileged/radio
  logic stays in the backend; the app calls it through `su -c "chroot … --json
  <cmd>"` and renders the streamed events. Never port raw-socket, monitor-mode,
  injection, or firmware logic into the APK — it multiplies the attack surface
  and the app can't be trusted with it anyway.
- **Safe by default.** The read-only / passive path is the promoted default.
  Anything that transmits or mutates (deauth, active capture, writes) is hidden
  behind an **Advanced mode** toggle and an authorized-use confirmation. Keep the
  "networks you own or are authorized to test" banner. No silent or mass actions,
  no firmware flashing from the app.
- **Prove on the device.** A green Gradle build proves nothing about radio
  behavior. The verification ladder ends on the physical phone, driven over adb,
  with screenshots and a live run. Report build proof, unit-test proof, and
  physical-device proof separately — never imply one from another.
- **Legible, not flashy.** Real cards, signal meters, encryption badges, empty
  and error states. Monospace is reserved strictly for machine data (BSSID / MAC
  / channel / hex / paths) so those stay scannable; everything else is sans.

## Workflow

Work in this order. Each phase has a matching task; verify before moving on.

### 1. Define the backend JSON bridge first

The contract is the interface. Before touching the app, make the backend speak
newline-delimited JSON (NDJSON): one `{"event": "...", ...}` object per line on
stdout, nothing else. Give it a `--json <command>` dispatch separate from the
human/interactive mode. Streaming commands (a live capture) emit a `*_started`
event, periodic `*_tick` heartbeats, per-result events, and a `*_complete`, then
restore device state in a `finally` so cleanup streams *before* the process
exits. Trap `SIGTERM` → `KeyboardInterrupt` so the app can stop a stream with
`pkill -TERM -f '<backend> --json <cmd>'` (see gotchas: `Process.destroy()` on
`su` does not reach the chrooted child). Add Python unit tests for every event
shape. See `references/patterns.md` for the bridge + streaming template.

### 2. Project setup (Compose + Material 3)

Use the toolchain proven on API 23: AGP 8.7.3, Kotlin 2.1.21 (built-in Compose
compiler via the `org.jetbrains.kotlin.plugin.compose` plugin), Gradle 8.11.1,
compileSdk/targetSdk 35, **minSdk 23**, JVM 17, Compose BOM 2024.12.01. Host the
UI from a `ComponentActivity` (`setContent`), drop `viewBinding`/`appcompat`/
`recyclerview`. Exact `build.gradle.kts` deps are in `references/patterns.md`.

### 3. Dark-technical theme (`ui/theme`)

Commit to one dark scheme (dynamic color off) for brand consistency across every
device. One signature accent (amber worked well) plus a cool "live" accent (cyan)
for radio/streaming activity, over near-black slate surfaces, plus semantic
ok/warn/error. Define a monospace `DataStyle` and use it *only* for data values.
Palette + `Theme.kt` in `references/patterns.md`.

### 4. Architecture — `StateFlow<UiState>` + a pure `reduceUi`

MVVM with a single source of truth:
- `ui/state/UiState.kt` — an immutable `UiState` data class and a **pure**
  `reduceUi(state, event): UiState` that folds one backend event into the state.
  Keep it free of Android/Compose types so it unit-tests on the JVM (only
  `org.json` as a test dep). This is where all event→UI logic lives and gets
  tested.
- `NexhuntViewModel` (an `AndroidViewModel` for persisted prefs) exposes the
  `StateFlow<UiState>`, folds bridge events through `reduceUi`, owns a `busy`
  flag for short commands and the streaming lifecycle, and persists the
  Advanced-mode toggle. Add `@JvmOverloads` to the constructor if it has a
  defaulted param, or the default `AndroidViewModelFactory` can't find it.
- `NetHunterBridge` — `ProcessBuilder("su","-c", cmd)`, NDJSON → listener on a
  background thread; add `signalStopPassive()` (pkill) and a `stop()` backstop.
  Reuse a security-tested `ShellCommand` single-quote escaper for every argument.

Templates + the reducer pattern are in `references/patterns.md`.

### 5. Screens & reusable components

Screens are **stateless** composables that take `UiState` + callbacks; the app
shell (`NexhuntApp`) wires them to the ViewModel and holds nav state in
`rememberSaveable`. Use a Material 3 `NavigationBar` (a handful of destinations),
a detail overlay, and dialogs/sheets for sub-flows — no navigation-compose
dependency needed. Build a small component kit first (card, signal meter,
encryption/status badges, empty state, error banner, confirm dialog, mono text)
and compose screens from it. Lists use `LazyColumn` (the 2013 CPU is slow — keep
them lean, avoid heavy animation).

### 6. Safety gating

Passive/read-only is always visible. Gate transmitting/mutating actions behind
the persisted Advanced-mode toggle, and put an authorized-use `ConfirmDialog` in
front of each, captioned with the real-world caveat (e.g. "needs a working
injector — build/hardware-dependent, reliable with an external adapter"). This
keeps the default experience safe and honest while leaving power features one
toggle away.

### 7. Verification ladder

Run top to bottom; do not skip to the end:
1. `python3 -m unittest` (backend, incl. new event shapes).
2. `JAVA_HOME=<JBR> ./gradlew testDebugUnitTest assembleDebug lintDebug`
   (JBR = Android Studio's bundled JDK 21). Fix compile errors — see the gotcha
   catalog in `references/device-and-gotchas.md`.
3. Deploy the backend to the chroot, install the APK, then **drive it on the
   physical phone over adb**: screenshot each screen, run the live flow (checks →
   scan → passive → stop/restore), and confirm real state (`monitor: 2`, a
   running `tcpdump`, Wi-Fi restored). The full adb workflow + Nexus 5 quirks
   (screen-off black screenshots, su prompt, the bare-chroot `PATH` trap) are in
   `references/device-and-gotchas.md`.

## Reference files

- **`references/patterns.md`** — copy-ready templates: the `--json` bridge +
  streaming/SIGTERM backend pattern, `build.gradle.kts` deps, the theme, and the
  `UiState`/`reduceUi`/ViewModel/bridge Kotlin patterns. Read when scaffolding.
- **`references/device-and-gotchas.md`** — the adb device-proof workflow, Nexus 5
  / API 23 quirks (launcher-icon fallback, the bare-chroot `PATH` self-heal, Wi-Fi
  restore), and the Compose/Kotlin compile-gotcha catalog. Read before the first
  build and before device testing.

Adapt freely — the domain may be Wi-Fi, BLE, NFC, or RF, but the shape (JSON
bridge, pure reducer, safe-by-default gating, on-device proof) carries over.
