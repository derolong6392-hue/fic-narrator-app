package com.ficnarrator.app.data

import android.content.Context
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.floatPreferencesKey
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map

private val Context.dataStore by preferencesDataStore("fic_narrator")

class SessionStore(private val context: Context) {
    private val urlKey = stringPreferencesKey("server_url")
    private val tunnelKey = stringPreferencesKey("tunnel_url")
    private val channelKey = stringPreferencesKey("pair_channel")
    private val tokenKey = stringPreferencesKey("token")
    private val consentKey = booleanPreferencesKey("consent_seen")
    private val voiceKey = stringPreferencesKey("last_voice")
    private val speedKey = floatPreferencesKey("speed")

    val serverUrl: Flow<String> = context.dataStore.data.map { it[urlKey].orEmpty() }
    val token: Flow<String> = context.dataStore.data.map { it[tokenKey].orEmpty() }
    val consentSeen: Flow<Boolean> = context.dataStore.data.map { it[consentKey] ?: false }
    val lastVoiceId: Flow<String> = context.dataStore.data.map { it[voiceKey].orEmpty() }
    val speed: Flow<Float> = context.dataStore.data.map { it[speedKey] ?: 1.0f }

    suspend fun savePairing(url: String, token: String, tunnelUrl: String = "", channel: String = "") {
        context.dataStore.edit {
            val cleaned = url.trim().trimEnd('/')
            if (cleaned.contains("trycloudflare.com")) {
                it[tunnelKey] = cleaned
            } else if (cleaned.isNotBlank()) {
                it[urlKey] = cleaned
            }
            if (tunnelUrl.isNotBlank()) it[tunnelKey] = tunnelUrl.trim().trimEnd('/')
            if (channel.isNotBlank()) it[channelKey] = channel.trim()
            it[tokenKey] = token.trim()
        }
    }

    suspend fun saveTunnel(url: String) {
        context.dataStore.edit { it[tunnelKey] = url.trim().trimEnd('/') }
    }

    suspend fun clearPairing() {
        context.dataStore.edit {
            it.remove(urlKey)
            it.remove(tunnelKey)
            it.remove(channelKey)
            it.remove(tokenKey)
        }
    }

    suspend fun markConsentSeen() {
        context.dataStore.edit { it[consentKey] = true }
    }

    suspend fun saveVoice(id: String) {
        context.dataStore.edit { it[voiceKey] = id }
    }

    suspend fun saveSpeed(speed: Float) {
        context.dataStore.edit { it[speedKey] = speed }
    }

    suspend fun snapshot(): Pair<String, String> {
        val prefs = context.dataStore.data.first()
        val lan = prefs[urlKey].orEmpty()
        val tunnel = prefs[tunnelKey].orEmpty()
        return (lan.ifBlank { tunnel }) to prefs[tokenKey].orEmpty()
    }

    data class Pairing(val lanUrl: String, val tunnelUrl: String, val token: String, val channel: String)

    suspend fun pairing(): Pairing {
        val prefs = context.dataStore.data.first()
        return Pairing(
            lanUrl = prefs[urlKey].orEmpty(),
            tunnelUrl = prefs[tunnelKey].orEmpty(),
            token = prefs[tokenKey].orEmpty(),
            channel = prefs[channelKey].orEmpty(),
        )
    }

    suspend fun savePosition(ficId: String, chapter: Int, positionMs: Long) {
        context.dataStore.edit {
            it[intPreferencesKey("pos_ch_$ficId")] = chapter
            it[longPreferencesKey("pos_ms_$ficId")] = positionMs
        }
    }

    suspend fun loadPosition(ficId: String): Pair<Int, Long> {
        val prefs = context.dataStore.data.first()
        val chapter = prefs[intPreferencesKey("pos_ch_$ficId")] ?: 0
        val position = prefs[longPreferencesKey("pos_ms_$ficId")] ?: 0L
        return chapter to position
    }
}
