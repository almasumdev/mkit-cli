package mkit.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.InlineTextContent
import androidx.compose.foundation.text.appendInlineContent
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.LayoutCoordinates
import androidx.compose.ui.layout.layout
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.Placeholder
import androidx.compose.ui.text.PlaceholderVerticalAlign
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.LineHeightStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.coerceIn
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import kotlin.math.abs
import kotlin.math.roundToInt

/*
 * The pieces of the Pro surface (docs/ui-guide, Pro area). ProContainer.kt decides dialog or full
 * page and lays the three parts out (header, scrolling body, pinned foot); this file draws what is
 * inside them. No billing here: every word and every tap comes in through ProUi, ProLabels and
 * ProActions.
 */

// ---- text ----

private val ProLineStyle = LineHeightStyle(LineHeightStyle.Alignment.Center, LineHeightStyle.Trim.None)

/** Kit text rules, with the line box exactly [lineSp] tall and the text centred in it. */
private fun TextStyle.pro(lineSp: Float? = null): TextStyle {
    val s = kitText().copy(lineHeightStyle = ProLineStyle)
    return if (lineSp == null) s else s.copy(lineHeight = lineSp.sp)
}

/** The Pro heading: 20 / 700, line 25. */
internal fun KitTypography.proHeadingStyle(): TextStyle = sheetTitleFull.pro(25f)

@Composable
private fun proEyebrowStyle(): TextStyle {
    val type = Kit.type
    return remember(type) {
        type.chip.copy(fontSize = 13.sp, fontWeight = FontWeight.Bold, letterSpacing = (13f * 0.08f).sp).pro(16f)
    }
}

// ---- phase helpers ----

internal val ProPhase.isOwned: Boolean
    get() = this is ProPhase.OwnedLifetime || this is ProPhase.OwnedMonthly

private val ProPhase.priceOff: Boolean
    get() = this is ProPhase.PriceLoading || this is ProPhase.PriceNotLoaded

/** The chosen plan (or the only plan) has a real price to buy at. */
private val ProUi.chosenHasPrice: Boolean
    get() {
        val plan = plans.firstOrNull { it.id == chosen } ?: plans.singleOrNull()
        return !plan?.price.isNullOrBlank()
    }

private val ProPhase.storeBusy: Boolean
    get() = this is ProPhase.Buying || this is ProPhase.Restoring || this is ProPhase.Pending

// ---- opening position: where the blocks sit, so the dialog can open on whole lines ----

/**
 * Where the blocks of the body sit (features, the plan group, notes, links), reported by the parts
 * as they are placed. ProContainer.kt reads it right after the first layout, and again whenever a
 * block, the viewport or the scroll range changes before the user has scrolled (the insets arrive,
 * the price fails to load), to open the body with the plans whole in view and no half line at the
 * top or bottom edge.
 */
internal class ProSnap {
    enum class Kind { Feature, Plans, Text }

    class Block(val kind: Kind, val coords: LayoutCoordinates, val relY: Float, val height: Float)

    val blocks = HashMap<Any, Block>()

    /** The scrolling content box; block tops are measured from it, so they do not move with the scroll. */
    var content: LayoutCoordinates? = null

    /** Counts every change of a block's height or place, so the opening position can be redone. */
    var version by mutableIntStateOf(0)

    var viewportH by mutableFloatStateOf(0f)

    class Plan(val y: Int, val t0: Float, val t1: Float, val fb: Float, val fs: Float)

    private fun top(b: Block): Float {
        val c = content
        return if (c != null && c.isAttached && b.coords.isAttached) {
            c.localPositionOf(b.coords, Offset.Zero).y
        } else {
            b.relY
        }
    }

