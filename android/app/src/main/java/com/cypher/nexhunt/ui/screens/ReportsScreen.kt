package com.cypher.nexhunt.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.cypher.nexhunt.ui.components.LabeledValue
import com.cypher.nexhunt.ui.components.MonoText
import com.cypher.nexhunt.ui.components.SectionCard
import com.cypher.nexhunt.ui.components.SectionHeader
import com.cypher.nexhunt.ui.components.VerticalSpace
import com.cypher.nexhunt.ui.state.UiState
import com.cypher.nexhunt.ui.theme.TextMuted

@Composable
fun ReportsScreen(
    state: UiState,
    onExport: (String) -> Unit,
    onShare: () -> Unit,
    onCopySummary: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val summary = reportSummary(state)
    Column(
        modifier = modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        SectionCard {
            SectionHeader("Export")
            Text("Reports are written to /sdcard/nexhunt/reports/ with observations, timestamps, device metadata, and capture hashes.",
                style = MaterialTheme.typography.bodySmall, color = TextMuted)
            VerticalSpace(12.dp)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(onClick = { onExport("json") }, enabled = !state.busy, modifier = Modifier.weight(1f)) {
                    Text("Export JSON")
                }
                Button(onClick = { onExport("markdown") }, enabled = !state.busy, modifier = Modifier.weight(1f)) {
                    Text("Export Markdown")
                }
            }
            if (state.report != null) {
                VerticalSpace(10.dp)
                LabeledValue("Format", state.report.format.uppercase())
                LabeledValue("Size", "${state.report.bytes} bytes")
                MonoText(state.report.path, color = TextMuted, modifier = Modifier.padding(top = 4.dp))
            }
        }

        SectionCard {
            SectionHeader("Preview")
            MonoText(summary, color = MaterialTheme.colorScheme.onSurface)
        }

        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
            OutlinedButton(onClick = onShare, enabled = state.report != null, modifier = Modifier.weight(1f)) {
                androidx.compose.material3.Icon(Icons.Filled.Share, null,
                    modifier = Modifier.padding(end = 6.dp).then(Modifier))
                Text("Share")
            }
            OutlinedButton(onClick = { onCopySummary(summary) }, modifier = Modifier.weight(1f)) {
                androidx.compose.material3.Icon(Icons.Filled.ContentCopy, null,
                    modifier = Modifier.padding(end = 6.dp).then(Modifier))
                Text("Copy")
            }
        }

        Text(
            "Cached observations remain visible here even when root, Wi‑Fi, or the backend is unavailable — label them as historical when sharing.",
            style = MaterialTheme.typography.bodySmall, color = TextMuted,
        )
    }
}

private fun reportSummary(state: UiState): String = buildString {
    appendLine("Nexhunt scan summary")
    appendLine("Status: ${state.statusLine}")
    state.device?.let { appendLine("Device: ${it.model} · ${it.firmware}") }
    appendLine("Access points: ${state.aps.size}")
    state.aps.take(20).forEach { ap ->
        appendLine("- ${ap.ssid} | ch${ap.channel} | ${ap.signal} dBm | ${ap.encryption} | ${ap.clients.size} clients")
    }
    if (state.aps.size > 20) appendLine("… and ${state.aps.size - 20} more")
    state.lastError?.let { appendLine("Error: $it") }
}
