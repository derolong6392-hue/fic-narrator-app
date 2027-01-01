package com.ficnarrator.app.ui

import androidx.compose.ui.graphics.Color
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.pow

class ContrastTest {
    @Test
    fun themeTextMeetsWcagAa() {
        assertTrue(contrast(Cream, Ink) >= 4.5)
        assertTrue(contrast(Cream, Panel) >= 4.5)
        assertTrue(contrast(CreamMuted, Panel) >= 4.5)
        assertTrue(contrast(GoldInk, Gold) >= 4.5)
    }

    private fun contrast(foreground: Color, background: Color): Double {
        val lighter = maxOf(luminance(foreground), luminance(background))
        val darker = minOf(luminance(foreground), luminance(background))
        return (lighter + 0.05) / (darker + 0.05)
    }

    private fun luminance(color: Color): Double {
        fun channel(value: Float): Double {
            val scaled = value.toDouble()
            return if (scaled <= 0.03928) scaled / 12.92 else ((scaled + 0.055) / 1.055).pow(2.4)
        }
        return 0.2126 * channel(color.red) + 0.7152 * channel(color.green) + 0.0722 * channel(color.blue)
    }
}
