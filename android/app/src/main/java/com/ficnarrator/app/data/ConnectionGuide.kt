package com.ficnarrator.app.data

object ConnectionGuide {
    fun showVpnBanner(connected: Boolean, vpnActive: Boolean, alreadyShown: Boolean): Boolean {
        if (connected || alreadyShown || !vpnActive) return false
        return true
    }

    fun shouldReuseConnection(paired: Boolean, lastContactFresh: Boolean): Boolean {
        return paired && lastContactFresh
    }
}
