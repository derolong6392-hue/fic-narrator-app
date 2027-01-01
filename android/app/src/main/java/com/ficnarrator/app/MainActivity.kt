package com.ficnarrator.app

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.ContextCompat
import com.ficnarrator.app.ui.FicNarratorRoot
import com.ficnarrator.app.ui.FicNarratorTheme
import com.ficnarrator.app.ui.parsePairing

class MainActivity : ComponentActivity() {
    private val viewModel: AppViewModel by viewModels()
    private var sharedLink by mutableStateOf<String?>(null)
    private var sharedFile by mutableStateOf<java.io.File?>(null)
    private var sharedMime by mutableStateOf("application/octet-stream")

    private val notificationPermission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        handleIntent(intent)
        if (Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
        setContent {
            FicNarratorTheme {
                FicNarratorRoot(viewModel, sharedLink, sharedFile, sharedMime)
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIntent(intent)
    }

    private fun handleIntent(intent: Intent?) {
        if (intent == null) return
        when (intent.action) {
            Intent.ACTION_SEND -> {
                val stream = if (Build.VERSION.SDK_INT >= 33) {
                    intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
                } else {
                    @Suppress("DEPRECATION")
                    intent.getParcelableExtra(Intent.EXTRA_STREAM)
                }
                if (stream != null) {
                    sharedFile = copySharedFile(stream, intent.type)
                    sharedMime = intent.type ?: "application/octet-stream"
                    sharedLink = null
                } else {
                    val text = intent.getStringExtra(Intent.EXTRA_TEXT).orEmpty()
                    sharedLink = extractUrl(text)
                    sharedFile = null
                }
            }
            Intent.ACTION_VIEW -> {
                val data = intent.data ?: return
                val parsed = parsePairing(data.toString())
                if (parsed != null) viewModel.pair(parsed.url, parsed.token, extraUrls = parsed.urls, channel = parsed.channel)
            }
        }
    }

    private fun copySharedFile(uri: Uri, mime: String?): java.io.File? {
        val name = uri.lastPathSegment?.substringAfterLast('/') ?: "shared-fic"
        val dest = java.io.File(cacheDir, name.ifBlank { "shared-fic" })
        return try {
            contentResolver.openInputStream(uri)?.use { input ->
                dest.outputStream().use { output -> input.copyTo(output) }
            }
            dest
        } catch (_: Exception) {
            null
        }
    }

    private fun extractUrl(text: String): String? {
        val match = Regex("""https?://\S+""").find(text)
        return match?.value?.trimEnd('.', ',', ')', ']')
    }
}
