package com.cypher.nexhunt

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import com.cypher.nexhunt.ui.NexhuntApp
import com.cypher.nexhunt.ui.theme.NexhuntTheme

class MainActivity : ComponentActivity() {
    private val viewModel: NexhuntViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        requestStoragePermissionIfNeeded()
        setContent {
            NexhuntTheme {
                NexhuntApp(viewModel)
            }
        }
    }

    // Report sharing writes/reads files under /sdcard; ask once, non-blocking.
    private fun requestStoragePermissionIfNeeded() {
        if (Build.VERSION.SDK_INT in 23..28 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.WRITE_EXTERNAL_STORAGE)
            != PackageManager.PERMISSION_GRANTED
        ) {
            ActivityCompat.requestPermissions(
                this, arrayOf(Manifest.permission.WRITE_EXTERNAL_STORAGE), 40,
            )
        }
    }
}
