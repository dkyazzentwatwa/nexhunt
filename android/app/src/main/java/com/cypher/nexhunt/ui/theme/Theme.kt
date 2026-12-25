package com.cypher.nexhunt.ui.theme

import android.app.Activity
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.SideEffect
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.LocalView
import androidx.core.view.WindowCompat

// Nexhunt commits to a single dark, technical look (dynamic color off) for brand
// consistency across every device it runs on.
private val NexhuntColors = darkColorScheme(
    primary = Orange,
    onPrimary = OnOrange,
    primaryContainer = SurfaceVariant,
    onPrimaryContainer = OrangeBright,
    secondary = OrangeGlow,
    onSecondary = OnOrange,
    secondaryContainer = SurfaceVariant,
    onSecondaryContainer = OrangeGlow,
    tertiary = OrangeGlow,
    background = BgDeep,
    onBackground = TextPrimary,
    surface = Surface,
    onSurface = TextPrimary,
    surfaceVariant = SurfaceVariant,
    onSurfaceVariant = TextMuted,
    surfaceContainer = SurfaceElevated,
    surfaceContainerHigh = SurfaceVariant,
    outline = Outline,
    outlineVariant = Outline,
    error = Danger,
    onError = OnDanger,
)

@Composable
fun NexhuntTheme(content: @Composable () -> Unit) {
    // isSystemInDarkTheme() is read so the theme still recomposes correctly if the
    // system flips; the scheme itself is intentionally dark in both cases.
    @Suppress("UNUSED_VARIABLE") val dark = isSystemInDarkTheme()
    val view = LocalView.current
    if (!view.isInEditMode) {
        SideEffect {
            val window = (view.context as Activity).window
            window.statusBarColor = BgDeep.toArgb()
            window.navigationBarColor = BgDeep.toArgb()
            WindowCompat.getInsetsController(window, view).isAppearanceLightStatusBars = false
        }
    }
    MaterialTheme(
        colorScheme = NexhuntColors,
        typography = NexhuntTypography,
        content = content,
    )
}
