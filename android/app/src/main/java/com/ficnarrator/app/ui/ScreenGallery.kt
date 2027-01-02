package com.ficnarrator.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.RecordVoiceOver
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.unit.dp

private val ActiveJob = PageStatus(
    paired = true,
    pcStatus = "GPU detected. Voice model is ready.",
    lastContact = "17:42:10",
    jobLabel = "Rendering the opening preview",
    jobProgress = 0.25f,
    miniTitle = "These Little Moments",
    miniSubtitle = "The Sweetest Sound",
    playing = true,
)

@Composable
fun StatusBannerPreview(status: String, vpnBanner: Boolean, onScrollProbe: () -> Unit = {}) {
    AppShell(title = "Add", selected = "add") {
        LazyColumn(
            Modifier.fillMaxSize().padding(horizontal = 16.dp).testTag("scroll-root"),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            contentPadding = PaddingValues(top = 16.dp, bottom = 32.dp),
        ) {
            item {
                PageHeader(
                    status = ActiveJob.copy(
                        pcStatus = status,
                        vpnBanner = vpnBanner,
                        jobProgress = if (vpnBanner) -1f else 0.25f,
                        jobLabel = if (vpnBanner) "" else "Rendering the opening preview",
                        miniTitle = null,
                    ),
                )
            }
            item { Text("Add a fic", style = MaterialTheme.typography.headlineSmall) }
            item {
                OutlinedTextField(
                    "https://archiveofourown.org/series/4031788",
                    {},
                    label = { Text("Fanfiction link") },
                    modifier = Modifier.fillMaxWidth(),
                )
            }
            repeat(12) { index ->
                item {
                    Card(Modifier.fillMaxWidth().testTag("row-$index")) {
                        Text("Chapter ${index + 1}", Modifier.padding(16.dp), style = MaterialTheme.typography.titleMedium)
                    }
                }
            }
            item {
                Button(onClick = onScrollProbe, modifier = Modifier.testTag("still-tappable")) { Text("Narrate") }
            }
        }
    }
}

@Composable
fun PairingPreview() {
    AppShell(title = "Pair", selected = "add", showNav = false) {
        LazyColumn(
            Modifier.fillMaxSize().padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            contentPadding = PaddingValues(top = 16.dp, bottom = 32.dp),
        ) {
            item { Text("Pair with your PC", style = MaterialTheme.typography.headlineSmall) }
            item { Text("Open Fic Narrator on the PC, tap the PC below, then tap Allow. Pair once.") }
            item { Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Find PC") } }
            item {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Living room PC", style = MaterialTheme.typography.titleMedium)
                        Text("192.168.1.10:8787", style = MaterialTheme.typography.bodySmall)
                        Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Connect") }
                    }
                }
            }
            item { OutlinedTextField("http://", {}, label = { Text("Server URL") }, modifier = Modifier.fillMaxWidth()) }
            item { OutlinedTextField("", {}, label = { Text("Token") }, modifier = Modifier.fillMaxWidth()) }
            item { Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Pair") } }
        }
    }
}

@Composable
fun AddPreview(scrolled: Boolean = false) {
    val listState = rememberLazyListState(initialFirstVisibleItemIndex = if (scrolled) 8 else 0)
    AppShell(title = "Add", selected = "add") {
        LazyColumn(
            state = listState,
            modifier = Modifier.fillMaxSize().padding(horizontal = 16.dp).testTag("scroll-root"),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            contentPadding = PaddingValues(top = 16.dp, bottom = 32.dp),
        ) {
            item { PageHeader(ActiveJob) }
            item { Text("Add a fic", style = MaterialTheme.typography.headlineSmall) }
            item { Text("Paste a work, chapter, series, or collection link.") }
            item {
                OutlinedTextField(
                    "https://archiveofourown.org/series/4031788",
                    {},
                    label = { Text("Fanfiction link") },
                    modifier = Modifier.fillMaxWidth(),
                )
            }
            item {
                Button(onClick = {}, modifier = Modifier.fillMaxWidth()) {
                    Icon(Icons.Default.Link, contentDescription = null)
                    Text("  Fetch fic")
                }
            }
            item { Text("AO3 login for restricted works", style = MaterialTheme.typography.titleMedium) }
            item { OutlinedTextField("", {}, label = { Text("AO3 username") }, modifier = Modifier.fillMaxWidth()) }
            item { OutlinedTextField("", {}, label = { Text("AO3 password") }, modifier = Modifier.fillMaxWidth()) }
            item { OutlinedButton(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Import saved file") } }
            item { Text("Voice", style = MaterialTheme.typography.titleMedium) }
            item { Text("Reader") }
            item { Text(" ", modifier = Modifier.testTag("form-end")) }
        }
    }
}

@Composable
fun LibraryPreview() {
    AppShell(title = "Library", selected = "library") {
        LazyColumn(
            Modifier.fillMaxSize().padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            contentPadding = PaddingValues(top = 16.dp, bottom = 32.dp),
        ) {
            item { PageHeader(ActiveJob) }
            item { FicCoverCard("These Little Moments", "Lark_1987", 40, "12 works", onOpen = {}) }
            item { FicCoverCard("Harbor Lights", "northwind", 8, "", onOpen = {}) }
        }
    }
}

@Composable
fun FicPreview() {
    AppShell(title = "Library", selected = "library") {
        LazyColumn(
            Modifier.fillMaxSize().padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            contentPadding = PaddingValues(top = 16.dp, bottom = 32.dp),
        ) {
            item { PageHeader(ActiveJob) }
            item { Text("These Little Moments", style = MaterialTheme.typography.headlineSmall) }
            item { Text("Lark_1987", style = MaterialTheme.typography.bodyMedium) }
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    StatusChip("12 works")
                    StatusChip("40 chapters")
                }
            }
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = {}) { Text("Narrate all") }
                    OutlinedButton(onClick = {}) { Text("Remove") }
                }
            }
            item {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("The Sweetest Sound", style = MaterialTheme.typography.titleMedium)
                        StatusChip("Generating 2/6")
                        LinearProgressIndicator(progress = { 0.33f }, modifier = Modifier.fillMaxWidth())
                    }
                }
            }
        }
    }
}

