package com.ficnarrator.app.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PcEndpointTest {
    @Test
    fun rendezvousRoundTripUsesThePairingToken() {
        val token = "pair-token"
        val channel = "abcd1234abcd1234abcd1234abcd1234"
        val packed = Rendezvous.encryptForTest(token, channel, """{"url":"https://abc.trycloudflare.com"}""")
        val opened = Rendezvous.decryptText(token, channel, packed)
        assertTrue(opened.contains("https://abc.trycloudflare.com"))
    }

    @Test
    fun lanIsTriedBeforeTheTunnel() {
        val plan = PcEndpoint.plan("http://192.168.1.10:8787", "https://abc.trycloudflare.com")
        assertEquals(2, plan.size)
        assertTrue(plan[0].lan)
        assertEquals(2500, plan[0].connectMs)
        assertEquals("https://abc.trycloudflare.com", plan[1].baseUrl)
        assertFalse(plan[1].lan)
    }

    @Test
    fun tunnelUrlDoesNotGetTheLanPort() {
        assertEquals(
            "https://abc.trycloudflare.com",
            PcEndpoint.normalize("https://abc.trycloudflare.com"),
        )
    }

    @Test
    fun vpnBannerStaysHiddenWhileThePcAnswers() {
        assertFalse(ConnectionGuide.showVpnBanner(connected = true, vpnActive = true, alreadyShown = false))
        assertTrue(ConnectionGuide.showVpnBanner(connected = false, vpnActive = true, alreadyShown = false))
        assertFalse(ConnectionGuide.showVpnBanner(connected = false, vpnActive = true, alreadyShown = true))
        assertTrue(ConnectionGuide.shouldReuseConnection(paired = true, lastContactFresh = true))
    }

    @Test
    fun missingTunnelStillTriesLan() {
        val plan = PcEndpoint.plan("192.168.1.10", "")
        assertEquals(listOf("http://192.168.1.10:8787"), plan.map { it.baseUrl })
    }
}
