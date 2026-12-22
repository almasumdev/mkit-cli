package mkit.ui

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.InlineTextContent
import androidx.compose.foundation.text.appendInlineContent
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Switch
import androidx.compose.runtime.Composable
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.compositeOver
import androidx.compose.ui.graphics.painter.Painter
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.layoutId
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.text
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.Placeholder
import androidx.compose.ui.text.PlaceholderVerticalAlign
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.style.LineBreak
import androidx.compose.ui.text.style.LineHeightStyle
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.text.NumberFormat

/** What sits at the end of a [KitRow]. */
sealed interface RowTrailing {
    object None : RowTrailing

    /** A 20dp chevron. Always stays beside the text, even at big text. */
    object Chevron : RowTrailing

    /**
     * A 52 x 32 switch. The whole row toggles it. It decides alone: it moves under the text, at the
     * text start, only when its own title beside it needs more lines than [Kit.room] allows or is cramped.
     */
    class Switch(
        val checked: Boolean,
        val onChange: (Boolean) -> Unit,
        val enabled: Boolean = true,
    ) : RowTrailing

    /**
     * A value such as "System", 12.5 / 500, then a chevron when [chevron] is true (the usual row that
     * opens a picker). It decides alone, never with the screen: when beside the text it would add a
     * line, or leave fewer than 10 title characters, it becomes a text line under the subtitle and its
     * chevron stays beside the title. Otherwise it stays beside the text, however big the text is.
     * The dropped line counts as a line: with 2 lines in all the tile and chevron centre on the block.
     */
    class Value(val text: String, val chevron: Boolean = true) : RowTrailing

    /** A status chip. Drops under the subtitle, at the text start, only when beside it would add a line or leave fewer than 10 title characters. */
    class Status(val text: String, val tone: ChipTone) : RowTrailing

    /** A small action pill, 32 high with a 48 touch box. */
    class Pill(val label: String, val icon: ImageVector? = null, val onClick: () -> Unit) : RowTrailing

    /** The gold Pro crown, 24 circle, 48 touch. */
    class ProTag(val onClick: () -> Unit) : RowTrailing

    /**
     * A download's progress at the end: the percent over a short thin bar (56 x 3). [percent] null
     * means the size is not known yet: a bar that runs on its own, with no number. A control for the
     * big text rule, so at big text it moves under the text, at the text start.
     */
    class Progress(val percent: Int?) : RowTrailing

    /**
     * A small spinner that stands in for the chevron while something works: 16 at 1x text growing to
     * 24 at 2x (16 + 8 x (scale - 1)), in the secondary ink. A control for the big text rule, so it
     * moves under the text, at the text start, like a switch. Name it for screen readers on the row.
     */
    object Spinner : RowTrailing
}

private fun RowTrailing.kind(): RowKind = when (this) {
    RowTrailing.None -> RowKind.None
    RowTrailing.Chevron -> RowKind.Chevron
    is RowTrailing.Switch -> RowKind.Switch
    is RowTrailing.Value -> RowKind.Value
    is RowTrailing.Status -> RowKind.Chip
    is RowTrailing.Pill -> RowKind.Pill
    is RowTrailing.ProTag -> RowKind.Tag
    is RowTrailing.Progress -> RowKind.Progress
    RowTrailing.Spinner -> RowKind.Spinner
}

/**
 * The colours of an [IconTile]. Danger is the error wash with an error glyph (a destructive row:
 * delete, reset). Image is for an app's own icon drawn through the painter overload: no wash, no
 * tint, the picture fills the whole tile in the tile's rounded corner (11 of 36).
 */
enum class TileTone { Accent, Warn, Gold, Neutral, Danger, Image }

/**
 * The square icon tile: [size] 36 by default, corner size x 11/36, glyph size x 19/36. A [KitRow]
 * draws it at [Kit.space]'s rowTile: 36 at 1x, growing with the text up to 1.5x (54), the same on
 * every row of a screen. Pass `size = Kit.space.rowTile` to match a row elsewhere. The About maker row
 * uses 48; the Pro banner uses 48 or the row tile, whichever is bigger.
 */
