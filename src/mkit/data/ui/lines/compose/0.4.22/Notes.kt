package mkit.ui

import androidx.compose.foundation.LocalIndication
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.indication
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.sizeIn
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.appendInlineContent
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.graphics.painter.Painter
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.AlignmentLine
import androidx.compose.ui.layout.FirstBaseline
import androidx.compose.ui.layout.HorizontalAlignmentLine
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.layout
import androidx.compose.ui.layout.layoutId
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.Placeholder
import androidx.compose.ui.text.PlaceholderVerticalAlign
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.constrainHeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/** What a note says about itself. The tone picks the icon and its colour. */
enum class NoteTone { Info, Warn, Error, Ok, Quiet }

/**
 * A message line with an icon inline before the first word (notes, warnings, "Nothing to
 * restore", "Checking", price not loaded). 12.5 / 600, line 17. Text is ink (sub for [NoteTone.Quiet]);
 * the icon is sub for Info and Quiet, warn for Warn, error for Error, ok for Ok. Line 2 starts under
 * the icon. The text never cuts. [icon] defaults per tone: info, warning, error, check, info; [iconTint]
 * replaces the tone's colour on the icon only (a note that sits on a wash).
 */
@Composable
fun InlineNote(
    text: String,
    tone: NoteTone,
    modifier: Modifier = Modifier,
    icon: ImageVector? = null,
    textAlign: TextAlign = TextAlign.Unspecified,
    iconTint: Color? = null,
) {
    val c = Kit.colors
    val glyph = icon ?: when (tone) {
        NoteTone.Info, NoteTone.Quiet -> KitIcons.info
        NoteTone.Warn -> KitIcons.warning
        NoteTone.Error -> KitIcons.error
        NoteTone.Ok -> KitIcons.check
    }
    val tint: Color = iconTint ?: when (tone) {
        NoteTone.Info, NoteTone.Quiet -> c.sub
        NoteTone.Warn -> c.warn
        NoteTone.Error -> c.error
        NoteTone.Ok -> c.ok
    }
    InlineIconText(
        text = text,
        icon = glyph,
        style = Kit.type.subtitle.copy(fontWeight = FontWeight.SemiBold, lineHeight = 17.sp),
        color = if (tone == NoteTone.Quiet) c.sub else c.ink,
        iconTint = tint,
        modifier = modifier,
        textAlign = textAlign,
    )
}


/** How serious a [NoticeBar] is. The level picks the start bar's colour, the title's colour and the default icon. */
enum class NoticeLevel { Info, Warn, Error }

/** Room between two notices in a stack. */
val NoticeGapStack: Dp = 8.dp

/** Room after the last notice of a stack, before the page content under it. */
val NoticeGapAfter: Dp = 12.dp

private val NoticeCorner = 14.dp
private val NoticeBarWidth = 4.dp
private val NoticeMinHeight = 56.dp

/** Text start from the card edge: the 4 dp bar plus 12. */
private val NoticeStart = 16.dp
private val NoticeVertical = 12.dp
private val NoticeEnd = 12.dp
private val NoticeGap = 8.dp
private val NoticeBodyGap = 2.dp

/** Room between the text and the action's visible top once the action is under the text. */
private val NoticeUnderGap = 10.dp
private val NoticeActionHeight = 36.dp
private val NoticeActionCorner = 12.dp
private val NoticeActionSide = 14.dp
private val NoticeActionPadV = 6.dp
private val NoticeActionLine = 1.5.dp

/** Cap height as a share of the font size, the same approximation the kit's rows use. */
private const val NOTICE_CAP_RATIO = 0.7f

/** Where the action button's visible top sits inside its 48 dp touch box. */
private val ActionVisualTop = HorizontalAlignmentLine(::min)

