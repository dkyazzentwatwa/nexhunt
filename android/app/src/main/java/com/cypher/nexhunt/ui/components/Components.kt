package com.cypher.nexhunt.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material.icons.filled.Warning
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.cypher.nexhunt.ui.theme.Orange
import com.cypher.nexhunt.ui.theme.OrangeGlow
import com.cypher.nexhunt.ui.theme.Danger
import com.cypher.nexhunt.ui.theme.DataStyle
import com.cypher.nexhunt.ui.theme.Ok
import com.cypher.nexhunt.ui.theme.Outline
import com.cypher.nexhunt.ui.theme.TextMuted
import com.cypher.nexhunt.ui.theme.Warn

/** Monospace text, reserved for machine data (BSSID / MAC / channel / hex). */
@Composable
fun MonoText(text: String, modifier: Modifier = Modifier, color: Color = MaterialTheme.colorScheme.onSurface) {
    Text(text = text, modifier = modifier, style = DataStyle, color = color)
}

/**
 * Terminal-style title lockup for the top app bar: an orange `>` prompt, the
 * current screen in monospace, and the live status line as command output.
 */
@Composable
fun Wordmark(title: String, status: String, modifier: Modifier = Modifier) {
    Column(modifier) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("\u203A", style = DataStyle.copy(fontSize = 17.sp), color = Orange,
                fontWeight = FontWeight.Bold, modifier = Modifier.padding(end = 6.dp))
            Text(title, style = DataStyle.copy(fontSize = 16.sp), fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurface, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        if (status.isNotBlank()) {
            Text(status, style = DataStyle.copy(fontSize = 11.sp), color = TextMuted,
                maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

/** A surface card with a left accent spine — the app's instrument-panel motif. */
@Composable
fun SectionCard(
    modifier: Modifier = Modifier,
    content: @Composable androidx.compose.foundation.layout.ColumnScope.() -> Unit,
) {
    Card(
        modifier = modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
        border = androidx.compose.foundation.BorderStroke(1.dp, Outline.copy(alpha = 0.7f)),
        shape = RoundedCornerShape(10.dp),
    ) {
        Row(Modifier.height(IntrinsicSize.Min)) {
            Box(Modifier.width(2.dp).fillMaxHeight().background(Orange))
            Column(Modifier.padding(16.dp), content = content)
        }
    }
}

@Composable
fun SectionHeader(title: String, modifier: Modifier = Modifier, trailing: (@Composable () -> Unit)? = null) {
    Row(
        modifier = modifier.fillMaxWidth().padding(bottom = 4.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(title.uppercase(), style = DataStyle.copy(fontSize = 11.sp, letterSpacing = 1.sp), color = OrangeGlow)
        trailing?.invoke()
    }
}

/** Pill showing a labeled status in one of four semantic colors. */
enum class Tone { OK, WARN, ERROR, NEUTRAL, LIVE }

@Composable
fun StatusChip(label: String, tone: Tone, modifier: Modifier = Modifier, icon: ImageVector? = null) {
    val color = tone.color()
    Row(
        modifier = modifier
            .border(1.dp, color.copy(alpha = 0.5f), CircleShape)
            .background(color.copy(alpha = 0.12f), CircleShape)
            .padding(horizontal = 10.dp, vertical = 5.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(5.dp),
    ) {
        if (icon != null) Icon(icon, null, tint = color, modifier = Modifier.size(14.dp))
        else Box(Modifier.size(7.dp).background(color, CircleShape))
        Text(label, style = MaterialTheme.typography.labelSmall, color = color, fontWeight = FontWeight.Medium)
    }
}

private fun Tone.color(): Color = when (this) {
    Tone.OK -> Ok
    Tone.WARN -> Warn
    Tone.ERROR -> Danger
    Tone.LIVE -> OrangeGlow
    Tone.NEUTRAL -> TextMuted
}

/** Encryption badge, colored by relative strength. */
@Composable
fun EncryptionBadge(encryption: String, modifier: Modifier = Modifier) {
    val enc = encryption.uppercase()
    val color = when {
        enc.contains("WPA3") -> Ok
        enc.contains("WPA2") -> Orange
        enc.contains("WPA") -> Warn
        enc.contains("WEP") -> Danger
        enc.contains("OPEN") || enc.isBlank() -> Danger
        else -> TextMuted
    }
    Box(
        modifier
            .border(1.dp, color.copy(alpha = 0.5f), RoundedCornerShape(6.dp))
            .background(color.copy(alpha = 0.12f), RoundedCornerShape(6.dp))
            .padding(horizontal = 7.dp, vertical = 3.dp),
    ) {
        Text(if (enc.isBlank()) "OPEN" else enc, style = MaterialTheme.typography.labelSmall, color = color)
    }
}

/** Four-bar graded signal meter driven by dBm. */
@Composable
fun SignalMeter(signal: Int, modifier: Modifier = Modifier) {
    val filled = when {
        signal >= -50 -> 4
        signal >= -62 -> 3
        signal >= -74 -> 2
        else -> 1
    }
    val color = when {
        signal >= -62 -> Ok
        signal >= -74 -> Orange
        else -> Danger
    }
    Row(modifier, verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(2.dp)) {
        val heights = listOf(6.dp, 10.dp, 14.dp, 18.dp)
        heights.forEachIndexed { index, h ->
            Box(
                Modifier
                    .width(4.dp)
                    .height(h)
                    .background(
                        if (index < filled) color else TextMuted.copy(alpha = 0.25f),
                        RoundedCornerShape(1.dp),
                    ),
            )
        }
    }
}

/** Centered empty/placeholder state for a section. */
@Composable
fun EmptyState(icon: ImageVector, title: String, subtitle: String, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier.fillMaxWidth().padding(vertical = 32.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Icon(icon, null, tint = TextMuted, modifier = Modifier.size(40.dp))
        Text(title, style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.onSurface)
        Text(subtitle, style = MaterialTheme.typography.bodySmall, color = TextMuted,
            modifier = Modifier.padding(horizontal = 24.dp))
    }
}

/** Inline error banner with a dismiss affordance. */
@Composable
fun ErrorBanner(message: String, onDismiss: () -> Unit, modifier: Modifier = Modifier) {
    Row(
        modifier = modifier
            .fillMaxWidth()
            .border(1.dp, Danger.copy(alpha = 0.5f), RoundedCornerShape(12.dp))
            .background(Danger.copy(alpha = 0.10f), RoundedCornerShape(12.dp))
            .padding(horizontal = 14.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Icon(Icons.Filled.Warning, null, tint = Danger, modifier = Modifier.size(18.dp))
        Text(message, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.weight(1f), maxLines = 3, overflow = TextOverflow.Ellipsis)
        TextButton(onClick = onDismiss) { Text("Dismiss", color = Danger) }
    }
}

/** Orange authorized-use banner shown on the dashboard and detail screens. */
@Composable
fun AuthorizedUseBanner(modifier: Modifier = Modifier) {
    Row(
        modifier = modifier
            .fillMaxWidth()
            .border(1.dp, Orange.copy(alpha = 0.45f), RoundedCornerShape(12.dp))
            .background(Orange.copy(alpha = 0.08f), RoundedCornerShape(12.dp))
            .padding(14.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Icon(Icons.Filled.Shield, null, tint = Orange, modifier = Modifier.size(18.dp))
        Text(
            "For networks you own or are explicitly authorized to test. Monitor mode interrupts Wi‑Fi while active.",
            style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurface,
        )
    }
}

/** Generic confirmation dialog (used for the authorized-use deauth gate). */
@Composable
fun ConfirmDialog(
    title: String,
    message: String,
    confirmLabel: String,
    onConfirm: () -> Unit,
    onDismiss: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        icon = { Icon(Icons.Filled.Warning, null, tint = Orange) },
        title = { Text(title) },
        text = { Text(message, style = MaterialTheme.typography.bodyMedium) },
        confirmButton = { TextButton(onClick = { onConfirm(); onDismiss() }) { Text(confirmLabel, color = Orange) } },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
        containerColor = MaterialTheme.colorScheme.surfaceContainer,
    )
}

@Composable
fun LabeledValue(label: String, value: String, mono: Boolean = false, modifier: Modifier = Modifier) {
    Row(modifier.fillMaxWidth().padding(vertical = 3.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label, style = MaterialTheme.typography.bodySmall, color = TextMuted)
        if (mono) MonoText(value) else Text(value, style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurface)
    }
}

@Composable
fun VerticalSpace(height: androidx.compose.ui.unit.Dp) = Spacer(Modifier.height(height))
