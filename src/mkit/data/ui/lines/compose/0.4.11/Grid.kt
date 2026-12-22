package mkit.ui

import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.Placeable
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.constrainHeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min

/**
 * Equal cells in rows. The column count follows the room, not the device: [minCell] is in room dp
 * (dp divided by the text growth g, so big text means fewer columns), clamped to 1..[maxColumns].
 *
 *   columns = clamp(floor((widthDp / g + gap) / (minCell + gap)), 1, maxColumns)
 *   g       = 15.sp.toDp() / 15
 *
 * Every cell in a row has the row's height (the tallest cell's intrinsic height at the cell width), so
 * cards in one row line up. Each child is measured once, with fixed constraints. Placement is
 * RTL-aware. The last row keeps the same cell width, so a lone cell does not stretch.
 */
@Composable
fun KitGrid(
    modifier: Modifier = Modifier,
    maxColumns: Int = 2,
    minCell: Float = 120f,
    gap: Dp = 8.dp,
    content: @Composable () -> Unit,
) {
    Layout(content = content, modifier = modifier) { measurables, constraints ->
        val width = if (constraints.hasBoundedWidth) constraints.maxWidth else 360.dp.roundToPx()
        val gapPx = gap.roundToPx()
        val gapDp = gap.value
        val g = 15.sp.toDp().value / 15f
        val widthDp = width / density
        val fit = floor((widthDp / g + gapDp) / (minCell + gapDp)).toInt()
        val columns = max(1, min(max(1, maxColumns), fit))
        val cellW = max(0, (width - gapPx * (columns - 1)) / columns)

        val rows = measurables.chunked(columns)
        val placed = ArrayList<List<Placeable>>(rows.size)
        val rowHeights = IntArray(rows.size)
        for ((i, row) in rows.withIndex()) {
            val rowH = row.maxOf { it.maxIntrinsicHeight(cellW) }
            rowHeights[i] = rowH
            placed.add(row.map { it.measure(Constraints.fixed(cellW, rowH)) })
        }

        val total = rowHeights.sum() + gapPx * max(0, rows.size - 1)
        layout(width, constraints.constrainHeight(total)) {
            var y = 0
            for ((i, row) in placed.withIndex()) {
                for ((c, p) in row.withIndex()) p.placeRelative(c * (cellW + gapPx), y)
                y += rowHeights[i] + gapPx
            }
        }
    }
}