/**
 * A notice above a page's content (docs/ui-guide, Notice bar): a card with a coloured bar on its start
 * edge. The card is `card` with a 1 dp `edge`, corner 14, at least 56 high, full width, no shadow. The
 * bar is 4 dp wide and drawn like a CSS start border: it follows the card's rounded corners on the outside,
 * its inner side curves with the card's own inner corners, and it is mirrored in RTL. The [level] sets the bar
 * and the title colour: Info is primaryInk, Warn is warn, Error is error.
 *
 * The [title] is 15 / 600 in the level colour, with the level's icon as its first character (1.15 em,
 * same colour; [icon] or [iconPainter] replace it). An optional [body] is 12.5 in sub, 2 dp under the
 * title. Nothing cuts. The text starts 16 dp from the card edge with 12 above and below.
 *
 * [action] is an outlined button (36 visible, 48 touch, corner 12, 1.5 dp `outline` line, 13.5 / 600 ink
 * label) that runs [onAction], or [onClick] when there is no [onAction]. [onDismiss] adds the close X
 * after it (44 x 48 touch, 32 round ripple; [dismissLabel] is what a screen reader says, [KitStrings.close]
 * when null). [onClick] makes the whole card one tap, with a ripple in the card's shape.
 *
 * Big text: the action moves under the text, 10 dp below it at the text's start edge, when the title
 * would need more than [maxLinesBeside] lines beside the controls, or fewer than 16 of its characters
 * fit there. The X stays at the top end, centred on the title's first line. [maxLinesBeside] is
 * [Kit.room]'s maxLinesBeside when null; set it (say 1) for a notice whose action should sit beside the
 * text only while the title fits on that many lines (0 puts it under the text at every size).
 *
 * [buttons] is for a notice whose answer is a choice of two (say a [ButtonPair]): it sits under the text
 * at every size, across the text's width, 12 under the text and 12 above the card's foot, so the card
 * keeps 12 all round inside its bar. With it, [action] is not used.
 *
 * A stack of notices keeps [NoticeGapStack] between two and [NoticeGapAfter] after the last.
 */
