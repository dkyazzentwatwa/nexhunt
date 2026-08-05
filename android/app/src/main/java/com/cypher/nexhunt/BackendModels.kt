package com.cypher.nexhunt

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

