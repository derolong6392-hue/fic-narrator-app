package com.ficnarrator.app.ui

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class ScreenUiTest {
    @get:Rule
    val compose = createComposeRule()

    @Test
    fun bannerDoesNotBlockScrollingOrTaps() {
        var tapped = false
        compose.setContent {
            FicNarratorTheme(dynamicColor = false) {
                StatusBannerPreview(
                    status = "GPU detected. Voice model is not loaded yet.",
                    vpnBanner = true,
                    onScrollProbe = { tapped = true },
                )
            }
        }
        compose.onNodeWithTag("vpn-banner").assertIsDisplayed()
        compose.onNodeWithTag("still-tappable").performScrollTo().performClick()
        compose.onNodeWithText("Chapter 12").assertIsDisplayed()
        assertTrue(tapped)
    }

    @Test
    fun connectedStatusHidesTheVpnBanner() {
        compose.setContent {
            FicNarratorTheme(dynamicColor = false) {
                StatusBannerPreview(status = "Connected to the PC.", vpnBanner = false)
            }
        }
        compose.onNodeWithText("Connected to the PC.").assertIsDisplayed()
        compose.onNodeWithTag("vpn-banner").assertDoesNotExist()
    }
}
