package com.cypher.nexhunt

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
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

    @Test fun shellQuotingDoesNotAllowArgumentExpansion() {
        val command = ShellCommand.join(listOf("chroot", "safe path", "--ssid", "$(touch /tmp/should-not-run)"))
        assertEquals("'chroot' 'safe path' '--ssid' '$(touch /tmp/should-not-run)'", command)
    }
}
