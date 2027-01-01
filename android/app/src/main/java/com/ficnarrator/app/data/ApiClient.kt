package com.ficnarrator.app.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import android.content.Context
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.File
import java.util.concurrent.TimeUnit

class ApiException(message: String, val code: String? = null) : Exception(message)

class ApiClient(
    private val baseUrl: String,
    private val token: String,
    context: Context? = null,
) {
    private val json = Json { ignoreUnknownKeys = true; isLenient = true }
    private val client = context?.let { LanHttp.client(it) } ?: OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(120, TimeUnit.SECONDS)
        .writeTimeout(120, TimeUnit.SECONDS)
        .build()

    fun mediaUrl(path: String): String {
        val joined = if (path.startsWith("http")) path else baseUrl.trimEnd('/') + path
        val sep = if (joined.contains("?")) "&" else "?"
        return "$joined${sep}token=$token"
    }

    suspend fun health(): HealthResponse = get("/api/health", auth = false)

    suspend fun probeHealth(): String = withContext(Dispatchers.IO) {
        val url = baseUrl.trimEnd('/') + "/api/health"
        try {
            val request = Request.Builder().url(url).get().build()
            client.newCall(request).execute().use { response ->
                val text = response.body?.string().orEmpty().replace("\n", " ").take(180)
                "GET $url -> HTTP ${response.code} ${text}"
            }
        } catch (error: Exception) {
            "GET $url failed: ${error.javaClass.simpleName}: ${error.message ?: "no message"}"
        }
    }

    suspend fun claimPairing(): ClaimResponse = withContext(Dispatchers.IO) {
        val request = Request.Builder()
            .url(baseUrl.trimEnd('/') + "/api/pair/claim")
            .post("{}".toRequestBody("application/json".toMediaType()))
            .build()
        execute(request)
    }

    suspend fun requestPairing(device: String): ClaimResponse =
        post("/api/pair/request", json.encodeToString(PairRequestBody.serializer(), PairRequestBody(device)))

    suspend fun pairingStatus(requestId: String): ClaimResponse = get("/api/pair/request/$requestId", auth = false)

    suspend fun status(): HealthResponse = get("/api/status")

    suspend fun voices(): List<Voice> = get<VoicesResponse>("/api/voices").voices

    suspend fun uploadVoice(name: String, file: File, mime: String): Voice {
        val body = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart("name", name)
            .addFormDataPart("file", file.name, file.asRequestBody(mime.toMediaType()))
            .build()
        return postMultipart<VoiceWrap>("/api/voices", body).voice
    }

    suspend fun deleteVoice(id: String) {
        delete("/api/voices/$id")
    }

    suspend fun preview(id: String): PreviewResponse =
        post("/api/voices/$id/preview", "{}")

    suspend fun fics(): List<Fic> = get<FicsResponse>("/api/fics").fics

    suspend fun addFic(url: String): FicWrap =
        post("/api/fics", json.encodeToString(AddFicRequest.serializer(), AddFicRequest(url)))

    suspend fun addText(title: String, text: String, author: String): FicWrap =
        post(
            "/api/fics/text",
            json.encodeToString(AddTextRequest.serializer(), AddTextRequest(title, text, author)),
        )

    suspend fun importFile(file: File, mime: String): FicWrap {
        val body = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart("file", file.name, file.asRequestBody(mime.toMediaType()))
            .build()
        return postMultipart("/api/fics/import", body)
    }

    suspend fun fic(id: String, voiceId: String?): Fic {
        val query = if (voiceId.isNullOrBlank()) "" else "?voice_id=$voiceId"
        return get<FicWrap>("/api/fics/$id$query").fic
    }

    suspend fun deleteFic(id: String) {
        delete("/api/fics/$id")
    }

    suspend fun chapter(ficId: String, index: Int): ChapterBody =
        get<ChapterWrap>("/api/fics/$ficId/chapters/$index").chapter

    suspend fun generate(ficId: String, voiceId: String, chapterIndex: Int?): Job =
        post<JobWrap>(
            "/api/fics/$ficId/generate",
            json.encodeToString(GenerateRequest.serializer(), GenerateRequest(voiceId, chapterIndex)),
        ).job

    suspend fun approval(ficId: String, voiceId: String): ApprovalResponse =
        get("/api/fics/$ficId/approval?voice_id=$voiceId")

    suspend fun startApproval(ficId: String, voiceId: String, reroll: Boolean): ApprovalResponse =
        post(
            "/api/fics/$ficId/approval",
            json.encodeToString(ApprovalRequest.serializer(), ApprovalRequest(voiceId, reroll)),
        )

    suspend fun approve(ficId: String, voiceId: String, chapterIndex: Int?): Job =
        post<JobWrap>(
            "/api/fics/$ficId/approval/approve",
            json.encodeToString(ApproveRequest.serializer(), ApproveRequest(voiceId, chapterIndex)),
        ).job

    suspend fun job(id: String): Job = get<JobWrap>("/api/jobs/$id").job

    suspend fun playback(ficId: String, chapter: Int, voiceId: String): PlaybackState =
        get("/api/fics/$ficId/chapters/$chapter/playback?voice_id=$voiceId")

    suspend fun downloadChapter(ficId: String, chapter: Int, voiceId: String, dest: File) {
        withContext(Dispatchers.IO) {
            val request = authorized(
                Request.Builder().url(mediaUrl("/api/fics/$ficId/chapters/$chapter/download?voice_id=$voiceId")),
            ).build()
            client.newCall(request).execute().use { response ->
                if (!response.isSuccessful) throw ApiException(errorMessage(response.body?.string().orEmpty(), response.code))
                dest.parentFile?.mkdirs()
                dest.outputStream().use { out -> response.body?.byteStream()?.copyTo(out) }
            }
        }
    }

    suspend fun downloadTo(path: String, dest: File) {
        withContext(Dispatchers.IO) {
            val request = authorized(Request.Builder().url(mediaUrl(path))).build()
            client.newCall(request).execute().use { response ->
                if (!response.isSuccessful) throw ApiException("Download failed (${response.code})")
                dest.parentFile?.mkdirs()
                dest.outputStream().use { out -> response.body?.byteStream()?.copyTo(out) }
            }
        }
    }

    private suspend inline fun <reified T> get(path: String, auth: Boolean = true): T =
        withContext(Dispatchers.IO) {
            val builder = Request.Builder().url(baseUrl.trimEnd('/') + path).get()
            val request = if (auth) authorized(builder).build() else builder.build()
            execute(request)
        }

    private suspend inline fun <reified T> post(path: String, body: String): T =
        withContext(Dispatchers.IO) {
            val request = authorized(
                Request.Builder()
                    .url(baseUrl.trimEnd('/') + path)
                    .post(body.toRequestBody("application/json".toMediaType())),
            ).build()
            execute(request)
        }

    private suspend inline fun <reified T> postMultipart(path: String, body: MultipartBody): T =
        withContext(Dispatchers.IO) {
            val request = authorized(
                Request.Builder().url(baseUrl.trimEnd('/') + path).post(body),
            ).build()
            execute(request)
        }

    private suspend fun delete(path: String) = withContext(Dispatchers.IO) {
        val request = authorized(
            Request.Builder().url(baseUrl.trimEnd('/') + path).delete(),
        ).build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) {
                throw ApiException(errorMessage(response.body?.string().orEmpty(), response.code))
            }
        }
    }

    private fun authorized(builder: Request.Builder): Request.Builder =
        builder.header("Authorization", "Bearer $token")

    private inline fun <reified T> execute(request: Request): T {
        try {
            client.newCall(request).execute().use { response ->
                val text = response.body?.string().orEmpty()
                if (!response.isSuccessful) {
                    throw ApiException("HTTP ${response.code} from ${request.url}: ${errorMessage(text, response.code)}")
                }
                return try {
                    json.decodeFromString(text)
                } catch (error: Exception) {
                    throw ApiException("HTTP ${response.code} from ${request.url} returned unreadable JSON: ${error.message}")
                }
            }
        } catch (error: ApiException) {
            throw error
        } catch (error: Exception) {
            throw ApiException("${error.javaClass.simpleName} for ${request.url}: ${error.message ?: "no message"}")
        }
    }

    private fun errorMessage(body: String, code: Int): String {
        try {
            val element = json.parseToJsonElement(body)
            val detail = element.jsonObject["detail"]
            if (detail is JsonObject) {
                val message = detail["message"]?.jsonPrimitive?.contentOrNull
                if (!message.isNullOrBlank()) return message
            }
            val asText = detail?.jsonPrimitive?.contentOrNull
            if (!asText.isNullOrBlank()) return asText
        } catch (_: Exception) {
        }
        return if (body.isBlank()) "Server error ($code)" else body
    }
}
