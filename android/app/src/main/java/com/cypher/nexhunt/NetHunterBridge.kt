package com.cypher.nexhunt

import java.io.BufferedReader
import java.io.InputStreamReader
import java.util.concurrent.atomic.AtomicReference

class NetHunterBridge(
    private val chroot: String = BackendCommand.CHROOT,
    private val backend: String = BackendCommand.BACKEND,
) {
    interface Listener {
        fun onEvent(event: BackendEvent)
        fun onLine(line: String) {}
        fun onFinished(exitCode: Int) {}
    }

    // The most recently launched root process, so a long-running command (passive
    // capture) can be torn down. Passive is stopped primarily by SIGTERM via
    // signalStopPassive(); this reference is a backstop for destroy().
    private val current = AtomicReference<Process?>()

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
                listener.onFinished(-1)
                return@Thread
            }
            current.set(process)
            try {
                BufferedReader(InputStreamReader(process.inputStream)).useLines { lines ->
                    lines.forEach { line ->
                        listener.onLine(line)
                        BackendEventParser.parse(line)?.let(listener::onEvent)
                    }
                }
                listener.onFinished(process.waitFor())
            } finally {
                current.compareAndSet(process, null)
            }
        }
        thread.start()
        return thread
    }

    /**
     * SIGTERM the running invocation of the named `--json <command>` backend.
     * Process.destroy() on the `su` wrapper does not reliably reach the chrooted
     * Python child, so this is the only safe stop. Passive traps SIGTERM
     * explicitly (running restore_wifi); other radio commands (scan, capture,
     * deauth) restore via atexit; pure-compute commands (crack, captures,
     * report) just die. Returns the signalling thread.
     */
    fun signalStopCommand(command: String): Thread {
        val kill = ShellCommand.join(
            listOf("pkill", "-TERM", "-f", "nexhunt --json $command"),
        )
        val thread = Thread {
            try {
                ProcessBuilder("su", "-c", kill).start().waitFor()
            } catch (_: Exception) {
                // best-effort: the session also stops if the app process is killed
            }
        }
        thread.start()
        return thread
    }

    /** Backwards-compatible wrapper — passive was the only stop-able command
     *  before signalStopCommand existed. */
    fun signalStopPassive(): Thread = signalStopCommand("passive")

    /** Backstop teardown of the current root process (best-effort). */
    fun stop() {
        current.getAndSet(null)?.destroy()
    }

    private companion object {
        const val PYTHON = BackendCommand.PYTHON
    }
}

private object JSONObjectFactory {
    fun error(message: String): String = "{\"event\":\"error\",\"message\":${quote(message)}}"
    private fun quote(value: String): String = org.json.JSONObject.quote(value)
}
