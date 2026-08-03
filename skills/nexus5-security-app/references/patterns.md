# Patterns & templates

Copy-ready scaffolding for the app. Adapt names to the project.

## 1. Backend: the `--json` bridge (Python)

Separate machine mode from human mode. One JSON object per line, nothing else.

```python
def _json_emit(payload):
    print(json.dumps(payload, sort_keys=True, default=str), flush=True)

def json_mode(argv):
    _ensure_kali_path()                 # see device-and-gotchas.md (bare-chroot PATH)
    args = _json_parser().parse_args(argv)
    if args.command in ("scan", "capture", "deauth"):
        atexit.register(_json_cleanup)  # radio-mutating cmds restore on exit
    try:
        if args.command == "preflight":  return _json_preflight()
        if args.command == "passive":
            signal.signal(signal.SIGTERM, _sigterm_stops_passive)
            return _json_passive(args.channel, args.poll)
        ...
    except (SomeError, OSError, ValueError) as e:
        _json_emit({"event": "error", "code": "operation_failed", "message": str(e)})
        return 1
```

### Streaming command with SIGTERM-clean stop + deterministic restore

The app stops a stream with `pkill -TERM`; the restore must run in `finally` so
`*_complete` / `restore_complete` are streamed *before* the process exits. Keep
the streaming command OUT of the `atexit` set so restore happens exactly once.

```python
def _sigterm_stops_passive(_signum, _frame):
    raise KeyboardInterrupt        # SIGTERM behaves like Ctrl-C

def _json_passive(channel, poll=4):
    _json_emit({"event": "passive_started", "channel": channel, "poll_seconds": poll})
    saved = {}
    try:
        saved = passive_capture(channel, poll=poll, on_event=_json_emit)  # emits ticks + results
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_DFL)   # a 2nd signal must not abort restore
        _json_emit({"event": "passive_complete", "handshakes": len(saved)})
        _json_cleanup()                                 # emits restore_complete
    return 0
```

Event vocabulary that maps cleanly to a UI: `*_started`, periodic `*_tick`
heartbeats (so the UI advances even when idle), per-result events, `*_complete`,
`restore_complete`, and `error{code,message}`. Unit-test each shape.

## 2. `app/build.gradle.kts` (Compose, minSdk 23)

```kotlin
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")   // Kotlin 2.x built-in compiler
}
android {
    compileSdk = 35
    defaultConfig { minSdk = 23; targetSdk = 35; vectorDrawables { useSupportLibrary = true } }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures { compose = true }
}
dependencies {
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("com.google.android.material:material:1.12.0")  // for the XML window theme only
    val bom = platform("androidx.compose:compose-bom:2024.12.01")
    implementation(bom)
    implementation("androidx.compose.ui:ui"); implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.material:material-icons-extended")
    implementation("androidx.activity:activity-compose:1.9.3")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    debugImplementation("androidx.compose.ui:ui-tooling")
    testImplementation("junit:junit:4.13.2"); testImplementation("org.json:json:20240303")
    androidTestImplementation(bom); androidTestImplementation("androidx.compose.ui:ui-test-junit4")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
}
```

Root `build.gradle.kts` adds `id("org.jetbrains.kotlin.plugin.compose") version "2.1.21" apply false`.
The manifest activity uses a Material3 window theme and `android:configChanges=
"orientation|screenSize|keyboardHidden|uiMode"` so a long capture isn't torn down
on rotation.

## 3. Theme — one dark scheme, monospace only for data

```kotlin
private val Colors = darkColorScheme(
    primary = Amber, onPrimary = OnAmber,        // signature accent
    secondary = Cyan, onSecondary = OnCyan,      // "live"/streaming accent
    tertiary = Live,
    background = BgDeep /*~#0B0D10*/, surface = Surface /*~#12161B*/,
    surfaceContainer = SurfaceElevated, surfaceVariant = SurfaceVariant,
    onSurface = TextPrimary, onSurfaceVariant = TextMuted, outline = Outline,
    error = Danger, onError = OnDanger,
)
val DataStyle = TextStyle(fontFamily = FontFamily.Monospace, fontSize = 13.sp, letterSpacing = 0.5.sp)

@Composable fun AppTheme(content: @Composable () -> Unit) =
    MaterialTheme(colorScheme = Colors, typography = AppTypography, content = content)
```

`MonoText` (a `Text` with `DataStyle`) wraps every BSSID/MAC/channel/path.

