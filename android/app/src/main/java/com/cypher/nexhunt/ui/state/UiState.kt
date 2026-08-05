package com.cypher.nexhunt.ui.state

import com.cypher.nexhunt.AccessPoint
import com.cypher.nexhunt.BackendEvent
import org.json.JSONArray
import org.json.JSONObject

/** Bottom-navigation destinations. */
enum class Destination { DASHBOARD, SCAN, PASSIVE, CAPTURES, REPORTS }

data class DeviceCheck(val name: String, val ok: Boolean, val detail: String = "")

data class DeviceInfo(val model: String, val firmware: String, val chipset: String)

data class ScanState(
    val running: Boolean = false,
    val channel: Int = 0,
    val index: Int = 0,
    val total: Int = 0,
)

data class Handshake(val ssid: String, val bssid: String, val path: String)

data class PassiveState(
    val running: Boolean = false,
    val stopping: Boolean = false,
    val channel: Int = 6,
    val elapsed: Int = 0,
    val apsSeen: Int = 0,
    val handshakes: List<Handshake> = emptyList(),
)

data class CaptureRow(
    val name: String,
    val path: String,
    val size: Int,
    val complete: Boolean,
    val messages: List<Int> = emptyList(),
)

data class CrackState(
    val running: Boolean = false,
    val pcap: String? = null,
    val output: String = "",
    val done: Boolean = false,
    val found: Boolean = false,
    val key: String? = null,
)

data class ReportInfo(val format: String, val path: String, val bytes: Int)

data class RestoreInfo(val ok: Boolean, val states: List<String>, val failureReason: String)

/**
 * The complete, immutable UI model. Produced only by [reduceUi] (from backend
 * events) plus a few ViewModel-owned lifecycle fields (busy / advancedMode).
 */
data class UiState(
    val busy: Boolean = false,
    /** The `--json <command>` currently running through the bridge, or null if
     *  none. Used by screens to render a real Stop button (pkill -TERM against
     *  this command) while busy, instead of only being able to kill passive. */
    val runningCommand: String? = null,
    val statusLine: String = "Idle",
    val checks: List<DeviceCheck> = emptyList(),
    val preflightOk: Boolean? = null,
    val device: DeviceInfo? = null,
    val monitorState: Int? = null,
    val scan: ScanState = ScanState(),
    val aps: List<AccessPoint> = emptyList(),
    val clients: Map<String, List<String>> = emptyMap(),
    val passive: PassiveState = PassiveState(),
    val captures: List<CaptureRow> = emptyList(),
    val crack: CrackState = CrackState(),
    val report: ReportInfo? = null,
    val restore: RestoreInfo? = null,
    val lastError: String? = null,
    val advancedMode: Boolean = false,
    val log: List<String> = emptyList(),
) {
    val clientCount: Int get() = clients.values.sumOf { it.size }
}

private const val LOG_CAP = 250

/**
 * Pure reducer: fold one backend NDJSON event into the UI state. Kept free of
 * Android/Compose types so it is unit-testable on the JVM.
 */
fun reduceUi(state: UiState, event: BackendEvent): UiState {
    val p = event.payload
    val next = when (event.name) {
        "preflight_started" ->
            state.copy(checks = emptyList(), preflightOk = null, lastError = null,
                statusLine = "Running device checks…")

        "check" -> state.copy(
            checks = state.checks + DeviceCheck(
                name = p.optString("name"),
                ok = p.optString("status") == "ok",
                detail = p.optString("detail"),
            ),
        )

        "device_info" -> state.copy(
            device = DeviceInfo(
                model = p.optString("model", "unknown"),
                firmware = p.optString("firmware", "unknown"),
                chipset = p.optString("supported_chipset", "BCM4339 / Nexus 5"),
            ),
        )

        "preflight_complete" -> {
            val ok = p.optBoolean("ok")
            state.copy(preflightOk = ok,
                statusLine = if (ok) "Device ready" else "Checks need attention")
        }

        "monitor_check" -> state.copy(monitorState = p.optInt("status"))

        "scan_started" -> state.copy(
            scan = ScanState(running = true, total = p.optJSONArray("channels")?.length() ?: 0),
            lastError = null, statusLine = "Scanning…",
        )

        "channel_started" -> state.copy(
            scan = state.scan.copy(running = true, channel = p.optInt("channel"),
                index = p.optInt("index"), total = p.optInt("total")),
            statusLine = "Scanning channel ${p.optInt("channel")}…",
        )

        "channel_complete" -> state.copy(
            scan = state.scan.copy(index = p.optInt("index"), total = p.optInt("total")),
        )

        "scan_complete" -> state.copy(scan = state.scan.copy(running = false))

        "scan_result" -> {
            val aps = parseAccessPoints(p)
            state.copy(aps = aps, clients = parseClients(p),
                scan = state.scan.copy(running = false),
                statusLine = "Scan complete — ${aps.size} networks")
        }

        "passive_started" -> state.copy(
            passive = PassiveState(running = true, channel = p.optInt("channel", state.passive.channel)),
            lastError = null,
            statusLine = "Passive capture on channel ${p.optInt("channel", state.passive.channel)}",
        )

        "passive_tick" -> state.copy(
            passive = state.passive.copy(running = true, channel = p.optInt("channel"),
                elapsed = p.optInt("elapsed"), apsSeen = p.optInt("aps_seen")),
        )

        "handshake" -> {
            val bssid = p.optString("bssid")
            val existing = state.passive.handshakes.any { it.bssid == bssid }
            if (existing) state else state.copy(
                passive = state.passive.copy(
                    handshakes = state.passive.handshakes + Handshake(
                        ssid = p.optString("ssid", "<hidden>"), bssid = bssid,
                        path = p.optString("path"),
                    ),
                ),
            )
        }

        "passive_complete" -> state.copy(
            passive = state.passive.copy(running = false, stopping = false),
            statusLine = "Passive stopped — ${p.optInt("handshakes")} handshakes",
        )

        "capture_started" -> state.copy(statusLine = "Capturing handshake…")

        "capture_complete" -> state.copy(
            statusLine = if (p.optBoolean("complete")) "Handshake captured" else "No handshake captured",
        )

        "deauth_complete" -> state.copy(statusLine = "Deauth sent — ${p.optInt("sent")} frames")

        "captures" -> state.copy(captures = parseCaptures(p),
            statusLine = "${p.optJSONArray("captures")?.length() ?: 0} captures on device")

        "crack_started" -> state.copy(
            crack = CrackState(running = true, pcap = p.optString("pcap"), output = ""),
            statusLine = "Cracking…",
        )

        "crack_output" -> state.copy(
            crack = state.crack.copy(output = (state.crack.output + p.optString("text") + "\n").takeLast(6000)),
        )

        "crack_complete" -> {
            val found = p.optBoolean("found")
            state.copy(
                crack = state.crack.copy(running = false, done = true, found = found,
                    key = if (p.isNull("key")) null else p.optString("key")),
                statusLine = if (found) "Key found" else "Key not in wordlist",
            )
        }

        "report_complete" -> state.copy(
            report = ReportInfo(p.optString("format"), p.optString("path"), p.optInt("bytes")),
            statusLine = "Report saved",
        )

        "restore_complete" -> {
            val ok = p.optBoolean("connected", p.optBoolean("ok"))
            state.copy(
                restore = RestoreInfo(ok, jsonToStringList(p.optJSONArray("states")),
                    p.optString("failure_reason")),
                passive = state.passive.copy(running = false, stopping = false),
                statusLine = if (ok) "Wi‑Fi restored" else "Restore incomplete — toggle Wi‑Fi",
            )
        }

        "error" -> state.copy(
            lastError = p.optString("message", "Unknown backend error"),
            statusLine = "Error",
        )

        else -> state
    }
    return next.copy(log = (next.log + logLine(event)).takeLast(LOG_CAP))
}

