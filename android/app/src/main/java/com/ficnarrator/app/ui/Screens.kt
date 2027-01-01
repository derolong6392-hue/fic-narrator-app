package com.ficnarrator.app.ui

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.provider.Settings
import android.media.MediaPlayer
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.LibraryBooks
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.LinkOff
import androidx.compose.material.icons.filled.MonitorHeart
import androidx.compose.material.icons.filled.MenuBook
import androidx.compose.material.icons.filled.SystemUpdate
import androidx.compose.material.icons.filled.Bedtime
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.AssistChip
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.RecordVoiceOver
import androidx.compose.material.icons.filled.SkipNext
import androidx.compose.material.icons.filled.SkipPrevious
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.ficnarrator.app.AppViewModel
import com.ficnarrator.app.data.LanHttp
import kotlinx.coroutines.delay
import java.io.File

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FicNarratorRoot(viewModel: AppViewModel, sharedLink: String?, sharedFile: File? = null, sharedMime: String = "application/octet-stream") {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val nav = rememberNavController()

    LaunchedEffect(sharedLink, state.paired) {
        if (!sharedLink.isNullOrBlank()) {
            viewModel.setLinkDraft(sharedLink)
            nav.navigate("add") { launchSingleTop = true }
        }
    }
    LaunchedEffect(sharedFile, state.paired) {
        if (sharedFile != null && state.paired) {
            viewModel.importFicFile(sharedFile, sharedMime)
            nav.navigate("add") { launchSingleTop = true }
        }
    }

    val snackbar = remember { SnackbarHostState() }
    LaunchedEffect(state.message) {
        val message = state.message ?: return@LaunchedEffect
        snackbar.showSnackbar(message)
        viewModel.consumeMessage()
    }

    LaunchedEffect(state.paired, state.consentSeen) {
        if (state.consentSeen && !state.paired) viewModel.discover()
    }

    val context = LocalContext.current
    val route = nav.currentBackStackEntryAsState().value?.destination?.route.orEmpty()
    Scaffold(
        snackbarHost = { SnackbarHost(snackbar) },
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        when {
                            route.startsWith("library") || route.startsWith("fic") -> "Library"
                            route == "voices" -> "Voices"
                            route == "status" -> "Status"
                            route.startsWith("player") -> "Now playing"
                            else -> "Add"
                        },
                    )
                },
                actions = {
                    IconButton(onClick = { viewModel.checkForUpdate(installIfAvailable = true) }) {
                        Icon(Icons.Default.SystemUpdate, contentDescription = "Check for updates")
                    }
                    IconButton(onClick = { if (state.paired) viewModel.unpair() else viewModel.openPairing() }) {
                        Icon(if (state.paired) Icons.Default.LinkOff else Icons.Default.Link, contentDescription = "Connection")
                    }
                },
            )
        },
        bottomBar = {
            Column {
                if (state.currentFic != null && state.playback != null && !route.startsWith("player")) {
                    MiniPlayer(
                        title = state.currentFic?.title ?: "Now playing",
                        subtitle = state.chapter?.title ?: state.playback?.title.orEmpty(),
                        playing = state.playing,
                        onToggle = viewModel::togglePlay,
                        onOpen = {
                            val ficId = state.currentFic?.id ?: return@MiniPlayer
                            val chapter = state.chapter?.index ?: 0
                            nav.navigate("player/$ficId/$chapter")
                        },
                    )
                }
                if (!route.startsWith("player") && route != "scan") {
                    NavigationBar {
                        NavigationBarItem(
                            selected = route.startsWith("library") || route.startsWith("fic"),
                            onClick = { nav.navigate("library") { launchSingleTop = true } },
                            icon = { Icon(Icons.Default.LibraryBooks, contentDescription = null) },
                            label = { Text("Library") },
                        )
                        NavigationBarItem(
                            selected = route == "add" || route == "home",
                            onClick = { nav.navigate("add") { launchSingleTop = true } },
                            icon = { Icon(Icons.Default.Link, contentDescription = null) },
                            label = { Text("Add") },
                        )
                        NavigationBarItem(
                            selected = route == "voices",
                            onClick = { nav.navigate("voices") { launchSingleTop = true } },
                            icon = { Icon(Icons.Default.RecordVoiceOver, contentDescription = null) },
                            label = { Text("Voices") },
                        )
                        NavigationBarItem(
                            selected = route == "status",
                            onClick = { nav.navigate("status") { launchSingleTop = true } },
                            icon = { Icon(Icons.Default.MonitorHeart, contentDescription = null) },
                            label = { Text("Status") },
                        )
                    }
                }
            }
        },
    ) { padding ->
        Column(Modifier.padding(padding)) {
            if (!state.consentSeen) {
                Card(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp)) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Voice permission", style = MaterialTheme.typography.titleMedium)
                        Text("Only clone a voice when you have that person's permission. This app is for personal listening.")
                        Button(onClick = viewModel::acceptConsent) { Text("I understand") }
                    }
                }
            }
            if (!state.paired) {
                Card(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp)) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("Connect to your PC", style = MaterialTheme.typography.titleMedium)
                        Text("Pair once. The phone reconnects on its own after that.")
                        if (state.firewallHelp.isNotBlank()) {
                            Text(state.firewallHelp, style = MaterialTheme.typography.bodySmall)
                        }
                        Button(onClick = viewModel::openPairing, modifier = Modifier.fillMaxWidth()) {
                            Text("Connect to PC")
                        }
                    }
                }
            } else if (state.vpnSettings) {
                Card(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp)) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(LanHttp.VPN_GUIDANCE, style = MaterialTheme.typography.bodyMedium)
                        TextButton(onClick = { openVpnSettings(context) }) { Text("Open VPN settings") }
                    }
                }
            }
        NavHost(nav, startDestination = "library", modifier = Modifier.weight(1f)) {
            composable("add") { AddScreen(viewModel) }
            composable("library") {
                LibraryScreen(viewModel) { id -> nav.navigate("fic/$id") }
            }
            composable("fic/{id}", arguments = listOf(navArgument("id") { type = NavType.StringType })) { entry ->
                val id = entry.arguments?.getString("id").orEmpty()
                FicScreen(viewModel, id) { chapter -> nav.navigate("player/$id/$chapter") }
            }
            composable("voices") { VoicesScreen(viewModel) }
            composable("status") { StatusScreen(viewModel) }
            composable(
                "player/{id}/{chapter}",
                arguments = listOf(
                    navArgument("id") { type = NavType.StringType },
                    navArgument("chapter") { type = NavType.IntType },
                ),
            ) { entry ->
                val id = entry.arguments?.getString("id").orEmpty()
                val chapter = entry.arguments?.getInt("chapter") ?: 0
                PlayerScreen(viewModel, id, chapter)
            }
        }
        }
    }

    if (state.showPairing) {
        PairScreen(viewModel)
    }
}

