package com.ficnarrator.app.data

import java.util.Base64
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.security.SecureRandom
import java.util.concurrent.TimeUnit
import javax.crypto.Cipher
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

object Rendezvous {
    val relays = listOf("https://ntfy.sh", "https://ntfy.adminforge.de")
    private const val ROUNDS = 120_000

    private val client = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS)
        .readTimeout(6, TimeUnit.SECONDS)
        .callTimeout(8, TimeUnit.SECONDS)
        .build()

    fun deriveKey(token: String, channel: String): ByteArray {
        val spec = PBEKeySpec(token.toCharArray(), channel.toByteArray(Charsets.UTF_8), ROUNDS, 256)
        return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded
    }

    fun decryptText(token: String, channel: String, message: String): String {
        val padded = message + "=".repeat((4 - message.length % 4) % 4)
        val raw = Base64.getUrlDecoder().decode(padded)
        val nonce = raw.copyOfRange(0, 12)
        val blob = raw.copyOfRange(12, raw.size)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, SecretKeySpec(deriveKey(token, channel), "AES"), GCMParameterSpec(128, nonce))
        return String(cipher.doFinal(blob), Charsets.UTF_8)
    }

    fun decrypt(token: String, channel: String, message: String): JSONObject {
        return JSONObject(decryptText(token, channel, message))
    }

    fun encryptForTest(token: String, channel: String, payload: String): String {
        val nonce = ByteArray(12).also { SecureRandom().nextBytes(it) }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, SecretKeySpec(deriveKey(token, channel), "AES"), GCMParameterSpec(128, nonce))
        return Base64.getUrlEncoder().withoutPadding().encodeToString(nonce + cipher.doFinal(payload.toByteArray()))
    }

    fun lookup(token: String, channel: String): String? {
        if (token.isBlank() || channel.isBlank()) return null
        for (relay in relays) {
            try {
                val request = Request.Builder()
                    .url("$relay/$channel/json?since=all")
                    .get()
                    .build()
                client.newCall(request).execute().use { response ->
                    if (!response.isSuccessful) return@use
                    val source = response.body?.source() ?: return@use
                    var latest = ""
                    while (true) {
                        val line = try {
                            source.readUtf8Line()
                        } catch (_: Exception) {
                            null
                        } ?: break
                        if (line.isBlank()) continue
                        val event = JSONObject(line)
                        if (event.optString("event") == "message") {
                            latest = event.optString("message")
                        }
                    }
                    if (latest.isNotBlank()) {
                        val url = decrypt(token, channel, latest).optString("url")
                        if (url.startsWith("https://")) return url.trimEnd('/')
                    }
                }
            } catch (_: Exception) {
                continue
            }
        }
        return null
    }
}
