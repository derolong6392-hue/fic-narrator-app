package com.ficnarrator.app.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
data class ClaimResponse(
    val ok: Boolean = false,
    val token: String = "",
    val url: String = "",
    val urls: List<String> = emptyList(),
    val channel: String = "",
    @SerialName("tunnel_url") val tunnelUrl: String = "",
    val status: String = "",
    @SerialName("request_id") val requestId: String = "",
)

@Serializable
data class PairRequestBody(
    val device: String = "Android phone",
)

@Serializable
data class HealthResponse(
    val ok: Boolean = false,
    val version: String = "",
    val model: String = "",
    @SerialName("model_ready") val modelReady: Boolean = false,
    val device: String = "",
    @SerialName("setup_required") val setupRequired: Boolean = false,
    @SerialName("setup_status") val setupStatus: String = "",
    @SerialName("setup_message") val setupMessage: String = "",
    @SerialName("setup_error") val setupError: String = "",
)

@Serializable
data class LiveSetup(
    val required: Boolean = false,
    val status: String = "",
    val progress: Double = 0.0,
    val message: String = "",
    val error: String = "",
    val stalled: Boolean = false,
    @SerialName("downloaded_bytes") val downloadedBytes: Long = 0,
    @SerialName("download_total") val downloadTotal: Long = 0,
)

@Serializable
data class LiveStatus(
    val ok: Boolean = false,
    val summary: String = "",
    val lines: List<String> = emptyList(),
    val error: String = "",
    val setup: LiveSetup = LiveSetup(),
    @SerialName("model_ready") val modelReady: Boolean = false,
    @SerialName("model_loading") val modelLoading: Boolean = false,
    @SerialName("worker_running") val workerRunning: Boolean = true,
    @SerialName("queue_position") val queuePosition: Int = 0,
    val tunnel: TunnelStatus = TunnelStatus(),
)

@Serializable
data class TunnelStatus(
    val enabled: Boolean = true,
    val running: Boolean = false,
    val url: String = "",
    val error: String = "",
)

@Serializable
data class Voice(
    val id: String,
    val name: String,
    @SerialName("ref_text") val refText: String = "",
    @SerialName("duration_ms") val durationMs: Int = 0,
)

@Serializable
data class VoicesResponse(val voices: List<Voice> = emptyList())

@Serializable
data class VoiceWrap(val voice: Voice)

@Serializable
data class ChapterSummary(
    val id: String = "",
    val index: Int = 0,
    val title: String = "",
    val chars: Int = 0,
    @SerialName("audio_status") val audioStatus: String = "none",
    @SerialName("chunks_ready") val chunksReady: Int = 0,
    @SerialName("chunks_total") val chunksTotal: Int = 0,
    @SerialName("duration_ms") val durationMs: Int = 0,
)

@Serializable
data class Fic(
    val id: String,
    val url: String = "",
    val title: String = "",
    val author: String = "",
    val source: String = "",
    val summary: String = "",
    @SerialName("chapter_count") val chapterCount: Int = 0,
    val chapters: List<ChapterSummary> = emptyList(),
)

@Serializable
data class FicsResponse(val fics: List<Fic> = emptyList())

@Serializable
data class FicWrap(
    val fic: Fic,
    @SerialName("already_saved") val alreadySaved: Boolean = false,
)

@Serializable
data class Ao3Login(
    val configured: Boolean = false,
    val username: String = "",
)

@Serializable
data class Ao3LoginRequest(
    val username: String,
    val password: String,
)

@Serializable
data class ChapterBody(
    val index: Int = 0,
    val title: String = "",
    val body: String = "",
    val paragraphs: List<String> = emptyList(),
)

@Serializable
data class ChapterWrap(val chapter: ChapterBody)

@Serializable
data class Job(
    val id: String,
    val kind: String = "",
    val status: String = "",
    val progress: Double = 0.0,
    val message: String = "",
    val error: String = "",
    @SerialName("fic_id") val ficId: String? = null,
    @SerialName("voice_id") val voiceId: String? = null,
    @SerialName("chapter_index") val chapterIndex: Int? = null,
)

@Serializable
data class JobWrap(val job: Job)

@Serializable
data class PreviewResponse(
    val ready: Boolean = false,
    val url: String? = null,
    val job: Job? = null,
)

@Serializable
data class PlaybackChunk(
    val index: Int = 0,
    val status: String = "",
    @SerialName("duration_ms") val durationMs: Int = 0,
    @SerialName("paragraph_start") val paragraphStart: Int = 0,
    @SerialName("paragraph_end") val paragraphEnd: Int = 0,
    val text: String = "",
    val url: String? = null,
)

@Serializable
data class PlaybackState(
    @SerialName("chapter_index") val chapterIndex: Int = 0,
    val title: String = "",
    val paragraphs: List<String> = emptyList(),
    val status: String = "",
    @SerialName("chunks_ready") val chunksReady: Int = 0,
    @SerialName("chunks_total") val chunksTotal: Int = 0,
    @SerialName("duration_ms") val durationMs: Int = 0,
    @SerialName("complete_url") val completeUrl: String? = null,
    val chunks: List<PlaybackChunk> = emptyList(),
)

@Serializable
data class AddFicRequest(val url: String)

@Serializable
data class AddTextRequest(
    val title: String,
    val text: String,
    val author: String = "Unknown",
)

@Serializable
data class GenerateRequest(
    @SerialName("voice_id") val voiceId: String,
    @SerialName("chapter_index") val chapterIndex: Int? = null,
)

@Serializable
data class ApprovalRequest(
    @SerialName("voice_id") val voiceId: String,
    val reroll: Boolean = false,
)

@Serializable
data class ApproveRequest(
    @SerialName("voice_id") val voiceId: String,
    @SerialName("chapter_index") val chapterIndex: Int? = null,
)

@Serializable
data class ApprovalResponse(
    val status: String = "none",
    val approved: Boolean = false,
    val ready: Boolean = false,
    val seed: Int? = null,
    val text: String = "",
    @SerialName("duration_ms") val durationMs: Int = 0,
    @SerialName("audio_url") val audioUrl: String? = null,
    val job: Job? = null,
)

@Serializable
data class ErrorDetail(
    val message: String? = null,
    val code: String? = null,
)
