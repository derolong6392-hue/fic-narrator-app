package com.ficnarrator.app.data

import android.content.Context
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.os.Build
import java.util.concurrent.CountDownLatch
import okhttp3.Dns
import okhttp3.OkHttpClient
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.Proxy
import java.net.URL
import java.util.concurrent.TimeUnit

object LanHttp {
    const val VPN_GUIDANCE =
        "A VPN app is routing Fic Narrator's traffic. Open your VPN app (e.g. PrivadoVPN) > Settings > Split tunneling and add Fic Narrator, or enable Allow LAN."

    @Volatile
    var lastStrategy: String = "default"
        private set

    @Volatile
    var lastError: String = ""
        private set

    @Volatile
    var progress: String = ""
        private set

    fun remember(strategy: String) {
        lastStrategy = strategy
        lastError = ""
    }

    fun rememberError(message: String) {
        lastError = message
    }

    fun noteProgress(message: String) {
        progress = message
    }

    fun defaultClient(): OkHttpClient = baseBuilder(10).build()

    fun probeClient(): OkHttpClient = baseBuilder(4).build()

    fun wifiClient(context: Context): OkHttpClient? {
        val network = wifiNetwork(context) ?: return null
        return try {
            // Network.socketFactory still binds the socket to that network.
            // Android can reject that bind with EPERM when a VPN is always-on or in lockdown.
            baseBuilder(4)
                .socketFactory(network.socketFactory)
                .dns(wifiDns(network))
                .build()
        } catch (error: Exception) {
            rememberError("wifi: ${error.javaClass.simpleName}: ${error.message ?: "no message"}")
            null
        }
    }

    fun wifiOpen(context: Context, url: String, method: String, body: String?, token: String): Pair<Int, String> {
        val network = wifiNetwork(context) ?: throw ApiException("wifi-open: no Wi-Fi network is available")
        noteProgress("Trying Wi-Fi openConnection to $url…")
        val connection = network.openConnection(URL(url)) as HttpURLConnection
        connection.connectTimeout = 4000
        connection.readTimeout = 15000
        connection.requestMethod = method
        connection.instanceFollowRedirects = true
        connection.useCaches = false
        if (token.isNotBlank()) connection.setRequestProperty("Authorization", "Bearer $token")
        if (body != null) {
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", "application/json")
            connection.outputStream.use { it.write(body.toByteArray()) }
        }
        return try {
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            val text = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
            remember("wifi-open")
            code to text
        } finally {
            connection.disconnect()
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
            if (vpnActive(context)) appendLine("VPN: ${vpnLabel(context)}")
            appendLine("HTTP strategy: $lastStrategy")
            if (progress.isNotBlank()) appendLine("Last attempt: $progress")
            if (lastError.isNotBlank()) appendLine("Last HTTP error: $lastError")
            appendLine("ACCESS_NETWORK_STATE declared: yes")
            appendLine("CHANGE_NETWORK_STATE declared: yes")
            appendLine("Wi-Fi socketFactory binds the socket and can fail with EPERM under VPN lockdown.")
        }.trimEnd()
    }

    private fun wifiDns(network: Network): Dns {
        return object : Dns {
            override fun lookup(hostname: String): List<InetAddress> {
                return try {
                    network.getAllByName(hostname).toList()
                } catch (_: Exception) {
                    Dns.SYSTEM.lookup(hostname)
                }
            }
        }
    }

    private fun baseBuilder(connectSeconds: Long): OkHttpClient.Builder {
        return OkHttpClient.Builder()
            .proxy(Proxy.NO_PROXY)
            .connectTimeout(connectSeconds, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
    }

    fun wifiNetwork(context: Context): Network? {
        val manager = context.applicationContext.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val existing = manager.allNetworks.firstOrNull { network ->
            val caps = manager.getNetworkCapabilities(network) ?: return@firstOrNull false
            caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) &&
                !caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
        }
        if (existing != null) return existing
        return requestWifi(manager, notVpn = true) ?: requestWifi(manager, notVpn = false)
    }

    fun vpnLabel(context: Context): String {
        val manager = context.applicationContext.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val names = linkedSetOf<String>()
        for (network in manager.allNetworks) {
            val caps = manager.getNetworkCapabilities(network) ?: continue
            if (!caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)) continue
            if (Build.VERSION.SDK_INT >= 30) {
                val uid = caps.ownerUid
                if (uid >= 0) {
                    val packages = context.packageManager.getPackagesForUid(uid).orEmpty()
                    for (packageName in packages) {
                        val label = try {
                            context.packageManager.getApplicationLabel(
                                context.packageManager.getApplicationInfo(packageName, 0),
                            ).toString()
                        } catch (_: PackageManager.NameNotFoundException) {
                            packageName
                        }
                        names.add("$label ($packageName)")
                    }
                }
            }
            val link = manager.getLinkProperties(network)
            if (link?.interfaceName != null) names.add("interface ${link.interfaceName}")
        }
        if (names.isEmpty() && packageInstalled(context, "ch.privadovpn.android")) {
            names.add("PrivadoVPN (ch.privadovpn.android)")
        }
        return if (names.isEmpty()) "VPN active, app name unavailable" else names.joinToString(", ")
    }

    private fun requestWifi(manager: ConnectivityManager, notVpn: Boolean): Network? {
        val builder = NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
        if (notVpn) builder.addCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
        else builder.removeCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
        val latch = CountDownLatch(1)
        var found: Network? = null
        val callback = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                found = network
                latch.countDown()
            }
        }
        return try {
            manager.requestNetwork(builder.build(), callback)
            latch.await(1500, TimeUnit.MILLISECONDS)
            found
        } catch (_: Exception) {
            null
        } finally {
            try {
                manager.unregisterNetworkCallback(callback)
            } catch (_: Exception) {
            }
        }
    }

    private fun packageInstalled(context: Context, packageName: String): Boolean {
        return try {
            context.packageManager.getApplicationInfo(packageName, 0)
            true
        } catch (_: Exception) {
            false
        }
    }
}
