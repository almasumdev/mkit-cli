package mkit.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.calculateEndPadding
import androidx.compose.foundation.layout.calculateStartPadding
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.AlignmentLine
import androidx.compose.ui.layout.FirstBaseline
import androidx.compose.ui.layout.LastBaseline
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.Placeable
import androidx.compose.ui.layout.layoutId
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.constrainHeight
import androidx.compose.ui.unit.dp
import kotlin.math.ceil
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/*
 * The card header: a large lead (app icon, avatar), a title, an extra block under the title (chips, a
 * status line) and an end item (a plus, a switch). Docs/ui-guide, Row area, "Tile row".
 *
 * Widths: the title is laid out beside the lead and the end item. The extra block first gets the same
 * narrow width (text start to the end item's start). If its natural one-line width fits there, it stays
 * in the narrow width. Only when it does not fit does it get the full width, from the text start to the
 * row's end edge, so it runs under the end item. With extraUnderEnd = false (and with asRow) it never
 * does: it always stays in the narrow width and wraps there, and the line rule below counts its rows.
 *
 * Vertical anchor: the lead and the end item share one anchor, by the kit's line rule. Count the lines:
 * the title's lines, plus one for an extra block that is a single row in the narrow width (or two when it
 * is taller). One row = the extra's own single-row height (its height laid out with no width limit, its
 * top gap included), so a chip row with a gap above it still counts as one. With 1 or 2 lines and the
 * extra beside the end item, the lead, the block (the cap top of the title's first line to the bottom of
 * the extra) and the end item are centred on each other, even when the block is a little taller than the
 * lead. With 3 or more lines, or a control under the text, the lead sits at the top and centres on the
 * anchor lines ([topAnchorBottom]): a one-line title and the extra's first row, the block a 2-line tile
 * row centres on, so the top of the row is a 2-line row's and the rest runs below; the first title line
 * when the title wraps. An extra that runs under the end item always anchors on the first title line,
 * so the end item never sits over it. The end item centres on the same anchor. Its 48dp touch box may
 * reach into the row padding.
 *
 * Options (each off by default, so a caller that sets none gets the rule above to the pixel):
 *  - No lead: the end item takes the lead's anchor. 1 or 2 lines: it centres on the block (cap top to
 *    the bottom); 3 or more: on the anchor lines above. If it reaches above the title, the title moves down.
 *  - gap: one value for both the tile gap and the end gap.
 *  - controlTitle: the end item is a control (a switch). It moves under the text, at the text's start
 *    edge, when this title beside it needs more than Kit.room.maxLinesBeside lines or is cramped (fewer
 *    than UnderControlState.MIN_CHARS of its characters fit and it is longer). The text then runs to the
 *    row's end, the lead centres on the anchor lines, and the control sits 0.6 x the subtitle font (the
 *    title font with no extra) under the last baseline, placed by its visible part ([visualVertical]).
 *  - extraUnderEnd = false: the extra always stays beside the end item, in the narrow width, and wraps
 *    there. The line count then decides as usual: a 2-line block centres, 3 or more lines (a status that
 *    wraps to 2 under a 1-line title) anchor on the title and the status's first row.
 *  - asRow: the geometry of a centred Row, for apps that had their own. Implies extraUnderEnd = false;
 *    with 1 or 2 lines the lead, the title + extra box and the end item centre on each other by their
 *    boxes; with 3 or more the rule above, and nothing starts above the content top.
 */

private enum class TileSlot { Lead, Title, Extra, End }

/** Cap height as a share of the font size, the same approximation [RowLayout] uses. */
private const val TILE_CAP_RATIO = 0.7f

/** Rounding slack when comparing the extra's height with its own single-row height. */
private const val TILE_ROW_SLACK = 1.15f

/** Gap above a control moved under the text, as a share of the font of the line above it. */
private const val TILE_UNDER_GAP = 0.6f

/**
 * A card header with a [lead] of [leadSize] square, a [title], an optional [extra] block under it and an
 * optional [end] item. Every child is measured once (the verdicts read intrinsics); RTL is handled with
 * relative placement; no text is cut.
 *
 * [title] must be a Text (or a Row with a Text) so it reports its first baseline; [titleSize] is that
 * Text's font size, used for the cap height (the default is the kit's row title). [extra] includes its
 * own top gap. [contentPadding] is the card padding around everything.
 *
 * @param lead the leading art, or null for none: the end item then takes its anchor.
 * @param gap both gaps (lead to text, text to end item); null keeps Kit.space.tileGap and endGap.
 * @param controlTitle the title's plain text when [end] is a control that may move under the text at big
 *   text (needs a lead). Null keeps the end item beside.
 * @param asRow lay out as a centred Row at 1 or 2 lines (boxes, not the cap-top block), and never run the
 *   extra under the end item (it implies [extraUnderEnd] = false). For an app header that was a Row and
 *   must keep its pixels.
 * @param extraUnderEnd let an extra whose one-line width does not fit beside the end item run under it,
 *   at the full width (the default). False keeps it beside the end item, wrapping in the narrow width, so
 *   a short title and a status centre by the line rule instead of anchoring on the title line.
 */