    /**
     * Where the body opens. The plan block (the cards, or the failure or loading card with its
     * button) is whole above the 24 bottom fade whenever it fits the viewport: the top edge lands on
     * the first whole feature (or the very top, or the plan block's own top) that allows it, so as many
     * features as possible stay in view. If the block cannot fit, it opens at its top. A block cut by
     * the top edge is faded out whole; a text block in the bottom 24 is faded out whole too, so no
     * sentence shows half. Never stops mid card: the plan block is never a block that is hidden.
     */
    fun plan(maxScroll: Int, owned: Boolean, d: Density): Plan {
        val vh = viewportH
        val max = maxScroll.toFloat()
        val all = blocks.values.toList()
        val band = with(d) { 24.dp.toPx() }
        var y = 0f
        var noBottomFade = false
        val plans = all.firstOrNull { it.kind == Kind.Plans }
        if (!owned && plans != null) {
            val pTop = top(plans)
            val pEnd = pTop + plans.height
            // At the end of the scroll there is no fade; elsewhere the block must end above the 24 band.
            fun clear(v: Float) = pEnd <= v + vh - (if (v < max - 0.5f) band else 0f) + 0.5f
            val starts = (all.filter { it.kind == Kind.Feature }.map { top(it) } + 0f + pTop)
                .filter { it <= pTop + 0.5f }
                .map { minOf(it, max) }
                .sorted()
            val pick = starts.firstOrNull { clear(it) }
            if (pick != null) {
                y = pick
            } else {
                // Taller than the viewport: open at its top. If it only misses the fade band, the
                // fade is dropped so the card is not washed out.
                y = minOf(pTop, max)
                noBottomFade = plans.height <= vh
            }
        }
        y = y.coerceIn(0f, max)
        val text = all.filter { it.kind != Kind.Plans }
        val ten = with(d) { 10.dp.toPx() }
        // top edge: a block cut by the edge is hidden whole; a clean edge shows no fade until the first scroll
        val cut = text.filter { top(it) < y - 1f && top(it) + it.height > y + 1f }
        var t0 = 0f
        var t1 = 0f
        if (cut.isNotEmpty()) {
            t0 = cut.maxOf { top(it) + it.height } - y
            t1 = t0 + ten
        }
        // bottom edge: any block with a line in the 24 band or cut by the edge is hidden whole
        val bottom = y + vh
        val hide = text.filter { top(it) < bottom - 1f && top(it) + it.height > bottom - band + 1f }
        var fb = 0f
        var fs = 0f
        if (hide.isNotEmpty() && y < max - 0.5f) {
            val minTop = hide.minOf { top(it) }
            fb = maxOf(band, bottom - minTop + ten).coerceAtMost(vh)
            fs = ten
        } else if (noBottomFade && y < max - 0.5f) {
            fb = -1f
        }
        return Plan(y.roundToInt(), t0, t1, fb, fs)
    }
}

/** Reports this block's place to [snap], and forgets it when it leaves. */
@Composable
internal fun Modifier.proSnapBlock(snap: ProSnap?, key: Any, kind: ProSnap.Kind): Modifier {
    if (snap == null) return this
    DisposableEffect(snap, key) {
        onDispose {
            snap.blocks.remove(key)
            snap.version++
        }
    }
    return this.onGloballyPositioned { c ->
        val content = snap.content
        val rel = if (content != null && content.isAttached) content.localPositionOf(c, Offset.Zero).y else 0f
        val h = c.size.height.toFloat()
        val old = snap.blocks[key]
        snap.blocks[key] = ProSnap.Block(kind, c, rel, h)
        if (old == null || old.kind != kind || abs(old.height - h) > 0.5f || abs(old.relY - rel) > 0.5f) {
            snap.version++
        }
    }
}

// ---- small helpers ----

private const val LEAD_ID = "pro-lead"

/**
 * Text with a lead (icon or spinner) as its first inline character: [leadEm] wide and high, centred
 * on the first line, then [gapEm]. Same rule as [InlineIconText], with the size set by the caller.
 */
@Composable
private fun LeadText(
    text: String,
    style: TextStyle,
    color: Color,
    modifier: Modifier = Modifier,
    textAlign: TextAlign = TextAlign.Unspecified,
    leadEm: Float = 1.15f,
    gapEm: Float = 0.35f,
    lead: @Composable (Modifier) -> Unit,
) {
    val annotated = remember(text) {
        buildAnnotatedString {
            appendInlineContent(LEAD_ID, " ")
            append("\u2060")
            append(text)
        }
    }
    val inline = mapOf(
        LEAD_ID to InlineTextContent(
            Placeholder((leadEm + gapEm).em, leadEm.em, PlaceholderVerticalAlign.TextCenter),
        ) {
            Box(Modifier.fillMaxHeight(), contentAlignment = Alignment.CenterStart) {
                lead(Modifier.fillMaxHeight().aspectRatio(1f))
            }
        },
    )
    Text(
        text = annotated,
        modifier = modifier,
        style = style.kitText(),
        color = color,
        textAlign = textAlign,
        inlineContent = inline,
    )
}

/** CSS `linear-gradient(135deg, gold1, gold2 55%, gold3)` on the box it is drawn behind. */
private fun Modifier.proGoldFill(): Modifier = drawWithCache {
    val brush = proGradient(
        size,
        135f,
        listOf(0f to ProGold.Gold1, 0.55f to ProGold.Gold2, 1f to ProGold.Gold3),
    )
    onDrawBehind { drawRect(brush) }
}

private fun Modifier.proBadgeFill(): Modifier = drawWithCache {
    val brush = proGradient(size, 135f, listOf(0f to ProGold.Gold1, 1f to ProGold.Gold2))
    onDrawBehind { drawRect(brush) }
}

/** The faint fill of a skeleton or a failure block. */
@Composable
private fun quietFill(): Color {
    val c = Kit.colors
    return c.ink.copy(alpha = if (c.dark) 0.10f else 0.06f)
}

