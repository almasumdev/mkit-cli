package mkit.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.graphics.painter.Painter
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.LineBreak
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp

/*
 * The required update: a full screen shown only when the app's minimum build is set and this build
 * is below it (docs/ui-guide ?page=update-states, frames 22 to 28). The middle (mark, title, line,
 * the two versions) is centred and scrolls when it does not fit, with a line under it. The button
 * and the note under it are pinned at the foot and never scroll away; the note wraps in full.
 * The kit holds no update logic: the app drives [RequiredUi] and answers the callbacks.
 */

/** What the one button of the required update screen is doing. */
sealed interface RequiredUi {
    /** Nothing started: the Update button. */
    object Start : RequiredUi

    /** Update tapped, Play has not begun: a spinner, "Starting the download". */
    object Starting : RequiredUi

    /** The download runs. [percent] null means Play has not said the size yet. */
    data class Downloading(val percent: Int?) : RequiredUi

    /** The download landed: the Restart now button. */
    object Ready : RequiredUi

    /** The restart is under way: a spinner, "Installing". */
    object Installing : RequiredUi

    /** The download stopped: Try again with the reason under it. */
    object Failed : RequiredUi

    /** Play cannot update inside the app on this phone: Open Google Play. */
    object PlayCannot : RequiredUi
}

/**
 * The words of the required update screen. [body] and the two app-name notes take the app name.
 * [downloading] makes "Downloading 45%" from the percent (null: "Downloading...").
 */
@Immutable
class RequiredUpdateLabels(
    val title: String,
    val body: (appName: String) -> String,
    val onThisPhone: String,
    val newVersion: String,
    val newTag: String,
    val update: String,
    val starting: String,
    val downloading: (percent: Int?) -> String,
    val restartNow: String,
    val installing: String,
    val tryAgain: String,
    val openPlay: String,
    /** Under the button when ready: "Demo closes and opens again". */
    val readyNote: (appName: String) -> String,
    /** Under the button while installing: "Demo opens again by itself". */
    val installingNote: (appName: String) -> String,
    /** Under Try again, with an error icon: "Download stopped. Check your connection." */
    val failedNote: String,
    /** Under Open Google Play: "Tap Update there, then come back". */
    val playNote: String,
)

private val BadgeSize = 28.dp
private val MarkSize = 80.dp
private val CardCorner = 14.dp
private val ButtonCorner = 26.dp

