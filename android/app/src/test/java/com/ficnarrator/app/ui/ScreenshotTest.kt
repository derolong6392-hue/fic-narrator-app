package com.ficnarrator.app.ui

import android.graphics.Bitmap
import android.graphics.Canvas
import androidx.activity.ComponentActivity
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performScrollToNode
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], qualifiers = "w360dp-h780dp-420dpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class ScreenshotTest {
    @get:Rule
    val compose = createAndroidComposeRule<ComponentActivity>()

    @Test
    fun captureMainScreens() {
        val names = listOf("pairing", "add", "add-scrolled", "library", "fic", "player", "voices", "approval", "status", "vpn")
        var index by mutableIntStateOf(0)
        compose.setContent {
            FicNarratorTheme {
                when (names[index]) {
                    "pairing" -> PairingPreview()
                    "add" -> AddPreview()
                    "add-scrolled" -> AddPreview(scrolled = true)
                    "library" -> LibraryPreview()
                    "fic" -> FicPreview()
                    "player" -> PlayerPreview()
                    "voices" -> VoicesPreview()
                    "approval" -> ApprovalPreview()
                    "status" -> StatusPreview()
                    "vpn" -> StatusBannerPreview("PC is off or Fic Narrator isn't running.", vpnBanner = true)
                    else -> StatusBannerPreview("GPU detected. Voice model is not loaded yet.", vpnBanner = false)
                }
            }
        }
        val dir = File("/opt/cursor/artifacts")
        dir.mkdirs()
        names.forEachIndexed { shot, name ->
            index = shot
            compose.waitForIdle()
            if (name == "add-scrolled") {
                compose.onNodeWithTag("scroll-root").performScrollToNode(hasTestTag("form-end"))
                compose.waitForIdle()
            }
            val view = compose.activity.window.decorView
            val bitmap = Bitmap.createBitmap(view.width.coerceAtLeast(1), view.height.coerceAtLeast(1), Bitmap.Config.ARGB_8888)
            view.draw(Canvas(bitmap))
            File(dir, "screen-$name.png").outputStream().use { out ->
                bitmap.compress(Bitmap.CompressFormat.PNG, 100, out)
            }
        }
    }
}
