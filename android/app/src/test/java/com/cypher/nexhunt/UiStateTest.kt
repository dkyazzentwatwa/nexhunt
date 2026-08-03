package com.cypher.nexhunt

import com.cypher.nexhunt.ui.state.UiState
import com.cypher.nexhunt.ui.state.reduceUi
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class UiStateTest {
    private fun ev(name: String, json: String = "{}") =
        BackendEvent(name, JSONObject(json).put("event", name))

    private fun fold(start: UiState, vararg events: BackendEvent): UiState =
        events.fold(start) { state, event -> reduceUi(state, event) }

    @Test fun preflightSequenceMarksReady() {
        val state = fold(
            UiState(),
            ev("preflight_started"),
            ev("check", "{\"name\":\"root\",\"status\":\"ok\",\"detail\":\"su\"}"),
            ev("check", "{\"name\":\"tshark\",\"status\":\"error\"}"),
            ev("device_info", "{\"model\":\"Nexus 5\",\"firmware\":\"7.45\",\"supported_chipset\":\"BCM4339\"}"),
            ev("preflight_complete", "{\"ok\":true}"),
        )
        assertEquals(2, state.checks.size)
        assertTrue(state.checks.first { it.name == "root" }.ok)
        assertFalse(state.checks.first { it.name == "tshark" }.ok)
        assertEquals("7.45", state.device?.firmware)
        assertEquals(true, state.preflightOk)
        assertEquals("Device ready", state.statusLine)
    }

    @Test fun scanResultSortsBySignalAndMapsClients() {
        val state = reduceUi(UiState(), ev("scan_result",
            "{\"aps\":[" +
                "{\"ssid\":\"weak\",\"bssid\":\"00:00:00:00:00:01\",\"channel\":11,\"signal\":-80,\"enc\":\"WPA2\"}," +
                "{\"ssid\":\"strong\",\"bssid\":\"00:00:00:00:00:02\",\"channel\":1,\"signal\":-30,\"enc\":\"WPA2\"}]," +
                "\"clients\":{\"00:00:00:00:00:02\":[\"aa:bb:cc:dd:ee:ff\"]}}"))
        assertEquals("strong", state.aps.first().ssid)
        assertEquals(1, state.aps.first().clients.size)
        assertEquals(1, state.clientCount)
        assertTrue(state.statusLine.contains("2 networks"))
    }

    @Test fun hiddenSsidBecomesPlaceholder() {
        val state = reduceUi(UiState(), ev("scan_result",
            "{\"aps\":[{\"ssid\":\"\",\"bssid\":\"00:00:00:00:00:09\",\"channel\":6,\"signal\":-50,\"enc\":\"WPA2\"}],\"clients\":{}}"))
        assertEquals("<hidden>", state.aps.first().ssid)
    }

    @Test fun passiveLifecycleTracksTallyAndHandshakes() {
        var state = reduceUi(UiState(), ev("passive_started", "{\"channel\":6,\"poll_seconds\":4}"))
        assertTrue(state.passive.running)
        assertEquals(6, state.passive.channel)

        state = reduceUi(state, ev("passive_tick",
            "{\"channel\":6,\"elapsed\":8,\"handshakes\":0,\"aps_seen\":5}"))
        assertEquals(8, state.passive.elapsed)
        assertEquals(5, state.passive.apsSeen)

        state = reduceUi(state, ev("handshake",
            "{\"bssid\":\"aa:bb:cc:dd:ee:01\",\"ssid\":\"lab\",\"path\":\"/root/handshakes/lab.pcap\"}"))
        assertEquals(1, state.passive.handshakes.size)
        assertEquals("lab", state.passive.handshakes.first().ssid)

        // a repeat of the same BSSID must not duplicate
        state = reduceUi(state, ev("handshake",
            "{\"bssid\":\"aa:bb:cc:dd:ee:01\",\"ssid\":\"lab\",\"path\":\"/root/handshakes/lab.pcap\"}"))
        assertEquals(1, state.passive.handshakes.size)

        state = reduceUi(state, ev("passive_complete", "{\"handshakes\":1}"))
        assertFalse(state.passive.running)
        assertTrue(state.statusLine.contains("1 handshakes"))
    }

    @Test fun scanProgressAdvancesThenClears() {
        var state = reduceUi(UiState(), ev("scan_started", "{\"channels\":[1,6,11],\"dwell_seconds\":3}"))
        assertTrue(state.scan.running)
        state = reduceUi(state, ev("channel_started", "{\"channel\":6,\"index\":2,\"total\":3}"))
        assertEquals(6, state.scan.channel)
        assertEquals(2, state.scan.index)
        state = reduceUi(state, ev("scan_complete", "{\"aps\":4,\"clients\":2}"))
        assertFalse(state.scan.running)
    }

    @Test fun crackStreamsOutputThenReportsKey() {
        val state = fold(
            UiState(),
            ev("crack_started", "{\"pcap\":\"/root/handshakes/lab.pcap\"}"),
            ev("crack_output", "{\"text\":\"Reading packets\"}"),
            ev("crack_complete", "{\"found\":true,\"key\":\"hunter2\"}"),
        )
        assertTrue(state.crack.done)
        assertTrue(state.crack.found)
        assertEquals("hunter2", state.crack.key)
        assertTrue(state.crack.output.contains("Reading packets"))
        assertEquals("Key found", state.statusLine)
    }

    @Test fun crackNotFoundLeavesNullKey() {
        val state = reduceUi(UiState(), ev("crack_complete", "{\"found\":false,\"key\":null}"))
        assertFalse(state.crack.found)
        assertNull(state.crack.key)
    }

    @Test fun capturesParseRows() {
        val state = reduceUi(UiState(), ev("captures",
            "{\"captures\":[{\"name\":\"lab.pcap\",\"path\":\"/root/handshakes/lab.pcap\"," +
                "\"size\":4096,\"complete\":true,\"messages\":[1,2,3,4]}]}"))
        assertEquals(1, state.captures.size)
        assertTrue(state.captures.first().complete)
        assertEquals(listOf(1, 2, 3, 4), state.captures.first().messages)
    }

    @Test fun restoreCompleteClearsPassiveAndRecordsState() {
        val running = reduceUi(UiState(), ev("passive_started", "{\"channel\":6}"))
        val state = reduceUi(running, ev("restore_complete",
            "{\"connected\":true,\"ok\":true,\"states\":[\"monitor_disabled\",\"interface_up\"],\"failure_reason\":\"\"}"))
        assertTrue(state.restore!!.ok)
        assertEquals(2, state.restore!!.states.size)
        assertFalse(state.passive.running)
    }

    @Test fun errorSetsLastError() {
        val state = reduceUi(UiState(), ev("error", "{\"code\":\"operation_failed\",\"message\":\"monitor died\"}"))
        assertEquals("monitor died", state.lastError)
        assertEquals("Error", state.statusLine)
    }

    @Test fun everyEventAppendsToTheLog() {
        val state = fold(UiState(), ev("preflight_started"), ev("error", "{\"message\":\"x\"}"))
        assertEquals(2, state.log.size)
        assertTrue(state.log.last().contains("x"))
    }
}
