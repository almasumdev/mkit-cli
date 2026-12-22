package mkit.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.SubcomposeLayout
import androidx.compose.ui.layout.layoutId
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.LineBreak
import androidx.compose.ui.text.style.LineHeightStyle
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.constrainHeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlin.math.ceil
import kotlin.math.max
import kotlin.math.roundToInt

/** What the Pro banner shows. The band (feature icons and price) only exists when it is not [Owned]. */
sealed interface BannerState {
    /** Not owned, no offer: the band shows the regular price. */
    object Free : BannerState

    /** A launch offer: [oldPrice] is struck before the price pill. */
    class Offer(val oldPrice: String) : BannerState

    /**
     * Owned: a green tick on the crown tile, no band. [label] is the line under the title ("Every
     * feature is yours"); when blank the `line` passed to [ProBanner] is used.
     */
    class Owned(val label: String) : BannerState
}

private enum class BannerSlot { Ghost, Tile, Title, Line, Chev, Band }

private val BannerLineStyle = LineHeightStyle(LineHeightStyle.Alignment.Center, LineHeightStyle.Trim.None)
private val SealGreen = Color(0xFF1F9D55)

private const val CAP_RATIO = 0.7f

/** Watermark sizes in order of preference: 112, then 104 down to 56 by 8. */
private val GhostSizes = intArrayOf(112, 104, 96, 88, 80, 72, 64, 56)

/**
 * The Pro banner for the Settings screen (docs/ui-guide, Pro "Settings banner"): a gold gradient card
 * (corner 16, padding 14; start and end Kit.space.cardPad) with a crown tile (48, or the row tile when that is bigger: see below), the [title] (17 / 700) and [line] (13) wrapping in
 * full, a chevron, and under them the band: [features] as icons in soft circles, "+N" for [extraCount]
 * more (and for any icon that does not fit), and the [price] pill at the end. The whole card is one tap
 * target and its ripple is the card shape.
 *
 * The tile is 48, or [Kit.space]'s rowTile when that is bigger (big text: up to 54 at 1.5x and over), so
 * it is never smaller than the row tiles next to it. The crown and the corner follow the size (28/48 and
 * 14/48). Up to 1.3x the row tile is at most 48 and the tile stays exactly 48.
 *
 * Start and end padding are [Kit.space]'s cardPad (14 at Roomy), top and bottom 14. The title and line
 * start where a [KitRow]'s text starts (cardPad + rowTile + tileGap), so they line up with the rows under
 * the banner (1.3x: the 48 tile then has a gap of 11 where the rows' 47 tile has 12). Only when the 48
 * tile would leave less than 10 before that start (1x up to about 1.15x) does the text keep its 1x
 * place, 14 after the tile: 76 at 1x, 12 past the rows' 64.
 *
 * Anchor, the row rule with the tile: with 1 or 2 lines (title and line together) the tile, the text
 * block (first cap top to last baseline) and the chevron are centred on each other, also when the block
 * is taller than the tile (big text): the header is then as tall as the block. With 3 or more lines the
 * tile and the chevron centre on the anchor lines ([topAnchorBottom]): a one-line title and the first
 * line under it, where a 2-line header puts them, the rest running below; the first title line's cap
 * height when the title wraps. The band never counts.
 *
 * The band has a minimum of 44 and grows with the text. It is always one row: the price pill is
 * measured first at its natural width and never shrinks or wraps, the icons get the rest, and the ones
 * that do not fully fit hide from the end while "+N" grows. Only when the pill cannot fit even alone
 * does it go to its own line under the icons. The crown watermark (112 at 8%) sits behind everything and shrinks
 * toward the chevron corner (down to 56), or is left out, so it never touches a line of text.
 *
 * [onClick] null (a Pro owner, nothing to open) leaves the chevron out, gives the text its room and
 * draws no ripple.
 *
 * [price] null (not loaded) shows a "See Pro" pill ([KitStrings.seePro]) while the card can be tapped
 * and is not owned, so the card always has its button; with no [onClick] the pill is left out.
 * [state] Offer strikes the old price before the pill (not when there is no price).
 */
