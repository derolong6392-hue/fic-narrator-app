package com.ficnarrator.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bedtime
import androidx.compose.material.icons.filled.Forward10
import androidx.compose.material.icons.filled.LibraryBooks
import androidx.compose.material.icons.filled.Link
import androidx.compose.material.icons.filled.MenuBook
import androidx.compose.material.icons.filled.MonitorHeart
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.RecordVoiceOver
import androidx.compose.material.icons.filled.Replay10
import androidx.compose.material.icons.filled.SkipNext
import androidx.compose.material.icons.filled.SkipPrevious
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp

@Composable
fun CoverMark(icon: ImageVector = Icons.Default.MenuBook) {
    Box(
        Modifier.size(56.dp).clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.primary),
        contentAlignment = Alignment.Center,
    ) {
        Icon(icon, contentDescription = null, tint = MaterialTheme.colorScheme.onPrimary)
    }
}

@Composable
fun StatusChip(label: String) {
    AssistChip(onClick = {}, label = { Text(label) })
}

@Composable
fun EmptyState(title: String, body: String, icon: ImageVector = Icons.Default.MenuBook) {
    Card(
        Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    ) {
        Column(Modifier.padding(24.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Icon(icon, contentDescription = null, tint = MaterialTheme.colorScheme.primary)
            Text(title, style = MaterialTheme.typography.titleMedium)
            Text(body, style = MaterialTheme.typography.bodyMedium)
        }
    }
}

@Composable
fun FicCoverCard(
    title: String,
    author: String,
    chapters: Int,
    detail: String,
    onOpen: () -> Unit,
) {
    Card(
        Modifier.fillMaxWidth().clickable(onClick = onOpen),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    ) {
        Row(Modifier.padding(16.dp), horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            CoverMark()
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(title, style = MaterialTheme.typography.titleMedium)
                Text(author, style = MaterialTheme.typography.bodyMedium)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    StatusChip("$chapters chapters")
                    if (detail.isNotBlank()) StatusChip(detail)
                }
            }
        }
    }
}

@Composable
fun MiniPlayerBar(title: String, subtitle: String, playing: Boolean, onToggle: () -> Unit, onOpen: () -> Unit) {
    Card(
        Modifier.fillMaxWidth().clickable(onClick = onOpen),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
    ) {
        Row(
            Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            CoverMark()
            Column(Modifier.weight(1f)) {
                Text(title, style = MaterialTheme.typography.titleMedium, maxLines = 1)
                Text(subtitle, style = MaterialTheme.typography.bodySmall, maxLines = 1)
            }
            FilledIconButton(onClick = onToggle) {
                Icon(if (playing) Icons.Default.Pause else Icons.Default.PlayArrow, contentDescription = "Play or pause")
            }
        }
    }
}

@Composable
fun PlayerTransport(
    title: String,
    chapter: String,
    positionMs: Long,
    durationMs: Long,
    playing: Boolean,
    partsReady: String,
    progress: Float,
    onSeek: (Long) -> Unit,
    onToggle: () -> Unit,
    onBack: () -> Unit,
    onForward: () -> Unit,
    onPreviousChapter: () -> Unit,
    onNextChapter: () -> Unit,
) {
    val duration = durationMs.coerceAtLeast(1)
    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(title, style = MaterialTheme.typography.headlineSmall)
        Text(chapter, style = MaterialTheme.typography.titleMedium)
        if (partsReady.isNotBlank()) {
            LinearProgressIndicator(progress = { progress }, modifier = Modifier.fillMaxWidth())
            Text(partsReady, style = MaterialTheme.typography.bodySmall)
        }
        Slider(
            value = positionMs.toFloat().coerceIn(0f, duration.toFloat()),
            onValueChange = { onSeek(it.toLong()) },
            valueRange = 0f..duration.toFloat(),
        )
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(formatClock(positionMs), style = MaterialTheme.typography.bodySmall)
            Text(formatClock(durationMs), style = MaterialTheme.typography.bodySmall)
        }
        Row(
            Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceEvenly,
        ) {
            IconButton(onClick = onPreviousChapter) { Icon(Icons.Default.SkipPrevious, contentDescription = "Previous chapter") }
            IconButton(onClick = onBack) { Icon(Icons.Default.Replay10, contentDescription = "Back 10 seconds") }
            FilledIconButton(onClick = onToggle, modifier = Modifier.size(72.dp), shape = CircleShape) {
                Icon(
                    if (playing) Icons.Default.Pause else Icons.Default.PlayArrow,
                    contentDescription = "Play or pause",
                    modifier = Modifier.size(36.dp),
                )
            }
            IconButton(onClick = onForward) { Icon(Icons.Default.Forward10, contentDescription = "Forward 10 seconds") }
            IconButton(onClick = onNextChapter) { Icon(Icons.Default.SkipNext, contentDescription = "Next chapter") }
        }
    }
}

@Composable
fun SleepRow(selectedMinutes: Int?, untilChapterEnd: Boolean, onMinutes: (Int) -> Unit, onChapterEnd: () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Default.Bedtime, contentDescription = "Sleep timer", tint = MaterialTheme.colorScheme.primary)
            listOf(0, 15, 30).forEach { minutes ->
                androidx.compose.material3.FilterChip(
                    selected = if (minutes == 0) selectedMinutes == null && !untilChapterEnd else selectedMinutes == minutes,
                    onClick = { onMinutes(minutes) },
                    label = { Text(if (minutes == 0) "Off" else "${minutes}m") },
                )
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            androidx.compose.material3.FilterChip(
                selected = selectedMinutes == 45,
                onClick = { onMinutes(45) },
                label = { Text("45m") },
            )
            androidx.compose.material3.FilterChip(
                selected = untilChapterEnd,
                onClick = onChapterEnd,
                label = { Text("End of chapter") },
            )
        }
    }
}

@Composable
fun AppBottomBar(selected: String, onSelect: (String) -> Unit) {
    NavigationBar(containerColor = MaterialTheme.colorScheme.surface) {
        listOf(
            Triple("library", "Library", Icons.Default.LibraryBooks),
            Triple("add", "Add", Icons.Default.Link),
            Triple("voices", "Voices", Icons.Default.RecordVoiceOver),
            Triple("status", "Status", Icons.Default.MonitorHeart),
        ).forEach { (route, label, icon) ->
            NavigationBarItem(
                selected = selected == route,
                onClick = { onSelect(route) },
                icon = { Icon(icon, contentDescription = null) },
                label = { Text(label) },
            )
        }
    }
}

fun formatClock(ms: Long): String {
    val total = (ms / 1000).coerceAtLeast(0)
    return "%d:%02d".format(total / 60, total % 60)
}

@Composable
fun SectionSpacer() {
    Spacer(Modifier.height(8.dp).width(1.dp))
}
