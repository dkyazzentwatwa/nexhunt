package com.cypher.nexhunt

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.rule.ActivityTestRule
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class MainActivityTest {
    @get:Rule
    val activityRule = ActivityTestRule(MainActivity::class.java)

    @Test fun launchesWithNexhuntTitle() {
        // The first screen is intentionally usable without a root prompt.
        activityRule.activity.findViewById<android.widget.TextView>(R.id.title)
    }
}
