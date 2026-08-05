package com.cypher.nexhunt.ui

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Assessment
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.Radar
import androidx.compose.material.icons.filled.Sensors
import androidx.compose.material.icons.filled.SpaceDashboard
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.cypher.nexhunt.NexhuntViewModel
import com.cypher.nexhunt.ui.components.ErrorBanner
import com.cypher.nexhunt.ui.screens.CapturesScreen
import com.cypher.nexhunt.ui.screens.CrackDialog
import com.cypher.nexhunt.ui.screens.DashboardScreen
import com.cypher.nexhunt.ui.screens.NetworkDetailScreen
import com.cypher.nexhunt.ui.screens.PassiveScreen
import com.cypher.nexhunt.ui.screens.ReportsScreen
import com.cypher.nexhunt.ui.screens.ScanScreen
import com.cypher.nexhunt.ui.state.Destination
import java.io.File

private data class Tab(val destination: Destination, val label: String, val icon: ImageVector)

private val TABS = listOf(
    Tab(Destination.DASHBOARD, "Home", Icons.Filled.SpaceDashboard),
    Tab(Destination.SCAN, "Scan", Icons.Filled.Radar),
    Tab(Destination.PASSIVE, "Passive", Icons.Filled.Sensors),
    Tab(Destination.CAPTURES, "Captures", Icons.Filled.Folder),
    Tab(Destination.REPORTS, "Reports", Icons.Filled.Assessment),
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun NexhuntApp(vm: NexhuntViewModel) {
    val state by vm.uiState.collectAsStateWithLifecycle()
    val context = LocalContext.current

    var tab by rememberSaveable { mutableStateOf(Destination.DASHBOARD) }
    var detailBssid by rememberSaveable { mutableStateOf<String?>(null) }
    var crackPcap by rememberSaveable { mutableStateOf<String?>(null) }

    val detailAp = detailBssid?.let { bssid -> state.aps.firstOrNull { it.bssid == bssid } }
    val inDetail = detailAp != null

    BackHandler(enabled = inDetail) { detailBssid = null }

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        topBar = {
            TopAppBar(
                title = {
                    Column {
                        Text(if (inDetail) detailAp!!.ssid else titleFor(tab))
                        Text(state.statusLine, style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                },
                navigationIcon = {
                    if (inDetail) IconButton(onClick = { detailBssid = null }) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back")
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.surface,
                    titleContentColor = MaterialTheme.colorScheme.onSurface,
                ),
            )
        },
        bottomBar = {
            NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
                TABS.forEach { entry ->
                    NavigationBarItem(
                        selected = !inDetail && tab == entry.destination,
                        onClick = { detailBssid = null; tab = entry.destination },
                        icon = { Icon(entry.icon, entry.label) },
                        label = { Text(entry.label) },
                        colors = NavigationBarItemDefaults.colors(
                            selectedIconColor = MaterialTheme.colorScheme.onSecondaryContainer,
                            indicatorColor = MaterialTheme.colorScheme.secondaryContainer,
                        ),
                    )
                }
            }
        },
    ) { padding ->
        Column(Modifier.padding(padding).fillMaxSize()) {
            state.lastError?.let { error ->
                ErrorBanner(error, onDismiss = vm::clearError, modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp))
            }
            val content = Modifier.fillMaxSize()
            when {
                inDetail -> NetworkDetailScreen(
                    ap = detailAp!!,
                    advancedMode = state.advancedMode,
                    busy = state.busy,
                    onGoToPassive = { ch -> vm.setPassiveChannel(ch); detailBssid = null; tab = Destination.PASSIVE },
                    onCapture = { ap, client -> vm.capture(ap, client) },
                    onDeauth = { ap, client -> vm.deauth(ap, client) },
                    modifier = content,
                )
                tab == Destination.DASHBOARD -> DashboardScreen(
                    state = state,
                    onRunChecks = vm::runPreflight,
                    onRestoreWifi = vm::restore,
                    onSetAdvanced = vm::setAdvanced,
                    onCopyDiagnostic = { copy(context, vm.diagnosticCommand("preflight"), "Diagnostic command") },
                    modifier = content,
                )
                tab == Destination.SCAN -> ScanScreen(
                    state = state,
                    onStartScan = { vm.runScan() },
                    onRestore = vm::restore,
                    onOpenDetail = { detailBssid = it.bssid },
                    onStopCurrent = vm::stopCurrent,
                    modifier = content,
                )
                tab == Destination.PASSIVE -> PassiveScreen(
                    state = state,
                    onSelectChannel = vm::setPassiveChannel,
                    onStart = vm::startPassive,
                    onStop = vm::stopPassive,
                    modifier = content,
                )
                tab == Destination.CAPTURES -> CapturesScreen(
                    state = state,
                    onRefresh = vm::refreshCaptures,
                    onCrack = { crackPcap = it },
                    modifier = content,
                )
                tab == Destination.REPORTS -> ReportsScreen(
                    state = state,
                    onExport = vm::exportReport,
                    onShare = { shareReport(context, state.report?.path) },
                    onCopySummary = { copy(context, it, "Report summary") },
                    modifier = content,
                )
            }
        }
    }

    crackPcap?.let { pcap ->
        CrackDialog(
            pcap = pcap,
            onRun = { wordlist -> vm.crack(pcap, wordlist); crackPcap = null; tab = Destination.CAPTURES },
            onDismiss = { crackPcap = null },
        )
    }
}

private fun titleFor(destination: Destination): String = when (destination) {
    Destination.DASHBOARD -> "Nexhunt"
    Destination.SCAN -> "Scan"
    Destination.PASSIVE -> "Passive capture"
    Destination.CAPTURES -> "Captures"
    Destination.REPORTS -> "Reports"
}

private fun copy(context: Context, text: String, label: String) {
    (context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager)
        .setPrimaryClip(ClipData.newPlainText(label, text))
    Toast.makeText(context, "Copied $label", Toast.LENGTH_SHORT).show()
}

private fun shareReport(context: Context, path: String?) {
    if (path.isNullOrEmpty()) {
        Toast.makeText(context, "Export a report first", Toast.LENGTH_SHORT).show()
        return
    }
    val content = try { File(path).readText() } catch (_: Exception) { path }
    context.startActivity(Intent.createChooser(
        Intent(Intent.ACTION_SEND).apply { type = "text/plain"; putExtra(Intent.EXTRA_TEXT, content) },
        "Share Nexhunt report",
    ))
}