@Composable
fun IconTile(
    icon: ImageVector,
    tone: TileTone = TileTone.Accent,
    size: Dp = RowTile,
    modifier: Modifier = Modifier,
) {
    val (fill, ink) = tileColors(tone)
    IconTileBox(fill, size, modifier) {
        Icon(imageVector = icon, contentDescription = null, modifier = Modifier.size(size * (19f / 36f)), tint = ink)
    }
}

/**
 * An [IconTile] drawing a [painter] (an app's own drawable), tinted like the vector version. With
 * [TileTone.Image] it is not tinted: an app icon fills the tile edge to edge.
 */
@Composable
fun IconTile(
    painter: Painter,
    tone: TileTone = TileTone.Accent,
    size: Dp = RowTile,
    modifier: Modifier = Modifier,
) {
    if (tone == TileTone.Image) {
        IconTileBox(Color.Transparent, size, modifier) {
            Image(
                painter = painter,
                contentDescription = null,
                modifier = Modifier.fillMaxSize(),
                contentScale = ContentScale.Crop,
            )
        }
        return
    }
    val (fill, ink) = tileColors(tone)
    IconTileBox(fill, size, modifier) {
        Icon(painter = painter, contentDescription = null, modifier = Modifier.size(size * (19f / 36f)), tint = ink)
    }
}

@Composable
private fun tileColors(tone: TileTone): Pair<Color, Color> {
    val c = Kit.colors
    return when (tone) {
        TileTone.Accent -> c.wash to c.tileGlyph
        TileTone.Warn -> c.warnWash to c.warn
        TileTone.Gold -> ProGold.Ink to ProGold.Gold1
        TileTone.Neutral -> c.surfaceVariant to c.sub
        TileTone.Danger -> c.error.copy(alpha = 0.14f).compositeOver(c.card) to c.error
        TileTone.Image -> Color.Transparent to Color.Unspecified
    }
}

@Composable
private fun IconTileBox(fill: Color, size: Dp, modifier: Modifier, content: @Composable () -> Unit) {
    Box(
        modifier = modifier
            .size(size)
            .clip(RoundedCornerShape(size * (11f / 36f)))
            .background(fill),
        contentAlignment = Alignment.Center,
    ) { content() }
}

/** Rows in a list: 8dp between them, no dividers. */
@Composable
fun RowGroup(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(Kit.space.cardGap), content = content)
}

private val RowLineStyle = LineHeightStyle(LineHeightStyle.Alignment.Center, LineHeightStyle.Trim.None)
private const val TAG_ID = "kit-row-tag"

/**
 * The kit's row (docs/ui-guide, Row): a card at least 64 high, padding 14, corner 16, a 1dp edge,
 * an icon tile at the start (36 at 1x, growing with the text up to 54: [Kit.space] rowTile), the
 * title (15 / 600) and subtitle (12.5 / 400) wrapping in full, then the [trailing] item. Text never
 * cuts: no maxLines, no ellipsis, words wrap whole (no hyphens).
 *
 * The tile and the end item centre on the text block (cap top to last baseline) when it is 1 or 2
 * lines, a dropped value or chip line included; with 3 or more lines, a control moved under the
 * text, or a chip dropped once the tile has stopped growing (text past 1.5x), the tile sits at the
 * top and its centre is the middle of the first title line's cap height. A [titleTag] ("New") sits
 * inline after the title, wraps with it and never moves that anchor. Each row
 * decides alone at big text; [UnderControlScope] is no longer needed (deprecated, kept to compile).
 *
 * With [RowTrailing.Switch] the whole row toggles and [onClick] is ignored. [enabled] false is 45%
 * and no ripple. [icon] or [iconPainter] makes the tile; with neither the row has no tile. An app's
 * own icon goes in [iconPainter] with `tone = TileTone.Image`: full-bleed in the tile, no wash.
 *
 * [titleAnnotated] is drawn in place of [title] (search highlights, say); [title] still names the
 * row for screen readers and for the big-text count, so keep the two the same words.
 * [subtitleDataLines] cuts the subtitle to 1 or 2 lines with an ellipsis. It is ONLY for text the
 * user typed or picked (a file, a contact or a note name), the one place the standard allows a cut;
 * app copy never uses it. [danger] draws the title in the error colour (a destructive row); pair it
 * with `tone = TileTone.Danger`.
 */
