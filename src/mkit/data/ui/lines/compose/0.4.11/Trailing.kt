package mkit.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.text.appendInlineContent
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.layoutId
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.Placeholder
import androidx.compose.ui.text.PlaceholderVerticalAlign
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.constrainHeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import kotlin.math.max

private const val SlotText = "kit-text"
private const val SlotTrailing = "kit-trailing"

/**
 * A text with a control at its end (an action word, a close X, a button), beside it when there is
 * room and under it when there is not. The same rule the kit rows use (docs/ui-guide, Big text): the
 * controls go under, at the end side, when fewer than [minChars] characters of [plain] fit beside them,
 * or when the words would need more than [maxLinesBeside] lines there ([Kit.room] gives it per tier).
 *
 * [plain] is the text [text] draws, set in [style], so the verdict can be measured; [leadIcon] says the
 * text starts with a 1.5 em inline icon (see [InlineIconText]), which is part of what is measured.
 * [gap] is the room between the text and the controls beside it, [underGap] the room above the controls
 * once they are under. The controls' width comes from intrinsics, so every child is measured once, after
 * the verdict. Under, the text takes the full width.
 */
@Composable
fun KitBesideOrUnder(
    plain: String,
    style: TextStyle,
    modifier: Modifier = Modifier,
    maxLinesBeside: Int = Kit.room.maxLinesBeside,
    minChars: Float = UnderControlState.MIN_CHARS,
    leadIcon: Boolean = false,
    gap: Dp = 8.dp,
    underGap: Dp = 0.dp,
    text: @Composable () -> Unit,
    trailing: @Composable () -> Unit,
) {
    BesideOrUnderLayout(
        plain = plain,
        style = style,
        modifier = modifier,
        maxLinesBeside = maxLinesBeside,
        minChars = minChars,
        leadIcon = leadIcon,
        gap = gap,
        underGap = underGap,
        textVertical = 0.dp,
        text = text,
        trailing = trailing,
    )
}

/**
 * The layout behind [KitBesideOrUnder]. [textVertical] is room above and below the text that the
 * controls' own 48 dp touch height may overlap: beside, the body is as tall as the larger of the padded
 * text and the controls; under, the room is above the text only, since the controls' box brings its own
 * below (a one-line note is then 48 tall, not 48 plus padding).
 */
@Composable
internal fun BesideOrUnderLayout(
    plain: String,
    style: TextStyle,
    modifier: Modifier,
    maxLinesBeside: Int,
    minChars: Float,
    leadIcon: Boolean,
    gap: Dp,
    underGap: Dp,
    textVertical: Dp,
    text: @Composable () -> Unit,
    trailing: @Composable () -> Unit,
) {
    val measurer = rememberTextMeasurer(cacheSize = 8)
    Layout(
        content = {
            Box(Modifier.layoutId(SlotText)) { text() }
            Box(Modifier.layoutId(SlotTrailing)) { trailing() }
        },
        modifier = modifier,
    ) { measurables, constraints ->
        val textM = measurables.first { it.layoutId == SlotText }
        val trailingM = measurables.first { it.layoutId == SlotTrailing }

        val width = if (constraints.hasBoundedWidth) constraints.maxWidth else 360.dp.roundToPx()
        val gapPx = gap.roundToPx()
        val underGapPx = underGap.roundToPx()
        val vertical = textVertical.roundToPx()

        // The controls' natural width, from intrinsics: a Measurable may be measured only once per
        // pass, and the verdict below decides the final constraints.
        val trailingW = minOf(width, trailingM.maxIntrinsicWidth(Constraints.Infinity))
        val hasTrailing = trailingW > 0
        val besideW = max(1, width - if (hasTrailing) trailingW + gapPx else 0)

        var under = false
        if (hasTrailing && plain.isNotEmpty()) {
            val oneLine = measurer.measure(
                text = plain,
                style = style.kitText(),
                softWrap = false,
                layoutDirection = layoutDirection,
                density = this,
            )
            val glyph = oneLine.size.width.toFloat() / plain.length
            under = glyph > 0f && besideW / glyph < minChars
            if (!under) {
                // Also under when the words take more lines beside the controls than allowed. A lead
                // icon is the text's first character (1.5 em wide), so it is part of what is measured.
                val beside = if (leadIcon) {
                    measurer.measure(
                        text = buildAnnotatedString {
                            appendInlineContent("icon", " ")
                            append("⁠")
                            append(plain)
                        },
                        style = style.kitText(),
                        placeholders = listOf(
                            AnnotatedString.Range(Placeholder(1.5.em, 1.15.em, PlaceholderVerticalAlign.TextCenter), 0, 1),
                        ),
                        constraints = Constraints(maxWidth = besideW),
                        layoutDirection = layoutDirection,
                        density = this,
                    )
                } else {
                    measurer.measure(
                        text = plain,
                        style = style.kitText(),
                        constraints = Constraints(maxWidth = besideW),
                        layoutDirection = layoutDirection,
                        density = this,
                    )
                }
                under = beside.lineCount > maxLinesBeside
            }
        }

        val textP = textM.measure(Constraints(maxWidth = if (under) width else besideW))
        val trailingP = trailingM.measure(Constraints(maxWidth = width))

        if (under) {
            val rowTop = vertical + textP.height + underGapPx
            layout(width, constraints.constrainHeight(rowTop + trailingP.height)) {
                textP.placeRelative(0, vertical)
                trailingP.placeRelative(width - trailingP.width, rowTop)
            }
        } else {
            val h = max(textP.height + 2 * vertical, trailingP.height)
            layout(width, constraints.constrainHeight(h)) {
                textP.placeRelative(0, (h - textP.height) / 2)
                trailingP.placeRelative(width - trailingP.width, (h - trailingP.height) / 2)
            }
        }
    }
}
