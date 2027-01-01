package com.ficnarrator.app.data

import android.content.Context
import android.content.pm.PackageManager
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.os.Build
import okhttp3.Dns
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okio.Buffer
import java.io.File
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.InetSocketAddress
import java.net.Proxy
import java.net.Socket
import java.net.URL
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import javax.net.SocketFactory

object LanHttp {
    const val VPN_GUIDANCE =
        "A VPN app is routing Fic Narrator's traffic. Open your VPN app (e.g. PrivadoVPN) > Settings > Split tunneling and add Fic Narrator, or enable Allow LAN."
    const val TAILSCALE_GUIDANCE =
        "If the home Wi-Fi stays blocked, install Tailscale on the phone and the PC, sign in to the same account, and use the PC Tailscale address."

    @Volatile var lastStrategy: String = "default"
        private set
    @Volatile var lastError: String = ""
        private set
    @Volatile var progress: String = ""
        private set
    @Volatile private var appContext: Context? = null
    @Volatile private var watching = false
    private val hosts = linkedSetOf<String>()
    @Volatile private var tunnelBase: String = ""

    fun rememberTunnel(url: String) {
        tunnelBase = PcEndpoint.normalize(url)
        hostOf(tunnelBase)?.let { host ->
            synchronized(hosts) { hosts.add(host) }
        }
    }
    private val strategyByKind = ConcurrentHashMap<String, String>()

