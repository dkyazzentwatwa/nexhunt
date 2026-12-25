package com.cypher.nexhunt.ui.screens

import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.GraphicEq
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material.icons.filled.WifiTethering
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.cypher.nexhunt.ui.components.EmptyState
import com.cypher.nexhunt.ui.components.MonoText
import com.cypher.nexhunt.ui.components.SectionCard
import com.cypher.nexhunt.ui.components.SectionHeader
import com.cypher.nexhunt.ui.state.UiState
import com.cypher.nexhunt.ui.theme.OrangeGlow
import com.cypher.nexhunt.ui.theme.Ok
import com.cypher.nexhunt.ui.theme.Outline
import com.cypher.nexhunt.ui.theme.TextMuted

@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun PassiveScreen(
    state: UiState,
    onSelectChannel: (Int) -> Unit,
    onStart: (Int) -> Unit,
    onStop: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val passive = state.passive
    val busyChannels = remember(state.aps) { state.aps.map { it.channel }.toSet() }

    LazyColumn(
        modifier = modifier.fillMaxWidth(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        item {
            SectionCard {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Icon(Icons.Filled.WifiTethering, null, tint = OrangeGlow, modifier = Modifier.size(20.dp))
                    Text("Passive capture", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                }
                Text(
                    "Park one 2.4GHz channel and silently record the handshake of every network on it as devices join. Transmits nothing — the recommended mode.",
                    style = MaterialTheme.typography.bodySmall, color = TextMuted,
                    modifier = Modifier.padding(top = 4.dp),
                )
            }
        }

        item {
            SectionCard {
                SectionHeader("Channel", trailing = {
                    if (busyChannels.isNotEmpty())
                        Text("• active from last scan", style = MaterialTheme.typography.labelSmall, color = Ok)
                })
                androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    (1..11).forEach { ch ->
                        ChannelPickChip(
                            channel = ch,
                            selected = passive.channel == ch,
                            busy = ch in busyChannels,
                            enabled = !passive.running,
                            onClick = { onSelectChannel(ch) },
                        )
                    }
                }
            }
        }

        item {
            if (!passive.running) {
                Button(
                    onClick = { onStart(passive.channel) },
                    enabled = !state.busy,
                    modifier = Modifier.fillMaxWidth().size(width = 0.dp, height = 52.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = OrangeGlow,
                        contentColor = MaterialTheme.colorScheme.onSecondary),
                ) {
                    Icon(Icons.Filled.GraphicEq, null, modifier = Modifier.size(18.dp))
                    Text("  Park channel ${passive.channel}", fontWeight = FontWeight.SemiBold)
                }
            } else {
                Button(
                    onClick = onStop,
                    enabled = !passive.stopping,
                    modifier = Modifier.fillMaxWidth().size(width = 0.dp, height = 52.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.error,
                        contentColor = MaterialTheme.colorScheme.onError),
                ) {
                    Icon(Icons.Filled.Stop, null, modifier = Modifier.size(18.dp))
                    Text(if (passive.stopping) "  Stopping…" else "  Stop capture", fontWeight = FontWeight.SemiBold)
                }
            }
        }

        if (passive.running || passive.elapsed > 0 || passive.handshakes.isNotEmpty()) {
            item { TallyCard(state) }
        }

        item {
            SectionHeader("Captured this session (${passive.handshakes.size})",
                modifier = Modifier.padding(top = 4.dp))
        }

        if (passive.handshakes.isEmpty()) {
            item {
                EmptyState(
                    icon = Icons.Filled.WifiTethering,
                    title = if (passive.running) "Listening…" else "No handshakes yet",
                    subtitle = if (passive.running)
                        "A handshake is recorded when a device joins a network on this channel. Toggle Wi‑Fi on a device you own to trigger one."
                    else "Pick a channel and park it to start capturing.",
                )
            }
        } else {
            items(passive.handshakes, key = { it.bssid }) { hs ->
                Card(
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
                    border = androidx.compose.foundation.BorderStroke(1.dp, Ok.copy(alpha = 0.4f)),
                    shape = RoundedCornerShape(12.dp), modifier = Modifier.fillMaxWidth(),
                ) {
                    Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        Icon(Icons.Filled.GraphicEq, null, tint = Ok, modifier = Modifier.size(20.dp))
                        Column(Modifier.weight(1f)) {
                            Text(hs.ssid, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                            MonoText(hs.bssid, color = TextMuted)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun TallyCard(state: UiState) {
    val p = state.passive
    Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerHigh),
        border = androidx.compose.foundation.BorderStroke(1.dp, if (p.running) OrangeGlow.copy(alpha = 0.5f) else Outline),
        shape = RoundedCornerShape(16.dp), modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (p.running) LiveDot()
                Text(if (p.running) "  LIVE" else "STOPPED",
                    style = MaterialTheme.typography.labelSmall,
                    color = if (p.running) OrangeGlow else TextMuted, fontWeight = FontWeight.Bold)
            }
            androidx.compose.foundation.layout.Spacer(Modifier.size(10.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Stat("Channel", p.channel.toString())
                Stat("Elapsed", formatElapsed(p.elapsed))
                Stat("APs seen", p.apsSeen.toString())
                Stat("Handshakes", p.handshakes.size.toString())
            }
        }
    }
}

@Composable
private fun Stat(label: String, value: String) {
    Column(horizontalAlignment = Alignment.CenterHorizontally) {
        MonoText(value, color = MaterialTheme.colorScheme.onSurface)
        Text(label, style = MaterialTheme.typography.labelSmall, color = TextMuted)
    }
}

@Composable
private fun LiveDot() {
    val transition = rememberInfiniteTransition(label = "live")
    val alpha by transition.animateFloat(
        initialValue = 1f, targetValue = 0.25f,
        animationSpec = infiniteRepeatable(tween(700), RepeatMode.Reverse), label = "pulse",
    )
    Box(Modifier.size(8.dp).alpha(alpha).background(OrangeGlow, CircleShape))
}

@Composable
private fun ChannelPickChip(channel: Int, selected: Boolean, busy: Boolean, enabled: Boolean, onClick: () -> Unit) {
    val border = when { selected -> OrangeGlow; busy -> Ok.copy(alpha = 0.6f); else -> Outline }
    val bg = if (selected) OrangeGlow.copy(alpha = 0.18f) else Color.Transparent
    Box(
        Modifier
            .size(width = 46.dp, height = 40.dp)
            .border(1.5.dp, border, RoundedCornerShape(10.dp))
            .background(bg, RoundedCornerShape(10.dp))
            .alpha(if (enabled) 1f else 0.5f)
            .then(if (enabled) Modifier.clickable { onClick() } else Modifier),
        contentAlignment = Alignment.Center,
    ) {
        MonoText("$channel", color = if (selected) OrangeGlow else MaterialTheme.colorScheme.onSurface)
    }
}

private fun formatElapsed(seconds: Int): String = "%d:%02d".format(seconds / 60, seconds % 60)