@Composable
fun ProBanner(
    state: BannerState,
    title: String,
    line: String,
    price: String?,
    features: List<ImageVector>,
    extraCount: Int,
    onClick: (() -> Unit)?,
    modifier: Modifier = Modifier,
) {
    val type = Kit.type
    val shape = remember { RoundedCornerShape(16.dp) }
    val owned = state as? BannerState.Owned
    val oldPrice = (state as? BannerState.Offer)?.oldPrice
    val lineText = if (owned != null && owned.label.isNotBlank()) owned.label else line
    val ink = ProGold.Ink
    val measurer = rememberTextMeasurer(cacheSize = 8)
    // 48, or the row tile when the text has grown it past 48 (1.5x and over: 54).
    val space = Kit.space
    val tileDp = maxOf(48.dp, space.rowTile)

    val titleStyle = remember(type) {
        type.cardTitle.kitText().copy(
            color = ink,
            lineHeight = 22.sp,
            lineHeightStyle = BannerLineStyle,
            lineBreak = LineBreak.Paragraph,
        )
    }
    val lineStyle = remember(type) {
        type.cardLine.kitText().copy(
            color = ProGold.InkSoft,
            fontWeight = FontWeight.Medium,
            lineHeight = 18.sp,
            lineHeightStyle = BannerLineStyle,
            lineBreak = LineBreak.Paragraph,
        )
    }
    val seePro = Kit.strings.seePro
    val shownPrice = price ?: if (onClick != null && owned == null && seePro.isNotBlank()) seePro else null
    val shownOld = if (price != null) oldPrice else null
    val hasBand = owned == null && (features.isNotEmpty() || extraCount > 0 || shownPrice != null)

    Box(
        modifier = modifier
            .fillMaxWidth()
            .clip(shape)
            .bannerGold()
            .then(if (onClick != null) Modifier.tap(shape, onClick = onClick) else Modifier),
    ) {
        Layout(
            content = {
                Icon(
                    imageVector = KitIcons.crown,
                    contentDescription = null,
                    modifier = Modifier.layoutId(BannerSlot.Ghost),
                    tint = ink.copy(alpha = 0.08f),
                )
                Box(Modifier.layoutId(BannerSlot.Tile)) { BannerTile(owned != null, tileDp) }
                BasicText(text = title, modifier = Modifier.layoutId(BannerSlot.Title), style = titleStyle)
                if (lineText.isNotBlank()) {
                    BasicText(text = lineText, modifier = Modifier.layoutId(BannerSlot.Line), style = lineStyle)
                }
                if (onClick != null) {
                    Icon(
                        imageVector = KitIcons.chevron,
                        contentDescription = null,
                        modifier = Modifier.layoutId(BannerSlot.Chev),
                        tint = if (owned != null) ProGold.InkSoft else ink,
                    )
                }
                if (hasBand) {
                    ProBand(
                        features = features,
                        extraCount = extraCount,
                        price = shownPrice,
                        oldPrice = shownOld,
                        modifier = Modifier.layoutId(BannerSlot.Band),
                    )
                }
            },
        ) { measurables, constraints ->
            fun find(slot: BannerSlot) = measurables.firstOrNull { it.layoutId == slot }

            val ltr = layoutDirection == LayoutDirection.Ltr
            val width = if (constraints.hasBoundedWidth) constraints.maxWidth else 360.dp.roundToPx()
            // Top and bottom stay 14; start and end are the row's card padding (14 at Roomy, so 1x is unchanged).
            val padY = 14.dp.roundToPx()
            val pad = space.cardPad.roundToPx()
            val chevGap = 14.dp.roundToPx()
            val tilePx = tileDp.roundToPx()
            val chevPx = if (onClick != null) 22.dp.roundToPx() else 0
            val bandGap = 12.dp.roundToPx()
            // The text starts where a KitRow's text starts (card padding + row tile + tile gap, each
            // rounded like RowLayout), so the banner title lines up with the rows under it. When the 48
            // tile is bigger than the row tile, that leaves a smaller gap after it; under 10 (the kit's
            // smallest tile gap: 1x up to about 1.15x) the text keeps its 1x place, 14 after the tile (76).
            val rowTextStart = pad + space.rowTile.roundToPx() + space.tileGap.roundToPx()
            val textStart = if (rowTextStart - pad - tilePx >= 10.dp.roundToPx()) {
                rowTextStart
            } else {
                pad + tilePx + 14.dp.roundToPx()
            }
            val textW = max(1, width - textStart - pad - chevPx - (if (chevPx > 0) chevGap else 0))

            val tilePl = find(BannerSlot.Tile)!!.measure(Constraints.fixed(tilePx, tilePx))
            val chevPl = find(BannerSlot.Chev)?.measure(Constraints.fixed(chevPx, chevPx))
            val titlePl = find(BannerSlot.Title)!!.measure(Constraints(maxWidth = textW))
            val linePl = find(BannerSlot.Line)?.measure(Constraints(maxWidth = textW))

            val tL = measurer.measure(
                text = AnnotatedString(title),
                style = titleStyle,
                constraints = Constraints(maxWidth = textW),
                layoutDirection = layoutDirection,
                density = this,
            )
            val lL: TextLayoutResult? = if (linePl != null) {
                measurer.measure(
                    text = AnnotatedString(lineText),
                    style = lineStyle,
                    constraints = Constraints(maxWidth = textW),
                    layoutDirection = layoutDirection,
                    density = this,
                )
            } else {
                null
            }

            // The header anchor. All px, relative to the text box top until placed.
            val capPx = CAP_RATIO * titleStyle.fontSize.toPx()
            val base0 = tL.getLineBaseline(0)
            val capTopRel = base0 - capPx
            val lineTopRel = titlePl.height.toFloat()
            val lastBaseRel = if (lL != null) {
                lineTopRel + lL.getLineBaseline(lL.lineCount - 1)
            } else {
                tL.getLineBaseline(tL.lineCount - 1)
            }
            val blockH = lastBaseRel - capTopRel
            val lines = tL.lineCount + (lL?.lineCount ?: 0)
            val textBoxH = (titlePl.height + (linePl?.height ?: 0)).toFloat()
            val tile = tilePx.toFloat()
            val chev = chevPx.toFloat()

            val headerH: Float
            val tileTop: Float
            val textTop: Float
            val chevTop: Float
            if (lines < 3) {
                // Centred: the tile, the text block (cap top to last baseline) and the chevron share a middle,
                // also when the block is taller than the tile (big text): the header is then as tall as the block.
                headerH = max(tile, max(blockH, chev))
                tileTop = (headerH - tile) / 2f
                textTop = headerH / 2f - (capTopRel + lastBaseRel) / 2f
                chevTop = (headerH - chev) / 2f
            } else {
                // Tall: the tile centre meets the middle of the anchor lines (cap top to [topAnchorBottom]):
                // a one-line title and the first line under it, else the first title line's cap height.
                val lineFirstRel = if (lL != null) lineTopRel + lL.getLineBaseline(0) else null
                val anchorMid = (capTopRel + topAnchorBottom(tL.lineCount, base0, lineFirstRel)) / 2f
                val d = tile / 2f - anchorMid
                tileTop = max(0f, -d)
                textTop = max(0f, d)
                chevTop = tileTop + (tile - chev) / 2f
                headerH = max(tileTop + tile, max(textTop + textBoxH, chevTop + chev))
            }

            val bandPl = find(BannerSlot.Band)?.measure(
                Constraints(minWidth = max(0, width - 2 * pad), maxWidth = max(0, width - 2 * pad)),
            )
            val bandTop = padY + ceil(headerH).toInt() + bandGap
            val height = if (bandPl != null) bandTop + bandPl.height + padY else padY + ceil(headerH).toInt() + padY

            // The crown watermark: biggest size first, never touching a text line (2dp of air).
            val ghostPl = find(BannerSlot.Ghost)
            var ghostX = 0
            var ghostY = 0
            var ghostSize = 0
            if (ghostPl != null) {
                val air = 2.dp.toPx()
                val rects = ArrayList<FloatArray>(tL.lineCount + (lL?.lineCount ?: 0))
                val titleLeft = if (ltr) textStart.toFloat() else (width - textStart - titlePl.width).toFloat()
                val titleY = padY + textTop
                for (i in 0 until tL.lineCount) {
                    rects.add(
                        floatArrayOf(
                            titleLeft + tL.getLineLeft(i),
                            titleY + tL.getLineTop(i),
                            titleLeft + tL.getLineRight(i),
                            titleY + tL.getLineBottom(i),
                        ),
                    )
                }
                if (lL != null && linePl != null) {
                    val lineLeft = if (ltr) textStart.toFloat() else (width - textStart - linePl.width).toFloat()
                    val lineY = titleY + lineTopRel
                    for (i in 0 until lL.lineCount) {
                        rects.add(
                            floatArrayOf(
                                lineLeft + lL.getLineLeft(i),
                                lineY + lL.getLineTop(i),
                                lineLeft + lL.getLineRight(i),
                                lineY + lL.getLineBottom(i),
                            ),
                        )
                    }
                }
                for (s in GhostSizes) {
                    val gs = s.dp.toPx()
                    val left = if (ltr) width - gs + 18f / 112f * gs else -18f / 112f * gs
                    val top = -26f / 112f * gs
                    // The crown's painted extent inside its 24 grid: x 2..22, y 2.2..20.8.
                    val x0 = left + 2f / 24f * gs
                    val x1 = left + 22f / 24f * gs
                    val y0 = top + 2.2f / 24f * gs
                    val y1 = top + 20.8f / 24f * gs
                    val hit = rects.any { r ->
                        r[2] > r[0] && r[0] < x1 + air && r[2] > x0 - air && r[1] < y1 + air && r[3] > y0 - air
                    }
                    if (!hit) {
                        ghostSize = gs.roundToInt()
                        ghostX = left.roundToInt()
                        ghostY = top.roundToInt()
                        break
                    }
                }
            }
            val ghostMeasured = if (ghostPl != null && ghostSize > 0) {
                ghostPl.measure(Constraints.fixed(ghostSize, ghostSize))
            } else {
                null
            }

            layout(width, constraints.constrainHeight(height)) {
                // Placed first so it sits behind everything.
                ghostMeasured?.place(ghostX, ghostY)
                tilePl.placeRelative(pad, (padY + tileTop).roundToInt())
                titlePl.placeRelative(textStart, (padY + textTop).roundToInt())
                linePl?.placeRelative(textStart, (padY + textTop + lineTopRel).roundToInt())
                chevPl?.placeRelative(width - pad - chevPx, (padY + chevTop).roundToInt())
                bandPl?.placeRelative(pad, bandTop)
            }
        }
    }
}

