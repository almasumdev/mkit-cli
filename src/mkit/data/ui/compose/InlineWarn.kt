package mkit.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.snap
import androidx.compose.foundation.LocalIndication
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.indication
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.AlignmentLine
import androidx.compose.ui.layout.FirstBaseline
import androidx.compose.ui.layout.LastBaseline
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.layout
import androidx.compose.ui.layout.layoutId
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.collapse
import androidx.compose.ui.semantics.expand
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.constrainHeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/** The action under a [KitInlineWarn]'s text: a kit [Pill] with [label] and an optional [icon]. */
@Immutable
data class KitInlineAction(val label: String, val icon: ImageVector? = null, val onClick: () -> Unit)

private val WarnCorner = 12.dp
private val WarnMinVisible = 32.dp

/** A [NoteTone.Info] line stands a little taller, so it reads as something to open, not as an alarm. */
private val InfoMinVisible = 36.dp
private val WarnPadH = 12.dp
private val WarnPadV = 8.dp
private val WarnChevGap = 8.dp
private val WarnChevSize = 20.dp
private val WarnActionGap = 8.dp
private val WarnPillVisible = 32.dp

/** The inner padding grows with the text by one factor, never past this. */
private const val WARN_MAX_GROW = 1.5f

/** The line height of the text inside ([InlineNote]: 12.5 / 600, line 17). */
private const val WARN_LINE_SP = 17f

/** Cap height as a share of the font size, the same approximation the kit's rows use. */
private const val WARN_CAP_RATIO = 0.7f

private enum class WarnSlot { Text, Chev }

/**
 * A warning line inside a card or on a page (docs/ui-guide, Room area, "In-card warning"): one
 * [InlineNote] on a wash. The wash is `warnWash` ([NoteTone.Error]: the error colour at 14%;
 * [NoteTone.Info]: `wash`, with the icon and chevron in `primaryInk`, for something good to know that is
 * not wrong), corner 12, at least 32 high (Info 36), as wide as the content and never past its edge.
 * Inside: 12 at the start and end, 8 above and below at 1x; both grow with the text by one factor (the
 * real font scale, up to 1.5x), so 18 and 12 at 2x. The text is 12.5 / 600, line 17, ink, with the tone icon as its first character
 * (1.15 em, 0.35 em gap, no hanging indent). It never cuts.
 *
 * Two ways to act, pick one:
 *  - [onClick]: the whole line is one tap. A chevron (20, tone colour, mirrored in RTL) sits 8 after the
 *    text, centred on the text block for 1 or 2 lines and on the first line for 3 or more. The touch box
 *    is at least 48 high and reaches out above and below the wash ([touchReach]); the ripple is the wash
 *    shape; the role is Button and the spoken label is the text. A line that opens something in place (a
 *    popup, more rows) passes [expanded]: the chevron then points down, turns to point up while it is
 *    open, and a screen reader says expanded or collapsed.
 *  - [action]: the line itself is not tappable. A kit [Pill] sits 8 under the text at the text start, 32
 *    to look at, its 48 touch box reaching into the gap above and the bottom padding.
 * With both, [onClick] wins and the pill is not drawn. With neither, it is a plain warning on its wash.
 *
 * Callers: leave at least 8 of visible space above and below the wash, and 16 when the neighbour also
 * has a touch box that reaches out (a [Pill] or a switch with [touchReach], another tappable warning),
 * so no two touch areas overlap. Do not clip it closer than that.
 *
 * @param tone [NoteTone.Warn], [NoteTone.Error] or [NoteTone.Info]; any other tone draws as Warn.
 * @param icon replaces the tone's icon (as [InlineNote]).
 * @param expanded null for a line that goes somewhere (chevron to the end); else whether what it opens is open.
 */