@Composable
fun PlayerPreview() {
    AppShell(title = "Now playing", selected = "library", showNav = false) {
        LazyColumn(
            Modifier.fillMaxSize().padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
            contentPadding = PaddingValues(top = 8.dp, bottom = 32.dp),
        ) {
            item { PageHeader(ActiveJob.copy(miniTitle = null)) }
            item {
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
            }
            item { SleepRow(selectedMinutes = 15, untilChapterEnd = false, onMinutes = {}, onChapterEnd = {}) }
            item { Text("The lamp was lit, and the kettle began to sing.", style = MaterialTheme.typography.bodyLarge) }
        }
    }
}

@Composable
fun VoicesPreview() {
    AppShell(title = "Voices", selected = "voices") {
        LazyColumn(
            Modifier.fillMaxSize().padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            contentPadding = PaddingValues(top = 16.dp, bottom = 32.dp),
        ) {
            item { PageHeader(ActiveJob) }
            item { Text("Voices", style = MaterialTheme.typography.headlineSmall) }
            item { Text("Record or upload 10 to 30 seconds of clear speech.") }
            item { OutlinedTextField("Reader", {}, label = { Text("Voice name") }, modifier = Modifier.fillMaxWidth()) }
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = {}) {
                        Icon(Icons.Default.RecordVoiceOver, contentDescription = null)
                        Text("  Choose file")
                    }
                    OutlinedButton(onClick = {}) { Text("Record") }
                }
            }
            item {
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
}

@Composable
fun ApprovalPreview() {
    AppShell(title = "Library", selected = "library") {
        LazyColumn(
            Modifier.fillMaxSize().padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            contentPadding = PaddingValues(top = 16.dp, bottom = 32.dp),
        ) {
            item { PageHeader(ActiveJob.copy(jobProgress = -1f, jobLabel = "")) }
            item {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Does this sound good?", style = MaterialTheme.typography.titleLarge)
                        Text("These Little Moments", style = MaterialTheme.typography.titleMedium)
                        Text("The lamp was lit, and the kettle began to sing.")
                        Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Play preview") }
                        Button(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Approve") }
                        OutlinedButton(onClick = {}, modifier = Modifier.fillMaxWidth()) { Text("Try again") }
                    }
                }
            }
        }
    }
}

@Composable
fun StatusPreview() {
    AppShell(title = "Status", selected = "status") {
        LazyColumn(
            Modifier.fillMaxSize().padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
            contentPadding = PaddingValues(top = 16.dp, bottom = 32.dp),
        ) {
            item { PageHeader(ActiveJob) }
            item { Text("The PC is reachable and the opening preview is still rendering.", style = MaterialTheme.typography.bodyMedium) }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun AppShell(
    title: String,
    selected: String,
    showNav: Boolean = true,
    content: @Composable () -> Unit,
) {
    Scaffold(
        containerColor = Ink,
        topBar = {
            TopAppBar(
                title = { Text(title) },
                actions = { IconButton(onClick = {}) { Icon(Icons.Default.MoreVert, contentDescription = "More") } },
            )
        },
        bottomBar = { if (showNav) AppBottomBar(selected = selected, onSelect = {}) },
    ) { padding ->
        Column(Modifier.fillMaxSize().padding(padding)) { content() }
    }
}