/**
 * The crown tile, [size] 48 at 1x: crown 28 in Gold1 on Ink, corner 14, both scaling with [size]
 * (28/48, 14/48; exactly 28 and 14 at 48). Owned adds the green seal at the bottom end, always 20.
 */
@Composable
private fun BannerTile(owned: Boolean, size: Dp) {
    Box(Modifier.size(size)) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .clip(RoundedCornerShape(size * 14f / 48f))
                .background(ProGold.Ink),
            contentAlignment = Alignment.Center,
        ) {
            ProCrown(size * 28f / 48f, tint = ProGold.Gold1)
        }
        if (owned) {
            // 20 green circle, 14 tick, 2 ring in the card's gold; it hangs 4 off the corner (6 with the ring).
            Box(
                modifier = Modifier
                    .align(Alignment.BottomEnd)
                    .offset(x = 6.dp, y = 6.dp)
                    .size(24.dp)
                    .background(ProGold.Gold2, CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                Box(
                    modifier = Modifier.size(20.dp).background(SealGreen, CircleShape),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(KitIcons.check, contentDescription = null, modifier = Modifier.size(14.dp), tint = Color.White)
                }
            }
        }
    }
}

/**
 * The band: 12 corner, cream at 42%, padding 8 (7 above and below), at least 44. One row: the feature
 * icons (each in a circle), then "+N", then the price at the end. The price is measured first at its natural width and
 * never shrinks; the icons get the rest minus a 12 gap before it (scaled with the text up to 1.5x), as many as fully fit, and the ones that do not become part of
 * "+N". Only when the price cannot fit even alone does it go to its own line under the icons. Subcomposed
 * because how many icons stay (and what "+N" says) depends on the width.
 */
