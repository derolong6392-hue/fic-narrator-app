package com.ficnarrator.app

import android.app.Application
import android.net.Uri
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.media3.common.Player
import com.ficnarrator.app.data.ApiClient
import com.ficnarrator.app.data.ApiException
import com.ficnarrator.app.data.ChapterBody
import com.ficnarrator.app.data.Fic
import com.ficnarrator.app.data.PlaybackState
import com.ficnarrator.app.data.Voice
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
    val linkDraft: String = "",
)

class AppViewModel(application: Application) : AndroidViewModel(application) {
    private val store = (application as FicNarratorApp).store
    private val playbackController = PlaybackController(application)
    private val _state = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = _state

    private var api: ApiClient? = null
    private var pollJob: Job? = null
    private var sleepJob: Job? = null
    private var ticker: Job? = null

    init {
        viewModelScope.launch {
            val (url, token) = store.snapshot()
            store.consentSeen.collect { seen -> _state.update { it.copy(consentSeen = seen) } }
        }
        viewModelScope.launch {
            val (url, token) = store.snapshot()
            val speed = 1f
            if (url.isNotBlank() && token.isNotBlank()) {
                pair(url, token, persist = false)
            }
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

    fun pair(url: String, token: String, persist: Boolean = true) {
        viewModelScope.launch {
            _state.update { it.copy(busy = true, message = null) }
            try {
                val client = ApiClient(url.trim().trimEnd('/'), token.trim())
                val health = client.status()
                api = client
                if (persist) store.savePairing(url, token)
                _state.update {
                    it.copy(
                        paired = true,
                        serverUrl = url.trim().trimEnd('/'),
                        token = token.trim(),
                        serverLabel = "${health.model} on ${health.device}",
                        busy = false,
                    )
                }
                refreshLibrary()
                refreshVoices()
            } catch (error: Exception) {
                _state.update { it.copy(busy = false, message = error.message ?: "Could not reach the server.") }
            }
        }
    }

    fun unpair() {
        viewModelScope.launch {
            store.clearPairing()
            api = null
            _state.update { UiState(consentSeen = it.consentSeen) }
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

    fun addLink(url: String) {
        val client = api ?: return
        viewModelScope.launch {
            _state.update { it.copy(busy = true, message = null) }
            try {
                val result = client.addFic(url)
                _state.update {
                    it.copy(
                        busy = false,
                        linkDraft = "",
                        message = if (result.alreadySaved) "Already in the library." else "Saved ${result.fic.title}.",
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
                onReady(client.mediaUrl("/api/voices/$id/preview/audio"))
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
            try {
                client.generate(ficId, voiceId, chapterIndex)
                _state.update { it.copy(message = "Narration started. Playback can begin when the first part is ready.") }
                openFic(ficId)
            } catch (error: Exception) {
                _state.update { it.copy(message = error.message) }
            }
        }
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
                    if (ready.isNotEmpty()) {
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

    fun startSleepTimer(minutes: Int) {
        sleepJob?.cancel()
        if (minutes <= 0) {
            _state.update { it.copy(sleepMinutesLeft = null) }
            return
        }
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
