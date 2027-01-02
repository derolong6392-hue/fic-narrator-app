package com.ficnarrator.app

import android.app.Application
import android.content.Intent
import android.net.Uri
import androidx.core.content.ContextCompat
import androidx.media3.common.Player
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.ficnarrator.app.data.ApiClient
import com.ficnarrator.app.data.ApiException
import com.ficnarrator.app.data.ConnectionGuide
import com.ficnarrator.app.data.LanHttp
import com.ficnarrator.app.data.PcEndpoint
import com.ficnarrator.app.data.PcLink
import com.ficnarrator.app.data.Rendezvous
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import com.ficnarrator.app.data.Discovery
import com.ficnarrator.app.data.Updates
import com.ficnarrator.app.data.ChapterBody
import com.ficnarrator.app.data.Fic
import com.ficnarrator.app.data.PlaybackState
import com.ficnarrator.app.data.Voice
import com.ficnarrator.app.playback.GenerationService
import com.ficnarrator.app.playback.PlaybackController
import com.ficnarrator.app.playback.QueueItem
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.io.File

data class UiState(
    val paired: Boolean = false,
    val showPairing: Boolean = false,
    val firewallHelp: String = "",
    val vpnSettings: Boolean = false,
    val serverUrl: String = "",
    val token: String = "",
    val consentSeen: Boolean = false,
    val busy: Boolean = false,
    val message: String? = null,
    val serverLabel: String = "",
    val voices: List<Voice> = emptyList(),
    val fics: List<Fic> = emptyList(),
    val selectedVoiceId: String = "",
    val currentFic: Fic? = null,
    val chapter: ChapterBody? = null,
    val playback: PlaybackState? = null,
    val playing: Boolean = false,
    val positionMs: Long = 0,
    val durationMs: Long = 0,
    val currentChunk: Int = 0,
    val speed: Float = 1f,
    val sleepMinutesLeft: Int? = null,
    val sleepUntilChapterEnd: Boolean = false,
    val linkDraft: String = "",
    val approvalVisible: Boolean = false,
    val approvalBusy: Boolean = false,
    val approvalText: String = "",
    val approvalUrl: String = "",
    val pendingChapterIndex: Int? = null,
    val pendingAllChapters: Boolean = false,
    val discovered: List<com.ficnarrator.app.data.DiscoveredPc> = emptyList(),
    val connectionReport: String = "",
    val candidateText: String = "",
    val updateAvailable: Boolean = false,
    val updateMessage: String = "",
    val pcStatus: String = "",
    val pcStatusError: Boolean = false,
    val setupRetry: Boolean = false,
    val lastContact: String = "",
    val vpnBannerShown: Boolean = false,
    val jobProgress: Float = -1f,
    val jobLabel: String = "",
)

class AppViewModel(application: Application) : AndroidViewModel(application) {
    private val store = (application as FicNarratorApp).store
    private val playbackController = PlaybackController(application)
    private val _state = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = _state

    private var api: ApiClient? = null
    private var pollJob: Job? = null
    private var statusJob: Job? = null
    private var sleepJob: Job? = null
    private var ticker: Job? = null

    init {
        viewModelScope.launch {
            val (url, token) = store.snapshot()
            store.consentSeen.collect { seen -> _state.update { it.copy(consentSeen = seen) } }
        }
        viewModelScope.launch {
            val saved = store.pairing()
            val speed = 1f
            if (saved.token.isNotBlank() && (saved.lanUrl.isNotBlank() || saved.tunnelUrl.isNotBlank() || saved.channel.isNotBlank())) {
                PcLink.channel = saved.channel
                PcLink.tunnelUrl = saved.tunnelUrl
                if (saved.tunnelUrl.isNotBlank()) LanHttp.rememberTunnel(saved.tunnelUrl)
                PcLink.onTunnel = { fresh ->
                    viewModelScope.launch { store.saveTunnel(fresh) }
                }
                pair(saved.lanUrl.ifBlank { saved.tunnelUrl }, saved.token, persist = false, extraUrls = listOf(saved.tunnelUrl))
            }
            checkForUpdate(installIfAvailable = false)
            store.speed.collect { value ->
                _state.update { it.copy(speed = value) }
                playbackController.setSpeed(value)
            }
        }
        viewModelScope.launch {
            store.lastVoiceId.collect { id ->
                if (id.isNotBlank()) _state.update { it.copy(selectedVoiceId = id) }
            }
        }
    }

    fun setLinkDraft(value: String) {
        _state.update { it.copy(linkDraft = value) }
    }

    fun consumeMessage() {
        _state.update { it.copy(message = null) }
    }

    fun acceptConsent() {
        viewModelScope.launch { store.markConsentSeen() }
    }

