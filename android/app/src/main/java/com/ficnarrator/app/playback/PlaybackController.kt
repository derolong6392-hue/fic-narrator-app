package com.ficnarrator.app.playback

import android.content.ComponentName
import android.content.Context
import android.net.Uri
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import com.ficnarrator.app.data.PlaybackChunk
import com.google.common.util.concurrent.ListenableFuture
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

data class QueueItem(
    val chunk: PlaybackChunk,
    val uri: Uri,
)

class PlaybackController(private val context: Context) {
    private var controllerFuture: ListenableFuture<MediaController>? = null
    var controller: MediaController? = null
        private set

    suspend fun connect() {
        if (controller != null) return
        val token = SessionToken(context, ComponentName(context, PlaybackService::class.java))
        val future = MediaController.Builder(context, token).buildAsync()
        controllerFuture = future
        controller = future.await()
    }

    fun release() {
        controllerFuture?.let { MediaController.releaseFuture(it) }
        controller = null
        controllerFuture = null
    }

    fun setQueue(items: List<QueueItem>, title: String, artist: String, startIndex: Int, startPositionMs: Long) {
        val player = controller ?: return
        val mediaItems = items.map { item ->
            MediaItem.Builder()
                .setUri(item.uri)
                .setMediaId(item.chunk.index.toString())
                .setMediaMetadata(
                    MediaMetadata.Builder()
                        .setTitle(title)
                        .setArtist(artist)
                        .setDisplayTitle(title)
                        .build(),
                )
                .build()
        }
        player.setMediaItems(mediaItems, startIndex.coerceAtLeast(0), startPositionMs.coerceAtLeast(0))
        player.prepare()
    }

    fun append(items: List<QueueItem>, title: String, artist: String) {
        val player = controller ?: return
        val existing = (0 until player.mediaItemCount).map { player.getMediaItemAt(it).mediaId }.toSet()
        val fresh = items.filter { it.chunk.index.toString() !in existing }
        if (fresh.isEmpty()) return
        player.addMediaItems(
            fresh.map { item ->
                MediaItem.Builder()
                    .setUri(item.uri)
                    .setMediaId(item.chunk.index.toString())
                    .setMediaMetadata(
                        MediaMetadata.Builder()
                            .setTitle(title)
                            .setArtist(artist)
                            .build(),
                    )
                    .build()
            },
        )
    }

    fun play() {
        controller?.play()
    }

    fun pause() {
        controller?.pause()
    }

    fun seekTo(index: Int, positionMs: Long) {
        controller?.seekTo(index, positionMs)
    }

    fun setSpeed(speed: Float) {
        controller?.setPlaybackSpeed(speed)
    }

    fun addListener(listener: Player.Listener) {
        controller?.addListener(listener)
    }

    fun removeListener(listener: Player.Listener) {
        controller?.removeListener(listener)
    }
}

private suspend fun <T> ListenableFuture<T>.await(): T =
    suspendCancellableCoroutine { cont ->
        addListener(
            {
                try {
                    cont.resume(get())
                } catch (error: Exception) {
                    cont.resumeWithException(error)
                }
            },
            { runnable -> runnable.run() },
        )
        cont.invokeOnCancellation { cancel(true) }
    }