@Composable
fun KitRow(
    title: String,
    modifier: Modifier = Modifier,
    subtitle: String? = null,
    icon: ImageVector? = null,
    iconPainter: Painter? = null,
    tone: TileTone = TileTone.Accent,
    trailing: RowTrailing = RowTrailing.None,
    titleTag: String? = null,
    enabled: Boolean = true,
    onClick: (() -> Unit)? = null,
    titleAnnotated: AnnotatedString? = null,
    subtitleDataLines: Int? = null,
    danger: Boolean = false,
) {
    val colors = Kit.colors
    val type = Kit.type
    val density = LocalDensity.current
    val measurer = rememberTextMeasurer()
    val shape = remember { RoundedCornerShape(RowCorner) }
    val kind = trailing.kind()
    val state = LocalUnderControl.current ?: remember { UnderControlState() }

    val titleStyle = remember(type, colors, danger) {
        type.title.kitText().copy(
            color = if (danger) colors.error else colors.ink,
            lineHeight = 20.sp,
            lineHeightStyle = RowLineStyle,
            lineBreak = LineBreak.Paragraph,
        )
    }
    val subStyle = remember(type, colors) {
        type.subtitle.kitText().copy(
            color = colors.sub,
            lineHeight = 17.sp,
            lineHeightStyle = RowLineStyle,
            lineBreak = LineBreak.Paragraph,
        )
    }
    val valueStyle = remember(type, colors) {
        type.value.kitText().copy(color = colors.sub, lineHeight = 17.sp, lineHeightStyle = RowLineStyle)
    }
    val tagStyle = remember(type, colors) {
        type.chip.kitText().copy(
            color = colors.onPrimary,
            fontSize = 11.sp,
            fontWeight = FontWeight.Bold,
            lineHeight = (11f * 1.35f).sp,
            lineHeightStyle = RowLineStyle,
        )
    }

    // The title text, with the tag as an inline box after it.
    val tagLabel = titleTag
    val titleBase = titleAnnotated ?: AnnotatedString(title)
    val titleParts = remember(titleBase, tagLabel, tagStyle, colors, density) {
        if (tagLabel == null) {
            Triple(titleBase, emptyList<AnnotatedString.Range<Placeholder>>(), emptyMap<String, InlineTextContent>())
        } else {
            val measured = measurer.measure(tagLabel, tagStyle)
            // text + 7 + 7 padding + 2 lead (the space before it is about 4 at 15sp, the guide gap is 6)
            val w = with(density) { (measured.size.width + 16.dp.toPx()).toSp() }
            val h = with(density) { (measured.size.height + 2.dp.toPx()).toSp() }
            val placeholder = Placeholder(w, h, PlaceholderVerticalAlign.TextCenter)
            val builder = AnnotatedString.Builder()
            builder.append(titleBase)
            builder.append(' ')
            val start = builder.length
            builder.appendInlineContent(TAG_ID, "�")
            val end = builder.length
            val inline = mapOf(
                TAG_ID to InlineTextContent(placeholder) {
                    Box(
                        Modifier
                            .fillMaxSize()
                            .padding(start = 2.dp)
                            .background(colors.primary, CircleShape),
                        contentAlignment = Alignment.Center,
                    ) { BasicText(tagLabel, style = tagStyle) }
                },
            )
            Triple(
                builder.toAnnotatedString(),
                listOf(AnnotatedString.Range(placeholder, start, end)),
                inline,
            )
        }
    }
    val titlePlain = remember(title) { title.replace("­", "").trim() }
    // The data-only cut: null means the subtitle wraps in full, as everywhere else.
    val subLines = subtitleDataLines?.coerceIn(1, 2) ?: Int.MAX_VALUE

    val valueText = (trailing as? RowTrailing.Value)?.text
    val tileSize = Kit.space.rowTile
    val spec = RowSpec(
        key = title,
        title = titleParts.first,
        titlePlain = titlePlain,
        placeholders = titleParts.second,
        subtitle = subtitle,
        subMaxLines = subLines,
        valueText = valueText,
        titleStyle = titleStyle,
        subStyle = subStyle,
        hasTile = icon != null || iconPainter != null,
        tile = tileSize,
        chipOnTitleLine = Kit.room.growth > KitSpacing.TILE_MAX_GROW,
        kind = kind,
        chevronWithValue = (trailing as? RowTrailing.Value)?.chevron == true,
        state = state,
        pad = Kit.space.cardPad,
        tileGap = Kit.space.tileGap,
        endGap = Kit.space.endGap,
        pillMaxLines = Kit.room.pillMaxLines,
        pillMaxTextLines = Kit.room.pillMaxTextLines,
        maxLinesBeside = Kit.room.maxLinesBeside,
    )
    if (!kind.control) {
        SideEffect { state.report(title, null) }
    }

    val press = when {
        trailing is RowTrailing.Switch -> Modifier.clip(shape).toggleable(
            value = trailing.checked,
            enabled = enabled && trailing.enabled,
            role = Role.Switch,
            onValueChange = trailing.onChange,
        )
        onClick != null -> Modifier.tap(shape, enabled = enabled, onClick = onClick)
        else -> Modifier
    }

    Box(
        modifier
            .fillMaxWidth()
            .clip(shape)
            .background(colors.card)
            .border(1.dp, colors.edge, shape)
            .then(press),
    ) {
        // A disabled row is 45%. Each part dims itself; the pill is left out because it draws its own
        // disabled look (a grey fill), which would otherwise dim twice.
        val dim = if (enabled) Modifier else Modifier.alpha(0.45f)
        RowLayout(spec, Modifier) {
            if (icon != null || iconPainter != null) {
                Box(Modifier.layoutId(RowSlot.Tile).then(dim)) {
                    if (icon != null) {
                        IconTile(icon, tone, size = tileSize)
                    } else {
                        IconTile(iconPainter!!, tone, size = tileSize)
                    }
                }
            }
            BasicText(
                text = titleParts.first,
                modifier = Modifier
                    .layoutId(RowSlot.Title)
                    .then(dim)
                    .then(
                        if (tagLabel != null || titleAnnotated != null) {
                            val spoken = if (tagLabel != null) "$title, $tagLabel" else title
                            Modifier.clearAndSetSemantics { this.text = AnnotatedString(spoken) }
                        } else {
                            Modifier
                        },
                    ),
                style = titleStyle,
                inlineContent = titleParts.third,
            )
            if (subtitle != null) {
                BasicText(
                    text = subtitle,
                    modifier = Modifier.layoutId(RowSlot.Sub).then(dim),
                    style = subStyle,
                    maxLines = subLines, // mkit-ui: data
                    overflow = if (subLines == Int.MAX_VALUE) TextOverflow.Clip else TextOverflow.Ellipsis, // mkit-ui: data
                )
            }
            when (trailing) {
                RowTrailing.None -> {}
                RowTrailing.Chevron -> RowChevron(Modifier.layoutId(RowSlot.Chev).then(dim))
                is RowTrailing.Value -> {
                    BasicText(text = trailing.text, modifier = Modifier.layoutId(RowSlot.Value).then(dim), style = valueStyle)
                    BasicText(text = trailing.text, modifier = Modifier.layoutId(RowSlot.ValueLine).then(dim), style = subStyle)
                    if (trailing.chevron) RowChevron(Modifier.layoutId(RowSlot.Chev).then(dim))
                }
                is RowTrailing.Switch -> Switch(
                    checked = trailing.checked,
                    onCheckedChange = null,
                    modifier = Modifier.layoutId(RowSlot.Trailing).then(dim),
                    enabled = trailing.enabled,
                )
                is RowTrailing.Status -> StatusChip(
                    text = trailing.text,
                    tone = trailing.tone,
                    modifier = Modifier.layoutId(RowSlot.Trailing).then(dim),
                )
                is RowTrailing.Pill -> Pill(
                    label = trailing.label,
                    onClick = trailing.onClick,
                    modifier = Modifier.layoutId(RowSlot.Trailing),
                    icon = trailing.icon,
                    enabled = enabled,
                )
                is RowTrailing.Progress -> RowProgress(trailing.percent, Modifier.layoutId(RowSlot.Trailing).then(dim))
                RowTrailing.Spinner -> RowSpinner(Modifier.layoutId(RowSlot.Trailing).then(dim))
                is RowTrailing.ProTag -> TapBox(
                    visible = RowTagVisible,
                    shape = CircleShape,
                    onClick = trailing.onClick,
                    label = "Pro",
                    modifier = Modifier.layoutId(RowSlot.Trailing).then(dim).visualVertical(RowTagVisible),
                    enabled = enabled,
                ) {
                    Icon(
                        imageVector = KitIcons.crown,
                        contentDescription = null,
                        modifier = Modifier.size(16.dp),
                        tint = ProGold.Gold2,
                    )
                }
            }
        }
    }
}