@Composable
fun NoticeBar(
    title: String,
    modifier: Modifier = Modifier,
    level: NoticeLevel = NoticeLevel.Info,
    body: String? = null,
    icon: ImageVector? = null,
    iconPainter: Painter? = null,
    action: String? = null,
    onAction: (() -> Unit)? = null,
    onDismiss: (() -> Unit)? = null,
    dismissLabel: String? = null,
    onClick: (() -> Unit)? = null,
    maxLinesBeside: Int? = null,
    buttons: (@Composable () -> Unit)? = null,
) {
    val c = Kit.colors
    val titleStyle = Kit.type.title
    val shape = remember { RoundedCornerShape(NoticeCorner) }
    // Motion: the start bar moves to the new level's colour; the text (title, icon and body) crossfades
    // and the card's height follows on the size spring.
    val tone: Color = kitMotionColor(noticeTone(level), "kitNoticeTone")
    val ground = c.card
    val edge = c.edge
    // With the X the end has no padding: the X's own touch box is the room at the end.
    val end = if (onDismiss != null) 0.dp else NoticeEnd
    val inner = remember { Path() }

    Box(
        modifier
            .fillMaxWidth()
            .clip(shape)
            .drawBehind {
                // Like CSS border-start 4 + border 1 + radius 14. The tone fills the outer shape up to where
                // the start corners end, the edge fills the rest, then the card sits inside with its own
                // rounded corners: on the start side (r - bar) x (r - 1dp), so the bar's inner side curves
                // too. Tone and edge are clipped apart on a whole pixel, so neither mixes into the other's
                // rim, and the card is drawn over both, so no light shows between them.
                val w = size.width
                val h = size.height
                val bar = NoticeBarWidth.roundToPx().toFloat()
                val r = NoticeCorner.toPx()
                val reach = NoticeCorner.roundToPx().toFloat()
                val s = 1.dp.toPx()
                val rtl = layoutDirection == LayoutDirection.Rtl
                val toneL = if (rtl) w - reach else 0f
                val edgeL = if (rtl) 0f else reach
                clipRect(left = toneL, right = toneL + reach) {
                    drawRoundRect(tone, cornerRadius = CornerRadius(r))
                }
                clipRect(left = edgeL, right = edgeL + w - reach) {
                    drawRoundRect(edge, cornerRadius = CornerRadius(r))
                }
                val startCorner = CornerRadius(r - bar, r - s)
                val endCorner = CornerRadius(r - s)
                inner.reset()
                inner.addRoundRect(
                    RoundRect(
                        left = if (rtl) s else bar,
                        top = s,
                        right = if (rtl) w - bar else w - s,
                        bottom = h - s,
                        topLeftCornerRadius = if (rtl) endCorner else startCorner,
                        topRightCornerRadius = if (rtl) startCorner else endCorner,
                        bottomRightCornerRadius = if (rtl) startCorner else endCorner,
                        bottomLeftCornerRadius = if (rtl) endCorner else startCorner,
                    ),
                )
                drawPath(inner, ground)
            }
            .then(if (onClick != null) Modifier.tap(shape, onClick = onClick) else Modifier),
    ) {
        Column {
            NoticeLayout(
                plain = title,
                style = titleStyle,
                maxLinesBeside = maxLinesBeside ?: Kit.room.maxLinesBeside,
                modifier = Modifier.padding(start = NoticeStart, end = end),
                text = {
                    KitSwap(
                        target = NoticeText(title, body, level, icon, iconPainter),
                        label = "kitNoticeText",
                        // A caller's painter object may be new on every pass: only its coming or going swaps.
                        contentKey = { listOf(it.title, it.body, it.level, it.icon, it.painter != null) },
                    ) { n ->
                        // Each text keeps its own level's colour, so the old one fades out in its colour.
                        val ink = noticeTone(n.level)
                        val glyph: ImageVector? = n.icon ?: if (n.painter == null) {
                            when (n.level) {
                                NoticeLevel.Info -> KitIcons.info
                                NoticeLevel.Warn -> KitIcons.warning
                                NoticeLevel.Error -> KitIcons.error
                            }
                        } else {
                            null
                        }
                        Column {
                            if (glyph != null) {
                                InlineIconText(text = n.title, icon = glyph, style = titleStyle, color = ink, iconTint = ink)
                            } else if (n.painter != null) {
                                InlineIconText(
                                    text = remember(n.title) { AnnotatedString(n.title) },
                                    icon = n.painter,
                                    style = titleStyle,
                                    color = ink,
                                    iconTint = ink,
                                )
                            }
                            if (!n.body.isNullOrEmpty()) {
                                Spacer(Modifier.height(NoticeBodyGap))
                                Text(text = n.body, style = Kit.type.subtitle.kitText(), color = c.sub)
                            }
                        }
                    }
                },
                action = if (action != null && buttons == null) {
                    { NoticeAction(action, onAction ?: onClick) }
                } else {
                    null
                },
                dismiss = if (onDismiss != null) {
                    { NoticeDismiss(onDismiss, dismissLabel ?: Kit.strings.close) }
                } else {
                    null
                },
            )
            if (buttons != null) {
                // The text's 12 under it and 12 to the foot: even all round inside the bar.
                Box(Modifier.fillMaxWidth().padding(start = NoticeStart, end = NoticeEnd, bottom = NoticeVertical)) { buttons() }
            }
        }
    }
}

/** What a [NoticeBar] says; a change crossfades. */
private data class NoticeText(
    val title: String,
    val body: String?,
    val level: NoticeLevel,
    val icon: ImageVector?,
    val painter: Painter?,
)

/** The colour of a notice level: its start bar, its title and its icon. */
@Composable
@ReadOnlyComposable
private fun noticeTone(level: NoticeLevel): Color = when (level) {
    NoticeLevel.Info -> Kit.colors.primaryInk
    NoticeLevel.Warn -> Kit.colors.warn
    NoticeLevel.Error -> Kit.colors.error
}

private enum class NoticeSlot { Text, Action, Dismiss }

/**
 * The notice's inside: the text, then the action and the X at the end. Beside, everything is centred on
 * the card's height (at least 56), and the controls' 48 dp touch boxes may reach into the 12 dp above and
 * below the text. Under (big text, see [NoticeBar]): the text keeps the width beside the X, the action
 * sits [NoticeUnderGap] under it at the start edge, and the X centres on the title's first line. The
 * verdict is measured from [plain] in [style] with its 1.5 em lead icon against [maxLinesBeside]; every
 * child is measured once.
 */