/** A clock, for "Payment pending" (Material schedule, 24 grid). */
private val ClockIcon: ImageVector by lazy {
    ImageVector.Builder(
        name = "proClock",
        defaultWidth = 24.dp,
        defaultHeight = 24.dp,
        viewportWidth = 24f,
        viewportHeight = 24f,
    )
        .addPath(
            pathData = addPathNodes(
                "M11.99 2C6.47 2 2 6.48 2 12s4.47 10 9.99 10C17.52 22 22 17.52 22 12S17.52 2 11.99 2zM12 20c-4.42 0-8-3.58-8-8s3.58-8 8-8 8 3.58 8 8-3.58 8-8 8zm.5-13H11v6l5.25 3.15.75-1.23-4.5-2.67z",
            ),
            fill = SolidColor(Color.Black),
        )
        .build()
}

// ---- header ----

/** The dialog header: eyebrow and the whole heading, 20 at the sides, 58 kept clear of the crown. */
@Composable
internal fun ProDialogHeader(eyebrow: String, heading: String) {
    Column(Modifier.fillMaxWidth().padding(start = 20.dp, end = 20.dp, top = 22.dp, bottom = 12.dp)) {
        ProEyebrow(eyebrow, Modifier.padding(end = 58.dp))
        Spacer(Modifier.height(6.dp))
        ProHeading(heading, Modifier.padding(end = 58.dp))
    }
}

@Composable
private fun ProEyebrow(text: String, modifier: Modifier = Modifier) {
    val locale = LocalConfiguration.current.locales[0]
    Text(
        text = text.uppercase(locale),
        modifier = modifier,
        style = proEyebrowStyle(),
        color = Kit.colors.primaryInk,
    )
}

@Composable
private fun ProHeading(text: String, modifier: Modifier = Modifier) {
    val type = Kit.type
    val style = remember(type) { type.proHeadingStyle() }
    Text(text = text, modifier = modifier.fillMaxWidth(), style = style, color = Kit.colors.ink)
}

/** The full page's pinned top row: crown 24, eyebrow, close X with a 48 touch box. */
@Composable
internal fun ProPageTopRow(eyebrow: String, onClose: () -> Unit) {
    val c = Kit.colors
    Row(
        Modifier.fillMaxWidth().heightIn(min = 64.dp).padding(start = 20.dp, end = 4.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(24.dp), contentAlignment = Alignment.Center) { ProCrown(24.dp) }
        ProEyebrow(eyebrow, Modifier.weight(1f))
        TapBox(
            visible = 48.dp,
            shape = CircleShape,
            onClick = onClose,
            label = Kit.strings.close,
        ) {
            Icon(KitIcons.close, contentDescription = null, modifier = Modifier.size(22.dp), tint = c.ink)
        }
    }
}

// ---- body ----

/**
 * The scrolling body. [compact] moves the terms line and the links in at the end (the pinned area
 * would take over the dialog). [scrolls] adds the 16 under the last block. On a full page [page] the
 * heading scrolls with the rest.
 */
@Composable
internal fun ProBody(
    ui: ProUi,
    labels: ProLabels,
    actions: ProActions,
    heading: String,
    page: Boolean,
    compact: Boolean,
    scrolls: Boolean,
    snap: ProSnap?,
) {
    val c = Kit.colors
    val type = Kit.type
    val phase = ui.phase
    Column(
        Modifier
            .fillMaxWidth()
            .padding(start = 20.dp, end = 20.dp, top = if (page) 4.dp else 2.dp, bottom = if (scrolls) 16.dp else 0.dp),
    ) {
        if (page) {
            ProHeading(heading, Modifier.proSnapBlock(snap, "heading", ProSnap.Kind.Text))
            Spacer(Modifier.height(14.dp))
        }
        if (phase.isOwned) {
            OwnedChipRow(phase, labels, snap)
            Spacer(Modifier.height(16.dp))
            ProFeatureList(ui.features, ticked = true, snap = snap)
            val offer = (phase as? ProPhase.OwnedMonthly)?.switchToLifetime
            if (offer != null) {
                Spacer(Modifier.height(16.dp))
                SwitchCard(offer, labels, actions.switchToLifetime, snap)
            }
            if (compact) {
                Spacer(Modifier.height(12.dp))
                ProLinks(ownedLinks(phase, labels, actions), bleed = true, snap = snap)
            }
        } else {
            ProFeatureList(ui.features, ticked = false, snap = snap)
            Spacer(Modifier.height(16.dp))
            ProPlanArea(ui, labels, actions, snap)
            if (compact) {
                val terms = ui.termsLine ?: ui.termsRoom
                if (terms != null) {
                    Spacer(Modifier.height(14.dp))
                    Text(
                        text = terms,
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 6.dp)
                            .then(
                                if (ui.termsLine == null) Modifier.alpha(0f).clearAndSetSemantics { } else Modifier,
                            )
                            .proSnapBlock(snap, "terms", ProSnap.Kind.Text),
                        style = type.subtitle.pro(17f),
                        color = c.ink,
                        textAlign = TextAlign.Center,
                    )
                }
                Spacer(Modifier.height(6.dp))
                ProLinks(freeLinks(ui, labels, actions), bleed = true, snap = snap)
            }
        }
    }
}

