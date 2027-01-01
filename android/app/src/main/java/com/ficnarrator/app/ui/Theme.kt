package com.ficnarrator.app.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.graphics.Color
import androidx.compose.material3.LocalContentColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

val Ink = Color(0xFF101218)
val Panel = Color(0xFF1C2030)
val PanelRaised = Color(0xFF272C3D)
val Cream = Color(0xFFF7F3EA)
val CreamMuted = Color(0xFFD9D3C7)
val Gold = Color(0xFFE0BE74)
val GoldInk = Color(0xFF1A1408)

private val DarkColors = darkColorScheme(
    primary = Gold,
    onPrimary = GoldInk,
    secondary = Color(0xFFB7D4FF),
    onSecondary = Color(0xFF0C1A2E),
    background = Ink,
    onBackground = Cream,
    surface = Panel,
    onSurface = Cream,
    surfaceVariant = PanelRaised,
    onSurfaceVariant = CreamMuted,
    error = Color(0xFFFFB4AB),
    onError = Color(0xFF3B0907),
    outline = Color(0xFF8E897E),
)

private fun textStyle(size: Int, line: Int, weight: FontWeight, color: Color = Cream) = TextStyle(
    fontFamily = FontFamily.SansSerif,
    fontWeight = weight,
    fontSize = size.sp,
    lineHeight = line.sp,
    color = color,
)

private val AppTypography = Typography(
    headlineSmall = textStyle(24, 32, FontWeight.SemiBold),
    titleLarge = textStyle(22, 28, FontWeight.SemiBold),
    titleMedium = textStyle(16, 24, FontWeight.Medium),
    bodyLarge = textStyle(16, 24, FontWeight.Normal),
    bodyMedium = textStyle(14, 20, FontWeight.Normal),
    bodySmall = textStyle(12, 16, FontWeight.Normal, CreamMuted),
    labelLarge = textStyle(14, 20, FontWeight.Medium),
)

@Composable
fun FicNarratorTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = DarkColors, typography = AppTypography) {
        CompositionLocalProvider(LocalContentColor provides Cream) {
            Surface(color = Ink, contentColor = Cream, content = content)
        }
    }
}
