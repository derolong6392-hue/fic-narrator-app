package com.ficnarrator.app.data

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import okhttp3.Dns
import okhttp3.OkHttpClient
import java.net.InetAddress
import java.net.Proxy
import java.util.concurrent.TimeUnit

object LanHttp {
    const val VPN_GUIDANCE =
        "A VPN is blocking local connections: turn on Allow LAN / local network access or exclude Fic Narrator in your VPN app"

    @Volatile
    var lastStrategy: String = "default"
        private set

    @Volatile
    var lastError: String = ""
        private set

    fun remember(strategy: String) {
        lastStrategy = strategy
        lastError = ""
    }

    fun rememberError(message: String) {
        lastError = message
    }

    fun defaultClient(): OkHttpClient = baseBuilder().build()

    fun wifiClient(context: Context): OkHttpClient? {
        val network = wifiNetwork(context) ?: return null
        return try {
            baseBuilder()
                .socketFactory(network.socketFactory)
                .dns(object : Dns {
                    override fun lookup(hostname: String): List<InetAddress> {
                        return try {
                            network.getAllByName(hostname).toList()
                        } catch (_: Exception) {
                            Dns.SYSTEM.lookup(hostname)
                        }
                    }
                })
                .build()
        } catch (error: Exception) {
            rememberError("Wi-Fi bind failed: ${error.javaClass.simpleName}: ${error.message ?: "no message"}")
            null
        }
    }

    fun vpnActive(context: Context): Boolean {
        val manager = context.applicationContext.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        return manager.allNetworks.any { network ->
            manager.getNetworkCapabilities(network)?.hasTransport(NetworkCapabilities.TRANSPORT_VPN) == true
        }
    }

    fun diagnostics(context: Context): String {
        return buildString {
            appendLine("VPN active: ${if (vpnActive(context)) "yes" else "no"}")
            appendLine("HTTP strategy: $lastStrategy")
            if (lastError.isNotBlank()) appendLine("Last HTTP error: $lastError")
            appendLine("ACCESS_NETWORK_STATE declared: yes")
            appendLine("CHANGE_NETWORK_STATE declared: yes")
        }.trimEnd()
    }

    private fun baseBuilder(): OkHttpClient.Builder {
        return OkHttpClient.Builder()
            .proxy(Proxy.NO_PROXY)
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
    }

    private fun wifiNetwork(context: Context): Network? {
        val manager = context.applicationContext.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        return manager.allNetworks.firstOrNull { network ->
            manager.getNetworkCapabilities(network)?.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) == true
        }
    }
}
