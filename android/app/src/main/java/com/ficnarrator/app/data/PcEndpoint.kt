package com.ficnarrator.app.data

data class PcAttempt(val baseUrl: String, val connectMs: Int, val lan: Boolean)

object PcEndpoint {
    const val OFFLINE = "PC is off or Fic Narrator isn't running."

    fun normalize(value: String): String {
        var url = value.trim().trimEnd('/')
        if (url.isBlank()) return url
        if (!url.startsWith("http://") && !url.startsWith("https://")) url = "http://$url"
        val hostPort = url.substringAfter("://")
        val tunnel = hostPort.contains("trycloudflare.com")
        if (!tunnel && !hostPort.contains(":")) url = "$url:8787"
        return url
    }

    fun plan(lanUrl: String, tunnelUrl: String): List<PcAttempt> {
        val attempts = mutableListOf<PcAttempt>()
        val lan = normalize(lanUrl)
        val tunnel = normalize(tunnelUrl)
        if (lan.isNotBlank() && !lan.contains("trycloudflare.com")) {
            attempts.add(PcAttempt(lan, 2500, true))
        }
        if (tunnel.startsWith("https://") && attempts.none { it.baseUrl == tunnel }) {
            attempts.add(PcAttempt(tunnel, 8000, false))
        }
        return attempts
    }
}