@Composable
fun PairScreen(viewModel: AppViewModel) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    var url by remember { mutableStateOf("http://") }
    var token by remember { mutableStateOf("") }
    var scanning by remember { mutableStateOf(false) }
    val context = LocalContext.current
    val cameraPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        scanning = granted
    }

    if (scanning) {
        var handled by remember { mutableStateOf(false) }
        QrScanScreen { code ->
            if (handled) return@QrScanScreen
            val parsed = parsePairing(code) ?: return@QrScanScreen
            handled = true
            scanning = false
            viewModel.pair(parsed.url, parsed.token, extraUrls = parsed.urls, channel = parsed.channel)
        }
        return
    }

    LaunchedEffect(Unit) { viewModel.discover() }
    LaunchedEffect(state.serverUrl) {
        if (state.serverUrl.isNotBlank() && (url == "http://" || url.isBlank())) {
            url = state.serverUrl
        }
    }

    Column(
        Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).padding(20.dp).verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Pair with your PC", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.SemiBold)
        Text("Open Fic Narrator on the PC, tap the PC below, then tap Allow. Pair once. After that the phone reconnects on its own.")
        Button(
            onClick = viewModel::discover,
            enabled = !state.busy,
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (state.busy) "Looking…" else "Find PC") }
        if (state.busy && state.connectionReport.isNotBlank()) {
            Text(state.connectionReport, style = MaterialTheme.typography.bodySmall)
        }
        state.discovered.forEach { pc ->
            Button(
                onClick = { viewModel.claim(pc) },
                enabled = !state.busy,
                modifier = Modifier.fillMaxWidth(),
            ) { Text("Connect to ${pc.name} (${pc.from})") }
            pc.urls.forEach { candidate ->
                Text(candidate, style = MaterialTheme.typography.bodySmall)
            }
        }
        if (state.candidateText.isNotBlank() && state.discovered.isEmpty()) {
            Text(state.candidateText, style = MaterialTheme.typography.bodySmall)
        }
        if (state.firewallHelp.isNotBlank()) {
            Text(state.firewallHelp, style = MaterialTheme.typography.bodySmall)
        }
        if (state.vpnSettings) {
            Button(onClick = { openVpnSettings(context) }, modifier = Modifier.fillMaxWidth()) {
                Text("Open VPN settings")
            }
        }
        if (state.connectionReport.isNotBlank()) {
            Text(state.connectionReport, style = MaterialTheme.typography.bodySmall)
        }
        OutlinedButton(onClick = viewModel::closePairing, modifier = Modifier.fillMaxWidth()) {
            Text("Back to the app")
        }
        OutlinedTextField(url, { url = it }, label = { Text("Server URL") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
        OutlinedTextField(token, { token = it }, label = { Text("Token") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
        Button(
            onClick = { viewModel.pair(url, token) },
            enabled = !state.busy && url.length > 8 && token.isNotBlank(),
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (state.busy) "Connecting…" else "Pair") }
        OutlinedButton(
            onClick = {
                val granted = ContextCompat.checkSelfPermission(context, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED
                if (granted) scanning = true else cameraPermission.launch(Manifest.permission.CAMERA)
            },
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Scan QR code") }
        OutlinedButton(
            onClick = { viewModel.testConnection(url, token) },
            enabled = !state.busy,
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Test connection") }
        OutlinedButton(
            onClick = { viewModel.copyDiagnostics(url, token) },
            enabled = !state.busy,
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Copy diagnostics") }
        state.message?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
        OutlinedButton(
            onClick = { viewModel.checkForUpdate(installIfAvailable = true) },
            enabled = !state.busy,
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (state.updateAvailable) "Update available" else "Update") }
        Text("The phone and PC must be on the same Wi-Fi, or both connected to Tailscale.", style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
fun AddScreen(viewModel: AppViewModel) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val context = LocalContext.current
    var pasteTitle by remember { mutableStateOf("") }
    var pasteAuthor by remember { mutableStateOf("") }
    var pasteText by remember { mutableStateOf("") }
    val importPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        val name = uri.lastPathSegment?.substringAfterLast('/') ?: "import.txt"
        val dest = File(context.cacheDir, name.ifBlank { "import.txt" })
        context.contentResolver.openInputStream(uri)?.use { input ->
            dest.outputStream().use { output -> input.copyTo(output) }
        }
        val mime = context.contentResolver.getType(uri) ?: "application/octet-stream"
        viewModel.importFicFile(dest, mime)
    }
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Add a fic", style = MaterialTheme.typography.headlineSmall)
        Text("Paste a work, chapter, series, or collection link.", style = MaterialTheme.typography.bodyMedium)
        OutlinedTextField(
            value = state.linkDraft,
            onValueChange = viewModel::setLinkDraft,
            label = { Text("Fanfiction link") },
            modifier = Modifier.fillMaxWidth(),
            placeholder = { Text("https://archiveofourown.org/works/… or /series/…") },
        )
        Button(
            onClick = { viewModel.addLink(state.linkDraft) },
            enabled = !state.busy && state.linkDraft.isNotBlank(),
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (state.busy) "Fetching…" else "Fetch fic") }
        Text(
            "If a site blocks the download, paste the chapter text or import an EPUB, HTML, or text file you saved.",
            style = MaterialTheme.typography.bodySmall,
        )
        var ao3User by remember { mutableStateOf("") }
        var ao3Password by remember { mutableStateOf("") }
        Text("AO3 login for restricted works", style = MaterialTheme.typography.titleSmall)
        Text(
            "Optional. The username and password are stored on the PC and used only for AO3.",
            style = MaterialTheme.typography.bodySmall,
        )
        OutlinedTextField(
            value = ao3User,
            onValueChange = { ao3User = it },
            label = { Text("AO3 username") },
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
        )
        OutlinedTextField(
            value = ao3Password,
            onValueChange = { ao3Password = it },
            label = { Text("AO3 password") },
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
            visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(),
        )
        OutlinedButton(
            onClick = { viewModel.saveAo3Login(ao3User, ao3Password) },
            enabled = !state.busy,
            modifier = Modifier.fillMaxWidth(),
        ) { Text(if (ao3User.isBlank() && ao3Password.isBlank()) "Clear AO3 login" else "Save AO3 login") }
        OutlinedTextField(
            value = pasteTitle,
            onValueChange = { pasteTitle = it },
            label = { Text("Title") },
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = pasteAuthor,
            onValueChange = { pasteAuthor = it },
            label = { Text("Author") },
            modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
            value = pasteText,
            onValueChange = { pasteText = it },
            label = { Text("Paste fic text") },
            modifier = Modifier.fillMaxWidth().height(160.dp),
        )
        Button(
            onClick = { viewModel.addPastedText(pasteTitle, pasteText, pasteAuthor) },
            enabled = !state.busy && pasteText.isNotBlank(),
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Save pasted text") }
        OutlinedButton(
            onClick = { importPicker.launch(arrayOf("application/epub+zip", "text/html", "text/plain", "application/xhtml+xml", "*/*")) },
            enabled = !state.busy,
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Import saved file") }
        if (state.voices.isNotEmpty()) {
            Text("Voice", style = MaterialTheme.typography.titleMedium)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                state.voices.take(4).forEach { voice ->
                    FilterChip(
                        selected = voice.id == state.selectedVoiceId,
                        onClick = { viewModel.selectVoice(voice.id) },
                        label = { Text(voice.name) },
                    )
                }
            }
        } else {
            Text("Add a voice on the Voices tab before generating narration.")
        }
    }
}

@Composable
fun LibraryScreen(viewModel: AppViewModel, onOpen: (String) -> Unit) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    LaunchedEffect(Unit) { viewModel.refreshLibrary() }
    LazyColumn(Modifier.fillMaxSize().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (state.fics.isEmpty()) {
            item {
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(24.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Icon(Icons.Default.MenuBook, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
                        Text("No fics yet", style = MaterialTheme.typography.titleMedium)
                        Text("Paste a work or series link on the Add tab.", style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
        }
        items(state.fics, key = { it.id }) { fic ->
            Card(Modifier.fillMaxWidth().clickable { onOpen(fic.id) }) {
                Row(Modifier.padding(16.dp), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                    BoxIcon()
                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(fic.title, style = MaterialTheme.typography.titleMedium)
                        Text(fic.author, style = MaterialTheme.typography.bodyMedium)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            AssistChip(onClick = { onOpen(fic.id) }, label = { Text("${fic.chapterCount} chapters") })
                            if (fic.summary.isNotBlank()) {
                                AssistChip(onClick = { onOpen(fic.id) }, label = { Text(fic.summary) })
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun BoxIcon() {
    androidx.compose.foundation.layout.Box(
        Modifier.size(56.dp).background(MaterialTheme.colorScheme.primary, CircleShape),
        contentAlignment = Alignment.Center,
    ) {
        Icon(Icons.Default.MenuBook, contentDescription = null, tint = MaterialTheme.colorScheme.onPrimary)
    }
}

@Composable
fun StatusScreen(viewModel: AppViewModel) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val context = LocalContext.current
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("PC status", style = MaterialTheme.typography.headlineSmall)
        Card(Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    state.pcStatus.ifBlank { if (state.paired) "Waiting for the PC…" else "Not connected." },
                    style = MaterialTheme.typography.bodyLarge,
                )
                if (state.lastContact.isNotBlank()) {
                    Text("Last contact ${state.lastContact}", style = MaterialTheme.typography.bodySmall)
                }
            }
        }
        if (state.setupRetry) {
            Button(onClick = viewModel::retrySetup, modifier = Modifier.fillMaxWidth()) {
                Icon(Icons.Default.SystemUpdate, contentDescription = null)
                Spacer(Modifier.width(8.dp))
                Text("Repair voice engine")
            }
        }
        OutlinedButton(
            onClick = { viewModel.copyDiagnostics(state.serverUrl, state.token) },
            modifier = Modifier.fillMaxWidth(),
        ) { Text("Copy diagnostics") }
        if (state.vpnSettings) {
            Card(Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(LanHttp.VPN_GUIDANCE, style = MaterialTheme.typography.bodyMedium)
                    TextButton(onClick = { openVpnSettings(context) }) { Text("Open VPN settings") }
                }
            }
        }
    }
}

@Composable
fun MiniPlayer(title: String, subtitle: String, playing: Boolean, onToggle: () -> Unit, onOpen: () -> Unit) {
    Card(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp).clickable(onClick = onOpen)) {
        Row(
            Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Column(Modifier.weight(1f)) {
                Text(title, style = MaterialTheme.typography.titleMedium, maxLines = 1)
                Text(subtitle, style = MaterialTheme.typography.bodySmall, maxLines = 1)
            }
            FilledIconButton(onClick = onToggle) {
                Icon(if (playing) Icons.Default.Pause else Icons.Default.PlayArrow, contentDescription = "Play or pause")
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FicScreen(viewModel: AppViewModel, ficId: String, onPlay: (Int) -> Unit) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    LaunchedEffect(ficId, state.selectedVoiceId) {
        while (true) {
            viewModel.openFic(ficId)
            delay(2000)
        }
    }
    val fic = state.currentFic
    if (fic == null || fic.id != ficId) {
        Text("Loading…", Modifier.padding(20.dp))
        return
    }
    if (state.approvalVisible) {
        var player by remember { mutableStateOf<MediaPlayer?>(null) }
        ModalBottomSheet(
            onDismissRequest = {
                player?.release()
                viewModel.dismissApproval()
            },
            sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        ) {
            Column(
                Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(24.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Text("Does this sound good?", style = MaterialTheme.typography.titleLarge)
                val current = state.currentFic
                if (current != null) {
                    Text(current.title, style = MaterialTheme.typography.titleMedium)
                    if (current.summary.isNotBlank()) {
                        Text("${current.summary} · ${current.chapterCount} chapters")
                    }
                }
                Text(state.approvalText)
                Button(onClick = {
                    player?.release()
                    player = MediaPlayer().apply {
                        setDataSource(state.approvalUrl)
                        setOnPreparedListener { start() }
                        prepareAsync()
                    }
                }) { Text("Play preview") }
                Button(onClick = {
                    player?.release()
                    viewModel.approvePreview()
                }, modifier = Modifier.fillMaxWidth()) { Text("Approve") }
                OutlinedButton(onClick = {
                    player?.release()
                    viewModel.rerollPreview()
                }, modifier = Modifier.fillMaxWidth()) { Text("Try again") }
                TextButton(onClick = {
                    player?.release()
                    viewModel.dismissApproval()
                }) { Text("Change voice") }
            }
        }
    }
    Column(Modifier.fillMaxSize().padding(16.dp)) {
        Text(fic.title, style = MaterialTheme.typography.headlineSmall)
        Text(fic.author, style = MaterialTheme.typography.bodyMedium)
        Text("Chapters", style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(top = 8.dp))
        if (fic.summary.isNotBlank()) {
            Text(
                "${fic.summary} · ${fic.chapterCount} chapters",
                style = MaterialTheme.typography.bodySmall,
            )
        }
        if (state.approvalBusy) {
            Text(state.message ?: "Rendering the opening preview…", style = MaterialTheme.typography.bodySmall)
            LinearProgressIndicator(modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp))
        }
        Spacer(Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { viewModel.generate(ficId, null) }, enabled = !state.approvalBusy) { Text("Narrate all") }
            OutlinedButton(onClick = { viewModel.deleteFic(ficId) }) { Text("Remove") }
        }
        Spacer(Modifier.height(8.dp))
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            items(fic.chapters, key = { it.index }) { chapter ->
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(12.dp)) {
                        Text(chapter.title.ifBlank { "Chapter ${chapter.index + 1}" }, fontWeight = FontWeight.Medium)
                        val progress = if (chapter.chunksTotal > 0) chapter.chunksReady.toFloat() / chapter.chunksTotal else 0f
                        Text(
                            when (chapter.audioStatus) {
                                "ready" -> "Ready"
                                "generating", "pending" -> "Generating ${chapter.chunksReady}/${chapter.chunksTotal}"
                                else -> "Not narrated"
                            },
                            style = MaterialTheme.typography.bodySmall,
                        )
                        if (chapter.chunksTotal > 0 && chapter.audioStatus != "ready") {
                            LinearProgressIndicator(progress = { progress }, modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
                        }
                        Row {
                            TextButton(onClick = { viewModel.generate(ficId, chapter.index) }, enabled = !state.approvalBusy) { Text("Narrate") }
                            TextButton(onClick = {
                                viewModel.startChapter(ficId, chapter.index, resume = true)
                                onPlay(chapter.index)
                            }) { Text("Play") }
                            TextButton(onClick = { viewModel.downloadChapter(ficId, chapter.index) }) { Text("Download") }
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun VoicesScreen(viewModel: AppViewModel) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val context = LocalContext.current
    var name by remember { mutableStateOf("") }
    var previewPlayer by remember { mutableStateOf<MediaPlayer?>(null) }
    LaunchedEffect(Unit) { viewModel.refreshVoices() }

    val pickAudio = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri: Uri? ->
        if (uri == null || name.isBlank()) return@rememberLauncherForActivityResult
        val dest = File(context.cacheDir, "voice-upload")
        context.contentResolver.openInputStream(uri)?.use { input -> dest.outputStream().use { input.copyTo(it) } }
        val mime = context.contentResolver.getType(uri) ?: "audio/*"
        viewModel.uploadVoice(name.trim(), dest, mime)
    }
    val recordPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }
    var recorder by remember { mutableStateOf<android.media.MediaRecorder?>(null) }
    var recording by remember { mutableStateOf(false) }
    val recordFile = remember { File(context.cacheDir, "voice-record.m4a") }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Text("Voices", style = MaterialTheme.typography.headlineSmall)
        Text("Record or upload 10 to 30 seconds of clear speech. Only clone a voice you have permission to use.")
        OutlinedTextField(name, { name = it }, label = { Text("Voice name") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = { pickAudio.launch("audio/*") }, enabled = name.isNotBlank()) { Text("Choose file") }
            OutlinedButton(onClick = {
                val granted = ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
                if (!granted) {
                    recordPermission.launch(Manifest.permission.RECORD_AUDIO)
                    return@OutlinedButton
                }
                if (!recording) {
                    val mediaRecorder = if (android.os.Build.VERSION.SDK_INT >= 31) {
                        android.media.MediaRecorder(context)
                    } else {
                        @Suppress("DEPRECATION")
                        android.media.MediaRecorder()
                    }
                    mediaRecorder.setAudioSource(android.media.MediaRecorder.AudioSource.MIC)
                    mediaRecorder.setOutputFormat(android.media.MediaRecorder.OutputFormat.MPEG_4)
                    mediaRecorder.setAudioEncoder(android.media.MediaRecorder.AudioEncoder.AAC)
                    mediaRecorder.setAudioSamplingRate(44100)
                    mediaRecorder.setOutputFile(recordFile.absolutePath)
                    mediaRecorder.prepare()
                    mediaRecorder.start()
                    recorder = mediaRecorder
                    recording = true
                } else {
                    recorder?.apply {
                        stop()
                        release()
                    }
                    recorder = null
                    recording = false
                    if (name.isNotBlank()) viewModel.uploadVoice(name.trim(), recordFile, "audio/mp4")
                }
            }) { Text(if (recording) "Stop and save" else "Record") }
        }
        state.voices.forEach { voice ->
                Card(Modifier.fillMaxWidth().clickable { viewModel.selectVoice(voice.id) }) {
                    Column(Modifier.padding(12.dp)) {
                        Text(voice.name, fontWeight = FontWeight.Medium)
                        Text("${voice.durationMs / 1000}s reference", style = MaterialTheme.typography.bodySmall)
                        Row {
                            TextButton(onClick = {
                                viewModel.previewVoice(voice.id) { url ->
                                    previewPlayer?.release()
                                    previewPlayer = MediaPlayer().apply {
                                        setDataSource(url)
                                        setOnPreparedListener { start() }
                                        prepareAsync()
                                    }
                                }
                            }) { Text("Preview") }
                            TextButton(onClick = { viewModel.deleteVoice(voice.id) }) { Text("Delete") }
                            if (voice.id == state.selectedVoiceId) Text("Selected", modifier = Modifier.padding(12.dp))
                        }
                    }
                }
        }
    }
}

@Composable
fun PlayerScreen(viewModel: AppViewModel, ficId: String, chapterIndex: Int) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val listState = rememberLazyListState()
    LaunchedEffect(ficId, chapterIndex) {
        viewModel.openFic(ficId)
        viewModel.startChapter(ficId, chapterIndex, resume = true)
    }
    val highlight = viewModel.highlightedParagraph()
    LaunchedEffect(highlight) {
        if (highlight >= 0) listState.animateScrollToItem(highlight)
    }
    val paragraphs = state.chapter?.paragraphs ?: state.playback?.paragraphs.orEmpty()
    val playback = state.playback

    Column(Modifier.fillMaxSize()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(state.currentFic?.title ?: "Playing", style = MaterialTheme.typography.headlineSmall)
            Text(state.chapter?.title ?: playback?.title.orEmpty(), style = MaterialTheme.typography.titleMedium)
            if (playback != null && playback.chunksTotal > 0) {
                LinearProgressIndicator(
                    progress = { playback.chunksReady.toFloat() / playback.chunksTotal },
                    modifier = Modifier.fillMaxWidth(),
                )
                Text("Parts ready ${playback.chunksReady}/${playback.chunksTotal}", style = MaterialTheme.typography.bodySmall)
            }
            val duration = state.durationMs.coerceAtLeast(1)
            Slider(
                value = state.positionMs.toFloat().coerceIn(0f, duration.toFloat()),
                onValueChange = { viewModel.seekTo(it.toLong()) },
                valueRange = 0f..duration.toFloat(),
            )
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(formatTime(state.positionMs), style = MaterialTheme.typography.bodySmall)
                Text(formatTime(state.durationMs), style = MaterialTheme.typography.bodySmall)
            }
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceEvenly,
                modifier = Modifier.fillMaxWidth(),
            ) {
                IconButton(onClick = { viewModel.skipChapter(-1) }) { Icon(Icons.Default.SkipPrevious, contentDescription = "Previous chapter") }
                IconButton(onClick = { viewModel.seekBy(-15_000) }) { Text("-15") }
                FilledIconButton(onClick = viewModel::togglePlay, modifier = Modifier.size(72.dp)) {
                    Icon(if (state.playing) Icons.Default.Pause else Icons.Default.PlayArrow, contentDescription = "Play or pause")
                }
                IconButton(onClick = { viewModel.seekBy(15_000) }) { Text("+15") }
                IconButton(onClick = { viewModel.skipChapter(1) }) { Icon(Icons.Default.SkipNext, contentDescription = "Next chapter") }
            }
            Text("Speed ${"%.2f".format(state.speed)}×")
            Slider(value = state.speed, onValueChange = viewModel::setSpeed, valueRange = 0.75f..2.0f)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Default.Bedtime, contentDescription = "Sleep timer")
                listOf(0, 15, 30, 45).forEach { minutes ->
                    FilterChip(
                        selected = state.sleepMinutesLeft == minutes && minutes != 0,
                        onClick = { viewModel.startSleepTimer(minutes) },
                        label = { Text(if (minutes == 0) "Off" else "${minutes}m") },
                    )
                }
                FilterChip(
                    selected = state.sleepUntilChapterEnd,
                    onClick = { viewModel.startSleepUntilChapterEnd() },
                    label = { Text("Chapter") },
                )
            }
            state.sleepMinutesLeft?.let { Text("Sleep timer: $it min") }
            if (state.sleepUntilChapterEnd) Text("Sleep timer: end of chapter")
        }
        LazyColumn(state = listState, modifier = Modifier.weight(1f).padding(horizontal = 16.dp)) {
            itemsIndexed(paragraphs) { index, paragraph ->
                val active = index == highlight
                Text(
                    paragraph,
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(if (active) MaterialTheme.colorScheme.surfaceVariant else MaterialTheme.colorScheme.background)
                        .padding(vertical = 8.dp),
                    color = if (active) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onBackground,
                )
            }
            item { Spacer(Modifier.height(24.dp).width(1.dp)) }
        }
    }
}

private fun formatTime(ms: Long): String {
    val total = (ms / 1000).coerceAtLeast(0)
    return "%d:%02d".format(total / 60, total % 60)
}

fun openVpnSettings(context: Context) {
    val intent = Intent(Settings.ACTION_VPN_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    context.startActivity(intent)
}

data class PairingScan(val url: String, val token: String, val urls: List<String>, val channel: String = "")

fun parsePairing(raw: String): PairingScan? {
    val uri = Uri.parse(raw.trim())
    if (uri.scheme == "ficnarrator") {
        val url = uri.getQueryParameter("url")
        val token = uri.getQueryParameter("token")
        val urls = uri.getQueryParameter("urls").orEmpty().split(',').map { it.trim() }.filter { it.isNotBlank() }
        val channel = uri.getQueryParameter("channel").orEmpty()
        if (!url.isNullOrBlank() && !token.isNullOrBlank()) return PairingScan(url, token, urls, channel)
    }
    return null
}
