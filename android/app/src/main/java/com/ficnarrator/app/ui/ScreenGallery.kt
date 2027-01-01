package com.ficnarrator.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp

@Composable
fun StatusBannerPreview(status: String, vpnBanner: Boolean, onScrollProbe: () -> Unit = {}) {
    Column(Modifier.fillMaxSize().background(Ink)) {
    Column(
        Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp).testTag("scroll-root"),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Card(Modifier.fillMaxWidth().testTag("status-banner")) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("PC status", style = MaterialTheme.typography.labelLarge)
                Text(status)
                if (vpnBanner) {
                    Text("A VPN is on, and the PC did not answer.", modifier = Modifier.testTag("vpn-banner"))
                }
            }
        }
        repeat(12) { index ->
            Card(Modifier.fillMaxWidth().testTag("row-$index")) {
                Text("Chapter ${index + 1}", Modifier.padding(16.dp))
            }
        }
        Button(onClick = onScrollProbe, modifier = Modifier.testTag("still-tappable")) { Text("Narrate") }
    }
    }
}

@Composable
fun PairingPreview() {
    ScreenColumn {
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

@Composable
fun AddPreview() {
    ScreenColumn {
        Text("Add a fic", style = MaterialTheme.typography.headlineSmall)
        Text("Paste a work, chapter, series, or collection link.")
        OutlinedTextField("https://archiveofourown.org/series/4031788", {}, label = { Text("Fanfiction link") }, modifier = Modifier.fillMaxWidth())
        Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Fetch fic") }
        Text("AO3 login for restricted works", style = MaterialTheme.typography.titleMedium)
        OutlinedTextField("", {}, label = { Text("AO3 username") }, modifier = Modifier.fillMaxWidth())
        OutlinedButton(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Import saved file") }
    }
}

@Composable
fun LibraryPreview() {
    ScreenColumn {
        Text("Library", style = MaterialTheme.typography.headlineSmall)
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp)) {
                Text("These Little Moments", style = MaterialTheme.typography.titleMedium)
                Text("Lark_1987 · 40 chapters · 12 works")
            }
        }
    }
}

@Composable
fun FicPreview() {
    ScreenColumn {
        Text("These Little Moments", style = MaterialTheme.typography.headlineSmall)
        Text("Lark_1987")
        Text("12 works · 40 chapters")
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = {}) { Text("Narrate all") }
            OutlinedButton(onClick = {}) { Text("Remove") }
        }
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("The Sweetest Sound", style = MaterialTheme.typography.titleMedium)
                Text("Ready")
                Row {
                    Text("Play", Modifier.padding(end = 16.dp))
                    Text("Download")
                }
            }
        }
    }
}

@Composable
fun PlayerPreview() {
    ScreenColumn {
        Text("These Little Moments", style = MaterialTheme.typography.headlineSmall)
        Text("The Sweetest Sound")
        LinearProgressIndicator(progress = { 0.4f }, modifier = Modifier.fillMaxWidth())
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("1:12")
            Text("3:04")
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(selected = false, onClick = {}, label = { Text("15m") })
            FilterChip(selected = true, onClick = {}, label = { Text("End of chapter") })
        }
        Text("The lamp was lit, and the kettle began to sing.")
        Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Pause") }
    }
}

@Composable
fun VoicesPreview() {
    ScreenColumn {
        Text("Voices", style = MaterialTheme.typography.headlineSmall)
        Text("Record or upload 10 to 30 seconds of clear speech.")
        OutlinedTextField("Reader", {}, label = { Text("Voice name") }, modifier = Modifier.fillMaxWidth())
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = {}) { Text("Choose file") }
            OutlinedButton(onClick = {}) { Text("Record") }
        }
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp)) {
                Text("Reader", style = MaterialTheme.typography.titleMedium)
                Text("12s reference")
            }
        }
    }
}

@Composable
fun ApprovalPreview() {
    ScreenColumn {
        Text("Does this sound good?", style = MaterialTheme.typography.titleLarge)
        Text("These Little Moments")
        Text("12 works · 40 chapters")
        Text("The lamp was lit, and the kettle began to sing.")
        Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Play preview") }
        Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Approve") }
        OutlinedButton(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Try again") }
    }
}

@Composable
private fun ScreenColumn(title: String = "", content: @Composable () -> Unit) {
    Column(Modifier.fillMaxSize().background(Ink)) {
        Text(title.ifBlank { "Fic Narrator" }, style = MaterialTheme.typography.titleLarge, modifier = Modifier.padding(16.dp))
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) { content() }
        Row(Modifier.fillMaxWidth().padding(12.dp), horizontalArrangement = Arrangement.SpaceEvenly) {
            Text("Library")
            Text("Add")
            Text("Voices")
            Text("Status")
        }
    }
}