    fun pair(
        url: String,
        token: String,
        persist: Boolean = true,
        extraUrls: List<String> = emptyList(),
        channel: String = "",
    ) {
        viewModelScope.launch {
            _state.update { it.copy(busy = true, message = null) }
            if (channel.isNotBlank()) PcLink.channel = channel
            val planned = PcEndpoint.plan(url, extraUrls.firstOrNull { it.contains("trycloudflare.com") } ?: PcLink.tunnelUrl)
            val urls = (planned.map { it.baseUrl } + (listOf(url) + extraUrls).map { normalizeServerUrl(it) })
                .filter { it.length > 8 }
                .distinct()
            var lastError = PcEndpoint.OFFLINE
            for (candidate in urls) {
                try {
                    if (candidate.contains("trycloudflare.com")) LanHttp.rememberTunnel(candidate)
                    val client = pcClient(candidate, token.trim())
                    client.health()
                    val health = client.status()
                    api = client
                    val liveTunnel = try { client.live().tunnel.url } catch (_: Exception) { "" }
                    if (liveTunnel.isNotBlank()) {
                        PcLink.tunnelUrl = liveTunnel
                        LanHttp.rememberTunnel(liveTunnel)
                    }
                    if (persist) {
                        store.savePairing(
                            candidate,
                            token,
                            tunnelUrl = liveTunnel.ifBlank { PcLink.tunnelUrl },
                            channel = PcLink.channel.ifBlank { channel },
                        )
                    } else if (liveTunnel.isNotBlank()) {
                        store.saveTunnel(liveTunnel)
                    }
                    _state.update {
                        it.copy(
                            paired = true,
                            showPairing = false,
                            serverUrl = candidate,
                            token = token.trim(),
                            serverLabel = "${health.model} on ${health.device}",
                            busy = false,
                        )
                    }
                    refreshLibrary()
                    refreshVoices()
                    startPcStatusPoll()
                    return@launch
                } catch (error: Exception) {
                    lastError = error.message ?: PcEndpoint.OFFLINE
                }
            }
            if (!persist && token.isNotBlank()) {
                _state.update {
                    it.copy(
                        paired = true,
                        busy = false,
                        pcStatus = PcEndpoint.OFFLINE,
                        pcStatusError = true,
                        message = null,
                    )
                }
                startPcStatusPoll()
                return@launch
            }
            _state.update { it.copy(busy = false, message = lastError, connectionReport = lastError) }
        }
    }

    fun openPairing() {
        _state.update { it.copy(showPairing = true) }
        discover()
    }

    fun closePairing() {
        _state.update { it.copy(showPairing = false) }
    }

    fun discover() {
        viewModelScope.launch {
            _state.update { it.copy(busy = true, connectionReport = "Looking for the PC on this Wi-Fi…") }
            LanHttp.noteProgress("Looking for the PC on this Wi-Fi…")
            val phones = Discovery.networkSummary(getApplication())
            val found = try {
                Discovery.find(getApplication())
            } catch (error: Exception) {
                emptyList()
            }
            val report = if (found.isEmpty()) {
                "$phones No PC answered. Open Fic Narrator on the PC and keep the phone on the same Wi-Fi."
            } else {
                "$phones Found ${found.size} PC. Tap it to pair, then allow the phone on the PC."
            }
            val urls = found.flatMap { it.urls }.map { normalizeServerUrl(it) }.filter { it.length > 8 }.distinct()
            LanHttp.rememberHosts(urls)
            val firstUrl = urls.firstOrNull().orEmpty()
            var firewallHelp = ""
            if (urls.isNotEmpty()) {
                val reachable = urls.any { candidate ->
                    _state.update { it.copy(connectionReport = "Found the PC. Trying $candidate…") }
                    try {
                        pcClient(candidate, "").health()
                        true
                    } catch (_: Exception) {
                        false
                    }
                }
                if (!reachable) {
                    firewallHelp = unreachableHelp(firstUrl)
                    startReachabilityRetry(urls)
                }
            }
            _state.update {
                it.copy(
                    busy = false,
                    discovered = found,
                    connectionReport = report,
                    candidateText = found.flatMap { pc -> pc.urls }.distinct().joinToString("\n"),
                    serverUrl = firstUrl.ifBlank { it.serverUrl },
                    firewallHelp = firewallHelp,
                    vpnSettings = ConnectionGuide.showVpnBanner(
                        connected = false,
                        vpnActive = firewallHelp.contains("VPN app"),
                        alreadyShown = _state.value.vpnBannerShown,
                    ),
                    vpnBannerShown = _state.value.vpnBannerShown || firewallHelp.contains("VPN app"),
                )
            }
        }
    }

    private fun unreachableHelp(url: String): String {
        val detail = LanHttp.lastError.ifBlank { "no HTTP response" }
        val vpn = if (LanHttp.vpnActive(getApplication())) {
            val label = LanHttp.vpnLabel(getApplication())
            "\n${LanHttp.VPN_GUIDANCE}\nVPN: $label"
        } else {
            ""
        }
        return "The phone found the PC, but the app could not open $url.\n$detail$vpn\n" +
            "1. Keep the phone on the same Wi-Fi as the PC.\n" +
            "2. On the PC, leave Fic Narrator open.\n" +
            "3. This screen retries automatically."
    }

