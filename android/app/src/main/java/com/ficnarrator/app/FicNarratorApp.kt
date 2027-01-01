package com.ficnarrator.app

import android.app.Application
import com.ficnarrator.app.data.SessionStore

class FicNarratorApp : Application() {
    lateinit var store: SessionStore
        private set

    override fun onCreate() {
        super.onCreate()
        store = SessionStore(this)
        com.ficnarrator.app.data.LanHttp.start(this)
    }
}
