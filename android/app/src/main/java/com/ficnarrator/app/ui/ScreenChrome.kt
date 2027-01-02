package com.ficnarrator.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp
import com.ficnarrator.app.AppViewModel
import com.ficnarrator.app.data.LanHttp

data class PageStatus(
    val consentSeen: Boolean = true,
    val paired: Boolean = true,
    val firewallHelp: String = "",
    val pcStatus: String = "",
    val lastContact: String = "",
    val jobLabel: String = "",
    val jobProgress: Float = -1f,
    val message: String? = null,
    val vpnBanner: Boolean = false,
    val setupRetry: Boolean = false,
    val miniTitle: String? = null,
    val miniSubtitle: String = "",
    val playing: Boolean = false,
)

@Composable
fun PageHeader(
    status: PageStatus,
    onAcceptConsent: () -> Unit = {},
    onConnect: () -> Unit = {},
    onCopyDiagnostics: () -> Unit = {},
    onUnpair: () -> Unit = {},
    onRepair: () -> Unit = {},
    onVpnSettings: () -> Unit = {},
    onMiniToggle: () -> Unit = {},
    onMiniOpen: () -> Unit = {},
) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        if (!status.consentSeen) {
            Card(Modifier.fillMaxWidth().testTag("consent-card")) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Voice permission", style = MaterialTheme.typography.titleMedium)
                    Text("Only clone a voice when you have that person's permission. This app is for personal listening.")
                    Button(onClick = onAcceptConsent) { Text("I understand") }
                }
            }
        }
        if (!status.paired) {
            Card(Modifier.fillMaxWidth().testTag("connect-card")) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Connect to your PC", style = MaterialTheme.typography.titleMedium)
                    Text("Pair once. The phone reconnects on its own after that.")
                    if (status.firewallHelp.isNotBlank()) {
                        Text(status.firewallHelp, style = MaterialTheme.typography.bodySmall)
                    }
                    Button(onClick = onConnect, modifier = Modifier.fillMaxWidth()) { Text("Connect to PC") }
                }
            }
        } else {
            Card(Modifier.fillMaxWidth().testTag("status-card")) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("PC status", style = MaterialTheme.typography.labelLarge)
                    Text(
                        status.pcStatus.ifBlank { "Waiting for the PC…" },
                        style = MaterialTheme.typography.bodyMedium,
                        maxLines = 2,
                    )
                    if (status.jobProgress >= 0f) {
                        LinearProgressIndicator(
                            progress = { status.jobProgress.coerceIn(0f, 1f) },
                            modifier = Modifier.fillMaxWidth().testTag("job-progress"),
                        )
                        val percent = (status.jobProgress.coerceIn(0f, 1f) * 100).toInt()
                        Text(
                            status.jobLabel.ifBlank { "Working" } + " · $percent%",
                            style = MaterialTheme.typography.bodySmall,
                        )
                    }
                    if (status.lastContact.isNotBlank()) {
                        Text("Last contact ${status.lastContact}", style = MaterialTheme.typography.bodySmall)
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        TextButton(onClick = onCopyDiagnostics) { Text("Copy diagnostics") }
                        TextButton(onClick = onUnpair) { Text("Unpair") }
                    }
                    if (status.setupRetry) {
                        Button(onClick = onRepair, modifier = Modifier.fillMaxWidth()) { Text("Repair voice engine") }
                    }
                }
            }
        }
        if (status.vpnBanner) {
            Card(Modifier.fillMaxWidth().testTag("vpn-banner")) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(LanHttp.VPN_GUIDANCE, style = MaterialTheme.typography.bodyMedium)
                    TextButton(onClick = onVpnSettings) { Text("Open VPN settings") }
                }
            }
        }
        val message = status.message
        if (!message.isNullOrBlank() && message != status.jobLabel && !status.pcStatus.contains(message)) {
            Text(message, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.testTag("inline-message"))
        }
        if (!status.miniTitle.isNullOrBlank()) {
            MiniPlayerBar(
                title = status.miniTitle,
                subtitle = status.miniSubtitle,
                playing = status.playing,
                onToggle = onMiniToggle,
                onOpen = onMiniOpen,
            )
        }
    }
}

@Composable
fun BoundPageHeader(
    viewModel: AppViewModel,
    status: PageStatus,
    onOpenPlayer: () -> Unit,
) {
    val context = androidx.compose.ui.platform.LocalContext.current
    PageHeader(
        status = status,
        onAcceptConsent = viewModel::acceptConsent,
        onConnect = viewModel::openPairing,
        onCopyDiagnostics = { viewModel.copyDiagnostics(status.let { viewModel.state.value.serverUrl }, viewModel.state.value.token) },
        onUnpair = viewModel::unpair,
        onRepair = viewModel::retrySetup,
        onVpnSettings = { openVpnSettings(context) },
        onMiniToggle = viewModel::togglePlay,
        onMiniOpen = onOpenPlayer,
    )
}

fun pageStatus(
    state: com.ficnarrator.app.UiState,
    includeMini: Boolean,
): PageStatus = PageStatus(
    consentSeen = state.consentSeen,
    paired = state.paired,
    firewallHelp = state.firewallHelp,
    pcStatus = state.pcStatus,
    lastContact = state.lastContact,
    jobLabel = state.jobLabel,
    jobProgress = if (state.approvalBusy || state.jobProgress >= 0f) state.jobProgress.coerceAtLeast(0f) else -1f,
    message = state.message,
    vpnBanner = state.vpnSettings,
    setupRetry = state.setupRetry,
    miniTitle = if (includeMini && state.currentFic != null && state.playback != null) state.currentFic.title else null,
    miniSubtitle = state.chapter?.title ?: state.playback?.title.orEmpty(),
    playing = state.playing,
)