    private fun startReachabilityRetry(urls: List<String>) {
        viewModelScope.launch {
            repeat(40) {
                delay(3000)
                if (_state.value.paired) return@launch
                val answered = urls.firstOrNull { candidate ->
                    try {
                        pcClient(candidate, "").health()
                        true
                    } catch (_: Exception) {
                        false
                    }
                }
                if (answered != null) {
                    _state.update {
                        it.copy(
                            firewallHelp = "",
                            vpnSettings = false,
                            connectionReport = "The PC answered at $answered. Tap Connect to pair, then Allow on the PC.",
                        )
                    }
                    return@launch
                }
            }
        }
    }

    fun claim(pc: com.ficnarrator.app.data.DiscoveredPc) {
        viewModelScope.launch {
            val urls = pc.urls.map { normalizeServerUrl(it) }.filter { it.length > 8 }.distinct()
            _state.update {
                it.copy(
                    busy = true,
                    message = null,
                    serverUrl = urls.firstOrNull() ?: it.serverUrl,
                    connectionReport = "Connecting to ${urls.firstOrNull() ?: "the PC"}…",
                )
            }
            var lastError = "The PC did not accept pairing."
            val device = android.os.Build.MODEL ?: "Android phone"
            for (url in urls) {
                try {
                    _state.update { it.copy(connectionReport = "Asking $url to pair this phone…") }
                    val client = pcClient(url, "")
                    val started = client.requestPairing(device)
                    val requestId = started.requestId
                    if (requestId.isBlank()) throw ApiException("The PC did not start pairing.")
                    _state.update { it.copy(connectionReport = "Waiting for Allow on the PC…") }
                    repeat(90) {
                        val status = client.pairingStatus(requestId)
                        if (status.status == "approved" && status.token.isNotBlank()) {
                            pair(status.url.ifBlank { url }, status.token, extraUrls = status.urls, channel = status.channel)
                            return@launch
                        }
                        if (status.status == "denied") {
                            throw ApiException("The PC denied this phone.")
                        }
                        delay(1000)
                    }
                    throw ApiException("The PC did not allow this phone in time. Tap Allow on the PC, then try again.")
                } catch (error: Exception) {
                    lastError = error.message ?: lastError
                    try {
                        val claim = pcClient(url, "").claimPairing()
                        if (claim.token.isNotBlank()) {
                            pair(claim.url.ifBlank { url }, claim.token, extraUrls = claim.urls, channel = claim.channel)
                            return@launch
                        }
                    } catch (_: Exception) {
                    }
                }
            }
            _state.update {
                it.copy(
                    busy = false,
                    message = lastError,
                    connectionReport = lastError,
                    firewallHelp = lastError,
                    vpnSettings = false,
                )
            }
        }
    }

    fun copyDiagnostics(url: String, token: String) {
        viewModelScope.launch {
            _state.update { it.copy(busy = true) }
            val report = buildConnectionReport(url, token)
            val text = buildString {
                appendLine("Fic Narrator Android")
                appendLine("Server URL: ${normalizeServerUrl(url)}")
            appendLine("Token present: ${if (token.isBlank()) "no" else "yes"}")
            appendLine(LanHttp.diagnostics(getApplication()))
            val probeUrl = normalizeServerUrl(url)
            if (probeUrl.startsWith("http") && probeUrl.length > 8) {
                appendLine(pcClient(probeUrl, token.trim()).probeHealth())
            }
            appendLine(report)
            if (token.isNotBlank() && probeUrl.startsWith("http")) {
                try {
                    val live = pcClient(probeUrl, token.trim()).live()
                    appendLine("PC status: ${live.summary}")
                    live.lines.forEach { appendLine("  $it") }
                } catch (error: Exception) {
                    appendLine("PC status failed: ${error.javaClass.simpleName}: ${error.message ?: "no message"}")
                }
            }
            }
            val clipboard = getApplication<Application>().getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
            clipboard.setPrimaryClip(android.content.ClipData.newPlainText("Fic Narrator diagnostics", text))
            _state.update { it.copy(busy = false, connectionReport = text, message = "Diagnostics copied.") }
        }
    }

    private suspend fun cachedAudio(client: ApiClient, path: String, name: String): String {
        val dest = File(getApplication<Application>().cacheDir, name)
        client.downloadTo(path, dest)
        return dest.absolutePath
    }

    private fun pcClient(url: String, token: String): ApiClient =
        ApiClient(url, token, getApplication())

    private fun normalizeServerUrl(value: String): String {
        var url = value.trim().trimEnd('/')
        if (url.isBlank() || url == "http:" || url == "https:") return url
        if (!url.startsWith("http://") && !url.startsWith("https://")) url = "http://$url"
        return PcEndpoint.normalize(url)
    }

    fun testConnection(url: String, token: String) {
        viewModelScope.launch {
            _state.update { it.copy(busy = true) }
            val report = buildConnectionReport(url, token)
            _state.update { it.copy(busy = false, connectionReport = report, message = report) }
        }
    }

