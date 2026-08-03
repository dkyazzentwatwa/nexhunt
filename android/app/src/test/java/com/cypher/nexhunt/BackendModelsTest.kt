package com.cypher.nexhunt

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

class BackendModelsTest {
    @Test fun parsesJsonEvent() {
        val event = BackendEventParser.parse("{\"event\":\"check\",\"status\":\"ok\"}")
        assertNotNull(event)
        assertEquals("check", event!!.name)
        assertEquals("ok", event.payload.getString("status"))
    }

    @Test fun ignoresTerminalNoise() {
        assertEquals(null, BackendEventParser.parse("Running as root"))
    }

    @Test fun reducesScanResultsAndSortsBySignal() {
        val state = SessionState()
        state.reduce(BackendEvent("scan_result", JSONObject(
            "{\"aps\":[{" +
                "\"ssid\":\"weak\",\"bssid\":\"00:00:00:00:00:01\",\"channel\":11,\"signal\":-80,\"enc\":\"WPA2\"}," +
                "{\"ssid\":\"strong\",\"bssid\":\"00:00:00:00:00:02\",\"channel\":1,\"signal\":-30,\"enc\":\"WPA2\"}]," +
                "\"clients\":{\"00:00:00:00:00:02\":[\"aa:bb:cc:dd:ee:ff\"]}}"
        )))
        assertEquals("strong", state.aps.first().ssid)
        assertEquals(1, state.aps.first().clients.size)
        assertTrue(state.status.contains("2 APs"))
    }

    @Test fun shellQuotingDoesNotAllowArgumentExpansion() {
        val command = ShellCommand.join(listOf("chroot", "safe path", "--ssid", "$(touch /tmp/should-not-run)"))
        assertEquals("'chroot' 'safe path' '--ssid' '$(touch /tmp/should-not-run)'", command)
    }

    @Test fun reportSummaryLabelsObservedState() {
        val state = SessionState()
        state.reduce(BackendEvent("scan_result", JSONObject(
            "{\"aps\":[{\"ssid\":\"lab\",\"bssid\":\"00:00:00:00:00:01\",\"channel\":6,\"signal\":-40,\"enc\":\"WPA2\"}],\"clients\":{}}"
        )))
        assertTrue(ReportRenderer.renderSummary(state).contains("Nexhunt scan summary"))
        assertTrue(ReportRenderer.renderSummary(state).contains("lab"))
    }
}
