// main app interface

package com.example.howfar

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import com.example.howfar.ui.theme.HowfarTheme
import java.util.Locale

class MainActivity : ComponentActivity() {
    private val reloadHandler = Handler(Looper.getMainLooper())
    private var isRunning by mutableStateOf(false)
    private var runs by mutableStateOf<List<RunRecord>>(emptyList())
    private var pendingDeleteRunId by mutableStateOf<Long?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            val permissionLauncher = rememberLauncherForActivityResult(
                contract = ActivityResultContracts.RequestPermission(),
            ) { granted ->
                if (granted) {
                    startRun()
                }
            }

            HowfarTheme {
                Scaffold(modifier = Modifier.fillMaxSize()) { innerPadding ->
                    HowFarScreen(
                        isRunning = isRunning,
                        runs = runs,
                        onStartRun = {
                            if (hasFineLocationPermission()) {
                                startRun()
                            } else {
                                permissionLauncher.launch(Manifest.permission.ACCESS_FINE_LOCATION)
                            }
                        },
                        onEndRun = { endRun() },
                        pendingDeleteRunId = pendingDeleteRunId,
                        onDeleteRun = { runId -> pendingDeleteRunId = runId },
                        onCancelDelete = { pendingDeleteRunId = null },
                        onConfirmDelete = { runId -> deleteRun(runId) },
                        modifier = Modifier.padding(innerPadding)
                    )
                }
            }
        }
    }

    override fun onResume() {
        super.onResume()
        isRunning = RunTrackingService.isRunActive
        loadRuns()
    }

    override fun onDestroy() {
        reloadHandler.removeCallbacksAndMessages(null)
        super.onDestroy()
    }

    private fun hasFineLocationPermission(): Boolean {
        return ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED
    }

    private fun startRun() {
        try {
            val intent = Intent(this, RunTrackingService::class.java).apply {
                action = RunTrackingService.ACTION_START
            }
            ContextCompat.startForegroundService(this, intent)
            isRunning = true
        } catch (error: Exception) {
            logFailure("start_service_failed", error)
        }
    }

    private fun endRun() {
        try {
            val intent = Intent(this, RunTrackingService::class.java).apply {
                action = RunTrackingService.ACTION_END
            }
            startService(intent)
            isRunning = false
            reloadHandler.postDelayed({ loadRuns() }, HISTORY_RELOAD_DELAY_MILLIS)
        } catch (error: Exception) {
            logFailure("end_service_failed", error)
        }
    }

    private fun loadRuns() {
        try {
            val database = RunDatabaseHelper.getInstance(this)
            database.pruneOldFailureLogs()
            runs = database.getRuns()
        } catch (error: Exception) {
            logFailure("load_run_history_failed", error)
        }
    }

    private fun deleteRun(runId: Long) {
        try {
            RunDatabaseHelper.getInstance(this).deleteRun(runId)
            pendingDeleteRunId = null
            loadRuns()
        } catch (error: Exception) {
            logFailure("delete_run_failed", error)
        }
    }

    private fun logFailure(event: String, throwable: Throwable? = null) {
        try {
            RunDatabaseHelper.getInstance(this).insertFailureLog(event, throwable)
        } catch (_: Exception) {
        }
    }

    companion object {
        private const val HISTORY_RELOAD_DELAY_MILLIS = 1_000L
    }
}

@androidx.compose.runtime.Composable
private fun HowFarScreen(
    isRunning: Boolean,
    runs: List<RunRecord>,
    onStartRun: () -> Unit,
    onEndRun: () -> Unit,
    pendingDeleteRunId: Long?,
    onDeleteRun: (Long) -> Unit,
    onCancelDelete: () -> Unit,
    onConfirmDelete: (Long) -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Button(
            onClick = onStartRun,
            enabled = !isRunning,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text("Start Run")
        }

        Button(
            onClick = onEndRun,
            enabled = isRunning,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text("End Run")
        }

        Text("Past Runs")

        LazyColumn(
            verticalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f),
        ) {
            items(runs) { run ->
                RunRow(
                    run = run,
                    isConfirmingDelete = pendingDeleteRunId == run.id,
                    onDeleteRun = onDeleteRun,
                    onCancelDelete = onCancelDelete,
                    onConfirmDelete = onConfirmDelete,
                )
                HorizontalDivider()
            }
        }
    }
}

@androidx.compose.runtime.Composable
private fun RunRow(
    run: RunRecord,
    isConfirmingDelete: Boolean,
    onDeleteRun: (Long) -> Unit,
    onCancelDelete: () -> Unit,
    onConfirmDelete: (Long) -> Unit,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            text = "${formatMiles(run.distanceMeters)}  ${formatElapsedTime(run.elapsedMillis)}  ${formatMph(run.distanceMeters, run.elapsedMillis)}",
            fontSize = HISTORY_TEXT_SIZE,
            modifier = Modifier.weight(1f),
        )

        if (isConfirmingDelete) {
            TextButton(onClick = { onConfirmDelete(run.id) }) {
                Text("confirm", fontSize = HISTORY_TEXT_SIZE)
            }
            TextButton(onClick = onCancelDelete) {
                Text("cancel", fontSize = HISTORY_TEXT_SIZE)
            }
        } else {
            Text(
                text = "x",
                fontSize = HISTORY_TEXT_SIZE,
                modifier = Modifier.clickable { onDeleteRun(run.id) },
            )
        }
    }
}

private fun formatMiles(distanceMeters: Double): String {
    val miles = distanceMeters / 1609.344
    return String.format(Locale.US, "%.2f mi", miles)
}

private fun formatMph(distanceMeters: Double, elapsedMillis: Long): String {
    if (elapsedMillis <= 0L) return "0.00 mph"

    val miles = distanceMeters / 1609.344
    val hours = elapsedMillis / 3_600_000.0
    return String.format(Locale.US, "%.2f mph", miles / hours)
}

private fun formatElapsedTime(elapsedMillis: Long): String {
    val totalSeconds = elapsedMillis / 1000
    val hours = totalSeconds / 3600
    val minutes = (totalSeconds % 3600) / 60
    val seconds = totalSeconds % 60

    return if (hours > 0) {
        String.format(Locale.US, "%d:%02d:%02d", hours, minutes, seconds)
    } else {
        String.format(Locale.US, "%d:%02d", minutes, seconds)
    }
}

private val HISTORY_TEXT_SIZE: TextUnit = 12.sp