    fun checkForUpdate(installIfAvailable: Boolean = false) {
        viewModelScope.launch {
            val current = try {
                getApplication<Application>().packageManager.getPackageInfo(getApplication<Application>().packageName, 0).versionName ?: "1.2.2"
            } catch (_: Exception) {
                "1.2.2"
            }
            val info = Updates.check(current)
            _state.update { it.copy(updateAvailable = info.available, updateMessage = info.message) }
            if (!installIfAvailable) {
                if (!info.available) _state.update { it.copy(message = info.message) }
                return@launch
            }
            if (!info.available) {
                _state.update { it.copy(message = info.message) }
                return@launch
            }
            try {
                _state.update { it.copy(busy = true, updateMessage = "Downloading the update…") }
                val apk = Updates.download(getApplication(), info)
                Updates.install(getApplication(), apk)
                _state.update { it.copy(busy = false, updateMessage = "Android will ask to install the update.") }
            } catch (error: Exception) {
                _state.update { it.copy(busy = false, message = error.message ?: "The update could not be installed.") }
            }
        }
    }

    private suspend fun buildConnectionReport(url: String, token: String): String {
        val lines = mutableListOf(Discovery.networkSummary(getApplication()))
        val found = try { Discovery.find(getApplication()) } catch (_: Exception) { emptyList() }
        if (found.isEmpty()) {
            lines.add("No PC answered the Wi-Fi search. Open Fic Narrator on the PC and open Phone pairing.")
        } else {
            lines.add("PCs found on this Wi-Fi:")
            found.forEach { pc ->
                lines.add("${pc.name} at ${pc.from}")
                pc.urls.forEach { lines.add(it) }
            }
        }
        val targets = (listOf(url) + found.flatMap { it.urls }).map { it.trim().trimEnd('/') }.filter { it.startsWith("http") }.distinct()
        if (targets.isEmpty()) {
            lines.add("Enter the PC address, or tap Find PC.")
            return lines.joinToString("\n")
        }
        for (target in targets) {
            try {
                val client = pcClient(target, token.trim())
                lines.add(client.probeHealth())
                val health = client.health()
                lines.add("$target answered. Fic Narrator ${health.version} is running.")
                if (token.isBlank()) {
                    lines.add("The PC is reachable. Enter the token from Phone pairing, or open Phone pairing on the PC and tap the PC.")
                } else {
                    try {
                        client.status()
                        lines.add("The token was accepted. The phone can use this PC.")
                    } catch (error: Exception) {
                        lines.add("The PC answered, but the token was rejected. Open Phone pairing on the PC and use the token shown there.")
                    }
                }
                return lines.joinToString("\n")
            } catch (error: Exception) {
                lines.add("$target failed: ${error.javaClass.simpleName}: ${error.message ?: "no message"}")
            }
        }
        lines.add("The phone could not reach the PC. Keep both devices on the same Wi-Fi, leave Fic Narrator open on the PC, and on the PC tap Phone pairing, then Test connection.")
        return lines.joinToString("\n")
    }

    private fun explainConnection(url: String, token: String, error: Exception): String {
        val network = Discovery.networkSummary(getApplication())
        val detail = error.message.orEmpty()
        return when {
            detail.contains("token", ignoreCase = true) || detail.contains("401") ->
                "$network The PC answered at $url, but the token did not match. Open Phone pairing on the PC and use that token."
            !Discovery.onWifi(getApplication()) ->
                "$network The phone could not reach $url."
            else ->
                "$network The phone could not reach $url.\n$detail"
        }
    }

    fun unpair() {
        viewModelScope.launch {
            statusJob?.cancel()
            store.clearPairing()
            api = null
            _state.update { UiState(consentSeen = it.consentSeen) }
        }
    }

    fun retrySetup() {
        val client = api ?: return
        viewModelScope.launch {
            try {
                client.retrySetup()
                refreshPcStatus()
            } catch (error: Exception) {
                _state.update { it.copy(pcStatus = error.message ?: "Setup retry failed.", pcStatusError = true) }
            }
        }
    }

    private fun startPcStatusPoll() {
        statusJob?.cancel()
        statusJob = viewModelScope.launch {
            while (true) {
                refreshPcStatus()
                delay(2000)
            }
        }
    }

