package com.ficnarrator.app.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val scheme = darkColorScheme(
    primary = Color(0xFFE8C27A),
    onPrimary = Color(0xFF1B1E27),
    secondary = Color(0xFF7EB6FF),
    background = Color(0xFF12141A),
    surface = Color(0xFF1B1E27),
    onBackground = Color(0xFFF3EDE2),
    onSurface = Color(0xFFF3EDE2),
    surfaceVariant = Color(0xFF262B38),
    onSurfaceVariant = Color(0xFFC9C2B6),
)

@Composable
fun FicNarratorTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = scheme, content = content)
}
