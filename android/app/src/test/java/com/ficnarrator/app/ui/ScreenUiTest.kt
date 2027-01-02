package com.ficnarrator.app.ui

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.getUnclippedBoundsInRoot
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.hasTestTag
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToNode
import androidx.compose.ui.unit.dp
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], qualifiers = "w360dp-h780dp")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class ScreenUiTest {
    @get:Rule
    val compose = createComposeRule()

    @Test
    fun bannerDoesNotBlockScrollingOrTaps() {
        var tapped = false
        compose.setContent {
            FicNarratorTheme {
                StatusBannerPreview(
                    status = "GPU detected. Voice model is not loaded yet.",
                    vpnBanner = true,
                    onScrollProbe = { tapped = true },
                )
            }
        }
        compose.onNodeWithTag("scroll-root").performScrollToNode(hasTestTag("vpn-banner"))
        compose.onNodeWithTag("vpn-banner").assertIsDisplayed()
        compose.onNodeWithTag("scroll-root").performScrollToNode(hasTestTag("still-tappable"))
        compose.onNodeWithTag("still-tappable").performClick()
        compose.onNodeWithText("Chapter 12").assertIsDisplayed()
        assertTrue(tapped)
    }

    @Test
    fun connectedStatusHidesTheVpnBanner() {
        compose.setContent {
            FicNarratorTheme {
                StatusBannerPreview(status = "Connected to the PC.", vpnBanner = false)
            }
        }
        compose.onNodeWithText("Connected to the PC.").assertIsDisplayed()
        compose.onNodeWithTag("vpn-banner").assertDoesNotExist()
    }

    @Test
    fun siblingBlocksDoNotOverlap() {
        compose.setContent {
            FicNarratorTheme {
                StatusBannerPreview(status = "GPU detected. Voice model is ready.", vpnBanner = true)
            }
        }
        val status = compose.onNodeWithTag("status-card").getUnclippedBoundsInRoot()
        val banner = compose.onNodeWithTag("vpn-banner").getUnclippedBoundsInRoot()
        val form = compose.onNodeWithText("Fanfiction link").getUnclippedBoundsInRoot()
        assertFalse(overlaps(status, banner))
        assertFalse(overlaps(banner, form))
        assertTrue(banner.top >= status.bottom - 1.dp)
        assertTrue(form.top >= banner.bottom - 1.dp)
    }

    @Test
    fun statusCardAndBannerScrollWithThePage() {
        compose.setContent {
            FicNarratorTheme {
                StatusBannerPreview(status = "GPU detected. Voice model is ready.", vpnBanner = true)
            }
        }
        compose.onNodeWithTag("status-card").performScrollTo()
        val statusTop = compose.onNodeWithTag("status-card").getUnclippedBoundsInRoot().top
        compose.onNodeWithTag("vpn-banner").performScrollTo()
        val bannerTop = compose.onNodeWithTag("vpn-banner").getUnclippedBoundsInRoot().top
        compose.onNodeWithTag("status-card").performScrollTo()
        compose.onNodeWithTag("scroll-root").performScrollToNode(hasTestTag("still-tappable"))
        compose.waitForIdle()
        val statusGone = runCatching { compose.onNodeWithTag("status-card").assertIsDisplayed() }.isFailure
        val bannerGone = runCatching { compose.onNodeWithTag("vpn-banner").assertIsDisplayed() }.isFailure
        if (!statusGone) {
            assertTrue(compose.onNodeWithTag("status-card").getUnclippedBoundsInRoot().top < statusTop)
        }
        if (!bannerGone) {
            assertTrue(compose.onNodeWithTag("vpn-banner").getUnclippedBoundsInRoot().top < bannerTop)
        }
        assertTrue(statusGone || bannerGone || compose.onNodeWithTag("status-card").getUnclippedBoundsInRoot().top < statusTop)
    }

    private fun overlaps(a: androidx.compose.ui.unit.DpRect, b: androidx.compose.ui.unit.DpRect): Boolean {
        return a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top
    }
}