@Composable
private fun OwnedChipRow(phase: ProPhase, labels: ProLabels, snap: ProSnap?) {
    val c = Kit.colors
    val type = Kit.type
    val monthly = phase as? ProPhase.OwnedMonthly
    FlowRow(
        Modifier.fillMaxWidth().proSnapBlock(snap, "chip", ProSnap.Kind.Text),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
        itemVerticalAlignment = Alignment.CenterVertically,
    ) {
        OwnedChip(if (monthly != null) labels.chipMonthly else labels.chipLifetime)
        if (monthly != null) {
            Text(
                text = monthly.renew,
                style = type.aboutVersion.pro(18f),
                color = c.sub,
            )
        }
    }
}

/** The features, one per line. The icon scales with the text and centres on the first line. */
@Composable
private fun ProFeatureList(features: List<ProFeatureUi>, ticked: Boolean, snap: ProSnap?) {
    val c = Kit.colors
    val type = Kit.type
    val density = LocalDensity.current
    val style = remember(type) { type.title.pro(20f) }
    val iconSize = with(density) { 22.sp.toDp() }
    val lift = with(density) { 1.sp.toDp() }
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        features.forEachIndexed { i, f ->
            Row(
                Modifier.fillMaxWidth().proSnapBlock(snap, "feature$i", ProSnap.Kind.Feature),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Icon(
                    imageVector = if (ticked) KitIcons.checkCircle else f.icon,
                    contentDescription = null,
                    modifier = Modifier.size(iconSize).offset(y = -lift),
                    tint = when {
                        ticked -> c.ok
                        i == 0 -> ProGold.Gold3
                        else -> c.primaryInk
                    },
                )
                Text(text = f.text, modifier = Modifier.weight(1f), style = style, color = c.ink)
            }
        }
    }
}

/** The "Switch to lifetime" card: a shared row with the gold tile. A spinner takes the chevron while switching. */
@Composable
private fun SwitchCard(offer: SwitchOffer, labels: ProLabels, onClick: () -> Unit, snap: ProSnap?) {
    KitRow(
        title = offer.title,
        subtitle = offer.subtitle,
        icon = KitIcons.crown,
        tone = TileTone.Gold,
        trailing = if (offer.switching) RowTrailing.Spinner else RowTrailing.Chevron,
        enabled = offer.enabled,
        onClick = if (offer.switching || !offer.enabled) null else onClick,
        modifier = Modifier
            .proSnapBlock(snap, "switch", ProSnap.Kind.Text)
            .then(
                if (offer.switching) {
                    Modifier.semantics { contentDescription = labels.switching }
                } else {
                    Modifier
                },
            ),
    )
}

// ---- plans ----

private class PlanStyles(type: KitTypography) {
    val line1 = type.subtitle.copy(fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold).pro(16f)
    val price = type.cardTitle.copy(fontSize = 18.sp).pro(24f)
    val old = type.value.copy(fontSize = 13.sp, textDecoration = TextDecoration.LineThrough).pro(null)
    val line3 = type.subtitle.copy(fontSize = 12.sp).pro(16f)
    val badge = type.chip.copy(fontSize = 10.5.sp, fontWeight = FontWeight.Bold).pro(18f)

    /** "Checking price" on the price line: 14 / 500 on the price's 24 line. */
    val checking = type.subtitle.copy(fontSize = 14.sp, fontWeight = FontWeight.Medium).pro(24f)
}

/** The plan cards, or a failure block of the same height when the price did not load. */
@Composable
private fun ProPlanArea(ui: ProUi, labels: ProLabels, actions: ProActions, snap: ProSnap?) {
    val phase = ui.phase
    val loading = phase is ProPhase.PriceLoading
    val busy = phase.storeBusy || phase.priceOff
    val dim = phase.storeBusy
    Box(Modifier.fillMaxWidth().proSnapBlock(snap, "plans", ProSnap.Kind.Plans)) {
        if (phase is ProPhase.PriceNotLoaded) {
            StackMax(
                ghost = {
                    PlanCards(
                        plans = ui.plans,
                        chosen = ui.chosen,
                        enabled = false,
                        dim = false,
                        loading = false,
                        checking = labels.priceChecking,
                        onChoose = {},
                        modifier = Modifier.alpha(0f).clearAndSetSemantics { },
                    )
                },
                top = { PriceFailure(labels, actions.retry) },
            )
        } else {
            PlanCards(
                plans = ui.plans,
                chosen = ui.chosen,
                enabled = !busy,
                dim = dim,
                loading = loading,
                checking = labels.priceChecking,
                onChoose = actions.choose,
            )
        }
    }
}

