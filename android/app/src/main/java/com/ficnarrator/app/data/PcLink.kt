package com.ficnarrator.app.data

object PcLink {
    @Volatile var channel: String = ""
    @Volatile var tunnelUrl: String = ""
    @Volatile var onTunnel: ((String) -> Unit)? = null
}
