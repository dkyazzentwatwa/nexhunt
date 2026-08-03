package com.cypher.nexhunt.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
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
import androidx.compose.material.icons.filled.FolderOff
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.cypher.nexhunt.ui.components.EmptyState
import com.cypher.nexhunt.ui.components.MonoText
import com.cypher.nexhunt.ui.components.StatusChip
import com.cypher.nexhunt.ui.components.Tone
import com.cypher.nexhunt.ui.state.CaptureRow
import com.cypher.nexhunt.ui.state.UiState
import com.cypher.nexhunt.ui.theme.Ok
import com.cypher.nexhunt.ui.theme.Outline
import com.cypher.nexhunt.ui.theme.TextMuted

@Composable
fun CapturesScreen(
    state: UiState,
    onRefresh: () -> Unit,
    onCrack: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    LazyColumn(
        modifier = modifier.fillMaxWidth(),
        contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        item {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically) {
                Column {
                    Text("Captures", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    Text("Saved handshakes stay on the phone.", style = MaterialTheme.typography.bodySmall, color = TextMuted)
                }
                OutlinedButton(onClick = onRefresh, enabled = !state.busy) {
                    Icon(Icons.Filled.Refresh, null, modifier = Modifier.size(16.dp))
                    Text("  Refresh")
                }
            }
        }

        if (state.crack.running || state.crack.done) {
            item { CrackCard(state) }
        }

        if (state.captures.isEmpty()) {
            item {
                EmptyState(
                    icon = Icons.Filled.FolderOff,
                    title = "No captures found",
                    subtitle = "Capture a handshake (passive or active), then Refresh. Files live in /root/handshakes/.",
                )
            }
        } else {
            items(state.captures, key = { it.path }) { capture ->
                CaptureCard(capture, onClick = { onCrack(capture.path) })
            }
        }
    }
}

@Composable
private fun CaptureCard(capture: CaptureRow, onClick: () -> Unit) {
    Card(
        onClick = onClick,
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
        border = BorderStroke(1.dp, Outline), shape = RoundedCornerShape(12.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(14.dp)) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically) {
                Text(capture.name, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.Medium,
                    modifier = Modifier.weight(1f))
                StatusChip(
                    if (capture.complete) "Verified 4‑way" else "Incomplete",
                    tone = if (capture.complete) Tone.OK else Tone.WARN,
                )
            }
            Row(Modifier.padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                MonoText("${capture.size / 1024} KB", color = TextMuted)
                if (capture.messages.isNotEmpty())
                    MonoText("EAPOL ${capture.messages.joinToString("")}", color = TextMuted)
                Text("· tap to crack", style = MaterialTheme.typography.bodySmall, color = TextMuted)
            }
        }
    }
}

@Composable
fun CrackDialog(pcap: String, onRun: (String) -> Unit, onDismiss: () -> Unit) {
    var wordlist by rememberSaveable { mutableStateOf("/usr/share/wordlists/rockyou.txt") }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Offline wordlist check") },
        text = {
            Column {
                Text("Runs aircrack-ng inside the chroot against a wordlist already on the device.",
                    style = MaterialTheme.typography.bodySmall, color = TextMuted)
                MonoText(pcap.substringAfterLast('/'), color = TextMuted,
                    modifier = Modifier.padding(vertical = 8.dp))
                OutlinedTextField(
                    value = wordlist, onValueChange = { wordlist = it },
                    modifier = Modifier.fillMaxWidth(), singleLine = true,
                    label = { Text("Wordlist path") },
                )
            }
        },
        confirmButton = {
            TextButton(onClick = { if (wordlist.isNotBlank()) onRun(wordlist.trim()) }) { Text("Run check") }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel") } },
        containerColor = MaterialTheme.colorScheme.surfaceContainer,
    )
}

@Composable
private fun CrackCard(state: UiState) {
    val crack = state.crack
    Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerHigh),
        border = BorderStroke(1.dp, if (crack.found) Ok.copy(alpha = 0.5f) else Outline),
        shape = RoundedCornerShape(14.dp), modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Icon(Icons.Filled.Lock, null, tint = if (crack.found) Ok else MaterialTheme.colorScheme.primary,
                    modifier = Modifier.size(18.dp))
                Text(
                    when {
                        crack.running -> "Cracking…"
                        crack.found -> "Key recovered"
                        else -> "Key not in wordlist"
                    },
                    style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold,
                )
            }
            if (crack.found && crack.key != null) {
                androidx.compose.foundation.layout.Spacer(Modifier.size(8.dp))
                Row(
                    Modifier.fillMaxWidth().background(Ok.copy(alpha = 0.10f), RoundedCornerShape(8.dp)).padding(10.dp),
                ) { MonoText("KEY: ${crack.key}", color = Ok) }
            }
            if (crack.output.isNotBlank()) {
                androidx.compose.foundation.layout.Spacer(Modifier.size(8.dp))
                MonoText(crack.output.trim().lines().takeLast(8).joinToString("\n"), color = TextMuted)
            }
        }
    }
}