/**
 * The full screen of a required update. Back does nothing here and taps cannot reach what is under
 * it; the app also blocks Back (the kit has no back handler) and shows this over everything.
 *
 *  - [mark] draws the app's mark (the same one About uses, longer side 80). With none, a plain
 *    primary disc stands in. The small update badge sits on its bottom end corner.
 *  - [newVersion] null hides the two version boxes.
 *  - [note] is the line under the button for Start, Starting and Downloading ("12.4 MB from Google
 *    Play", "5.6 of 12.4 MB"); the app formats it, null leaves the line empty. The other states use
 *    the words in [labels].
 *  - [onUpdate]: Start and Failed. [onRestart]: Ready. [onOpenPlay]: PlayCannot.
 *  - [playMark] is Google's own Play mark (a painter of the app's drawable), drawn as it is, untinted,
 *    inline before "Open Google Play". Null leaves the label alone.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun RequiredUpdateScreen(
    state: RequiredUi,
    labels: RequiredUpdateLabels,
    appName: String,
    currentVersion: String,
    newVersion: String?,
    onUpdate: () -> Unit,
    onOpenPlay: () -> Unit,
    onRestart: () -> Unit,
    modifier: Modifier = Modifier,
    mark: (@Composable () -> Unit)? = null,
    note: String? = null,
    playMark: Painter? = null,
) {
    val c = Kit.colors
    val type = Kit.type
    Column(
        modifier
            .fillMaxSize()
            .background(c.page)
            // Swallows taps so nothing under the screen can be reached.
            .pointerInput(Unit) { detectTapGestures { } }
            .windowInsetsPadding(WindowInsets.safeDrawing),
    ) {
        BoxWithConstraints(Modifier.weight(1f).fillMaxWidth()) {
            val viewport = maxHeight
            val scroll = rememberScrollState()
            val scrolls = scroll.canScrollForward || scroll.canScrollBackward
            Column(Modifier.fillMaxSize()) {
                Column(
                    Modifier
                        .weight(1f)
                        .fillMaxWidth()
                        .verticalScroll(scroll),
                ) {
                    // Centred in the free space; taller content scrolls instead of being cut.
                    Column(
                        Modifier
                            .fillMaxWidth()
                            .heightIn(min = viewport - (if (scrolls) 1.dp else 0.dp))
                            .padding(start = 20.dp, end = 20.dp, top = 16.dp, bottom = if (scrolls) 12.dp else 16.dp),
                        verticalArrangement = Arrangement.Center,
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Column(Modifier.widthIn(max = 420.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                            UpdateMark(mark)
                            Spacer(Modifier.height(24.dp))
                            Text(
                                text = labels.title,
                                modifier = Modifier.fillMaxWidth(),
                                style = type.dialogTitle.copy(
                                    fontSize = 19.sp,
                                    lineHeight = 24.sp,
                                    lineBreak = LineBreak.Heading,
                                ).kitText(),
                                color = c.ink,
                                textAlign = TextAlign.Center,
                            )
                            Spacer(Modifier.height(8.dp))
                            Text(
                                text = labels.body(appName),
                                modifier = Modifier.widthIn(max = 320.dp),
                                style = type.dialogBody.copy(
                                    fontSize = 13.sp,
                                    lineHeight = 19.sp,
                                    lineBreak = LineBreak.Heading,
                                ).kitText(),
                                color = c.sub,
                                textAlign = TextAlign.Center,
                            )
                            if (newVersion != null) {
                                Spacer(Modifier.height(22.dp))
                                VersionBoxes(labels, currentVersion, newVersion)
                            }
                        }
                    }
                }
                if (scrolls) {
                    Box(Modifier.fillMaxWidth().height(1.dp).background(c.edge))
                }
            }
        }
        // Pinned: the button and its line stay whole whatever the text size.
        Column(
            Modifier
                .fillMaxWidth()
                .padding(start = 20.dp, end = 20.dp, top = 16.dp, bottom = 18.dp),
        ) {
            RequiredButton(state, labels, onUpdate, onOpenPlay, onRestart, playMark)
            Spacer(Modifier.height(8.dp))
            RequiredNote(state, labels, appName, note)
        }
    }
}

/** The app's mark with the update badge on its bottom end corner. */
@Composable
private fun UpdateMark(mark: (@Composable () -> Unit)?) {
    val c = Kit.colors
    Box(Modifier.size(MarkSize), contentAlignment = Alignment.Center) {
        if (mark != null) {
            mark()
        } else {
            Box(Modifier.size(MarkSize).clip(CircleShape).background(c.wash))
        }
        Box(
            Modifier
                .align(Alignment.BottomEnd)
                .size(BadgeSize)
                .background(c.primary, CircleShape)
                .border(3.dp, c.page, CircleShape),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = KitIcons.updateDown,
                contentDescription = null,
                modifier = Modifier.size(16.dp),
                tint = c.onPrimary,
            )
        }
    }
}