@Composable
private fun NoticeLayout(
    plain: String,
    style: TextStyle,
    maxLinesBeside: Int,
    modifier: Modifier,
    text: @Composable () -> Unit,
    action: (@Composable () -> Unit)?,
    dismiss: (@Composable () -> Unit)?,
) {
    val measurer = rememberTextMeasurer(cacheSize = 8)
    Layout(
        content = {
            Box(Modifier.layoutId(NoticeSlot.Text)) { text() }
            if (action != null) Box(Modifier.layoutId(NoticeSlot.Action)) { action() }
            if (dismiss != null) Box(Modifier.layoutId(NoticeSlot.Dismiss)) { dismiss() }
        },
        modifier = modifier,
    ) { measurables, constraints ->
        val textM = measurables.first { it.layoutId == NoticeSlot.Text }
        val actionM = measurables.firstOrNull { it.layoutId == NoticeSlot.Action }
        val dismissM = measurables.firstOrNull { it.layoutId == NoticeSlot.Dismiss }

        val width = if (constraints.hasBoundedWidth) constraints.maxWidth else 360.dp.roundToPx()
        val gap = NoticeGap.roundToPx()
        val vertical = NoticeVertical.roundToPx()
        val minH = max(constraints.minHeight, NoticeMinHeight.roundToPx())

        // The controls' natural widths, from intrinsics: each child is measured once, after the verdict.
        val dismissW = dismissM?.let { min(width, it.maxIntrinsicWidth(Constraints.Infinity)) } ?: 0
        val actionW = actionM?.let { min(width, it.maxIntrinsicWidth(Constraints.Infinity)) } ?: 0
        // The X never moves, so the text always loses its width; the action's only while beside.
        val besideX = max(1, width - if (dismissM != null) dismissW + gap else 0)
        val besideAll = max(1, besideX - if (actionM != null) actionW + gap else 0)

        var under = false
        if (actionM != null && plain.isNotEmpty()) {
            val oneLine = measurer.measure(
                text = plain,
                style = style.kitText(),
                softWrap = false,
                layoutDirection = layoutDirection,
                density = this,
            )
            val glyph = oneLine.size.width.toFloat() / plain.length
            val fit = if (glyph > 0f) besideAll / glyph else Float.MAX_VALUE
            under = fit < UnderControlState.MIN_CHARS && plain.length > fit
            if (!under) {
                // The lead icon is the title's first character (1.5 em wide), so it is part of what is measured.
                val beside = measurer.measure(
                    text = buildAnnotatedString {
                        appendInlineContent("icon", " ")
                        append("\u2060")
                        append(plain)
                    },
                    style = style.kitText(),
                    placeholders = listOf(
                        AnnotatedString.Range(Placeholder(1.5.em, 1.15.em, PlaceholderVerticalAlign.TextCenter), 0, 1),
                    ),
                    constraints = Constraints(maxWidth = besideAll),
                    layoutDirection = layoutDirection,
                    density = this,
                )
                under = beside.lineCount > maxLinesBeside
            }
        }

        val textP = textM.measure(Constraints(maxWidth = if (under || actionM == null) besideX else besideAll))
        val actionP = actionM?.measure(Constraints(maxWidth = width))
        val dismissP = dismissM?.measure(Constraints(maxWidth = width))

        if (!under || actionP == null) {
            val controlsH = max(actionP?.height ?: 0, dismissP?.height ?: 0)
            val h = constraints.constrainHeight(max(minH, max(textP.height + 2 * vertical, controlsH)))
            layout(width, h) {
                textP.placeRelative(0, (h - textP.height) / 2)
                var x = width
                if (dismissP != null) {
                    x -= dismissP.width
                    dismissP.placeRelative(x, (h - dismissP.height) / 2)
                    x -= gap
                }
                if (actionP != null) {
                    x -= actionP.width
                    actionP.placeRelative(x, (h - actionP.height) / 2)
                }
            }
        } else {
            // The action's visible top inside its touch box; the touch room below it is the same.
            val inset = actionP[ActionVisualTop].let { if (it == AlignmentLine.Unspecified) 0 else it }
            val actionTop = vertical + textP.height + NoticeUnderGap.roundToPx() - inset
            val actionBottom = actionTop + actionP.height - inset + vertical
            // The X centres on the title's first line: its cap middle, from the first baseline.
            val baseline = textP[FirstBaseline].let {
                if (it == AlignmentLine.Unspecified) (style.fontSize.toPx() * 1.1f).roundToInt() else it
            }
            val firstLineMid = vertical + baseline - (NOTICE_CAP_RATIO * style.fontSize.toPx() / 2f).roundToInt()
            val dismissTop = dismissP?.let { max(0, firstLineMid - it.height / 2) } ?: 0
            val dismissBottom = dismissP?.let { dismissTop + it.height } ?: 0
            val h = constraints.constrainHeight(max(minH, max(actionBottom, dismissBottom)))
            layout(width, h) {
                textP.placeRelative(0, vertical)
                actionP.placeRelative(0, actionTop)
                dismissP?.placeRelative(width - dismissP.width, dismissTop)
            }
        }
    }
}

