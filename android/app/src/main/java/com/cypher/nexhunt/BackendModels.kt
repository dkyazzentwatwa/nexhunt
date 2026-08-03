package com.cypher.nexhunt

import org.json.JSONArray
import org.json.JSONObject

data class AccessPoint(
    val ssid: String,
    val bssid: String,
    val channel: Int,
    val signal: Int,
    val encryption: String,
    val clients: List<String> = emptyList(),
)

data class BackendEvent(val name: String, val payload: JSONObject)

object BackendEventParser {
    fun parse(line: String): BackendEvent? {
        if (!line.trim().startsWith("{")) return null
        return try {
            val json = JSONObject(line)
            BackendEvent(json.optString("event", "unknown"), json)
        } catch (_: Exception) {
            null
        }
    }
}

class SessionState {
    var aps: List<AccessPoint> = emptyList()
        private set
    var clients: Map<String, List<String>> = emptyMap()
        private set
    var status: String = "Not checked"
        private set
    var lastError: String? = null
        private set

    fun reduce(event: BackendEvent) {
        when (event.name) {
            "preflight_complete" -> status = if (event.payload.optBoolean("ok")) "Ready" else "Needs attention"
            "scan_started" -> { status = "Scanning"; lastError = null }
            "scan_result" -> applyScan(event.payload)
            "restore_complete" -> status = if (event.payload.optBoolean("connected")) "Wi‑Fi restored" else "Restore incomplete"
            "error" -> lastError = event.payload.optString("message", "Unknown backend error")
        }
    }

    private fun applyScan(json: JSONObject) {
        val rows = mutableListOf<AccessPoint>()
        val apArray = json.optJSONArray("aps") ?: JSONArray()
        val clientMap = mutableMapOf<String, List<String>>()
        val clientJson = json.optJSONObject("clients")
        if (clientJson != null) {
            for (key in clientJson.keys()) {
                val values = clientJson.optJSONArray(key) ?: JSONArray()
                clientMap[key] = (0 until values.length()).map { values.optString(it) }
            }
        }
        for (index in 0 until apArray.length()) {
            val ap = apArray.optJSONObject(index) ?: continue
            val bssid = ap.optString("bssid")
            rows += AccessPoint(
                ssid = ap.optString("ssid", "<hidden>"),
                bssid = bssid,
                channel = ap.optInt("channel"),
                signal = ap.optInt("signal", -100),
                encryption = ap.optString("enc", "Unknown"),
                clients = clientMap[bssid].orEmpty(),
            )
        }
        aps = rows.sortedByDescending { it.signal }
        clients = clientMap
        status = "Scan complete: ${aps.size} APs"
    }
}

object ShellCommand {
    fun quote(value: String): String = "'" + value.replace("'", "'\"'\"'") + "'"

    fun join(arguments: List<String>): String = arguments.joinToString(" ", transform = ::quote)
}

object BackendCommand {
    const val CHROOT = "/data/local/nhsystem/kali-armhf"
    const val PYTHON = "/usr/bin/python3"
    const val BACKEND = "/usr/local/bin/nexhunt"
    const val BROADCAST = "ff:ff:ff:ff:ff:ff"

    fun json(vararg arguments: String): List<String> = arguments.toList()
}

object ReportRenderer {
    fun renderSummary(state: SessionState): String = buildString {
        appendLine("Nexhunt scan summary")
        appendLine("Status: ${state.status}")
        appendLine("Access points: ${state.aps.size}")
        state.aps.forEach { ap ->
            appendLine("- ${ap.ssid} | ch${ap.channel} | ${ap.signal} dBm | ${ap.encryption} | ${ap.clients.size} clients")
        }
        state.lastError?.let { appendLine("Error: $it") }
    }
}