/**
 * "On this phone" and "New version" side by side in one card, split by a hairline. When the longest
 * word of either side does not fit its half (big text, a long translation), the two sit one above the
 * other, split by a hairline across, so no word is cut inside.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun VersionBoxes(labels: RequiredUpdateLabels, current: String, new: String) {
    val c = Kit.colors
    val type = Kit.type
    val shape = RoundedCornerShape(CardCorner)
    val label = type.subtitle.copy(fontSize = 12.sp, lineHeight = 16.sp).kitText()
    val value = type.cardTitle.copy(lineHeight = 22.sp).kitText()
    val measurer = rememberTextMeasurer()
    val density = LocalDensity.current
    val newValue: @Composable () -> Unit = {
        FlowRow(
            modifier = Modifier.padding(top = 3.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.CenterHorizontally),
            verticalArrangement = Arrangement.spacedBy(4.dp),
            itemVerticalAlignment = Alignment.CenterVertically,
        ) {
            Text(text = new, style = value, color = c.ink, textAlign = TextAlign.Center)
            UpdateNewTag(labels.newTag)
        }
    }
    val oldBox: @Composable (Modifier) -> Unit = { m ->
        Column(m.padding(horizontal = 8.dp, vertical = 11.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(labels.onThisPhone, style = label, color = c.sub, textAlign = TextAlign.Center)
            Text(
                text = current,
                modifier = Modifier.padding(top = 3.dp),
                style = value.copy(fontWeight = FontWeight.SemiBold),
                color = c.sub,
                textAlign = TextAlign.Center,
            )
        }
    }
    val newBox: @Composable (Modifier) -> Unit = { m ->
        Column(m.padding(horizontal = 8.dp, vertical = 11.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(labels.newVersion, style = label, color = c.sub, textAlign = TextAlign.Center)
            newValue()
        }
    }
    BoxWithConstraints(Modifier.fillMaxWidth()) {
        val sideBySide = with(density) {
            val half = (constraints.maxWidth - 1.dp.roundToPx()) / 2 - 16.dp.roundToPx()
            val widest = maxOf(
                measurer.widestWord(listOf(labels.onThisPhone, labels.newVersion), label),
                measurer.widestWord(listOf(current, new), value.copy(fontWeight = FontWeight.SemiBold)),
            )
            widest <= half
        }
        if (sideBySide) {
            Row(
                Modifier
                    .fillMaxWidth()
                    .height(IntrinsicSize.Min)
                    .clip(shape)
                    .background(c.card)
                    .border(1.dp, c.edge, shape),
            ) {
                oldBox(Modifier.weight(1f))
                Box(Modifier.width(1.dp).fillMaxHeight().background(c.edge))
                newBox(Modifier.weight(1f))
            }
        } else {
            Column(
                Modifier
                    .fillMaxWidth()
                    .clip(shape)
                    .background(c.card)
                    .border(1.dp, c.edge, shape),
            ) {
                oldBox(Modifier.fillMaxWidth())
                Box(Modifier.fillMaxWidth().height(1.dp).background(c.edge))
                newBox(Modifier.fillMaxWidth())
            }
        }
    }
}

/** The one button. It changes in place; it is never two buttons. */
@Composable
private fun RequiredButton(
    state: RequiredUi,
    labels: RequiredUpdateLabels,
    onUpdate: () -> Unit,
    onOpenPlay: () -> Unit,
    onRestart: () -> Unit,
    playMark: Painter?,
) {
    when (state) {
        RequiredUi.Start -> KitButton(
            label = labels.update, onClick = onUpdate, kind = ButtonKind.Main,
            icon = KitIcons.arrowDown, big = true, fullWidth = true,
        )
        RequiredUi.Starting -> KitButton(
            label = labels.starting, onClick = {}, kind = ButtonKind.Main,
            big = true, loading = true, fullWidth = true,
        )
        is RequiredUi.Downloading -> DownloadFillButton(labels.downloading(state.percent), state.percent)
        RequiredUi.Ready -> KitButton(
            label = labels.restartNow, onClick = onRestart, kind = ButtonKind.Main,
            icon = KitIcons.restart, big = true, fullWidth = true,
        )
        RequiredUi.Installing -> KitButton(
            label = labels.installing, onClick = {}, kind = ButtonKind.Main,
            big = true, loading = true, fullWidth = true,
        )
        RequiredUi.Failed -> KitButton(
            label = labels.tryAgain, onClick = onUpdate, kind = ButtonKind.Main,
            icon = KitIcons.restart, big = true, fullWidth = true,
        )
        RequiredUi.PlayCannot -> KitButton(
            label = labels.openPlay, onClick = onOpenPlay, kind = ButtonKind.Main,
            big = true, fullWidth = true, iconPainter = playMark, tintIcon = false,
        )
    }
}

