package com.cypher.nexhunt

import android.Manifest
import android.app.AlertDialog
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.graphics.Typeface
import android.os.Build
import android.os.Bundle
import android.text.InputType
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import com.cypher.nexhunt.databinding.ActivityMainBinding

class MainActivity : AppCompatActivity() {
    private lateinit var binding: ActivityMainBinding
    private val bridge = NetHunterBridge()
    private val state = SessionState()
    private var latestReportPath: String? = null
    private var advancedMode = false
    private val eventLog = mutableListOf<String>()
    private val timeline = mutableListOf<String>()

    private val orange get() = ContextCompat.getColor(this, R.color.nexhunt_orange)
    private val textColor get() = ContextCompat.getColor(this, R.color.nexhunt_text)
    private val muted get() = ContextCompat.getColor(this, R.color.nexhunt_muted)
    private val okColor get() = ContextCompat.getColor(this, R.color.nexhunt_ok)
    private val errorColor get() = ContextCompat.getColor(this, R.color.nexhunt_error)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)
        listOf(binding.title, binding.subtitle, binding.warning, binding.rootStatus,
            binding.radioStatus, binding.backendStatus, binding.homeButton, binding.scanButton,
            binding.capturesButton, binding.reportsButton).forEach { it.typeface = Typeface.MONOSPACE }
        requestStoragePermissionIfNeeded()
        binding.homeButton.setOnClickListener { showHome() }
        binding.scanButton.setOnClickListener { showScan() }
        binding.capturesButton.setOnClickListener { showCaptures() }
        binding.reportsButton.setOnClickListener { showReports() }
        showHome()
    }

    private fun requestStoragePermissionIfNeeded() {
        if (Build.VERSION.SDK_INT >= 23 && ContextCompat.checkSelfPermission(this, Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.WRITE_EXTERNAL_STORAGE), 40)
        }
    }

    private fun showHome() {
        clearContent("Device check")
        addText("NEXHUNT // FIELD CONSOLE\nA beginner-friendly front end for your rooted NetHunter backend.", 16)
        addText("Start here before touching the radio. Green means the backend reported success; it does not prove live radio behavior.", 14)
        addWorkflow()
        addButton("[+] RUN DEVICE CHECKS").setOnClickListener { runBackend(BackendCommand.json("preflight")) }
        addButton("[>] RESTORE WI-FI").setOnClickListener { runBackend(BackendCommand.json("restore")) }
        addButton(if (advancedMode) "MODE: ADVANCED // SWITCH TO BEGINNER" else "MODE: BEGINNER // SHOW ADVANCED")
            .setOnClickListener { advancedMode = !advancedMode; showHome() }
        addText("STATUS: ${state.status}", 15)
        state.lastError?.let { addText("[!] LAST ERROR: $it", 14, errorColor) }
        addDeviceProfile()
        addButton("[?] TROUBLESHOOTING WIZARD").setOnClickListener { showTroubleshooting() }
        addButton("[=] COPY DIAGNOSTIC COMMAND").setOnClickListener { copyText("su -c 'chroot ${BackendCommand.CHROOT} ${BackendCommand.PYTHON} ${BackendCommand.BACKEND} --json preflight'", "Diagnostic command") }
        if (advancedMode) addEventConsole()
    }

    private fun addWorkflow() {
        addText("WORKFLOW  1 CHECK  >  2 SCAN  >  3 INSPECT  >  4 CAPTURE  >  5 REPORT", 11, muted)
    }

    private fun addDeviceProfile() {
        addText("DEVICE PROFILE\nmodel: ${Build.MODEL}\nandroid: ${Build.VERSION.RELEASE} / API ${Build.VERSION.SDK_INT}\nchipset target: BCM4339 / Nexus 5\nbackend: ${BackendCommand.BACKEND}\nstorage: /sdcard/nexhunt/reports/", 13, muted)
    }

    private fun showScan() {
        clearContent("Scan // passive discovery")
        addText("Passive scan hops channels 1–11. Wi-Fi disconnects while monitor mode is active and may take a minute to return.", 14)
        addText("OBSERVED  APs: ${state.aps.size}   CLIENTS: ${state.clients.values.sumOf { it.size }}   STATUS: ${state.status}", 14, orange)
        val filter = EditText(this).apply { hint = "ssid / channel / encryption / client count"; setTextColor(textColor); setHintTextColor(muted); typeface = Typeface.MONOSPACE; setSingleLine(true) }
        binding.content.addView(filter)
        addButton("[F] APPLY FILTER").setOnClickListener { renderAps(filter.text.toString()) }
        val scan = addButton("[>] START SCAN")
        scan.setOnClickListener { scan.isEnabled = false; runBackend(BackendCommand.json("scan", "--dwell", "3")) { if (it.name == "scan_result") showScan() } }
        addButton("[STOP] STOP / RESTORE").setOnClickListener { runBackend(BackendCommand.json("restore")) }
        renderAps("")
        if (advancedMode) addEventConsole()
    }

    private fun renderAps(query: String) {
        val normalized = query.trim().lowercase()
        val matches = state.aps.filter { ap -> normalized.isEmpty() || listOf(ap.ssid, ap.bssid, ap.channel.toString(), ap.encryption, ap.clients.size.toString()).any { it.lowercase().contains(normalized) } }
        if (matches.isEmpty()) addText("[0] NO MATCHING APs\nTry clearing the filter, moving closer to the test AP, or open Troubleshooting.", 14, muted)
        else matches.forEach { addAccessPoint(it) }
    }

    private fun addAccessPoint(ap: AccessPoint) {
        val bars = signalBars(ap.signal)
        val button = addButton("$bars ${ap.ssid}\nch${ap.channel}  ${ap.signal} dBm  ${ap.encryption}\n${ap.clients.size} observed clients  // tap for details")
        button.setOnClickListener { showNetwork(ap) }
    }

    private fun signalBars(signal: Int): String = when { signal >= -45 -> "[||||]"; signal >= -60 -> "[||| ]"; signal >= -75 -> "[||  ]"; else -> "[|   ]" }

    private fun showNetwork(ap: AccessPoint) {
        clearContent("Network // ${ap.ssid}")
        addText("${ap.ssid}\nBSSID: ${ap.bssid}\nChannel: ${ap.channel}\nSignal: ${ap.signal} dBm ${signalBars(ap.signal)}\nEncryption: ${ap.encryption}\nObserved clients: ${ap.clients.size}", 15)
        addText("ACTIVITY SUMMARY\nLast seen: now\nEvidence state: OBSERVED\nNo claim is made beyond what the device reported.", 13, muted)
        if (ap.clients.isNotEmpty()) addText("OBSERVED CLIENTS\n${ap.clients.joinToString("\n")}", 14)
        addButton("[+] CAPTURE HANDSHAKE").setOnClickListener {
            val client = ap.clients.firstOrNull() ?: "ff:ff:ff:ff:ff:ff"
            runBackend(BackendCommand.json("capture", "--bssid", ap.bssid, "--ssid", ap.ssid, "--channel", ap.channel.toString(), "--client", client))
        }
        addButton("[!] DEAUTH SELECTED NETWORK").setOnClickListener {
            AlertDialog.Builder(this).setTitle("AUTHORIZED-USE CONFIRMATION")
                .setMessage("This can disconnect clients from ${ap.ssid}. Continue only on a network you own or are explicitly authorized to test.")
                .setNegativeButton("CANCEL", null).setPositiveButton("CONTINUE") { _, _ ->
                    val client = ap.clients.firstOrNull() ?: "ff:ff:ff:ff:ff:ff"
                    runBackend(BackendCommand.json("deauth", "--bssid", ap.bssid, "--channel", ap.channel.toString(), "--client", client))
                }.show()
        }
        addButton("[<] BACK TO SCAN").setOnClickListener { showScan() }
    }

    private fun showCaptures() {
        clearContent("Captures // evidence locker")
        addText("Saved captures stay on the phone. Completeness is based on backend EAPOL inspection, not a password result.", 14)
        addButton("[R] REFRESH CAPTURES").setOnClickListener { refreshCaptures() }
        addText("Select a capture to run an offline wordlist check. Results are labeled success, failure, or incomplete.", 13, muted)
        refreshCaptures()
    }

    private fun refreshCaptures() {
        runBackend(BackendCommand.json("captures")) { event ->
            if (event.name != "captures") return@runBackend
            val rows = event.payload.optJSONArray("captures") ?: return@runBackend
            for (index in 0 until rows.length()) {
                val row = rows.optJSONObject(index) ?: continue
                val path = row.optString("path")
                val complete = if (row.optBoolean("complete")) "VERIFIED HANDSHAKE" else "INCOMPLETE CAPTURE"
                val button = addButton("${row.optString("name")}\n$complete  // ${row.optInt("size")} bytes")
                button.setOnClickListener { showCrackDialog(path) }
            }
            if (rows.length() == 0) addText("[0] NO SAVED CAPTURES FOUND.", 14, muted)
        }
    }

    private fun showCrackDialog(pcap: String) {
        val input = EditText(this).apply { hint = "/usr/share/wordlists/your-wordlist.txt"; inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI; setPadding(40, 20, 40, 0) }
        AlertDialog.Builder(this).setTitle("WORDLIST PATH").setMessage("Use a wordlist already available inside the Kali chroot.").setView(input)
            .setNegativeButton("CANCEL", null).setPositiveButton("RUN OFFLINE CHECK") { _, _ ->
                val wordlist = input.text.toString().trim()
                if (wordlist.isEmpty()) addText("[!] NO WORDLIST SELECTED.", 14, errorColor) else runBackend(BackendCommand.json("crack", "--pcap", pcap, "--wordlist", wordlist))
            }.show()
    }

    private fun showReports() {
        clearContent("Reports // export")
        addText("Reports are written to /sdcard/nexhunt/reports/. They include observations, timestamps, device metadata, and capture hashes.", 14)
        addButton("[JSON] EXPORT JSON REPORT").setOnClickListener { runBackend(BackendCommand.json("report", "--format", "json")) }
        addButton("[MD] EXPORT MARKDOWN REPORT").setOnClickListener { runBackend(BackendCommand.json("report", "--format", "markdown")) }
        addButton("[SHARE] SHARE LATEST REPORT").setOnClickListener { shareReport(latestReportPath) }
        addText("REPORT PREVIEW\n${ReportRenderer.renderSummary(state)}", 13, muted)
        addText("OFFLINE MODE: cached observations remain visible here even when root, Wi-Fi, or the backend is unavailable. Label them as historical when sharing.", 13, muted)
        addButton("[=] COPY REPORT SUMMARY").setOnClickListener { copyText(ReportRenderer.renderSummary(state), "Nexhunt report summary") }
    }

    private fun showTroubleshooting() {
        clearContent("Troubleshooting // guided fixes")
        addText("Choose the symptom. Nexhunt will show a safe next step and a copyable diagnostic command.", 14)
        listOf(
            "[?] NO ROOT OR CHROOT" to "Grant Magisk access, then verify the Kali chroot path: ${BackendCommand.CHROOT}",
            "[?] NO NETWORKS FOUND" to "Run checks, confirm Nexmon/nexutil, move close to your owned test AP, and try a longer dwell.",
            "[?] CAPTURE INCOMPLETE" to "Keep the test client active, confirm the AP/client selection, and retry only with authorization.",
            "[?] WI-FI WILL NOT RESTORE" to "Wait for cleanup, run Restore Wi-Fi, then verify connectivity. Slow reconnection is normal on Nexus 5.",
            "[?] TOOL MISSING" to "Install or repair tools inside NetHunter. Nexhunt never flashes firmware or edits /system."
        ).forEach { (title, detail) ->
            addButton(title).setOnClickListener { AlertDialog.Builder(this).setTitle(title).setMessage(detail).setPositiveButton("OK", null).show() }
        }
        addText("Cleanup state is surfaced as RESTORE COMPLETE, RESTORE INCOMPLETE, or FAILED. Never treat an unverified result as proof.", 13, muted)
        addButton("[<] BACK HOME").setOnClickListener { showHome() }
    }

    private fun shareReport(path: String?) {
        if (path.isNullOrEmpty()) { addText("[!] GENERATE A REPORT FIRST.", 14, errorColor); return }
        val content = try { java.io.File(path).readText() } catch (_: Exception) { path }
        startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).apply { type = "text/plain"; putExtra(Intent.EXTRA_TEXT, content) }, "Share Nexhunt report"))
    }

    private fun runBackend(arguments: List<String>, eventHandler: ((BackendEvent) -> Unit)? = null) {
        addText("$ ${arguments.joinToString(" ")}\n", 13, muted)
        bridge.runJson(arguments, object : NetHunterBridge.Listener {
            override fun onEvent(event: BackendEvent) {
                state.reduce(event)
                runOnUiThread { appendEvent(event); eventHandler?.invoke(event) }
            }
            override fun onFinished(exitCode: Int) { runOnUiThread { addText(if (exitCode == 0) "[+] FINISHED SUCCESSFULLY." else "[!] FINISHED WITH STATUS $exitCode. Open Troubleshooting.", 14, if (exitCode == 0) okColor else errorColor); updateStatusStrip() } }
        })
    }

    private fun appendEvent(event: BackendEvent) {
        val message = when (event.name) {
            "check" -> "${event.payload.optString("name")}: ${event.payload.optString("status")}" 
            "channel_started" -> "channel ${event.payload.optInt("channel")} (${event.payload.optInt("index")}/${event.payload.optInt("total")})"
            "scan_result" -> "${state.aps.size} APs / ${state.clients.values.sumOf { it.size }} clients observed"
            "captures" -> "${event.payload.optJSONArray("captures")?.length() ?: 0} captures found"
            "report_complete" -> { latestReportPath = event.payload.optString("path"); "report saved: $latestReportPath" }
            "restore_complete" -> "restore: ${event.payload.optString("states")}" 
            "error" -> "ERROR: ${event.payload.optString("message")}" 
            "crack_output" -> event.payload.optString("text").trim()
            else -> event.name.replace('_', ' ')
        }
        eventLog.add("[${event.name}] $message")
        timeline.add(message)
        addText("${if (event.name == "error") "[!]" else "[+]"} $message", 14, if (event.name == "error") errorColor else textColor)
        updateStatusStrip()
    }

    private fun addEventConsole() {
        addText("EVENT CONSOLE // ${eventLog.size} events", 13, orange)
        addText(if (eventLog.isEmpty()) "[empty] Run a backend action to stream events here." else eventLog.takeLast(12).joinToString("\n"), 11, muted)
        addText("SESSION TIMELINE\n${timeline.takeLast(8).mapIndexed { i, item -> "${i + 1}. $item" }.joinToString("\n")}", 11, muted)
    }

    private fun updateStatusStrip() {
        val ready = state.status == "Ready"
        binding.rootStatus.text = if (state.lastError == null) "[+] ROOT" else "[!] ROOT"
        binding.rootStatus.setTextColor(if (state.lastError == null) okColor else errorColor)
        binding.radioStatus.text = if (state.status.contains("Scanning")) "[>] RADIO" else "[?] RADIO"
        binding.radioStatus.setTextColor(if (state.status.contains("Scanning")) orange else muted)
        binding.backendStatus.text = if (ready) "[+] BACKEND" else "[?] BACKEND"
        binding.backendStatus.setTextColor(if (ready) okColor else muted)
    }

    private fun clearContent(title: String) {
        binding.content.removeAllViews()
        val heading = TextView(this).apply { text = title; textSize = 24f; typeface = Typeface.MONOSPACE; setTextColor(textColor); setPadding(0, 0, 0, 12) }
        binding.content.addView(heading)
        updateStatusStrip()
    }

    private fun addText(text: String, size: Int, color: Int = textColor): TextView = TextView(this).also {
        it.text = text; it.textSize = size.toFloat(); it.typeface = Typeface.MONOSPACE; it.setTextColor(color); it.setPadding(0, 8, 0, 8); binding.content.addView(it)
    }

    private fun addButton(text: String): Button = Button(this).also {
        it.text = text; it.typeface = Typeface.MONOSPACE; it.setAllCaps(false); it.setTextColor(ContextCompat.getColor(this, R.color.nexhunt_black)); it.backgroundTintList = ColorStateList.valueOf(orange); binding.content.addView(it)
    }

    private fun copyText(text: String, label: String) {
        (getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText(label, text))
        addText("[+] COPIED: $label", 13, okColor)
    }
}