/** Two children in one spot: [top] takes at least the height of [ghost], which keeps its room. */
@Composable
private fun StackMax(ghost: @Composable () -> Unit, top: @Composable () -> Unit) {
    Layout(content = { Box { ghost() }; Box(propagateMinConstraints = true) { top() } }) { (g, t), cons ->
        val loose = cons.copy(minHeight = 0)
        val gp = g.measure(loose)
        val tp = t.measure(cons.copy(minHeight = gp.height))
        layout(maxOf(gp.width, tp.width), maxOf(gp.height, tp.height)) {
            gp.place(0, 0)
            tp.place(0, 0)
        }
    }
}

private fun planNeedPx(p: PlanUi, checking: String, s: PlanStyles, m: TextMeasurer, d: Density): Float = with(d) {
    fun w(t: String, st: TextStyle) = m.measure(t, st, softWrap = false).size.width.toFloat()
    fun words(t: String?, st: TextStyle) =
        t?.split(' ')?.filter { it.isNotEmpty() }?.maxOfOrNull { w(it, st) } ?: 0f
    var need = maxOf(
        words(p.title, s.line1),
        words(p.note ?: p.period, s.line3),
        // No price yet: room for a sample price and the longest word of "Checking price", so the
        // cards keep the same layout when the price arrives.
        p.price?.let { w(it, s.price) } ?: maxOf(w("$9.99", s.price), words(checking, s.checking)),
        p.oldPrice?.let { w(it, s.old) } ?: 0f,
    )
    p.badge?.let { need = maxOf(need, w(it, s.badge) + 12.dp.toPx()) }
    need + 26.dp.toPx()
}

/**
 * Equal height cards side by side. When a price or a word does not fit the card's width, one card
 * per line with the price at the end.
 */
@Composable
private fun PlanCards(
    plans: List<PlanUi>,
    chosen: String?,
    enabled: Boolean,
    dim: Boolean,
    loading: Boolean,
    checking: String,
    onChoose: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val density = LocalDensity.current
    val measurer = rememberTextMeasurer()
    val type = Kit.type
    val styles = remember(type) { PlanStyles(type) }
    val gap = 10.dp
    BoxWithConstraints(modifier.fillMaxWidth().then(if (dim) Modifier.alpha(0.55f) else Modifier)) {
        val n = plans.size
        val stacked = n > 1 && with(density) {
            val per = (constraints.maxWidth - gap.roundToPx() * (n - 1)) / n
            plans.any { planNeedPx(it, checking, styles, measurer, density) > per }
        }
        if (stacked) {
            Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(gap)) {
                plans.forEach { p ->
                    PlanCard(
                        plan = p,
                        selected = p.id == chosen,
                        enabled = enabled,
                        loading = loading,
                        checking = checking,
                        stacked = true,
                        styles = styles,
                        onClick = { onChoose(p.id) },
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            }
        } else {
            Row(
                Modifier.fillMaxWidth().height(IntrinsicSize.Max),
                horizontalArrangement = Arrangement.spacedBy(gap),
            ) {
                plans.forEach { p ->
                    PlanCard(
                        plan = p,
                        selected = n == 1 || p.id == chosen,
                        enabled = enabled,
                        loading = loading,
                        checking = checking,
                        stacked = false,
                        styles = styles,
                        onClick = { onChoose(p.id) },
                        modifier = Modifier.weight(1f).fillMaxHeight(),
                    )
                }
            }
        }
    }
}

@Composable
private fun PlanCard(
    plan: PlanUi,
    selected: Boolean,
    enabled: Boolean,
    loading: Boolean,
    checking: String,
    stacked: Boolean,
    styles: PlanStyles,
    onClick: () -> Unit,
    modifier: Modifier,
) {
    val c = Kit.colors
    val density = LocalDensity.current
    // Line 1 is never lower than the badge, so a badge that arrives with the price moves nothing.
    val line1Min = with(density) { maxOf(18.dp, styles.badge.lineHeight.toDp()) }
    val shape = RoundedCornerShape(12.dp)
    Box(
        modifier
            .clip(shape)
            .background(if (selected) c.wash else c.card)
            .border(if (selected) 2.dp else 1.dp, if (selected) c.primary else c.edge, shape)
            .selectable(selected = selected, enabled = enabled, role = Role.RadioButton, onClick = onClick)
            .heightIn(min = 76.dp)
            .padding(horizontal = if (selected) 11.dp else 12.dp, vertical = if (selected) 10.dp else 11.dp),
    ) {
        val line1: @Composable () -> Unit = {
            FlowRow(
                modifier = Modifier.heightIn(min = line1Min),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                itemVerticalAlignment = Alignment.CenterVertically,
            ) {
                Text(text = plan.title, style = styles.line1, color = c.sub)
                if (plan.badge != null) {
                    Box(
                        Modifier.heightIn(min = 18.dp).clip(RoundedCornerShape(9.dp)).proBadgeFill().padding(horizontal = 6.dp),
                        contentAlignment = Alignment.Center,
                    ) { Text(text = plan.badge, style = styles.badge, color = ProGold.Ink, softWrap = false) }
                }
            }
        }
        val line2: @Composable () -> Unit = {
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                itemVerticalAlignment = Alignment.Bottom,
            ) {
                if (loading || plan.price == null) {
                    Text(text = checking, style = styles.checking, color = c.sub)
                } else {
                    Text(text = plan.price, style = styles.price, color = c.ink, softWrap = false)
                }
                if (plan.oldPrice != null && !loading) {
                    Text(text = plan.oldPrice, style = styles.old, color = c.sub, softWrap = false)
                }
            }
        }
        val line3: @Composable () -> Unit = {
            val t = plan.note ?: plan.period
            if (t != null) Text(text = t, style = styles.line3, color = c.sub)
        }
        if (stacked) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    line1()
                    line3()
                }
                Spacer(Modifier.size(12.dp))
                Column(horizontalAlignment = Alignment.End) { line2() }
            }
        } else {
            Column(Modifier.fillMaxWidth()) {
                line1()
                line2()
                line3()
            }
        }
    }
}

