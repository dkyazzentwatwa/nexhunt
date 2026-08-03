# Device proof & gotcha catalog

## On-device proof workflow (adb)

A green build proves nothing about radio behavior. Prove the app on the physical
phone. `export PATH="$PATH:$HOME/Library/Android/sdk/platform-tools"` first.

```bash
adb devices -l                                            # confirm the phone (not just an emulator)
# deploy the backend into the chroot:
adb push backend.py /sdcard/backend.py
adb shell 'su -c "cp /sdcard/backend.py <CHROOT>/usr/local/bin/<name> && chmod 755 <CHROOT>/usr/local/bin/<name>"'
# install + launch the app:
adb install -r -d app/build/outputs/apk/debug/app-debug.apk
adb shell am start -n <pkg>/.MainActivity
# screenshot (pull, then view the file):
adb shell screencap -p /sdcard/s.png && adb pull /sdcard/s.png ./s.png
# drive the UI (coordinates are in the screenshot's pixel space):
adb shell input tap <x> <y>
adb shell input swipe <x1> <y1> <x2> <y2>                # scroll
```

**Verify real state, not just the UI:** during a live capture, confirm the
backend is actually working — `adb shell 'su -c "nexutil -m"'` → `monitor: 2`,
`adb shell 'su -c "ps | grep tcpdump"'` shows a running sniffer, and
`cat /sys/class/net/wlan0/type` is `803` (radiotap/monitor) vs `1` (normal).
After stop, confirm it flips back and the sniffer is gone.

### Nexus 5 / API 23 device quirks

- **Black screenshot = screen asleep**, not a crash. Check
  `adb shell dumpsys power | grep 'Display Power'`; a live process +
  `ActivityManager: Displayed …` in logcat means it rendered. Wake + unlock:
  `adb shell input keyevent KEYCODE_WAKEUP` then `adb shell input swipe 540 1600 540 400`.
- **First root call pops a Magisk/SuperSU "Superuser Request" dialog.** Tap GRANT
  (its coordinates are on-screen). Granting the user's own tool root on their own
  rooted device is the intended flow. The app's launcher icon appears in it.
- **Bare-chroot `PATH` trap (important).** The app launches the backend via a bare
  `chroot`, which inherits Android's `PATH` (`/sbin:/system/bin:…`, no `/usr/bin`).
  So `shutil.which("tshark")` returns `None` even though the binary exists —
  device checks read half-red. Fix in the **backend**: prepend the Kali bin dirs
  at startup so tool discovery works from any launcher:
  ```python
  KALI_PATH_DIRS = ["/usr/local/sbin","/usr/local/bin","/usr/sbin","/usr/bin","/sbin","/bin"]
  def _ensure_kali_path():
      parts = os.environ.get("PATH","").split(os.pathsep)
      missing = [d for d in KALI_PATH_DIRS if d not in parts]
      if missing: os.environ["PATH"] = os.pathsep.join(missing + [p for p in parts if p])
  ```
- **Wi-Fi restore is slow (1–2 min)** from inside the chroot — the UI should say
  "Restore incomplete — toggle Wi‑Fi" honestly rather than claim success. For an
  instant reconnect from an Android shell: `adb shell 'su -c "svc wifi disable; sleep 2; svc wifi enable"'`.
- **Launcher icon on API 23:** adaptive icons are v26+. Ship an `<adaptive-icon>`
  in `mipmap-anydpi-v26/` AND a full-bleed `<vector>` fallback in `mipmap-anydpi/`
  (matches all APIs, lower priority than -v26) so it installs and renders on 6.0.

## Compose / Kotlin compile-gotcha catalog

Hit these building the reference app; each is a hard compile error, not a warning.

- **`FlowRow` / `FlowColumn` are experimental** → annotate the composable with
  `@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)`.
- **Material icons are extension properties**, not members. You must
  `import androidx.compose.material.icons.filled.Warning` and use
  `Icons.Filled.Warning` — a fully-qualified `androidx.…Icons.Filled.Warning`
  will NOT resolve.
- **`var x by rememberSaveable { mutableStateOf(...) }`** needs
  `import androidx.compose.runtime.getValue` and `…setValue` in scope, or the `by`
  delegate fails with a cryptic "no method getValue/setValue".
- **`AndroidViewModel` + default `viewModels()` factory** needs a `(Application)`
  JVM constructor. If your VM ctor has a defaulted second param, add
  `@JvmOverloads constructor(...)` or the factory can't instantiate it.
- **`LinearProgressIndicator`/`CircularProgressIndicator`** use the lambda form in
  M3 1.3: `LinearProgressIndicator(progress = { fraction })`, not `progress =
  fraction` (deprecated).
- **`TopAppBar`, `ModalBottomSheet`** are `@OptIn(ExperimentalMaterial3Api::class)`.
  `FilterChip`, `Card(onClick=…)` are stable.
- **Instrumented UI tests** use `createAndroidComposeRule<MainActivity>()` +
  `onNodeWithText(...).assertIsDisplayed()`. `ActivityTestRule` + `findViewById`
  is dead once you drop XML/viewBinding.
- **Removing `viewBinding`/XML** means deleting `res/layout/` and any
  `R.id.*`/`ActivityMainBinding` references (old tests included).

## Verification command

```bash
cd android && JAVA_HOME="/Applications/Android Studio.app/Contents/jbr/Contents/Home" \
  ./gradlew testDebugUnitTest assembleDebug lintDebug --console=plain
```
The JBR is Android Studio's bundled JDK 21; the system JDK may be too old for AGP 8.7.
