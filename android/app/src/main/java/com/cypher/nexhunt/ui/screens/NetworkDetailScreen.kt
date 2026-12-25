package com.cypher.nexhunt.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bolt
import androidx.compose.material.icons.filled.Sensors
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.cypher.nexhunt.AccessPoint
import com.cypher.nexhunt.BackendCommand
import com.cypher.nexhunt.ui.components.ConfirmDialog
import com.cypher.nexhunt.ui.components.EncryptionBadge
import com.cypher.nexhunt.ui.components.LabeledValue
import com.cypher.nexhunt.ui.components.MonoText
import com.cypher.nexhunt.ui.components.SectionCard
import com.cypher.nexhunt.ui.components.SectionHeader
import com.cypher.nexhunt.ui.components.SignalMeter
import com.cypher.nexhunt.ui.components.VerticalSpace
import com.cypher.nexhunt.ui.theme.OrangeGlow
import com.cypher.nexhunt.ui.theme.Danger
import com.cypher.nexhunt.ui.theme.TextMuted

@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun NetworkDetailScreen(
    ap: AccessPoint,
    advancedMode: Boolean,
    busy: Boolean,
    onGoToPassive: (Int) -> Unit,
    onCapture: (AccessPoint, String) -> Unit,
    onDeauth: (AccessPoint, String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val clientOptions = remember(ap.bssid) { listOf(BackendCommand.BROADCAST) + ap.clients }
    var selectedClient by rememberSaveable(ap.bssid) {
        mutableStateOf(ap.clients.firstOrNull() ?: BackendCommand.BROADCAST)
    }
    var confirm by remember { mutableStateOf<ConfirmAction?>(null) }

    Column(
        modifier = modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        SectionCard {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                SignalMeter(ap.signal)
                Column(Modifier.weight(1f)) {
                    Text(ap.ssid, style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.SemiBold)
                    MonoText(ap.bssid, color = TextMuted)
                }
                EncryptionBadge(ap.encryption)
            }
            VerticalSpace(12.dp)
            LabeledValue("Channel", ap.channel.toString(), mono = true)
            LabeledValue("Signal", "${ap.signal} dBm", mono = true)
            LabeledValue("Encryption", ap.encryption)
            LabeledValue("Observed clients", ap.clients.size.toString())
        }

        if (ap.clients.isNotEmpty()) {
            SectionCard {
                SectionHeader("Observed clients")
                ap.clients.forEach { MonoText(it, color = TextMuted, modifier = Modifier.padding(vertical = 2.dp)) }
            }
        }

        // Passive is the promoted, always-available path.
        SectionCard {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(Icons.Filled.Sensors, null, tint = OrangeGlow, modifier = Modifier.size(18.dp))
                Text("Capture passively", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            }
            Text(
                "Park channel ${ap.channel} and record this network's handshake the next time a device joins — no transmission, works on any Nexmon phone.",
                style = MaterialTheme.typography.bodySmall, color = TextMuted,
                modifier = Modifier.padding(top = 4.dp, bottom = 12.dp),
            )
            Button(onClick = { onGoToPassive(ap.channel) }, modifier = Modifier.fillMaxWidth(),
                colors = ButtonDefaults.buttonColors(containerColor = OrangeGlow, contentColor = MaterialTheme.colorScheme.onSecondary)) {
                Text("Park channel ${ap.channel} in Passive")
            }
        }

        if (advancedMode) {
            SectionCard {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Icon(Icons.Filled.Bolt, null, tint = Danger, modifier = Modifier.size(18.dp))
                    Text("Active capture", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                }
                Text(
                    "Forces a handshake by deauthenticating a client. Requires working frame injection — build/hardware-dependent on the internal Nexmon card, reliable with an external adapter.",
                    style = MaterialTheme.typography.bodySmall, color = TextMuted,
                    modifier = Modifier.padding(top = 4.dp, bottom = 10.dp),
                )
                Text("Target client", style = MaterialTheme.typography.labelSmall, color = TextMuted)
                androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    clientOptions.forEach { client ->
                        FilterChip(
                            selected = selectedClient == client,
                            onClick = { selectedClient = client },
                            label = { Text(if (client == BackendCommand.BROADCAST) "All (broadcast)" else client.takeLast(8)) },
                        )
                    }
                }
                VerticalSpace(12.dp)
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Button(onClick = { confirm = ConfirmAction.CAPTURE }, enabled = !busy, modifier = Modifier.weight(1f)) {
                        Text("Capture handshake")
                    }
                    OutlinedButton(onClick = { confirm = ConfirmAction.DEAUTH }, enabled = !busy, modifier = Modifier.weight(1f),
                        colors = ButtonDefaults.outlinedButtonColors(contentColor = Danger)) {
                        Text("Deauth")
                    }
                }
            }
        }
    }

    when (confirm) {
        ConfirmAction.CAPTURE -> ConfirmDialog(
            title = "Authorized-use confirmation",
            message = "This deauthenticates a client of ${ap.ssid} to force a handshake. Continue only on a network you own or are explicitly authorized to test.",
            confirmLabel = "Capture",
            onConfirm = { onCapture(ap, selectedClient) },
            onDismiss = { confirm = null },
        )
        ConfirmAction.DEAUTH -> ConfirmDialog(
            title = "Authorized-use confirmation",
            message = "This disconnects clients from ${ap.ssid}. Continue only on a network you own or are explicitly authorized to test.",
            confirmLabel = "Send deauth",
            onConfirm = { onDeauth(ap, selectedClient) },
            onDismiss = { confirm = null },
        )
        null -> Unit
    }
}

private enum class ConfirmAction { CAPTURE, DEAUTH }