## 4. `UiState` + pure `reduceUi`

Keep this file free of Android/Compose imports — it must unit-test on the JVM.

```kotlin
data class UiState(
    val busy: Boolean = false, val statusLine: String = "Idle",
    val checks: List<DeviceCheck> = emptyList(), val preflightOk: Boolean? = null,
    val aps: List<AccessPoint> = emptyList(),
    val passive: PassiveState = PassiveState(),          // running, channel, elapsed, handshakes…
    val lastError: String? = null, val advancedMode: Boolean = false,
    val log: List<String> = emptyList(),                 // capped raw event console
)

fun reduceUi(state: UiState, event: BackendEvent): UiState {
    val p = event.payload
    val next = when (event.name) {
        "preflight_started" -> state.copy(checks = emptyList(), statusLine = "Running checks…")
        "check" -> state.copy(checks = state.checks + DeviceCheck(p.optString("name"),
                     p.optString("status") == "ok", p.optString("detail")))
        "passive_tick" -> state.copy(passive = state.passive.copy(running = true,
                     elapsed = p.optInt("elapsed"), apsSeen = p.optInt("aps_seen")))
        "handshake" -> { /* append unless BSSID already present */ state }
        "restore_complete" -> state.copy(passive = state.passive.copy(running = false),
                     statusLine = if (p.optBoolean("connected", p.optBoolean("ok"))) "Wi‑Fi restored"
                                  else "Restore incomplete — toggle Wi‑Fi")
        "error" -> state.copy(lastError = p.optString("message"), statusLine = "Error")
        else -> state
    }
    return next.copy(log = (next.log + logLine(event)).takeLast(250))
}
```

Unit-test it by folding a sequence of `BackendEvent(name, JSONObject(json))` and
asserting the resulting `UiState` (list growth, dedupe, status lines, error).

## 5. ViewModel

```kotlin
class NexhuntViewModel @JvmOverloads constructor(     // @JvmOverloads: default factory needs (Application)
    app: Application, private val bridge: NetHunterBridge = NetHunterBridge(),
) : AndroidViewModel(app) {
    private val _uiState = MutableStateFlow(UiState(advancedMode = prefs.getBoolean("advanced", false)))
    val uiState: StateFlow<UiState> = _uiState.asStateFlow()
    private val listener = object : NetHunterBridge.Listener {
        override fun onEvent(e: BackendEvent) = _uiState.update { reduceUi(it, e) }   // update() is thread-safe
        override fun onFinished(code: Int) = _uiState.update { it.copy(busy = false) }
    }
    fun startPassive(ch: Int) { _uiState.update { it.copy(passive = it.passive.copy(running = true, channel = ch)) }
                                bridge.runJson(listOf("passive","--channel","$ch"), listener) }
    fun stopPassive() { bridge.signalStopPassive() }     // pkill -TERM; backend restores cleanly
    private fun launch(args: List<String>) { if (_uiState.value.busy || _uiState.value.passive.running) return
        _uiState.update { it.copy(busy = true) }; bridge.runJson(args, listener) }
}
```

## 6. Bridge + shell escaping

```kotlin
object ShellCommand {   // security-tested: every arg becomes one single-quoted token
    fun quote(v: String) = "'" + v.replace("'", "'\"'\"'") + "'"
    fun join(args: List<String>) = args.joinToString(" ", transform = ::quote)
}
class NetHunterBridge(private val chroot: String, private val backend: String) {
    private val current = java.util.concurrent.atomic.AtomicReference<Process?>()
    fun runJson(args: List<String>, l: Listener): Thread {
        val cmd = ShellCommand.join(listOf("chroot", chroot, "/usr/bin/python3", backend, "--json") + args)
        return Thread {
            val p = ProcessBuilder("su","-c",cmd).redirectErrorStream(true).start()
            current.set(p)
            p.inputStream.bufferedReader().useLines { it.forEach { line ->
                BackendEventParser.parse(line)?.let(l::onEvent) } }
            l.onFinished(p.waitFor()); current.compareAndSet(p, null)
        }.also { it.start() }
    }
    fun signalStopPassive() = Thread {                 // Process.destroy() on su won't reach the chrooted child
        ProcessBuilder("su","-c", ShellCommand.join(listOf("pkill","-TERM","-f","$backend --json passive"))).start().waitFor()
    }.start()
}
```
