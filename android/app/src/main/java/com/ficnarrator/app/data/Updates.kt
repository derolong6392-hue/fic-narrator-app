package com.ficnarrator.app.data

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.io.File
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

// Public GitHub release feed. The app never asks the user for this address.
const val UPDATE_FEED_URL =
    "https://github.com/derolong6392-hue/fic-narrator-app/releases/latest/download/latest.json"

data class UpdateInfo(
    val available: Boolean,
    val message: String,
    val version: String = "",
    val url: String = "",
    val sha256: String = "",
)

object Updates {
    private val client = OkHttpClient.Builder()
        .connectTimeout(20, TimeUnit.SECONDS)
        .readTimeout(120, TimeUnit.SECONDS)
        .build()

    suspend fun check(currentVersion: String): UpdateInfo = withContext(Dispatchers.IO) {
        if (UPDATE_FEED_URL.isBlank()) {
            return@withContext UpdateInfo(false, "Updates are not available yet because the update site has not been published.")
        }
        try {
            val manifest = readManifest()
            val remote = manifest.optString("version")
            val android = manifest.optJSONObject("android")
            val available = isNewer(remote, currentVersion)
            UpdateInfo(
                available = available,
                message = if (available) "Update available: $remote" else "Fic Narrator is up to date.",
                version = remote,
                url = android?.optString("url").orEmpty(),
                sha256 = android?.optString("sha256").orEmpty(),
            )
        } catch (error: Exception) {
            UpdateInfo(false, "Could not check for updates. ${error.message ?: "The update site did not answer."}")
        }
    }

    suspend fun download(context: Context, info: UpdateInfo): File = withContext(Dispatchers.IO) {
        if (info.url.isBlank() || info.sha256.isBlank()) {
            throw ApiException("The update manifest is missing the Android download.")
        }
        val dest = File(context.cacheDir, "FicNarrator-update.apk")
        val request = Request.Builder().url(info.url).build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw ApiException("The update download failed (${response.code}).")
            dest.outputStream().use { output -> response.body?.byteStream()?.copyTo(output) }
        }
        val digest = MessageDigest.getInstance("SHA-256")
        dest.inputStream().use { input ->
            val buffer = ByteArray(256 * 1024)
            while (true) {
                val read = input.read(buffer)
                if (read <= 0) break
                digest.update(buffer, 0, read)
            }
        }
        val actual = digest.digest().joinToString("") { "%02x".format(it) }
        if (!actual.equals(info.sha256, ignoreCase = true)) {
            dest.delete()
            throw ApiException("The downloaded update did not match its checksum, so it was discarded.")
        }
        dest
    }

    fun install(context: Context, apk: File) {
        if (Build.VERSION.SDK_INT >= 26 && !context.packageManager.canRequestPackageInstalls()) {
            val settings = Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${context.packageName}"))
            settings.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(settings)
            throw ApiException("Allow Fic Narrator to install updates, then tap Update again.")
        }
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.files", apk)
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        context.startActivity(intent)
    }

    private fun readManifest(): JSONObject {
        val request = Request.Builder().url(UPDATE_FEED_URL).build()
        client.newCall(request).execute().use { response ->
            if (!response.isSuccessful) throw ApiException("The update site answered ${response.code}.")
            return JSONObject(response.body?.string().orEmpty())
        }
    }

    private fun isNewer(remote: String, local: String): Boolean {
        val left = remote.split('.').map { it.filter(Char::isDigit).toIntOrNull() ?: 0 }
        val right = local.split('.').map { it.filter(Char::isDigit).toIntOrNull() ?: 0 }
        val size = maxOf(left.size, right.size)
        for (index in 0 until size) {
            val a = left.getOrElse(index) { 0 }
            val b = right.getOrElse(index) { 0 }
            if (a != b) return a > b
        }
        return false
    }
}