@Composable
private fun ProBand(
    features: List<ImageVector>,
    extraCount: Int,
    price: String?,
    oldPrice: String?,
    modifier: Modifier,
) {
    val type = Kit.type
    val measurer = rememberTextMeasurer(cacheSize = 8)
    val moreStyle = remember(type) {
        type.subtitle.kitText().copy(fontSize = 13.sp, fontWeight = FontWeight.Bold, color = ProGold.Ink)
    }
    SubcomposeLayout(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(ProGold.Cream.copy(alpha = 0.42f)),
    ) { constraints ->
        val bandW = if (constraints.hasBoundedWidth) constraints.maxWidth else 320.dp.roundToPx()
        val padX = 8.dp.roundToPx()
        val padY = 7.dp.roundToPx()
        val inner = max(0, bandW - 2 * padX)
        val colGap = 4.dp.roundToPx()
        val rowGap = 8.dp.roundToPx()
        // At least 12 between the icon group (or the count) and the pill, growing with the text up to 1.5.
        val airToPrice = (12f * fontScale.coerceIn(1f, 1.5f)).dp.roundToPx()
        val moreLead = 3.dp.roundToPx()
        // Glyph 16 in a circle of glyph + 12 (28 at 1x); both grow with the text, up to 1.5.
        val glyph = 16f * fontScale.coerceIn(1f, 1.5f)
        val box = (glyph + 12f).dp.roundToPx()
        val n = features.size

        // The price group's natural width comes from its intrinsics, so it is measured once, below.
        val priceMeasurable = if (price != null) subcompose("price") { PriceGroup(price, oldPrice) }.first() else null
        val naturalPriceW = priceMeasurable?.maxIntrinsicWidth(Constraints.Infinity) ?: 0
        val stacked = priceMeasurable != null && naturalPriceW > inner
        val pricePl = priceMeasurable?.measure(Constraints(maxWidth = max(1, inner)))
        val priceW = pricePl?.width ?: 0

        fun moreWidth(count: Int): Int = if (count <= 0) {
            0
        } else {
            measurer.measure(
                text = AnnotatedString("+$count"),
                style = moreStyle,
                softWrap = false,
                layoutDirection = layoutDirection,
                density = this,
            ).size.width
        }

        // Width of the icon group when [hidden] icons from the end are left out.
        fun groupWidth(hidden: Int): Int {
            val vis = n - hidden
            val icons = vis * box + max(0, vis - 1) * colGap
            val m = moreWidth(extraCount + hidden)
            return if (m > 0) icons + (if (vis > 0) colGap else 0) + moreLead + m else icons
        }

        // One row: the icons share what the price leaves. Stacked: the icons have the whole row.
        val avail = if (stacked || pricePl == null) inner else max(0, inner - priceW - airToPrice)
        var hidden = 0
        while (hidden < n && groupWidth(hidden) > avail) hidden++
        // Not even "+N" alone fits: no group at all (the price keeps its row).
        val groupFits = groupWidth(hidden) in 1..avail
        val visible = if (groupFits) n - hidden else 0
        val moreCount = if (groupFits) extraCount + hidden else 0

        val iconPls = (0 until visible).map { i ->
            subcompose("c$i") { FeatureIcon(features[i], glyph) }.first()
                .measure(Constraints.fixed(box, box))
        }
        val morePl = if (moreCount > 0) {
            subcompose("more") { BasicText(text = "+$moreCount", style = moreStyle, softWrap = false) }.first()
                .measure(Constraints())
        } else {
            null
        }

        val hasGroup = iconPls.isNotEmpty() || morePl != null
        val priceH = pricePl?.height ?: 0
        val groupH = if (hasGroup) max(box, morePl?.height ?: 0) else 0
        val contentH = if (stacked && hasGroup) groupH + rowGap + priceH else max(groupH, priceH)
        val bandH = max(44.dp.roundToPx(), contentH + 2 * padY)
        val top = (bandH - contentH) / 2
        val row1H = if (stacked && hasGroup) groupH else contentH

        layout(bandW, bandH) {
            var x = padX
            for (c in iconPls) {
                c.placeRelative(x, top + (row1H - c.height) / 2)
                x += c.width + colGap
            }
            if (morePl != null) {
                // The gap after the last icon is already in x; the "+N" has its own lead on top.
                val mx = if (iconPls.isEmpty()) padX + moreLead else x + moreLead
                morePl.placeRelative(mx, top + (row1H - morePl.height) / 2)
            }
            if (pricePl != null) {
                val py = if (stacked && hasGroup) top + groupH + rowGap else top + (contentH - pricePl.height) / 2
                pricePl.placeRelative(bandW - padX - pricePl.width, py)
            }
        }
    }
}