@Composable
private fun RowChevron(modifier: Modifier) {
    Icon(
        imageVector = KitIcons.chevron,
        contentDescription = null,
        modifier = modifier.size(20.dp),
        tint = Kit.colors.sub,
    )
}

private val ProgressBarWidth = 56.dp
private val ProgressBarHeight = 3.dp

/**
 * The download at the end of a row (guide .upct): the percent in the ink, 12.5 / 600, right over a
 * 56 x 3 bar with a 4 gap. The bar is the primary on the surface-variant track. With no percent only
 * the bar shows and it runs on its own.
 */
@Composable
private fun RowProgress(percent: Int?, modifier: Modifier) {
    val c = Kit.colors
    val type = Kit.type
    val style = remember(type, c) {
        type.value.copy(color = c.ink, fontWeight = FontWeight.SemiBold, lineHeight = 17.sp).kitText()
    }
    val shown by animateFloatAsState(
        (percent ?: 0).coerceIn(0, 100) / 100f,
        tween(200),
        label = "kitRowProgress",
    )
    Column(modifier, horizontalAlignment = Alignment.End) {
        if (percent != null) {
            BasicText(text = percentText(percent), style = style)
            Spacer(Modifier.height(4.dp))
        }
        Box(
            Modifier
                .width(ProgressBarWidth)
                .height(ProgressBarHeight)
                .clip(CircleShape)
                .background(c.surfaceVariant),
        ) {
            if (percent == null) {
                LinearProgressIndicator(
                    modifier = Modifier.fillMaxWidth().height(ProgressBarHeight),
                    color = c.primary,
                    trackColor = Color.Transparent,
                )
            } else {
                Box(
                    Modifier
                        .fillMaxHeight()
                        .fillMaxWidth(shown)
                        .background(c.primary)
                        .semantics { progressBarRangeInfo = ProgressBarRangeInfo(shown, 0f..1f) },
                )
            }
        }
    }
}

/** "45%" in the phone's own digits. */
internal fun percentText(percent: Int): String =
    NumberFormat.getPercentInstance().format(percent.coerceIn(0, 100) / 100.0)

/** The row spinner: 16 at 1x text, 24 at 2x (guide: calc(16 + 8 x (fs - 1))), stroke 2 growing to 2.5. */
@Composable
private fun RowSpinner(modifier: Modifier) {
    val scale = LocalDensity.current.fontScale.coerceIn(1f, 2f)
    CircularProgressIndicator(
        modifier = modifier.size((16f + 8f * (scale - 1f)).dp),
        color = Kit.colors.sub,
        strokeWidth = (2f + 0.5f * (scale - 1f)).dp,
    )
}