/**
 * "Can't load the price" with Try again, in the place of the cards. The message keeps at least 60%
 * of the width; Try again drops under it, at the end side, when it cannot sit beside it.
 */
@Composable
private fun PriceFailure(labels: ProLabels, onRetry: () -> Unit) {
    val c = Kit.colors
    val type = Kit.type
    val density = LocalDensity.current
    val measurer = rememberTextMeasurer()
    val retryStyle = remember(type) { type.link.pro(null) }
    val shape = RoundedCornerShape(12.dp)
    BoxWithConstraints(
        Modifier.fillMaxWidth().clip(shape).background(quietFill()),
        contentAlignment = Alignment.CenterStart,
    ) {
        val beside = with(density) {
            val retryW = measurer.measure(labels.retry, retryStyle, softWrap = false).size.width + 24.dp.roundToPx()
            val inner = constraints.maxWidth - 18.dp.roundToPx()
            inner - retryW - 10.dp.roundToPx() >= 0.6f * inner
        }
        val text: @Composable (Modifier) -> Unit = { m ->
            Column(m) {
                InlineIconText(
                    text = labels.cantLoadPrice,
                    icon = KitIcons.info,
                    style = type.title.copy(fontSize = 14.sp, lineHeight = 19.sp),
                    color = c.ink,
                    iconTint = c.sub,
                )
                Text(text = labels.checkConnection, style = type.subtitle.pro(17f), color = c.sub)
            }
        }
        val retry: @Composable (Modifier) -> Unit = { m ->
            Box(
                m
                    .heightIn(min = 44.dp)
                    .tap(RoundedCornerShape(22.dp), onClick = onRetry)
                    .padding(horizontal = 12.dp),
                contentAlignment = Alignment.Center,
            ) { Text(text = labels.retry, style = retryStyle, color = c.primaryInk, softWrap = false) }
        }
        if (beside) {
            Row(
                Modifier.fillMaxWidth().padding(start = 14.dp, end = 4.dp, top = 6.dp, bottom = 6.dp),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                text(Modifier.weight(1f))
                retry(Modifier)
            }
        } else {
            Column(Modifier.fillMaxWidth().padding(start = 14.dp, end = 4.dp, top = 6.dp, bottom = 6.dp)) {
                text(Modifier.fillMaxWidth())
                retry(Modifier.align(Alignment.End))
            }
        }
    }
}

// ---- foot ----

/**
 * The pinned buy area. Free: buy, the terms slot (a message takes its place), Not now, the links.
 * Owned: Done and the links. [compact] leaves the terms and the links to the body. [page] is the
 * full page's foot (20 below, over the system bar).
 */
@Composable
internal fun ProFoot(
    ui: ProUi,
    labels: ProLabels,
    actions: ProActions,
    page: Boolean,
    compact: Boolean,
) {
    val phase = ui.phase
    val bottom = when {
        page -> 20.dp
        compact -> 16.dp
        else -> 4.dp
    }
    Column(
        Modifier.fillMaxWidth().padding(start = 20.dp, end = 20.dp, top = 16.dp, bottom = bottom),
    ) {
        if (phase.isOwned) {
            KitButton(
                label = labels.done,
                onClick = actions.done,
                modifier = Modifier.fillMaxWidth(),
                kind = ButtonKind.Main,
                big = true,
                fullWidth = true,
            )
            if (!compact) {
                Spacer(Modifier.height(4.dp))
                ProLinks(ownedLinks(phase, labels, actions))
            }
            return@Column
        }
        BuyButton(ui, labels, actions)
        val message = message(ui, labels)
        if (compact) {
            if (message != null) {
                Spacer(Modifier.height(8.dp))
                InlineNote(
                    text = message.second,
                    tone = message.first,
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 6.dp),
                    textAlign = TextAlign.Center,
                )
            }
            Spacer(Modifier.height(10.dp))
        } else {
            Spacer(Modifier.height(8.dp))
            TermsSlot(ui.termsLine, ui.termsRoom, message)
            Spacer(Modifier.height(12.dp))
        }
        KitButton(
            label = if (phase is ProPhase.Pending) labels.close else labels.notNow,
            onClick = if (phase is ProPhase.Pending) actions.close else actions.notNow,
            modifier = Modifier.fillMaxWidth(),
            kind = ButtonKind.Tonal,
            round = true,
            fullWidth = true,
        )
        if (!compact) {
            Spacer(Modifier.height(4.dp))
            ProLinks(freeLinks(ui, labels, actions))
        }
    }
}