/** A feature picture: [glyph] dp in Ink, centred in a circle of Ink at 12%. */
@Composable
private fun FeatureIcon(icon: ImageVector, glyph: Float) {
    Box(
        modifier = Modifier.background(ProGold.Ink.copy(alpha = 0.12f), CircleShape),
        contentAlignment = Alignment.Center,
    ) {
        Icon(icon, contentDescription = null, modifier = Modifier.size(glyph.dp), tint = ProGold.Ink)
    }
}

/**
 * The price group: during an offer the old price, struck, in faint ink, then the pill. The pill is Ink
 * with a cream label 15 / 700, 30 high at least, and never wraps.
 */
@Composable
private fun PriceGroup(price: String, oldPrice: String?) {
    val fsx = max(0f, LocalDensity.current.fontScale - 1f)
    val type = Kit.type
    val base = remember(type) {
        type.button.kitText().copy(fontSize = 15.sp, fontWeight = FontWeight.Bold, lineHeight = 20.sp)
    }
    Row(verticalAlignment = Alignment.CenterVertically) {
        if (oldPrice != null) {
            Text(
                text = oldPrice,
                style = base.copy(fontSize = 12.sp, fontWeight = FontWeight.Medium, lineHeight = 15.sp, textDecoration = TextDecoration.LineThrough),
                color = ProGold.InkFaint,
                softWrap = false,
            )
            Spacer(Modifier.width(6.dp))
        }
        Row(
            modifier = Modifier
                .heightIn(min = 30.dp)
                .clip(RoundedCornerShape(50))
                .background(ProGold.Ink)
                .padding(horizontal = 12.dp, vertical = (4f + 2f * fsx).dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(text = price, style = base, color = ProGold.Cream, softWrap = false)
        }
    }
}

/** CSS `linear-gradient(135deg, gold1, gold2 55%, gold3)` over the whole card. */
private fun Modifier.bannerGold(): Modifier = drawWithCache {
    val brush = proGradient(
        size,
        135f,
        listOf(0f to ProGold.Gold1, 0.55f to ProGold.Gold2, 1f to ProGold.Gold3),
    )
    onDrawBehind { drawRect(brush) }
}