    private suspend fun refreshPcStatus() {
        var client = api
        if (client == null) {
            val saved = store.pairing()
            if (saved.token.isBlank()) return
            PcLink.channel = saved.channel
            if (saved.tunnelUrl.isNotBlank()) LanHttp.rememberTunnel(saved.tunnelUrl)
            val fresh = withContext(Dispatchers.IO) { Rendezvous.lookup(saved.token, saved.channel) }
            val target = fresh ?: saved.tunnelUrl.ifBlank { saved.lanUrl }
            if (target.isBlank()) {
                _state.update { it.copy(pcStatus = PcEndpoint.OFFLINE, pcStatusError = true) }
                return
            }
            if (!fresh.isNullOrBlank()) store.saveTunnel(fresh)
            client = pcClient(target, saved.token)
            try {
                client.live()
                api = client
                _state.update { it.copy(paired = true, serverUrl = target, token = saved.token) }
            } catch (_: Exception) {
                _state.update { it.copy(pcStatus = PcEndpoint.OFFLINE, pcStatusError = true) }
                return
            }
        }
        try {
            val live = client.live()
            val stamp = java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.US).format(java.util.Date())
            val text = live.summary.ifBlank { live.lines.joinToString(" ") }
            val setupRunning = live.setup.status == "running" || (live.setup.required && live.setup.status != "done")
            _state.update {
                it.copy(
                    pcStatus = text,
                    pcStatusError = live.error.isNotBlank() || live.setup.status == "error" || live.setup.stalled,
                    setupRetry = live.setup.status == "error" || live.setup.stalled,
                    lastContact = stamp,
                    serverLabel = text,
                    vpnSettings = false,
                    vpnBannerShown = false,
                    jobProgress = if (it.approvalBusy) it.jobProgress else if (setupRunning) live.setup.progress.toFloat() else -1f,
                    jobLabel = if (it.approvalBusy) it.jobLabel else if (setupRunning) live.setup.message else "",
                )
            }
        } catch (error: Exception) {
            val showVpn = ConnectionGuide.showVpnBanner(
                connected = false,
                vpnActive = LanHttp.vpnActive(getApplication()),
                alreadyShown = _state.value.vpnBannerShown,
            )
            _state.update {
                it.copy(
                    pcStatus = PcEndpoint.OFFLINE,
                    pcStatusError = true,
                    vpnSettings = showVpn || it.vpnSettings,
                    vpnBannerShown = it.vpnBannerShown || showVpn,
                )
            }
        }
    }

    fun refreshLibrary() {
        val client = api ?: return
        viewModelScope.launch {
            try {
                val fics = client.fics()
                _state.update { it.copy(fics = fics) }
            } catch (error: Exception) {
                _state.update { it.copy(message = error.message) }
            }
        }
    }

    fun refreshVoices() {
        val client = api ?: return
        viewModelScope.launch {
            try {
                val voices = client.voices()
                _state.update { current ->
                    val selected = current.selectedVoiceId.ifBlank { voices.firstOrNull()?.id.orEmpty() }
                    current.copy(voices = voices, selectedVoiceId = selected)
                }
            } catch (error: Exception) {
                _state.update { it.copy(message = error.message) }
            }
        }
    }

    fun selectVoice(id: String) {
        _state.update { it.copy(selectedVoiceId = id) }
        viewModelScope.launch { store.saveVoice(id) }
    }

    fun saveAo3Login(username: String, password: String) {
        val client = api ?: return
        viewModelScope.launch {
            try {
                val saved = client.saveAo3Login(username, password)
                _state.update {
                    it.copy(message = if (saved.configured) "Saved AO3 login for ${saved.username}." else "AO3 login cleared.")
                }
            } catch (error: Exception) {
                _state.update { it.copy(message = error.message ?: "AO3 login was not saved.") }
            }
        }
    }

    fun addLink(url: String) {
        val client = api ?: run {
            openPairing()
            _state.update { it.copy(message = "Connect to the PC first, then fetch the link.") }
            return
        }
        viewModelScope.launch {
            _state.update { it.copy(busy = true, message = null) }
            try {
                val result = client.addFic(url)
                _state.update {
                    it.copy(
                        busy = false,
                        linkDraft = "",
                        message = if (result.alreadySaved) {
                            "Already in the library."
                        } else if (result.fic.summary.isNotBlank()) {
                            "Saved ${result.fic.title}. ${result.fic.summary}."
                        } else {
                            "Saved ${result.fic.title}."
                        },
                    )
                }
                refreshLibrary()
                openFic(result.fic.id)
            } catch (error: Exception) {
                val text = (error as? ApiException)?.message ?: error.message ?: "Could not fetch that link."
                _state.update { it.copy(busy = false, message = text) }
            }
        }
    }

    fun addPastedText(title: String, text: String, author: String) {
        val client = api ?: return
        viewModelScope.launch {
            _state.update { it.copy(busy = true, message = null) }
            try {
                val result = client.addText(title.ifBlank { "Pasted fic" }, text, author.ifBlank { "Unknown" })
                _state.update { it.copy(busy = false, message = "Saved ${result.fic.title}.") }
                refreshLibrary()
                openFic(result.fic.id)
            } catch (error: Exception) {
                val message = (error as? ApiException)?.message ?: error.message ?: "Could not save that text."
                _state.update { it.copy(busy = false, message = message) }
            }
        }
    }

    fun importFicFile(file: File, mime: String) {
        val client = api ?: return
        viewModelScope.launch {
            _state.update { it.copy(busy = true, message = null) }
            try {
                val result = client.importFile(file, mime)
                _state.update { it.copy(busy = false, message = "Imported ${result.fic.title}.") }
                refreshLibrary()
                openFic(result.fic.id)
            } catch (error: Exception) {
                val message = (error as? ApiException)?.message ?: error.message ?: "Could not import that file."
                _state.update { it.copy(busy = false, message = message) }
            }
        }
    }

    fun openFic(id: String) {
        val client = api ?: return
        viewModelScope.launch {
            try {
                val fic = client.fic(id, _state.value.selectedVoiceId.ifBlank { null })
                _state.update { it.copy(currentFic = fic) }
            } catch (error: Exception) {
                _state.update { it.copy(message = error.message) }
            }
        }
    }

    fun deleteFic(id: String) {
        val client = api ?: return
        viewModelScope.launch {
            try {
                client.deleteFic(id)
                refreshLibrary()
            } catch (error: Exception) {
                _state.update { it.copy(message = error.message) }
            }
        }
    }

    fun uploadVoice(name: String, file: File, mime: String) {
        val client = api ?: return
        viewModelScope.launch {
            _state.update { it.copy(busy = true) }
            try {
                val voice = client.uploadVoice(name, file, mime)
                selectVoice(voice.id)
                refreshVoices()
                _state.update { it.copy(busy = false, message = "Saved voice ${voice.name}.") }
            } catch (error: Exception) {
                _state.update { it.copy(busy = false, message = error.message) }
            }
        }
    }

    fun deleteVoice(id: String) {
        val client = api ?: return
        viewModelScope.launch {
            try {
                client.deleteVoice(id)
                refreshVoices()
            } catch (error: Exception) {
                _state.update { it.copy(message = error.message) }
            }
        }
    }

    fun previewVoice(id: String, onReady: (String) -> Unit) {
        val client = api ?: return
        viewModelScope.launch {
            try {
                var preview = client.preview(id)
                val jobId = preview.job?.id
                if (!preview.ready && jobId != null) {
                    _state.update { it.copy(message = "Making a preview…") }
                    repeat(120) {
                        delay(1000)
                        val job = client.job(jobId)
                        if (job.status == "done") {
                            preview = preview.copy(ready = true)
                            return@repeat
                        }
                        if (job.status == "error") throw ApiException(job.error.ifBlank { "Preview failed." })
                    }
                }
                onReady(cachedAudio(client, "/api/voices/$id/preview/audio", "voice-$id.m4a"))
                _state.update { it.copy(message = null) }
            } catch (error: Exception) {
                _state.update { it.copy(message = error.message) }
            }
        }
    }

    fun generate(ficId: String, chapterIndex: Int?) {
        val client = api ?: return
        val voiceId = _state.value.selectedVoiceId
        if (voiceId.isBlank()) {
            _state.update { it.copy(message = "Add a voice first.") }
            return
        }
        viewModelScope.launch {
            _state.update {
                it.copy(
                    approvalBusy = true,
                    pendingChapterIndex = chapterIndex,
                    pendingAllChapters = chapterIndex == null,
                    message = "Rendering the opening of this fic…",
                )
            }
            try {
                val current = client.approval(ficId, voiceId)
                if (current.approved) {
                    startApprovedGeneration(client, ficId, voiceId, chapterIndex)
                    return@launch
                }
                showApprovalWhenReady(client, ficId, voiceId, reroll = false)
            } catch (error: Exception) {
                _state.update { it.copy(approvalBusy = false, message = error.message) }
            }
        }
    }

    fun approvePreview() {
        val client = api ?: return
        val ficId = _state.value.currentFic?.id ?: return
        val voiceId = _state.value.selectedVoiceId
        val chapterIndex = if (_state.value.pendingAllChapters) null else _state.value.pendingChapterIndex
        viewModelScope.launch {
            try {
                val job = client.approve(ficId, voiceId, chapterIndex)
                _state.update { it.copy(approvalVisible = false, approvalUrl = "", message = "Approved. Generating the full narration.") }
                watchGeneration(job.id, _state.value.currentFic?.title ?: "Fic")
                openFic(ficId)
            } catch (error: Exception) {
                _state.update { it.copy(message = error.message) }
            }
        }
    }

    fun rerollPreview() {
        val client = api ?: return
        val ficId = _state.value.currentFic?.id ?: return
        val voiceId = _state.value.selectedVoiceId
        viewModelScope.launch {
            _state.update { it.copy(approvalVisible = false, approvalBusy = true, message = "Trying another take…") }
            try {
                showApprovalWhenReady(client, ficId, voiceId, reroll = true)
            } catch (error: Exception) {
                _state.update { it.copy(approvalBusy = false, message = error.message) }
            }
        }
    }

    fun dismissApproval() {
        _state.update { it.copy(approvalVisible = false, approvalBusy = false, approvalUrl = "") }
    }

    private suspend fun showApprovalWhenReady(client: ApiClient, ficId: String, voiceId: String, reroll: Boolean) {
        var approval = client.startApproval(ficId, voiceId, reroll)
        val jobId = approval.job?.id
        if (!approval.ready && jobId != null) {
            repeat(900) {
                delay(1000)
                val job = client.job(jobId)
                val label = job.message.ifBlank { "Rendering the opening preview…" }
                _state.update {
                    it.copy(
                        message = null,
                        jobProgress = job.progress.toFloat().coerceIn(0f, 1f),
                        jobLabel = label,
                    )
                }
                if (job.status == "done") return@repeat
                if (job.status == "error") throw ApiException(job.error.ifBlank { "Preview failed." })
            }
            approval = client.approval(ficId, voiceId)
        }
        if (!approval.ready || approval.audioUrl.isNullOrBlank()) {
            throw ApiException("The opening preview is not ready yet.")
        }
        _state.update {
            it.copy(
                approvalBusy = false,
                approvalVisible = true,
                approvalText = approval.text,
                approvalUrl = cachedAudio(client, approval.audioUrl, "approval.m4a"),
                jobProgress = -1f,
                jobLabel = "",
                message = "Does this sound good?",
            )
        }
    }

    private suspend fun startApprovedGeneration(client: ApiClient, ficId: String, voiceId: String, chapterIndex: Int?) {
        val job = client.generate(ficId, voiceId, chapterIndex)
        _state.update { it.copy(approvalBusy = false, message = "Narration started. Playback can begin when the first part is ready.") }
        watchGeneration(job.id, _state.value.currentFic?.title ?: "Fic")
        openFic(ficId)
    }

    private fun watchGeneration(jobId: String, title: String) {
        val app = getApplication<Application>()
        val intent = Intent(app, GenerationService::class.java)
            .putExtra(GenerationService.EXTRA_JOB_ID, jobId)
            .putExtra(GenerationService.EXTRA_TITLE, title)
        ContextCompat.startForegroundService(app, intent)
    }

    fun startChapter(ficId: String, chapterIndex: Int, resume: Boolean) {
        val client = api ?: return
        val voiceId = _state.value.selectedVoiceId
        if (voiceId.isBlank()) {
            _state.update { it.copy(message = "Pick a voice first.") }
            return
        }
        pollJob?.cancel()
        pollJob = viewModelScope.launch {
            playbackController.connect()
            attachTicker()
            val chapter = client.chapter(ficId, chapterIndex)
            _state.update { it.copy(chapter = chapter) }
            var started = false
            val (savedChapter, savedMs) = store.loadPosition(ficId)
            while (isActive) {
                try {
                    val playback = client.playback(ficId, chapterIndex, voiceId)
                    _state.update { it.copy(playback = playback, currentFic = it.currentFic) }
                    val ready = playback.chunks.filter { it.status == "ready" && !it.url.isNullOrBlank() }
                    val offline = offlineFile(ficId, voiceId, chapterIndex)
                    if (offline.exists() && offline.length() > 0 && playback.status == "ready") {
                        val fic = _state.value.currentFic
                        if (!started) {
                            val startMs = if (resume && savedChapter == chapterIndex) savedMs else 0L
                            playbackController.setQueue(
                                listOf(
                                    QueueItem(
                                        com.ficnarrator.app.data.PlaybackChunk(index = 0, status = "ready", durationMs = playback.durationMs),
                                        Uri.fromFile(offline),
                                    ),
                                ),
                                chapter.title.ifBlank { fic?.title ?: "Chapter" },
                                fic?.author ?: "",
                                0,
                                startMs,
                            )
                            playbackController.setSpeed(_state.value.speed)
                            playbackController.play()
                            started = true
                        }
                    } else if (ready.isNotEmpty()) {
                        val fic = _state.value.currentFic
                        val items = ready.map { chunk ->
                            QueueItem(chunk, offlineOrRemote(ficId, voiceId, chapterIndex, chunk.index, chunk.url!!, client))
                        }
                        if (!started) {
                            val startMs = if (resume && savedChapter == chapterIndex) savedMs else 0L
                            val (index, offset) = locate(ready.map { it.durationMs }, startMs)
                            playbackController.setQueue(
                                items,
                                chapter.title.ifBlank { fic?.title ?: "Chapter" },
                                fic?.author ?: "",
                                index,
                                offset,
                            )
                            playbackController.setSpeed(_state.value.speed)
                            playbackController.play()
                            started = true
                        } else {
                            playbackController.append(items, chapter.title, _state.value.currentFic?.author ?: "")
                        }
                    }
                    if (playback.status == "ready" && playback.chunksReady >= playback.chunksTotal && playback.chunksTotal > 0) {
                        break
                    }
                } catch (error: Exception) {
                    val offline = offlineFile(ficId, voiceId, chapterIndex)
                    if (!started && offline.exists() && offline.length() > 0) {
                        val fic = _state.value.currentFic
                        val startMs = if (resume) store.loadPosition(ficId).second else 0L
                        playbackController.setQueue(
                            listOf(
                                QueueItem(
                                    com.ficnarrator.app.data.PlaybackChunk(index = 0, status = "ready"),
                                    Uri.fromFile(offline),
                                ),
                            ),
                            chapter.title.ifBlank { fic?.title ?: "Chapter" },
                            fic?.author ?: "",
                            0,
                            startMs,
                        )
                        playbackController.play()
                        started = true
                        break
                    }
                    _state.update { it.copy(message = error.message) }
                }
                delay(1500)
            }
        }
    }

    fun togglePlay() {
        val player = playbackController.controller ?: return
        if (player.isPlaying) playbackController.pause() else playbackController.play()
    }

    fun skipChapter(delta: Int) {
        val fic = _state.value.currentFic ?: return
        val current = _state.value.chapter?.index ?: return
        val next = current + delta
        if (next in 0 until fic.chapterCount) {
            startChapter(fic.id, next, resume = false)
        }
    }

    fun setSpeed(speed: Float) {
        _state.update { it.copy(speed = speed) }
        playbackController.setSpeed(speed)
        viewModelScope.launch { store.saveSpeed(speed) }
    }

    fun seekBy(deltaMs: Long) {
        val player = playbackController.controller ?: return
        val target = (player.currentPosition + deltaMs).coerceAtLeast(0)
        player.seekTo(target)
    }

    fun seekTo(positionMs: Long) {
        val player = playbackController.controller ?: return
        player.seekTo(positionMs.coerceAtLeast(0))
    }

    fun startSleepUntilChapterEnd() {
        sleepJob?.cancel()
        _state.update { it.copy(sleepMinutesLeft = null, sleepUntilChapterEnd = true, message = "Playback will stop at the end of this chapter.") }
    }

    fun startSleepTimer(minutes: Int) {
        sleepJob?.cancel()
        if (minutes <= 0) {
            _state.update { it.copy(sleepMinutesLeft = null, sleepUntilChapterEnd = false) }
            return
        }
        _state.update { it.copy(sleepUntilChapterEnd = false) }
        sleepJob = viewModelScope.launch {
            var left = minutes
            _state.update { it.copy(sleepMinutesLeft = left) }
            while (left > 0 && isActive) {
                delay(60_000)
                left -= 1
                _state.update { it.copy(sleepMinutesLeft = left) }
            }
            playbackController.pause()
            _state.update { it.copy(sleepMinutesLeft = null, message = "Sleep timer finished.") }
        }
    }

    fun downloadChapter(ficId: String, chapterIndex: Int) {
        val client = api ?: return
        val voiceId = _state.value.selectedVoiceId
        viewModelScope.launch {
            try {
                val dest = offlineFile(ficId, voiceId, chapterIndex)
                client.downloadChapter(ficId, chapterIndex, voiceId, dest)
                _state.update { it.copy(message = "Chapter saved for offline listening.") }
            } catch (error: Exception) {
                _state.update { it.copy(message = error.message) }
            }
        }
    }

    fun highlightedParagraph(): Int {
        val playback = _state.value.playback ?: return -1
        val chunk = playback.chunks.getOrNull(_state.value.currentChunk) ?: return -1
        return chunk.paragraphStart
    }

    private fun attachTicker() {
        if (ticker?.isActive == true) return
        ticker = viewModelScope.launch {
            playbackController.connect()
            playbackController.addListener(object : Player.Listener {
                override fun onIsPlayingChanged(isPlaying: Boolean) {
                    _state.update { it.copy(playing = isPlaying) }
                }

                override fun onPlaybackStateChanged(playbackState: Int) {
                    if (playbackState == Player.STATE_ENDED) onChapterEnded()
                }
            })
            while (isActive) {
                val player = playbackController.controller
                if (player != null) {
                    val chunkIndex = player.currentMediaItem?.mediaId?.toIntOrNull() ?: player.currentMediaItemIndex
                    _state.update {
                        it.copy(
                            playing = player.isPlaying,
                            positionMs = absolutePosition(player),
                            durationMs = player.duration.coerceAtLeast(0),
                            currentChunk = chunkIndex,
                        )
                    }
                    val ficId = _state.value.currentFic?.id
                    val chapter = _state.value.chapter?.index
                    if (ficId != null && chapter != null) {
                        store.savePosition(ficId, chapter, absolutePosition(player))
                    }
                }
                delay(400)
            }
        }
    }

    private fun onChapterEnded() {
        if (_state.value.sleepUntilChapterEnd) {
            playbackController.pause()
            _state.update { it.copy(sleepUntilChapterEnd = false, message = "Stopped at the end of the chapter.") }
            return
        }
        skipChapter(1)
    }

    private fun absolutePosition(player: Player): Long {
        val playback = _state.value.playback ?: return player.currentPosition
        val index = player.currentMediaItemIndex
        val before = playback.chunks.take(index).sumOf { it.durationMs.toLong() }
        return before + player.currentPosition
    }

    private fun locate(durations: List<Int>, positionMs: Long): Pair<Int, Long> {
        var remaining = positionMs
        durations.forEachIndexed { index, duration ->
            if (remaining < duration || index == durations.lastIndex) return index to remaining.coerceAtLeast(0)
            remaining -= duration
        }
        return 0 to 0L
    }

    private fun offlineFile(ficId: String, voiceId: String, chapter: Int): File {
        val dir = File(getApplication<Application>().filesDir, "offline/$ficId/$voiceId")
        return File(dir, "ch$chapter.m4a")
    }

    private fun offlineOrRemote(
        ficId: String,
        voiceId: String,
        chapter: Int,
        chunkIndex: Int,
        path: String,
        client: ApiClient,
    ): Uri {
        val full = offlineFile(ficId, voiceId, chapter)
        if (full.exists() && full.length() > 0 && chunkIndex == 0) {
            // Full-chapter offline files are played as a single item by the caller only when complete.
        }
        val chunkFile = File(full.parentFile, "ch${chapter}_$chunkIndex.m4a")
        if (chunkFile.exists() && chunkFile.length() > 0) return Uri.fromFile(chunkFile)
        if (full.exists() && full.length() > 0 && chunkIndex == 0) {
            // Prefer streaming chunks while generation is in progress; full file is used for download.
        }
        return Uri.parse(client.mediaUrl(path))
    }

    override fun onCleared() {
        pollJob?.cancel()
        ticker?.cancel()
        sleepJob?.cancel()
        playbackController.release()
        super.onCleared()
    }
}
