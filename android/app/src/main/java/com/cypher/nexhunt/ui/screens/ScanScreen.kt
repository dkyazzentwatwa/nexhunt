package com.cypher.nexhunt.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Group
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.WifiFind
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.cypher.nexhunt.AccessPoint
import com.cypher.nexhunt.ui.components.EmptyState
import com.cypher.nexhunt.ui.components.EncryptionBadge
import com.cypher.nexhunt.ui.components.MonoText
import com.cypher.nexhunt.ui.components.SignalMeter
import com.cypher.nexhunt.ui.components.StatusChip
import com.cypher.nexhunt.ui.components.Tone
import com.cypher.nexhunt.ui.state.UiState
import com.cypher.nexhunt.ui.theme.Outline
import com.cypher.nexhunt.ui.theme.TextMuted

private enum class SortKey(val label: String) { SIGNAL("Signal"), CHANNEL("Channel"), CLIENTS("Clients") }

@Composable
fun ScanScreen(
    state: UiState,
    onStartScan: () -> Unit,
    onRestore: () -> Unit,
    onOpenDetail: (AccessPoint) -> Unit,
    onStopCurrent: () -> Unit = {},
    modifier: Modifier = Modifier,
) {
    var query by rememberSaveable { mutableStateOf("") }
    var sort by rememberSaveable { mutableStateOf(SortKey.SIGNAL) }

    val filtered = state.aps
        .filter { ap -> query.isBlank() || ap.matches(query) }
        .let { list ->
            when (sort) {
                SortKey.SIGNAL -> list.sortedByDescending { it.signal }
                SortKey.CHANNEL -> list.sortedBy { it.channel }
                SortKey.CLIENTS -> list.sortedByDescending { it.clients.size }
            }
        }

    LazyColumn(
        modifier = modifier.fillMaxWidth(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Card(
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
                border = BorderStroke(1.dp, Outline), shape = RoundedCornerShape(16.dp),
            ) {
                Column(Modifier.padding(16.dp)) {
                    Row(
                        Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column {
                            Text("Active scan", style = MaterialTheme.typography.titleMedium,
                                fontWeight = FontWeight.SemiBold)
                            Text("Channels 1–11 · ~40s · transmits nothing",
                                style = MaterialTheme.typography.bodySmall, color = TextMuted)
                        }
                        StatusChip(
                            "${state.aps.size} APs · ${state.clientCount} clients",
                            tone = if (state.aps.isEmpty()) Tone.NEUTRAL else Tone.OK,
                        )
                    }
                    if (state.scan.running) {
                        androidx.compose.foundation.layout.Spacer(Modifier.size(12.dp))
                        val total = state.scan.total.coerceAtLeast(1)
                        LinearProgressIndicator(
                            progress = { state.scan.index.toFloat() / total },
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Text("Scanning channel ${state.scan.channel} (${state.scan.index}/${state.scan.total})",
                            style = MaterialTheme.typography.bodySmall, color = TextMuted,
                            modifier = Modifier.padding(top = 6.dp))
                    }
                    androidx.compose.foundation.layout.Spacer(Modifier.size(12.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        Button(onClick = onStartScan, enabled = !state.busy && !state.scan.running,
                            modifier = Modifier.weight(1f)) { Text(if (state.scan.running) "Scanning…" else "Start scan") }
                        // While a command is streaming, offer a real Stop that
                        // SIGTERMs it. When idle, fall back to a manual restore.
                        if (state.busy && state.runningCommand != null) {
                            OutlinedButton(onClick = onStopCurrent, modifier = Modifier.weight(1f)) {
                                Text("Stop")
                            }
                        } else {
                            OutlinedButton(onClick = onRestore, enabled = !state.busy,
                                modifier = Modifier.weight(1f)) { Text("Stop / restore") }
                        }
                    }
                }
            }
        }

        if (state.aps.isNotEmpty()) {
            item {
                OutlinedTextField(
                    value = query, onValueChange = { query = it },
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text("Filter by SSID, BSSID, channel…") },
                    leadingIcon = { Icon(Icons.Filled.Search, null) },
                    singleLine = true,
                )
            }
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    SortKey.entries.forEach { key ->
                        FilterChip(
                            selected = sort == key, onClick = { sort = key },
                            label = { Text(key.label) },
                            colors = FilterChipDefaults.filterChipColors(),
                        )
                    }
                }
            }
        }

        if (filtered.isEmpty()) {
            item {
                EmptyState(
                    icon = Icons.Filled.WifiFind,
                    title = if (state.aps.isEmpty()) "No scan yet" else "No matches",
                    subtitle = if (state.aps.isEmpty())
                        "Start a scan to discover nearby networks. Move close to your test AP for best results."
                    else "Try clearing the filter.",
                )
            }
        } else {
            items(filtered, key = { it.bssid }) { ap ->
                NetworkCard(ap = ap, onClick = { onOpenDetail(ap) })
            }
        }
    }
}

private fun AccessPoint.matches(query: String): Boolean {
    val q = query.trim().lowercase()
    return listOf(ssid, bssid, channel.toString(), encryption, clients.size.toString())
        .any { it.lowercase().contains(q) }
}

@Composable
fun NetworkCard(ap: AccessPoint, onClick: () -> Unit, modifier: Modifier = Modifier) {
    Card(
        onClick = onClick,
        modifier = modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
        border = BorderStroke(1.dp, Outline),
        shape = RoundedCornerShape(14.dp),
    ) {
        Row(
            Modifier.fillMaxWidth().padding(14.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            SignalMeter(ap.signal)
            Column(Modifier.weight(1f)) {
                Text(ap.ssid, style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.SemiBold, maxLines = 1)
                MonoText("${ap.bssid}  ·  ${ap.signal} dBm", color = TextMuted)
                Row(
                    Modifier.padding(top = 6.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    ChannelChip(ap.channel)
                    EncryptionBadge(ap.encryption)
                    if (ap.clients.isNotEmpty()) {
                        Row(verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                            Icon(Icons.Filled.Group, null, tint = TextMuted, modifier = Modifier.size(14.dp))
                            Text("${ap.clients.size}", style = MaterialTheme.typography.labelSmall, color = TextMuted)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun ChannelChip(channel: Int) {
    androidx.compose.foundation.layout.Box(
        Modifier
            .border(1.dp, MaterialTheme.colorScheme.secondary.copy(alpha = 0.4f), RoundedCornerShape(6.dp))
            .background(MaterialTheme.colorScheme.secondary.copy(alpha = 0.10f), RoundedCornerShape(6.dp))
            .padding(horizontal = 7.dp, vertical = 3.dp),
    ) {
        Text("CH $channel", style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.secondary)
    }
}