private fun logLine(event: BackendEvent): String {
    val p = event.payload
    val detail = when (event.name) {
        "check" -> "${p.optString("name")} = ${p.optString("status")}"
        "channel_started" -> "ch ${p.optInt("channel")} (${p.optInt("index")}/${p.optInt("total")})"
        "scan_result" -> "${p.optJSONArray("aps")?.length() ?: 0} APs"
        "handshake" -> "${p.optString("ssid")} ${p.optString("bssid")}"
        "passive_tick" -> "ch ${p.optInt("channel")} · ${p.optInt("elapsed")}s · ${p.optInt("aps_seen")} APs"
        "captures" -> "${p.optJSONArray("captures")?.length() ?: 0} captures"
        "report_complete" -> p.optString("path")
        "restore_complete" -> p.optString("states")
        "crack_complete" -> if (p.optBoolean("found")) "KEY ${p.optString("key")}" else "not found"
        "error" -> p.optString("message")
        else -> ""
    }
    return if (detail.isEmpty()) event.name else "${event.name}: $detail"
}

// ---- payload parsing helpers (shared with the ViewModel) --------------------

fun parseAccessPoints(json: JSONObject): List<AccessPoint> {
    val apArray = json.optJSONArray("aps") ?: JSONArray()
    val clients = parseClients(json)
    val rows = ArrayList<AccessPoint>(apArray.length())
    for (i in 0 until apArray.length()) {
        val ap = apArray.optJSONObject(i) ?: continue
        val bssid = ap.optString("bssid")
        rows += AccessPoint(
            ssid = ap.optString("ssid", "<hidden>").ifEmpty { "<hidden>" },
            bssid = bssid,
            channel = ap.optInt("channel"),
            signal = ap.optInt("signal", -100),
            encryption = ap.optString("enc", "Unknown"),
            clients = clients[bssid].orEmpty(),
        )
    }
    return rows.sortedByDescending { it.signal }
}

fun parseClients(json: JSONObject): Map<String, List<String>> {
    val result = LinkedHashMap<String, List<String>>()
    val clientJson = json.optJSONObject("clients") ?: return result
    for (key in clientJson.keys()) {
        val values = clientJson.optJSONArray(key) ?: JSONArray()
        result[key] = (0 until values.length()).map { values.optString(it) }
    }
    return result
}

private fun parseCaptures(json: JSONObject): List<CaptureRow> {
    val rows = json.optJSONArray("captures") ?: return emptyList()
    val out = ArrayList<CaptureRow>(rows.length())
    for (i in 0 until rows.length()) {
        val row = rows.optJSONObject(i) ?: continue
        out += CaptureRow(
            name = row.optString("name"),
            path = row.optString("path"),
            size = row.optInt("size"),
            complete = row.optBoolean("complete"),
            messages = jsonToIntList(row.optJSONArray("messages")),
        )
    }
    return out
}

private fun jsonToStringList(array: JSONArray?): List<String> =
    if (array == null) emptyList() else (0 until array.length()).map { array.optString(it) }

private fun jsonToIntList(array: JSONArray?): List<Int> =
    if (array == null) emptyList() else (0 until array.length()).map { array.optInt(it) }