    fun start(context: Context) {
        appContext = context.applicationContext
        if (watching) return
        watching = true
        val manager = context.applicationContext.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val callback = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) = reprobe()
            override fun onLost(network: Network) = reprobe()
        }
        try {
            manager.registerDefaultNetworkCallback(callback)
        } catch (_: Exception) {
            watching = false
        }
    }

    fun reprobe() {
        lastStrategy = "default"
        strategyByKind.clear()
        noteProgress("Network changed. The next PC request will try each connection again.")
    }

    fun rememberHosts(urls: List<String>) {
        synchronized(hosts) {
            urls.mapNotNull { hostOf(it) }.forEach { hosts.add(it) }
        }
    }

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

    fun defaultClient(): OkHttpClient = baseBuilder(4).build()

    fun streamingClient(): OkHttpClient {
        val context = appContext
        val strategy = lastStrategy
        if (context != null && strategy.startsWith("wifi")) {
            wifiClient(context, bind = strategy.contains("bind"))?.let { return it }
        }
        return defaultClient()
    }

    fun execute(request: Request, readSeconds: Long = 30): Pair<Int, String> {
        val context = appContext
        val kind = requestKind(request)
        val failures = mutableListOf<String>()
        val repeatable = repeatable(request)
        for (target in targets(repeatable)) {
            for (strategy in strategiesFor(context, target)) {
                noteProgress("Trying $strategy for $kind to ${target.url.host}…")
                try {
                    val result = executeOnce(context, strategy, target, readSeconds)
                    remember(strategy)
                    strategyByKind[kind] = strategy
                    return result
                } catch (error: Exception) {
                    val line = "$strategy ${target.url.host}: ${error.javaClass.simpleName}: ${error.message ?: "no message"}"
                    failures.add(line)
                    rememberError(line)
                }
            }
        }
        var detail = failures.joinToString("\n").ifBlank { "No connection strategy could reach the PC" }
        if (context != null && vpnBlocked(context, failures)) {
            detail += "\n$VPN_GUIDANCE\n$TAILSCALE_GUIDANCE"
        }
        rememberError(detail)
        throw ApiException(detail)
    }

    fun download(request: Request, dest: File, onHttpError: (Int) -> Unit) {
        val (code, _) = execute(request)
        if (code !in 200..299) onHttpError(code)
        // execute() already consumed the body for text calls. Downloads use a streaming path.
    }

    fun downloadBytes(request: Request, dest: File, onHttpError: (Int) -> Unit) {
        val context = appContext
        val failures = mutableListOf<String>()
        for (strategy in strategyOrder(context)) {
            try {
                val client = clientFor(context, strategy) ?: continue
                client.newCall(request).execute().use { response ->
                    if (!response.isSuccessful) onHttpError(response.code)
                    dest.parentFile?.mkdirs()
                    dest.outputStream().use { out -> response.body?.byteStream()?.copyTo(out) }
                    remember(strategy)
                    strategyByKind["download"] = strategy
                    return
                }
            } catch (error: Exception) {
                failures.add("$strategy: ${error.javaClass.simpleName}: ${error.message ?: "no message"}")
            }
        }
        if (context != null) {
            try {
                downloadOpen(context, request, dest, onHttpError)
                remember("wifi-open")
                strategyByKind["download"] = "wifi-open"
                return
            } catch (error: Exception) {
                failures.add("wifi-open: ${error.javaClass.simpleName}: ${error.message ?: "no message"}")
            }
        }
        val detail = failures.joinToString("\n").ifBlank { "Download failed" }
        rememberError(detail)
        throw ApiException(detail)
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
            strategyByKind.entries.sortedBy { it.key }.forEach { (kind, strategy) ->
                appendLine("Strategy for $kind: $strategy")
            }
            if (progress.isNotBlank()) appendLine("Last attempt: $progress")
            if (lastError.isNotBlank()) appendLine("Last HTTP error: $lastError")
            appendLine("ACCESS_NETWORK_STATE declared: yes")
            appendLine("CHANGE_NETWORK_STATE declared: yes")
        }.trimEnd()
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
                    context.packageManager.getPackagesForUid(uid).orEmpty().forEach { packageName ->
                        val label = try {
                            context.packageManager.getApplicationLabel(context.packageManager.getApplicationInfo(packageName, 0)).toString()
                        } catch (_: PackageManager.NameNotFoundException) {
                            packageName
                        }
                        names.add("$label ($packageName)")
                    }
                }
            }
        }
        if (names.isEmpty() && packageInstalled(context, "ch.privadovpn.android")) {
            names.add("PrivadoVPN (ch.privadovpn.android)")
        }
        return if (names.isEmpty()) "VPN active, app name unavailable" else names.joinToString(", ")
    }

    private fun executeOnce(context: Context?, strategy: String, request: Request, readSeconds: Long): Pair<Int, String> {
        if (strategy == "wifi-open") {
            if (context == null) throw ApiException("wifi-open needs the app context")
            return wifiOpen(context, request, readSeconds)
        }
        val client = clientFor(context, strategy, readSeconds) ?: throw ApiException("$strategy is not available")
        client.newCall(request).execute().use { response ->
            return response.code to response.body?.string().orEmpty()
        }
    }

    private fun clientFor(context: Context?, strategy: String, readSeconds: Long = 30): OkHttpClient? {
        return when (strategy) {
            "default" -> if (readSeconds <= 30) defaultClient() else baseBuilder(4, readSeconds).build()
            "wifi" -> context?.let { wifiClient(it, bind = false, readSeconds) }
            "wifi-bind" -> context?.let { wifiClient(it, bind = true, readSeconds) }
            else -> null
        }
    }

    private fun strategyOrder(context: Context?): List<String> {
        val strategies = mutableListOf<String>()
        val remembered = lastStrategy
        if (remembered.isNotBlank()) strategies.add(remembered)
        if (context != null && vpnActive(context)) {
            strategies.addAll(listOf("wifi", "wifi-bind", "wifi-open", "default"))
        } else {
            strategies.addAll(listOf("default", "wifi", "wifi-bind", "wifi-open"))
        }
        return strategies.distinct()
    }

    private fun strategiesFor(context: Context?, request: Request): List<String> {
        if (request.url.host.contains("trycloudflare.com")) return listOf("default")
        return strategyOrder(context)
    }

    private fun targets(request: Request): List<Request> {
        val original = request.url.host
        val tunnelHost = hostOf(tunnelBase)
        val extras = synchronized(hosts) { hosts.filter { it != original && it != tunnelHost } }
        val rewritten = extras.map { host ->
            request.newBuilder().url(request.url.newBuilder().host(host).build()).build()
        }
        val tunnel = if (tunnelBase.startsWith("https://") && original != tunnelHost) {
            val path = request.url.encodedPath
            val query = request.url.encodedQuery
            val joined = tunnelBase.trimEnd('/') + path + if (query.isNullOrBlank()) "" else "?$query"
            listOf(request.newBuilder().url(joined).build())
        } else {
            emptyList()
        }
        // LAN first with the original request, then other LAN hosts, then the tunnel.
        return if (original == tunnelHost) listOf(request) else listOf(request) + rewritten + tunnel
    }

    private fun wifiClient(context: Context, bind: Boolean, readSeconds: Long = 30): OkHttpClient? {
        val network = wifiNetwork(context) ?: return null
        return try {
            val factory = if (bind) BindSocketFactory(network) else network.socketFactory
            baseBuilder(4, readSeconds).socketFactory(factory).dns(wifiDns(network)).build()
        } catch (error: Exception) {
            rememberError("wifi: ${error.javaClass.simpleName}: ${error.message ?: "no message"}")
            null
        }
    }

    private fun wifiOpen(context: Context, request: Request, readSeconds: Long = 30): Pair<Int, String> {
        val network = wifiNetwork(context) ?: throw ApiException("no Wi-Fi network is available")
        val connection = network.openConnection(URL(request.url.toString())) as HttpURLConnection
        connection.connectTimeout = 4000
        connection.readTimeout = if (readSeconds > 30) (readSeconds * 1000).toInt() else 15000
        connection.requestMethod = request.method
        connection.useCaches = false
        request.header("Authorization")?.let { connection.setRequestProperty("Authorization", it) }
        val body = request.body
        if (body != null) {
            connection.doOutput = true
            connection.setRequestProperty("Content-Type", body.contentType()?.toString() ?: "application/json")
            val buffer = Buffer()
            body.writeTo(buffer)
            connection.outputStream.use { it.write(buffer.readByteArray()) }
        }
        return try {
            val code = connection.responseCode
            val stream = if (code in 200..299) connection.inputStream else connection.errorStream
            code to (stream?.bufferedReader()?.use { it.readText() }.orEmpty())
        } finally {
            connection.disconnect()
        }
    }

    private fun downloadOpen(context: Context, request: Request, dest: File, onHttpError: (Int) -> Unit) {
        val network = wifiNetwork(context) ?: throw ApiException("no Wi-Fi network is available")
        val connection = network.openConnection(URL(request.url.toString())) as HttpURLConnection
        connection.connectTimeout = 4000
        connection.readTimeout = 30000
        request.header("Authorization")?.let { connection.setRequestProperty("Authorization", it) }
        try {
            val code = connection.responseCode
            if (code !in 200..299) onHttpError(code)
            dest.parentFile?.mkdirs()
            connection.inputStream.use { input -> dest.outputStream().use { input.copyTo(it) } }
        } finally {
            connection.disconnect()
        }
    }

    private fun vpnBlocked(context: Context, failures: List<String>): Boolean {
        if (!vpnActive(context)) return false
        return failures.any { "10." in it || "100." in it || "EPERM" in it }
    }

    private fun repeatable(request: Request): Request {
        val body = request.body ?: return request
        val buffer = Buffer()
        body.writeTo(buffer)
        val bytes = buffer.readByteArray()
        val rebuilt = bytes.toRequestBody(body.contentType())
        return request.newBuilder().method(request.method, rebuilt).build()
    }

    private fun requestKind(request: Request): String {
        val path = request.url.encodedPath
        return when {
            path.contains("/api/pair") -> "pairing"
            path.contains("/api/live") || path.contains("/api/status") || path.contains("/api/health") -> "status"
            path.contains("/api/fics") && request.method == "POST" -> "add"
            path.contains("/preview") -> "preview"
            path.contains("/api/jobs") -> "jobs"
            path.contains("/download") || path.contains("/audio") -> "audio"
            else -> path
        }
    }

    private fun hostOf(url: String): String? {
        return try {
            URL(if (url.startsWith("http")) url else "http://$url").host
        } catch (_: Exception) {
            null
        }
    }

    private fun wifiDns(network: Network): Dns = object : Dns {
        override fun lookup(hostname: String): List<InetAddress> {
            return try {
                network.getAllByName(hostname).toList()
            } catch (_: Exception) {
                Dns.SYSTEM.lookup(hostname)
            }
        }
    }

    private fun baseBuilder(connectSeconds: Long, readSeconds: Long = 30): OkHttpClient.Builder {
        return OkHttpClient.Builder()
            .proxy(Proxy.NO_PROXY)
            .connectTimeout(connectSeconds, TimeUnit.SECONDS)
            .readTimeout(readSeconds, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
    }

    private fun wifiNetwork(context: Context): Network? {
        val manager = context.applicationContext.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val existing = manager.allNetworks.firstOrNull { network ->
            val caps = manager.getNetworkCapabilities(network) ?: return@firstOrNull false
            caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) && !caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
        }
        if (existing != null) return existing
        return requestWifi(manager)
    }

    private fun requestWifi(manager: ConnectivityManager): Network? {
        val request = NetworkRequest.Builder()
            .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
            .addCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
            .build()
        val latch = CountDownLatch(1)
        var found: Network? = null
        val callback = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) {
                found = network
                latch.countDown()
            }
        }
        return try {
            manager.requestNetwork(request, callback)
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

    private class BindSocketFactory(private val network: Network) : SocketFactory() {
        override fun createSocket(): Socket {
            val socket = Socket()
            network.bindSocket(socket)
            return socket
        }
        override fun createSocket(host: String, port: Int): Socket = connect(InetSocketAddress(host, port))
        override fun createSocket(host: String, port: Int, localHost: InetAddress, localPort: Int): Socket = connect(InetSocketAddress(host, port))
        override fun createSocket(host: InetAddress, port: Int): Socket = connect(InetSocketAddress(host, port))
        override fun createSocket(address: InetAddress, port: Int, localAddress: InetAddress, localPort: Int): Socket = connect(InetSocketAddress(address, port))
        private fun connect(address: InetSocketAddress): Socket {
            val socket = createSocket()
            socket.connect(address, 4000)
            return socket
        }
    }
}
