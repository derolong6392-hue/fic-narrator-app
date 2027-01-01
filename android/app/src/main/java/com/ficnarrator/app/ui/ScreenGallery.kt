package com.ficnarrator.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.RecordVoiceOver
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp

@Composable
fun StatusBannerPreview(status: String, vpnBanner: Boolean, onScrollProbe: () -> Unit = {}) {
    AppShell(title = "Status", selected = "status", miniPlayer = false) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp).testTag("scroll-root"),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Card(Modifier.fillMaxWidth().testTag("status-banner")) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("PC status", style = MaterialTheme.typography.labelLarge)
                    Text(status, style = MaterialTheme.typography.bodyLarge)
                    if (vpnBanner) {
                        Text("A VPN is on, and the PC did not answer.", modifier = Modifier.testTag("vpn-banner"))
                    }
                }
            }
            repeat(12) { index ->
                Card(Modifier.fillMaxWidth().testTag("row-$index")) {
                    Text("Chapter ${index + 1}", Modifier.padding(16.dp), style = MaterialTheme.typography.titleMedium)
                }
            }
            Button(onClick = onScrollProbe, modifier = Modifier.testTag("still-tappable")) { Text("Narrate") }
        }
    }
}

@Composable
fun PairingPreview() {
    AppShell(title = "Pair", selected = "add", showNav = false) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text("Pair with your PC", style = MaterialTheme.typography.headlineSmall)
            Text("Open Fic Narrator on the PC, tap the PC below, then tap Allow. Pair once.")
            Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Find PC") }
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Living room PC", style = MaterialTheme.typography.titleMedium)
                    Text("192.168.1.10:8787", style = MaterialTheme.typography.bodySmall)
                    Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Connect") }
                }
            }
            OutlinedTextField("http://", {}, label = { Text("Server URL") }, modifier = Modifier.fillMaxWidth())
            OutlinedTextField("", {}, label = { Text("Token") }, modifier = Modifier.fillMaxWidth())
            Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Pair") }
        }
    }
}

@Composable
fun AddPreview() {
    AppShell(title = "Add", selected = "add") {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text("Add a fic", style = MaterialTheme.typography.headlineSmall)
            Text("Paste a work, chapter, series, or collection link.")
            OutlinedTextField("https://archiveofourown.org/series/4031788", {}, label = { Text("Fanfiction link") }, modifier = Modifier.fillMaxWidth())
            Button(onClick = {}, modifier = Modifier.fillMaxWidth()) {
                Icon(Icons.Default.Link, contentDescription = null)
                Text("  Fetch fic")
            }
            Text("AO3 login for restricted works", style = MaterialTheme.typography.titleMedium)
            OutlinedTextField("", {}, label = { Text("AO3 username") }, modifier = Modifier.fillMaxWidth())
            OutlinedButton(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Import saved file") }
        }
    }
}

@Composable
fun LibraryPreview() {
    AppShell(title = "Library", selected = "library", miniPlayer = true) {
        Column(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            FicCoverCard("These Little Moments", "Lark_1987", 40, "12 works", onOpen = {})
            FicCoverCard("Harbor Lights", "northwind", 8, "", onOpen = {})
        }
    }
}

@Composable
fun FicPreview() {
    AppShell(title = "Library", selected = "library", miniPlayer = true) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text("These Little Moments", style = MaterialTheme.typography.headlineSmall)
            Text("Lark_1987", style = MaterialTheme.typography.bodyMedium)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                StatusChip("12 works")
                StatusChip("40 chapters")
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = {}) { Text("Narrate all") }
                OutlinedButton(onClick = {}) { Text("Remove") }
            }
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("The Sweetest Sound", style = MaterialTheme.typography.titleMedium)
                    StatusChip("Ready")
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Play")
                        Text("Download")
                    }
                }
            }
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Chapter 2", style = MaterialTheme.typography.titleMedium)
                    StatusChip("Generating 2/6")
                    androidx.compose.material3.LinearProgressIndicator(progress = { 0.33f }, modifier = Modifier.fillMaxWidth())
                }
            }
        }
    }
}

@Composable
fun PlayerPreview() {
    AppShell(title = "Now playing", selected = "library", showNav = false) {
        Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
            PlayerTransport(
                title = "These Little Moments",
                chapter = "The Sweetest Sound",
                positionMs = 72_000,
                durationMs = 184_000,
                playing = true,
                partsReady = "Parts ready 4/6",
                progress = 0.66f,
                onSeek = {},
                onToggle = {},
                onBack = {},
                onForward = {},
                onPreviousChapter = {},
                onNextChapter = {},
            )
            Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                SleepRow(selectedMinutes = 15, untilChapterEnd = false, onMinutes = {}, onChapterEnd = {})
                Text("The lamp was lit, and the kettle began to sing.", style = MaterialTheme.typography.bodyLarge)
            }
        }
    }
}

@Composable
fun VoicesPreview() {
    AppShell(title = "Voices", selected = "voices") {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text("Voices", style = MaterialTheme.typography.headlineSmall)
            Text("Record or upload 10 to 30 seconds of clear speech.")
            OutlinedTextField("Reader", {}, label = { Text("Voice name") }, modifier = Modifier.fillMaxWidth())
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = {}) {
                    Icon(Icons.Default.RecordVoiceOver, contentDescription = null)
                    Text("  Choose file")
                }
                OutlinedButton(onClick = {}) { Text("Record") }
            }
            Card(Modifier.fillMaxWidth()) {
                Row(Modifier.padding(16.dp), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                    CoverMark(Icons.Default.RecordVoiceOver)
                    Column {
                        Text("Reader", style = MaterialTheme.typography.titleMedium)
                        Text("12s reference", style = MaterialTheme.typography.bodySmall)
                        StatusChip("Selected")
                    }
                }
            }
        }
    }
}

@Composable
fun ApprovalPreview() {
    AppShell(title = "Library", selected = "library") {
        Column(
            Modifier.fillMaxSize().padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Text("Does this sound good?", style = MaterialTheme.typography.titleLarge)
            Text("These Little Moments", style = MaterialTheme.typography.titleMedium)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                StatusChip("12 works")
                StatusChip("40 chapters")
            }
            Text("The lamp was lit, and the kettle began to sing.")
            Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Play preview") }
            Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Approve") }
            OutlinedButton(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Try again") }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun AppShell(
    title: String,
    selected: String,
    showNav: Boolean = true,
    miniPlayer: Boolean = false,
    content: @Composable () -> Unit,
) {
    Scaffold(
        containerColor = Ink,
        topBar = { TopAppBar(title = { Text(title) }) },
        bottomBar = {
            Column {
                if (miniPlayer) {
                    MiniPlayerBar("These Little Moments", "The Sweetest Sound", playing = true, onToggle = {}, onOpen = {})
                }
                if (showNav) AppBottomBar(selected = selected, onSelect = {})
            }
        },
    ) { padding ->
        Column(Modifier.fillMaxSize().padding(padding).background(Ink)) { content() }
    }
}