/**
 * The notice's action: an outlined button, 36 high (it grows with the text), at least 48 wide, corner 12,
 * a 1.5 dp `outline` line on the card ground, the label 13.5 / 600 in ink. The touch box is 48 high; it
 * takes the tap with no indication of its own and the visible shape draws the ripple from the same source.
 * The visible top is published as [ActionVisualTop] so the notice can place the shape, not the touch box.
 */
@Composable
private fun NoticeAction(label: String, onClick: (() -> Unit)?) {
    val c = Kit.colors
    val shape = remember { RoundedCornerShape(NoticeActionCorner) }
    val source = remember { MutableInteractionSource() }
    Box(
        Modifier
            .sizeIn(minWidth = KitMinTouch, minHeight = KitMinTouch)
            .then(
                if (onClick != null) {
                    Modifier.clickable(interactionSource = source, indication = null, role = Role.Button, onClick = onClick)
                } else {
                    Modifier
                },
            ),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            Modifier
                .layout { measurable, constraints ->
                    val p = measurable.measure(constraints)
                    layout(p.width, p.height, mapOf(ActionVisualTop to 0)) { p.place(0, 0) }
                }
                .widthIn(min = KitMinTouch)
                .heightIn(min = NoticeActionHeight)
                .clip(shape)
                .background(c.card)
                .border(NoticeActionLine, c.outline, shape)
                .indication(source, LocalIndication.current)
                .padding(horizontal = NoticeActionSide, vertical = NoticeActionPadV),
            contentAlignment = Alignment.Center,
        ) {
            Text(text = label, style = Kit.type.note.kitText(), color = c.ink, textAlign = TextAlign.Center)
        }
    }
}

/**
 * The close X at a note's end: a 44 x 48 touch box, an 18 dp glyph in sub, and a 32 dp round ripple. The
 * box takes the tap with no indication of its own and the circle draws the ripple from the same source
 * (docs/app-ui.md, "Tap areas"). It is not [TapBox] because that reserves 48 wide.
 */
@Composable
private fun NoticeDismiss(onDismiss: () -> Unit, label: String) {
    val source = remember { MutableInteractionSource() }
    Box(
        modifier = Modifier
            .size(width = 44.dp, height = KitMinTouch)
            .clickable(interactionSource = source, indication = null, role = Role.Button, onClick = onDismiss)
            .semantics { contentDescription = label },
        contentAlignment = Alignment.Center,
    ) {
        Box(
            Modifier.size(32.dp).clip(CircleShape).indication(source, LocalIndication.current),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = KitIcons.close,
                contentDescription = null,
                modifier = Modifier.size(18.dp),
                tint = Kit.colors.sub,
            )
        }
    }
}