/**
 * The downloading face: a wash pill the primary fills from the start as the percent grows. The label
 * is drawn twice, in the ink over the wash and in the on-primary ink over the filled part, so it is
 * readable on both. It wraps and the pill grows, like every kit button. Not tappable.
 */
@Composable
private fun DownloadFillButton(label: String, percent: Int?) {
    val c = Kit.colors
    val density = LocalDensity.current
    val rtl = isRtl()
    val target = (percent ?: 0).coerceIn(0, 100) / 100f
    val shown by animateFloatAsState(target, tween(400), label = "kitRequiredFill")
    val style = Kit.type.button.copy(lineHeight = 1.25.em).kitText()
    val fontDp = with(density) { style.fontSize.toDp() }
    val side = (fontDp * 1.5f).coerceIn(16.dp, 24.dp)
    val vertical = fontDp * 0.75f
    val textModifier = Modifier
        .fillMaxWidth()
        .padding(horizontal = side, vertical = vertical)
    Box(
        Modifier
            .fillMaxWidth()
            .heightIn(min = 52.dp)
            .clip(RoundedCornerShape(ButtonCorner))
            .background(c.wash)
            .semantics(mergeDescendants = true) {
                contentDescription = label
                if (percent != null) progressBarRangeInfo = ProgressBarRangeInfo(shown, 0f..1f)
            },
        contentAlignment = Alignment.Center,
    ) {
        Box(
            Modifier.matchParentSize().drawBehind {
                val w = size.width * shown
                drawRect(c.primary, Offset(if (rtl) size.width - w else 0f, 0f), Size(w, size.height))
            },
        )
        Text(
            text = label,
            modifier = textModifier.clearAndSetSemantics { },
            style = style,
            color = c.ink,
            textAlign = TextAlign.Center,
        )
        Text(
            text = label,
            modifier = textModifier
                .clearAndSetSemantics { }
                .drawWithContent {
                    val w = size.width * shown
                    clipRect(left = if (rtl) size.width - w else 0f, right = if (rtl) size.width else w) {
                        this@drawWithContent.drawContent()
                    }
                },
            style = style,
            color = c.onPrimary,
            textAlign = TextAlign.Center,
        )
    }
}

/** The line under the button: size, progress, what happens next, or why it stopped. It wraps, never cut. */
@Composable
private fun RequiredNote(state: RequiredUi, labels: RequiredUpdateLabels, appName: String, note: String?) {
    val c = Kit.colors
    if (state == RequiredUi.Failed) {
        InlineNote(
            text = labels.failedNote,
            tone = NoteTone.Error,
            modifier = Modifier.fillMaxWidth().heightIn(min = 16.dp),
            textAlign = TextAlign.Center,
        )
        return
    }
    val text: String? = when (state) {
        RequiredUi.Start, RequiredUi.Starting, is RequiredUi.Downloading -> note
        RequiredUi.Ready -> labels.readyNote(appName)
        RequiredUi.Installing -> labels.installingNote(appName)
        RequiredUi.PlayCannot -> labels.playNote
        RequiredUi.Failed -> null
    }
    Text(
        text = text.orEmpty(),
        modifier = Modifier.fillMaxWidth().heightIn(min = 16.dp),
        style = Kit.type.subtitle.copy(fontSize = 12.sp, lineHeight = 16.sp).kitText(),
        color = c.sub,
        textAlign = TextAlign.Center,
    )
}
