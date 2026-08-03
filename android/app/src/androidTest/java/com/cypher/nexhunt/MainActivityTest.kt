package com.cypher.nexhunt

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class MainActivityTest {
    @get:Rule
    val composeRule = createAndroidComposeRule<MainActivity>()

    // The app is intentionally usable with no root prompt: the Compose shell and its
    // bottom navigation render regardless of backend availability.
    @Test fun rendersBottomNavigation() {
        composeRule.onNodeWithText("Passive").assertIsDisplayed()
        composeRule.onNodeWithText("Home").assertIsDisplayed()
    }
}