@Composable
fun KitInlineWarn(
    text: String,
    modifier: Modifier = Modifier,
    onClick: (() -> Unit)? = null,
    action: KitInlineAction? = null,
    tone: NoteTone = NoteTone.Warn,
    icon: ImageVector? = null,
    expanded: Boolean? = null,
) {
    val c = Kit.colors
    val noteTone = if (tone == NoteTone.Error || tone == NoteTone.Info) tone else NoteTone.Warn
    val minVisible = if (noteTone == NoteTone.Info) InfoMinVisible else WarnMinVisible
    // Motion: the wash and the chevron move to the new tone; the text and its icon crossfade and the
    // wash's height follows on the size spring.
    val wash: Color = kitMotionColor(
        when (noteTone) {
            NoteTone.Error -> c.error.copy(alpha = 0.14f)
            NoteTone.Info -> c.wash
            else -> c.warnWash
        },
        "kitWarnWash",
    )
    val toneColor: Color = kitMotionColor(
        when (noteTone) {
            NoteTone.Error -> c.error
            NoteTone.Info -> c.primaryInk
            else -> c.warn
        },
        "kitWarnTone",
    )
    val shape = remember { RoundedCornerShape(WarnCorner) }
    val grow = min(WARN_MAX_GROW, max(1f, Kit.room.growth))
    val padH = WarnPadH * grow
    val padV = WarnPadV * grow

    if (onClick == null) {
        // Not tappable: the wash, the text, and the action's pill under it.
        Column(
            modifier
                .fillMaxWidth()
                .heightIn(min = minVisible)
                .background(wash, shape)
                .padding(horizontal = padH, vertical = padV),
        ) {
            WarnText(text, noteTone, icon, Modifier.fillMaxWidth(), fill = true)
            if (action != null) {
                Pill(
                    label = action.label,
                    onClick = action.onClick,
                    icon = action.icon,
                    modifier = Modifier.padding(top = WarnActionGap).touchReach(WarnPillVisible),
                )
            }
        }
        return
    }

    val source = remember { MutableInteractionSource() }
    Box(
        modifier
            .fillMaxWidth()
            .touchReach(minVisible)
            .clickable(interactionSource = source, indication = null, role = Role.Button, onClick = onClick)
            .then(
                when (expanded) {
                    null -> Modifier
                    true -> Modifier.semantics { collapse { onClick(); true } }
                    false -> Modifier.semantics { expand { onClick(); true } }
                },
            )
            .heightIn(min = KitMinTouch),
        contentAlignment = Alignment.Center,
    ) {
        // The wash is the visible part: it reports its own top and bottom, so the box above sizes by it.
        WarnBody(
            text = text,
            tone = noteTone,
            icon = icon,
            chevronTint = toneColor,
            expanded = expanded,
            modifier = Modifier
                .layout { measurable, constraints ->
                    val p = measurable.measure(constraints)
                    layout(p.width, p.height, mapOf(VisualTop to 0, VisualBottom to p.height)) { p.place(0, 0) }
                }
                .fillMaxWidth()
                .heightIn(min = minVisible)
                .clip(shape)
                .background(wash)
                .indication(source, LocalIndication.current)
                .padding(horizontal = padH, vertical = padV),
        )
    }
}

/** The warning's [InlineNote]; a new text or tone crossfades. */
@Composable
private fun WarnText(text: String, tone: NoteTone, icon: ImageVector?, modifier: Modifier, fill: Boolean) {
    KitSwap(target = Triple(text, tone, icon), modifier = modifier, label = "kitWarnText") { (t, n, i) ->
        InlineNote(
            text = t,
            tone = n,
            icon = i,
            modifier = if (fill) Modifier.fillMaxWidth() else Modifier,
            // On the accent wash the icon wears the accent; a plain Info note keeps its quiet one.
            iconTint = if (n == NoteTone.Info) Kit.colors.primaryInk else null,
        )
    }
}

/**
 * The text and the chevron 8 after it. With 1 or 2 lines the chevron centres on the text block, with 3
 * or more on the first line (the middle of its cap height). The line count comes from the baselines
 * (each line is 17 sp), so every child is measured once.
 */
@Composable
private fun WarnBody(
    text: String,
    tone: NoteTone,
    icon: ImageVector?,
    chevronTint: Color,
    expanded: Boolean?,
    modifier: Modifier,
) {
    val fontSize = Kit.type.subtitle.fontSize
    // How far open: 0 points down, 1 up. The one chevron points to the end edge, so it is turned a
    // quarter first; the drawing mirrors in RTL, and so does the way it turns.
    val open = animateFloatAsState(
        if (expanded == true) 1f else 0f,
        if (Kit.motionOn) Kit.motion.valueSpec() else snap(),
        label = "kitWarnChevron",
    )
    val way = if (LocalLayoutDirection.current == LayoutDirection.Rtl) -1f else 1f
    Layout(
        content = {
            WarnText(text, tone, icon, Modifier.layoutId(WarnSlot.Text), fill = false)
            Icon(
                imageVector = KitIcons.chevron,
                contentDescription = null,
                tint = chevronTint,
                modifier = Modifier
                    .layoutId(WarnSlot.Chev)
                    .size(WarnChevSize)
                    .then(if (expanded == null) Modifier else Modifier.graphicsLayer { rotationZ = way * (90f + 180f * open.value) }),
            )
        },
        modifier = modifier,
    ) { measurables, constraints ->
        val chevM = measurables.first { it.layoutId == WarnSlot.Chev }
        val textM = measurables.first { it.layoutId == WarnSlot.Text }
        val width = if (constraints.hasBoundedWidth) constraints.maxWidth else 360.dp.roundToPx()
        val chev = chevM.measure(Constraints())
        val gap = WarnChevGap.roundToPx()
        val textW = max(1, width - chev.width - gap)
        val t = textM.measure(Constraints(maxWidth = textW))

        val first = t[FirstBaseline]
        val last = t[LastBaseline]
        val lineH = WARN_LINE_SP.sp.toPx()
        val lines = if (first == AlignmentLine.Unspecified || last == AlignmentLine.Unspecified || lineH <= 0f) {
            1
        } else {
            ((last - first) / lineH).roundToInt() + 1
        }

        val bodyH = constraints.constrainHeight(max(t.height, chev.height))
        val textTop = (bodyH - t.height) / 2
        val chevTop = if (lines <= 2 || first == AlignmentLine.Unspecified) {
            (bodyH - chev.height) / 2
        } else {
            val capMid = textTop + first - WARN_CAP_RATIO * fontSize.toPx() / 2f
            (capMid - chev.height / 2f).roundToInt()
        }
        layout(width, bodyH) {
            t.placeRelative(0, textTop)
            chev.placeRelative(width - chev.width, chevTop)
        }
    }
}
