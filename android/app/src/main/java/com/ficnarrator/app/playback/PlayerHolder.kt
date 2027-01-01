package com.ficnarrator.app.playback

import androidx.media3.common.Player

object PlayerHolder {
    @Volatile
    var player: Player? = null
        private set

    fun attach(player: Player) {
        this.player = player
    }

    fun detach() {
        player = null
    }
}
