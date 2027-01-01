package com.ficnarrator.app.playback

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import androidx.core.app.NotificationCompat
import com.ficnarrator.app.FicNarratorApp
import com.ficnarrator.app.R
import com.ficnarrator.app.data.ApiClient
import com.ficnarrator.app.data.LanHttp
import com.ficnarrator.app.data.PcLink
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class GenerationService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val jobId = intent?.getStringExtra(EXTRA_JOB_ID)
        val title = intent?.getStringExtra(EXTRA_TITLE) ?: "Fic"
        if (jobId.isNullOrBlank()) {
            stopSelf()
            return START_NOT_STICKY
        }
        ensureChannel()
        val notification = buildNotification("Generating $title", "Narration is running on the PC.")
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(NOTIFY_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        } else {
            startForeground(NOTIFY_ID, notification)
        }
        scope.launch {
            val store = (application as FicNarratorApp).store
            val saved = store.pairing()
            PcLink.channel = saved.channel
            if (saved.tunnelUrl.isNotBlank()) LanHttp.rememberTunnel(saved.tunnelUrl)
            val client = ApiClient(saved.lanUrl.ifBlank { saved.tunnelUrl }, saved.token, application)
            var finished = false
            var failed = false
            var detail = ""
            while (!finished) {
                try {
                    val job = client.job(jobId)
                    if (job.status == "done") {
                        finished = true
                    } else if (job.status == "error") {
                        finished = true
                        failed = true
                        detail = job.error
                    }
                } catch (error: Exception) {
                    detail = error.message.orEmpty()
                }
                if (!finished) delay(4000)
            }
            val manager = getSystemService(NotificationManager::class.java)
            val text = if (failed) {
                detail.ifBlank { "Generation failed." }
            } else {
                "$title is ready to listen."
            }
            manager.notify(DONE_ID, buildNotification(if (failed) "Generation failed" else "Fic ready", text))
            stopForeground(STOP_FOREGROUND_REMOVE)
            stopSelf()
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        scope.cancel()
        super.onDestroy()
    }

    private fun ensureChannel() {
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL, "Narration", NotificationManager.IMPORTANCE_DEFAULT),
        )
    }

    private fun buildNotification(title: String, text: String): Notification {
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentTitle(title)
            .setContentText(text)
            .setOngoing(false)
            .build()
    }

    companion object {
        const val EXTRA_JOB_ID = "job_id"
        const val EXTRA_TITLE = "title"
        private const val CHANNEL = "generation"
        private const val NOTIFY_ID = 42
        private const val DONE_ID = 43
    }
}