/** What a pending or failed purchase says, in place of the terms line. */
private fun message(ui: ProUi, labels: ProLabels): Pair<NoteTone, String>? = when (val p = ui.phase) {
    is ProPhase.Pending -> NoteTone.Info to labels.pendingNote
    is ProPhase.Failed -> NoteTone.Warn to p.message
    else -> null
}

/**
 * The terms line and a message in one spot: the line keeps its room (hidden) while a message shows,
 * so the height never changes between free states. With no [terms] yet (the price is loading),
 * [room] (the same sentence with a sample price) is drawn invisibly in its place.
 */
@Composable
private fun TermsSlot(terms: String?, room: String?, message: Pair<NoteTone, String>?) {
    val c = Kit.colors
    val type = Kit.type
    val line = terms ?: room
    Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
        if (line != null) {
            Text(
                text = line,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 6.dp)
                    .then(
                        if (message != null || terms == null) Modifier.alpha(0f).clearAndSetSemantics { } else Modifier,
                    ),
                style = type.subtitle.pro(17f),
                color = c.ink,
                textAlign = TextAlign.Center,
            )
        }
        if (message != null) {
            InlineNote(
                text = message.second,
                tone = message.first,
                modifier = Modifier.fillMaxWidth().padding(horizontal = 6.dp),
                textAlign = TextAlign.Center,
            )
        }
    }
}

/** The buy button: gold pill, crown, 15 / 700. Spinner while buying; grey when it cannot be pressed. */
@Composable
private fun BuyButton(ui: ProUi, labels: ProLabels, actions: ProActions) {
    val c = Kit.colors
    val type = Kit.type
    val density = LocalDensity.current
    val phase = ui.phase
    val spinner = phase is ProPhase.Buying
    // A checkout message (Failed, NothingToRestore) can win over the price phases, so the chosen
    // plan's own price decides too: no price, no buying.
    val noPrice = phase.priceOff || !ui.chosenHasPrice
    val off = phase is ProPhase.Pending || phase is ProPhase.Restoring || noPrice
    val label = when {
        phase is ProPhase.Pending -> labels.buyPending
        phase is ProPhase.PriceLoading -> labels.buyLoading
        noPrice -> labels.buyPlain
        else -> ui.buyLabel
    }
    val icon = if (phase is ProPhase.Pending) ClockIcon else KitIcons.crown
    val style = remember(type) { type.buy.kitText().copy(lineHeight = 1.25.em) }
    val shape = RoundedCornerShape(26.dp)
    val fontDp = with(density) { style.fontSize.toDp() }
    val side = (fontDp * 1.5f).coerceIn(16.dp, 24.dp)
    val content = if (off) c.ink.copy(alpha = 0.42f) else ProGold.Ink
    Box(
        Modifier
            .fillMaxWidth()
            .heightIn(min = 52.dp)
            .tap(shape, enabled = !off && !spinner, onClick = actions.buy)
            .then(if (off) Modifier.background(c.ink.copy(alpha = 0.12f)) else Modifier.proGoldFill())
            .padding(horizontal = side, vertical = fontDp * 0.75f),
        contentAlignment = Alignment.Center,
    ) {
        if (spinner) {
            CircularProgressIndicator(
                modifier = Modifier.size(22.dp).semantics { contentDescription = labels.buying },
                color = content,
                strokeWidth = 2.5.dp,
            )
        } else {
            LeadText(
                text = label,
                style = style,
                color = content,
                modifier = Modifier.fillMaxWidth(),
                textAlign = TextAlign.Center,
                leadEm = 20f / 15f,
                gapEm = 8f / 15f,
            ) { m -> Icon(imageVector = icon, contentDescription = null, modifier = m, tint = content) }
        }
    }
}

// ---- links ----

internal enum class LinkLook { Plain, Said, Checking }

internal class ProLinkItem(
    val label: String,
    val onClick: () -> Unit,
    val enabled: Boolean = true,
    val look: LinkLook = LinkLook.Plain,
)