@Composable
fun KitTileRow(
    lead: (@Composable () -> Unit)?,
    title: @Composable () -> Unit,
    modifier: Modifier = Modifier,
    extra: (@Composable () -> Unit)? = null,
    end: (@Composable () -> Unit)? = null,
    leadSize: Dp = Kit.space.leadLarge,
    contentPadding: PaddingValues = PaddingValues(Kit.space.cardPad),
    titleSize: TextUnit = Kit.type.title.fontSize,
    gap: Dp? = null,
    controlTitle: String? = null,
    asRow: Boolean = false,
    extraUnderEnd: Boolean = true,
) {
    val tileGap = gap ?: Kit.space.tileGap
    val endGap = gap ?: Kit.space.endGap
    val maxLinesBeside = Kit.room.maxLinesBeside
    val subtitleSize = Kit.type.subtitle.fontSize
    // asRow keeps the extra beside the end item too.
    val extraMayRunUnder = extraUnderEnd && !asRow
    Layout(
        content = {
            if (lead != null) Box(Modifier.layoutId(TileSlot.Lead), contentAlignment = Alignment.Center) { lead() }
            Box(Modifier.layoutId(TileSlot.Title)) { title() }
            if (extra != null) Box(Modifier.layoutId(TileSlot.Extra)) { extra() }
            if (end != null) Box(Modifier.layoutId(TileSlot.End)) { end() }
        },
        modifier = modifier,
    ) { measurables, constraints ->
        fun find(slot: TileSlot) = measurables.firstOrNull { it.layoutId == slot }

        val width = if (constraints.hasBoundedWidth) constraints.maxWidth else 360.dp.roundToPx()
        val padStart = contentPadding.calculateStartPadding(layoutDirection).roundToPx()
        val padEnd = contentPadding.calculateEndPadding(layoutDirection).roundToPx()
        val padTop = contentPadding.calculateTopPadding().roundToPx()
        val padBottom = contentPadding.calculateBottomPadding().roundToPx()
        val leadM = find(TileSlot.Lead)
        val leadPx = if (leadM != null) leadSize.roundToPx() else 0
        val gapLead = if (leadM != null) tileGap.roundToPx() else 0
        val gapEnd = endGap.roundToPx()
        val inner = max(0, width - padStart - padEnd)

        val leadPl = leadM?.measure(Constraints.fixed(leadPx, leadPx))
        val endPl = find(TileSlot.End)?.measure(Constraints(maxWidth = max(0, inner - leadPx - gapLead - gapEnd)))
        val textX = padStart + leadPx + gapLead
        val besideW = max(0, inner - leadPx - gapLead - if (endPl != null) endPl.width + gapEnd else 0)
        val fullW = max(0, inner - leadPx - gapLead)
        val titleM = find(TileSlot.Title)!!
        val extraM = find(TileSlot.Extra)
        // One title line, read from intrinsics (no extra measure).
        val oneLineH = max(1, titleM.maxIntrinsicHeight(Constraints.Infinity))

        // A control moves under the text when its title beside it needs too many lines or is cramped.
        // Read from intrinsics at the beside width, so it cannot flip once the control has moved.
        val under = controlTitle != null && controlTitle.isNotEmpty() && endPl != null && leadPl != null && run {
            val linesBeside = (titleM.maxIntrinsicHeight(besideW).toFloat() / oneLineH).roundToInt()
            val glyph = titleM.maxIntrinsicWidth(Constraints.Infinity).toFloat() / controlTitle.length
            val chars = if (glyph > 0f) besideW / glyph else Float.MAX_VALUE
            linesBeside > maxLinesBeside || (chars < UnderControlState.MIN_CHARS && controlTitle.length > chars)
        }
        // Does the extra block fit one line in the narrow width? Read from intrinsics, so it is measured once.
        // When it may not run under the end item, it stays in the narrow width and wraps there.
        val underEnd = !under && extraMayRunUnder && extraM != null && endPl != null &&
            extraM.maxIntrinsicWidth(Constraints.Infinity) > besideW
        val titleW = if (under) fullW else besideW
        val extraW = if (under || underEnd) fullW else besideW
        val titlePl = titleM.measure(Constraints(maxWidth = titleW))
        val extraPl = extraM?.measure(Constraints(maxWidth = extraW))

        fun Placeable.line(l: AlignmentLine, fallback: Int): Int =
            this[l].let { if (it == AlignmentLine.Unspecified) fallback else it }

        // The block, in px from the title box top.
        val capPx = TILE_CAP_RATIO * titleSize.toPx()
        val capTopRel = titlePl.line(FirstBaseline, (titlePl.height * 0.8f).roundToInt()) - capPx
        val textH = titlePl.height + (extraPl?.height ?: 0)
        val bottomRel = if (extraPl == null) titlePl.line(LastBaseline, titlePl.height).toFloat() else textH.toFloat()
        val blockH = bottomRel - capTopRel
        val leadH = leadPx.toFloat()
        // The line rule: 1 or 2 lines with the extra beside the end item centre on the block, else on the
        // anchor lines (below).
        val titleLines = max(1, (titlePl.height.toFloat() / oneLineH).roundToInt())
        // The extra's rows: its height against its own single-row height (laid out with no width limit).
        val extraLines = when {
            extraPl == null -> 0
            extraPl.height <= TILE_ROW_SLACK * extraM!!.maxIntrinsicHeight(Constraints.Infinity) -> 1
            else -> 2
        }
        val tall = under || underEnd || titleLines + extraLines > 2
        val endH = endPl?.height?.toFloat() ?: 0f
        // Tall: the anchor lines, cap top to [topAnchorBottom]. The extra's first row ends one single-row
        // height under the title, where a 2-line tile row's block ends. An extra that runs under the end
        // item never counts, so the end item stays on the first title line, clear of it.
        val extraFirstRel = if (extraPl != null && !underEnd) {
            titlePl.height + min(extraPl.height, extraM!!.maxIntrinsicHeight(Constraints.Infinity)).toFloat()
        } else {
            null
        }
        val anchorBottomRel = topAnchorBottom(titleLines, capTopRel + capPx, extraFirstRel)
        val anchorH = anchorBottomRel - capTopRel

        var leadTop = 0f
        var titleTop: Float
        var endTop = 0f
        var endX = width - padEnd - (endPl?.width ?: 0)
        var contentBottom: Float
        if (leadPl == null) {
            // No lead: the end item takes the anchor; the title moves down if the end item reaches above it.
            titleTop = 0f
            contentBottom = textH.toFloat()
            if (endPl != null) {
                val centre = if (!tall) (capTopRel + bottomRel) / 2f else capTopRel + anchorH / 2f
                val endTopRel = centre - endH / 2f
                titleTop = max(0f, -endTopRel)
                endTop = titleTop + endTopRel
                contentBottom = max(titleTop + textH, endTop + endH)
            }
        } else if (asRow && !tall) {
            // A centred Row, to the pixel: the boxes centre on each other.
            val contentH = maxOf(leadPx, textH, endPl?.height ?: 0)
            leadTop = ((contentH - leadPx) / 2f).roundToInt().toFloat()
            titleTop = ((contentH - textH) / 2f).roundToInt().toFloat()
            endTop = ((contentH - endH) / 2f).roundToInt().toFloat()
            contentBottom = contentH.toFloat()
        } else if (!tall) {
            contentBottom = max(leadH, blockH)
            val cy = contentBottom / 2f
            leadTop = cy - leadH / 2f
            titleTop = cy - blockH / 2f - capTopRel
            // The end item shares the lead's anchor. Its touch box may reach into the padding above and
            // below the content; only what goes past the padding moves the content down or adds height.
            val endCy = leadTop + leadH / 2f
            val shift = if (endPl != null) max(0f, endH / 2f - endCy - padTop) else 0f
            leadTop += shift
            titleTop += shift
            contentBottom += shift
            endTop = endCy + shift - endH / 2f
            if (endPl != null) contentBottom = max(contentBottom, endTop + endH - padBottom)
        } else {
            leadTop = max(0f, (anchorH - leadH) / 2f)
            val capTopY = max(0f, (leadH - anchorH) / 2f)
            titleTop = capTopY - capTopRel
            // asRow sizes by the text box, as the Row did; the default by the block's bottom.
            val textBottom = if (asRow) textH.toFloat() else bottomRel
            contentBottom = max(leadTop + leadH, titleTop + textBottom)
            val endCy = leadTop + leadH / 2f
            // The end item beside reaches into the padding first (as above); asRow also keeps the title
            // from starting above the content top. A control under the text does not shift anything.
            val endShift = if (endPl != null && !under) endH / 2f - endCy - padTop else 0f
            val shift = max(0f, max(endShift, if (asRow) -titleTop else 0f))
            leadTop += shift
            titleTop += shift
            contentBottom += shift
            if (under) {
                // Under the text at its start edge; the gap and the bottom go by the visible part.
                val last = if (extraPl != null) {
                    titlePl.height + extraPl.line(LastBaseline, extraPl.height)
                } else {
                    titlePl.line(LastBaseline, titlePl.height)
                }
                val underFont = if (extraPl != null) subtitleSize else titleSize
                val visTop = endPl!!.line(VisualTop, 0)
                val visH = (endPl.line(VisualBottom, endPl.height) - visTop).toFloat()
                val trackTop = titleTop + last + TILE_UNDER_GAP * underFont.toPx()
                endTop = trackTop - (endH - visH) / 2f
                endX = textX
                contentBottom = max(contentBottom, trackTop + visH)
            } else {
                endTop = endCy + shift - endH / 2f
                if (endPl != null) contentBottom = max(contentBottom, endTop + endH - padBottom)
            }
        }
        val rowH = padTop + ceil(contentBottom).toInt() + padBottom

        layout(width, constraints.constrainHeight(rowH)) {
            leadPl?.placeRelative(padStart, padTop + leadTop.roundToInt())
            titlePl.placeRelative(textX, padTop + titleTop.roundToInt())
            extraPl?.placeRelative(textX, padTop + (titleTop + titlePl.height).roundToInt())
            endPl?.placeRelative(endX, padTop + endTop.roundToInt())
        }
    }
}
