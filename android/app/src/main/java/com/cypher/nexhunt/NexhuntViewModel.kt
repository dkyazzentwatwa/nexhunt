package com.cypher.nexhunt

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import com.cypher.nexhunt.ui.state.UiState
import com.cypher.nexhunt.ui.state.reduceUi
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

/**
 * Single source of truth for the UI. Wraps [NetHunterBridge], folds its NDJSON
 * events into an immutable [UiState] through the pure [reduceUi], and owns the
 * short-command "busy" flag plus the persisted Advanced-mode preference.
 */
class NexhuntViewModel @JvmOverloads constructor(
    app: Application,
    private val bridge: NetHunterBridge = NetHunterBridge(),
) : AndroidViewModel(app) {

    private val prefs = app.getSharedPreferences("nexhunt", 0)

    private val _uiState = MutableStateFlow(
        UiState(advancedMode = prefs.getBoolean(KEY_ADVANCED, false)),
    )
    val uiState: StateFlow<UiState> = _uiState.asStateFlow()

    private val listener = object : NetHunterBridge.Listener {
        override fun onEvent(event: BackendEvent) = _uiState.update { reduceUi(it, event) }
        override fun onFinished(exitCode: Int) {
            _uiState.update {
                it.copy(busy = false, runningCommand = null,
                    passive = it.passive.copy(running = false, stopping = false))
            }
        }
    }

    // ---- device / scan ------------------------------------------------------

    fun runPreflight() = launch(BackendCommand.json("preflight"))

    fun runScan(channels: List<Int> = (1..11).toList(), dwell: Int = 3) {
        val args = buildList {
            add("scan"); add("--dwell"); add(dwell.toString())
            add("--channels"); channels.forEach { add(it.toString()) }
        }
        launch(args)
    }

    fun restore() = launch(BackendCommand.json("restore"))

    // ---- passive (streaming) ------------------------------------------------

    fun setPassiveChannel(channel: Int) =
        _uiState.update { it.copy(passive = it.passive.copy(channel = channel)) }

    fun startPassive(channel: Int) {
        val current = _uiState.value
        if (current.busy || current.passive.running) return
        _uiState.update {
            it.copy(runningCommand = "passive",
                passive = it.passive.copy(running = true, stopping = false,
                    channel = channel, elapsed = 0, apsSeen = 0, handshakes = emptyList()))
        }
        bridge.runJson(listOf("passive", "--channel", channel.toString()), listener)
    }

    fun stopPassive() {
        if (!_uiState.value.passive.running) return
        _uiState.update { it.copy(passive = it.passive.copy(stopping = true)) }
        bridge.signalStopPassive()
    }

    /** Generic Stop-current-command. Sends SIGTERM to whichever `--json <cmd>`
     *  the bridge is running (scan/capture/deauth/crack/…), unblocking the UI
     *  before the command's natural completion. No-op if idle. */
    fun stopCurrent() {
        val running = _uiState.value.runningCommand ?: return
        bridge.signalStopCommand(running)
    }

    // ---- capture / deauth / captures / crack --------------------------------

    fun capture(ap: AccessPoint, client: String) = launch(
        BackendCommand.json("capture", "--bssid", ap.bssid, "--ssid", ap.ssid,
            "--channel", ap.channel.toString(), "--client", client),
    )

    fun deauth(ap: AccessPoint, client: String) = launch(
        BackendCommand.json("deauth", "--bssid", ap.bssid,
            "--channel", ap.channel.toString(), "--client", client),
    )

    fun refreshCaptures() = launch(BackendCommand.json("captures"))

    fun crack(pcap: String, wordlist: String) = launch(
        BackendCommand.json("crack", "--pcap", pcap, "--wordlist", wordlist),
    )

    fun exportReport(format: String) = launch(BackendCommand.json("report", "--format", format))

    // ---- ui-only state ------------------------------------------------------

    fun setAdvanced(enabled: Boolean) {
        prefs.edit().putBoolean(KEY_ADVANCED, enabled).apply()
        _uiState.update { it.copy(advancedMode = enabled) }
    }

    fun clearError() = _uiState.update { it.copy(lastError = null) }

    fun diagnosticCommand(vararg args: String): String = "su -c " +
        ShellCommand.quote(ShellCommand.join(
            listOf("chroot", BackendCommand.CHROOT, BackendCommand.PYTHON,
                BackendCommand.BACKEND, "--json") + args,
        ))

    private fun launch(arguments: List<String>) {
        val current = _uiState.value
        if (current.busy || current.passive.running) return   // one command at a time
        // First positional is the --json subcommand name (scan/capture/…). Used
        // by stopCurrent() to build the correct pkill -f pattern.
        val command = arguments.firstOrNull()
        _uiState.update { it.copy(busy = true, runningCommand = command) }
        bridge.runJson(arguments, listener)
    }

    override fun onCleared() {
        super.onCleared()
        if (_uiState.value.passive.running) bridge.signalStopPassive()
        bridge.stop()
    }

    private companion object {
        const val KEY_ADVANCED = "advanced_mode"
    }
}