private fun freeLinks(ui: ProUi, labels: ProLabels, actions: ProActions): List<ProLinkItem> {
    val phase = ui.phase
    val off = phase is ProPhase.Buying || phase is ProPhase.Pending || phase is ProPhase.Restoring
    val restore = when (phase) {
        is ProPhase.NothingToRestore ->
            ProLinkItem(labels.nothingToRestore, actions.restore, look = LinkLook.Said)
        is ProPhase.Restoring ->
            ProLinkItem(labels.checking, {}, enabled = false, look = LinkLook.Checking)
        // Restore never waits for a price: a past buyer must get Pro back when prices fail to load.
        else -> ProLinkItem(labels.restore, actions.restore, enabled = !off)
    }
    return listOfNotNull(
        if (labels.dontAsk != null && actions.dontAsk != null) {
            ProLinkItem(labels.dontAsk, actions.dontAsk, enabled = !off)
        } else {
            null
        },
        restore,
        ProLinkItem(labels.privacy, actions.privacy, enabled = !off),
        ProLinkItem(labels.terms, actions.terms, enabled = !off),
    )
}

private fun ownedLinks(phase: ProPhase, labels: ProLabels, actions: ProActions): List<ProLinkItem> = listOfNotNull(
    if (phase is ProPhase.OwnedMonthly) ProLinkItem(labels.manage, actions.manage) else null,
    ProLinkItem(labels.privacy, actions.privacy),
    ProLinkItem(labels.terms, actions.terms),
)

/** Groups [items] into lines: one line when it fits, else the last two together on the last line. */
private fun linkLines(items: List<ProLinkItem>, widthOf: (List<ProLinkItem>) -> Float, avail: Float): List<List<ProLinkItem>> {
    if (items.isEmpty()) return emptyList()
    if (items.size == 1 || widthOf(items) <= avail) return listOf(items)
    if (items.size == 2) return items.map { listOf(it) }
    return linkLines(items.dropLast(2), widthOf, avail) + linkLines(items.takeLast(2), widthOf, avail)
}

/**
 * The links: 44 high, 13.5 / 600, one centred row with dots between. When the row has to wrap,
 * "Privacy" and "Terms" stay together on the last line and the rest sit above them; a dot never starts
 * or ends a line and no link is alone on a line next to a dot. [bleed] lets the row run 8 past the
 * body's padding on both sides (the links inside a scrolling body).
 */
@Composable
internal fun ProLinks(
    items: List<ProLinkItem>,
    modifier: Modifier = Modifier,
    bleed: Boolean = false,
    snap: ProSnap? = null,
) {
    val c = Kit.colors
    val type = Kit.type
    val density = LocalDensity.current
    val measurer = rememberTextMeasurer()
    val style = remember(type) { type.link.kitText() }
    val outer = modifier
        .fillMaxWidth()
        .proSnapBlock(snap, "links", ProSnap.Kind.Text)
        .then(
            if (bleed) {
                Modifier.layout { m, cons ->
                    val extra = 16.dp.roundToPx()
                    val w = cons.maxWidth + extra
                    val p = m.measure(cons.copy(minWidth = w, maxWidth = w))
                    layout(cons.maxWidth, p.height) { p.place(-extra / 2, 0) }
                }
            } else {
                Modifier
            },
        )
    BoxWithConstraints(outer) {
        val avail = maxWidth
        val lines = with(density) {
            val dot = measurer.measure("\u00B7", style, softWrap = false).size.width.toFloat()
            val lead = style.fontSize.toPx() * 1.5f
            fun one(i: ProLinkItem): Float {
                val text = measurer.measure(i.label, style, softWrap = false).size.width.toFloat()
                return text + 16.dp.toPx() + if (i.look == LinkLook.Plain) 0f else lead
            }
            linkLines(items, { g -> g.sumOf { one(it).toDouble() }.toFloat() + dot * (g.size - 1) }, constraints.maxWidth.toFloat())
        }
        Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
            lines.forEach { line ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    line.forEachIndexed { index, item ->
                        if (index > 0) {
                            Text(
                                text = "\u00B7",
                                modifier = Modifier.clearAndSetSemantics { },
                                style = style,
                                color = c.sub,
                            )
                        }
                        LinkButton(item, style, Modifier.widthIn(max = avail))
                    }
                }
            }
        }
    }
}

@Composable
private fun LinkButton(item: ProLinkItem, style: TextStyle, modifier: Modifier) {
    val c = Kit.colors
    val shape = RoundedCornerShape(22.dp)
    val checking = item.look == LinkLook.Checking
    Box(
        modifier
            .heightIn(min = 44.dp)
            .alpha(if (item.enabled || checking) 1f else 0.38f)
            .tap(shape, enabled = item.enabled && !checking, onClick = item.onClick)
            .padding(horizontal = 8.dp),
        contentAlignment = Alignment.Center,
    ) {
        when (item.look) {
            LinkLook.Plain -> Text(text = item.label, style = style, color = c.sub, textAlign = TextAlign.Center)
            LinkLook.Said -> LeadText(item.label, style, c.ink, textAlign = TextAlign.Center) { m ->
                Icon(KitIcons.info, contentDescription = null, modifier = m, tint = c.sub)
            }
            LinkLook.Checking -> LeadText(item.label, style, c.sub, textAlign = TextAlign.Center) { m ->
                CircularProgressIndicator(modifier = m, color = c.sub, strokeWidth = 2.dp)
            }
        }
    }
}
