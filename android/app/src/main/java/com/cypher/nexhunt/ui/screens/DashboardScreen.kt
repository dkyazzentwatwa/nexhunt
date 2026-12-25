package com.cypher.nexhunt.ui.screens

import android.os.Build
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Error
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.cypher.nexhunt.ui.components.AuthorizedUseBanner
import com.cypher.nexhunt.ui.components.LabeledValue
import com.cypher.nexhunt.ui.components.MonoText
import com.cypher.nexhunt.ui.components.SectionCard
import com.cypher.nexhunt.ui.components.SectionHeader
import com.cypher.nexhunt.ui.components.StatusChip
import com.cypher.nexhunt.ui.components.Tone
import com.cypher.nexhunt.ui.components.VerticalSpace
import com.cypher.nexhunt.ui.state.UiState
import com.cypher.nexhunt.ui.theme.Ok
import com.cypher.nexhunt.ui.theme.OrangeGlow
import com.cypher.nexhunt.ui.theme.TextMuted

@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun DashboardScreen(
    state: UiState,
    onRunChecks: () -> Unit,
    onRestoreWifi: () -> Unit,
    onSetAdvanced: (Boolean) -> Unit,
    onCopyDiagnostic: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        AuthorizedUseBanner()

        SectionCard {
            SectionHeader("Device readiness")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                StatusChip(
                    "Root",
                    tone = when (state.preflightOk) { null -> Tone.NEUTRAL; else -> if (rootOk(state)) Tone.OK else Tone.ERROR },
                )
                StatusChip(
                    "Backend",
                    tone = when (state.preflightOk) { null -> Tone.NEUTRAL; true -> Tone.OK; false -> Tone.WARN },
                )
                StatusChip(
                    if (state.monitorState != null) "Radio ${state.monitorState}" else "Radio",
                    tone = if (state.monitorState == 2) Tone.OK else Tone.NEUTRAL,
                )
            }
            VerticalSpace(6.dp)
            Row(verticalAlignment = Alignment.Top) {
                MonoText("nexhunt:~#", color = OrangeGlow)
                MonoText(" ${state.statusLine}", color = TextMuted, modifier = Modifier.weight(1f))
            }

            if (state.checks.isNotEmpty()) {
                VerticalSpace(10.dp)
                state.checks.forEach { check ->
                    Row(verticalAlignment = Alignment.Top,
                        modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp)) {
                        Icon(
                            if (check.ok) Icons.Filled.CheckCircle else Icons.Filled.Error,
                            contentDescription = if (check.ok) "pass" else "fail",
                            tint = if (check.ok) Ok else MaterialTheme.colorScheme.error,
                            modifier = Modifier.size(16.dp).padding(top = 2.dp),
                        )
                        Column(Modifier.padding(start = 8.dp)) {
                            Text(check.name, style = MaterialTheme.typography.bodyMedium)
                            if (check.detail.isNotBlank())
                                MonoText(check.detail, color = TextMuted)
                        }
                    }
                }
            }
            VerticalSpace(12.dp)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(onClick = onRunChecks, enabled = !state.busy, modifier = Modifier.weight(1f)) {
                    if (state.busy) {
                        CircularProgressIndicator(strokeWidth = 2.dp, modifier = Modifier.size(16.dp),
                            color = MaterialTheme.colorScheme.onPrimary)
                    } else Text("Run checks")
                }
                OutlinedButton(onClick = onRestoreWifi, enabled = !state.busy, modifier = Modifier.weight(1f)) {
                    Text("Restore Wi‑Fi")
                }
            }
        }

        SectionCard {
            SectionHeader("Device profile")
            LabeledValue("Model", "${Build.MANUFACTURER} ${Build.MODEL}")
            LabeledValue("Android", "${Build.VERSION.RELEASE} · API ${Build.VERSION.SDK_INT}")
            LabeledValue("Firmware", state.device?.firmware ?: "—", mono = true)
            LabeledValue("Chipset", state.device?.chipset ?: "BCM4339 / Nexus 5")
        }

        SectionCard {
            SectionHeader("Advanced mode")
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Show active capture, deauth & event console",
                        style = MaterialTheme.typography.bodyMedium)
                    Text(
                        "Active capture needs working frame injection — unreliable on the internal Nexmon card. Passive mode is the default.",
                        style = MaterialTheme.typography.bodySmall, color = TextMuted,
                    )
                }
                Switch(checked = state.advancedMode, onCheckedChange = onSetAdvanced)
            }
        }

        TroubleshootingCard()

        OutlinedButton(onClick = onCopyDiagnostic, modifier = Modifier.fillMaxWidth()) {
            Text("Copy diagnostic command")
        }

        if (state.advancedMode) {
            SectionCard {
                SectionHeader("Event console", trailing = {
                    Text("${state.log.size}", style = MaterialTheme.typography.labelSmall, color = TextMuted)
                })
                if (state.log.isEmpty()) {
                    Text("Run a backend action to stream events here.",
                        style = MaterialTheme.typography.bodySmall, color = TextMuted)
                } else {
                    state.log.takeLast(14).forEach { MonoText(it, color = TextMuted) }
                }
            }
        }
    }
}

private fun rootOk(state: UiState): Boolean =
    state.checks.firstOrNull { it.name == "root" }?.ok ?: (state.preflightOk == true)

@Composable
private fun TroubleshootingCard() {
    var expanded by remember { mutableStateOf(false) }
    val items = listOf(
        "No root or chroot" to "Grant Magisk root, then verify the Kali chroot at /data/local/nhsystem/kali-armhf.",
        "No networks found" to "Run checks, confirm Nexmon/nexutil, move close to your owned test AP, try a longer dwell.",
        "Capture incomplete" to "Keep a client active on the AP; a handshake only crosses the air on (re)connect.",
        "Wi‑Fi won't return" to "Run Restore Wi‑Fi, then toggle Wi‑Fi in Quick Settings. Slow reconnect is normal on Nexus 5.",
    )
    SectionCard {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("Troubleshooting", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
            Icon(Icons.Filled.ExpandMore, if (expanded) "collapse" else "expand",
                tint = TextMuted, modifier = Modifier.size(20.dp))
        }
        Text("Common symptoms and safe next steps.", style = MaterialTheme.typography.bodySmall, color = TextMuted)
        // Whole card toggles.
        Text(
            text = if (expanded) "Hide" else "Show guided fixes",
            style = MaterialTheme.typography.labelLarge,
            color = MaterialTheme.colorScheme.primary,
            modifier = Modifier.padding(top = 8.dp).fillMaxWidth().clickable { expanded = !expanded },
        )
        AnimatedVisibility(visible = expanded) {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.padding(top = 8.dp)) {
                items.forEach { (symptom, fix) ->
                    Column {
                        Text(symptom, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium)
                        Text(fix, style = MaterialTheme.typography.bodySmall, color = TextMuted)
                    }
                }
            }
        }
    }
}
