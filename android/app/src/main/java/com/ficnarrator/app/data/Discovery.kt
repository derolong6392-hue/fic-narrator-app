package com.ficnarrator.app.data

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.wifi.WifiManager
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.NetworkInterface

data class DiscoveredPc(
    val name: String,
    val from: String,
    val port: Int,
    val urls: List<String>,
    val pairingOpen: Boolean,
)

object Discovery {
    private const val PORT = 8788
    private val QUERY = "FICNARRATOR?".toByteArray()

    suspend fun find(context: Context, timeoutMs: Int = 1800): List<DiscoveredPc> = withContext(Dispatchers.IO) {
        val wifi = context.applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager
        val lock = wifi.createMulticastLock("fic-narrator-discovery")
        lock.setReferenceCounted(false)
        lock.acquire()
        val found = linkedMapOf<String, DiscoveredPc>()
        try {
            DatagramSocket().use { socket ->
                socket.broadcast = true
                socket.soTimeout = timeoutMs
                val targets = broadcastAddresses()
                for (target in targets) {
                    socket.send(DatagramPacket(QUERY, QUERY.size, target, PORT))
                }
                val deadline = System.currentTimeMillis() + timeoutMs
                val buffer = ByteArray(4096)
                while (System.currentTimeMillis() < deadline) {
                    try {
                        val packet = DatagramPacket(buffer, buffer.size)
                        socket.receive(packet)
                        val text = String(packet.data, 0, packet.length)
                        val json = JSONObject(text)
                        if (json.optString("service") != "fic-narrator") continue
                        val urls = mutableListOf<String>()
                        val array = json.optJSONArray("urls")
                        if (array != null) {
                            for (index in 0 until array.length()) urls.add(array.getString(index))
                        }
                        val from = packet.address.hostAddress ?: continue
                        val port = json.optInt("port", 8787)
                        if (urls.none { it.contains(from) }) urls.add(0, "http://$from:$port")
                        found[from] = DiscoveredPc(
                            name = json.optString("name", "Fic Narrator"),
                            from = from,
                            port = port,
                            urls = urls.distinct(),
                            pairingOpen = json.optBoolean("pairing_open", false),
                        )
                    } catch (_: Exception) {
                        break
                    }
                }
            }
        } finally {
            if (lock.isHeld) lock.release()
        }
        found.values.toList()
    }

    fun networkSummary(context: Context): String {
        val manager = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val network = manager.activeNetwork ?: return "The phone has no network connection. Turn on Wi-Fi and join the same network as the PC."
        val caps = manager.getNetworkCapabilities(network) ?: return "The phone cannot tell which network it is using."
        return when {
            caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) -> "The phone is on Wi-Fi."
            caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN) -> "The phone is using a VPN. If the PC is on Tailscale, that can work. Otherwise turn the VPN off and use the same Wi-Fi as the PC."
            caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR) -> "The phone is on mobile data. Join the same Wi-Fi as the PC, or connect both devices to Tailscale."
            else -> "The phone is not on Wi-Fi. Join the same Wi-Fi as the PC."
        }
    }

    fun onWifi(context: Context): Boolean {
        val manager = context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager
        val network = manager.activeNetwork ?: return false
        val caps = manager.getNetworkCapabilities(network) ?: return false
        return caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) || caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN)
    }

    private fun broadcastAddresses(): List<InetAddress> {
        val addresses = mutableListOf(InetAddress.getByName("255.255.255.255"))
        try {
            val interfaces = NetworkInterface.getNetworkInterfaces() ?: return addresses
            for (network in interfaces) {
                if (!network.isUp || network.isLoopback) continue
                for (address in network.interfaceAddresses) {
                    val broadcast = address.broadcast ?: continue
                    addresses.add(broadcast)
                }
            }
        } catch (_: Exception) {
        }
        return addresses.distinct()
    }
}
