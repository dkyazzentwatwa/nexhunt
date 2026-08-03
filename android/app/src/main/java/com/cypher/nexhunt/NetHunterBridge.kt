package com.cypher.nexhunt

import java.io.BufferedReader
import java.io.InputStreamReader

class NetHunterBridge(
    private val chroot: String = BackendCommand.CHROOT,
    private val backend: String = BackendCommand.BACKEND,
) {
    interface Listener {
        fun onEvent(event: BackendEvent)
        fun onLine(line: String) {}
        fun onFinished(exitCode: Int) {}
    }

    fun runJson(arguments: List<String>, listener: Listener): Thread {
        val command = ShellCommand.join(
            listOf("chroot", chroot, PYTHON, backend, "--json") + arguments,
        )
        val thread = Thread {
            val process = try {
                ProcessBuilder("su", "-c", command)
                    .redirectErrorStream(true)
                    .start()
            } catch (error: Exception) {
                listener.onEvent(BackendEventParser.parse(
                    JSONObjectFactory.error(error.message ?: "Unable to start root bridge"),
                )!!)
                return@Thread
            }
            BufferedReader(InputStreamReader(process.inputStream)).useLines { lines ->
                lines.forEach { line ->
                    listener.onLine(line)
                    BackendEventParser.parse(line)?.let(listener::onEvent)
                }
            }
            listener.onFinished(process.waitFor())
        }
        thread.start()
        return thread
    }

    private companion object {
        const val PYTHON = BackendCommand.PYTHON
    }
}

private object JSONObjectFactory {
    fun error(message: String): String = "{\"event\":\"error\",\"message\":${quote(message)}}"
    private fun quote(value: String): String = org.json.JSONObject.quote(value)
}
