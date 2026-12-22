package mkit.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.interaction.DragInteraction
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.Placeable
import androidx.compose.ui.layout.SubcomposeLayout
import androidx.compose.ui.layout.SubcomposeMeasureScope
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.DialogWindowProvider
import kotlin.math.abs
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.launch

/*
 * The Pro surface (docs/ui-guide, Pro area). One call, [ProSurface], draws every state of the Pro
 * dialog and its full page twin. There is no billing here: the app builds a [ProUi] from its own
 * state and answers the taps in [ProActions]. All words come in through [ProUi] and [ProLabels].
 */

/** Where the purchase is. The surface changes what it shows, never how big its container is. */
@Immutable
sealed interface ProPhase {
    /** Free, nothing going on. */
    data object Idle : ProPhase

    /** The buy button shows a spinner, plans and links are off. */
    data object Buying : ProPhase

    /** Payment pending in Google Play: buy is off and says so, the terms line says Pro turns on later. */
    data object Pending : ProPhase

    /** The purchase did not finish; [message] says so (and that nothing was charged). */
    data class Failed(val message: String) : ProPhase

    /** Restore is checking: the link shows a spinner, buy and plans are off. */
    data object Restoring : ProPhase

    /** Restore found nothing: the Restore link says so and still works. */
    data object NothingToRestore : ProPhase

    /**
     * The price is still loading: the cards say [ProLabels.priceChecking] on the price line, buy is
     * grey, off and says [ProLabels.buyLoading].
     */
    data object PriceLoading : ProPhase

    /** The price did not load: a failure block in place of the cards, buy is off, Try again. */
    data object PriceNotLoaded : ProPhase

    /** Pro lifetime is owned: thanks heading, chip, ticked features, Done. */
    data object OwnedLifetime : ProPhase

    /**
     * Pro monthly is owned: thanks heading, chip, [renew] line (the whole sentence, "Renews on 14
     * January"), ticked features, Done and Manage. [switchToLifetime] adds the Switch to lifetime card.
     */
    data class OwnedMonthly(val renew: String, val switchToLifetime: SwitchOffer?) : ProPhase
}

/**
 * The "Switch to lifetime" card of a monthly owner. [switching] shows a spinner and stops taps.
 * [enabled] is false while the lifetime price is missing (not loaded): the card stays but cannot be
 * tapped.
 */
@Immutable
data class SwitchOffer(
    val title: String,
    val subtitle: String,
    val switching: Boolean = false,
    val enabled: Boolean = true,
)

/**
 * One plan card. [price] null shows [ProLabels.priceChecking] in its place. Line 1 is [title] and
 * [badge] (a gold pill, "50% off"), at least the badge's height, so a badge that arrives with the
 * price moves nothing; line 2 is [price] and the struck [oldPrice]; line 3 is [note] when there is one (an
 * offer's end date), else [period] ("Pay once", "a month").
 */
@Immutable
data class PlanUi(
    val id: String,
    val title: String,
    val price: String?,
    val period: String?,
    val note: String?,
    val oldPrice: String?,
    val badge: String?,
)

/** One benefit line. The first one is the gold one in a free state, every one is ticked when owned. */
@Immutable
data class ProFeatureUi(val icon: ImageVector, val text: String)

/**
 * Everything the surface draws. [heading] is the free heading (it also sizes the container, so keep
 * passing it when owned). [eyebrow] is the app's "Name Pro" (shown in capitals). [buyLabel] and
 * [termsLine] are the free ones for the chosen plan; pass them even when owned (and [plans]
 * too), so the container is measured from the free layout. [termsRoom] is the terms sentence
 * filled with a sample price ("One payment of $9.99."): while [termsLine] is null (the price is
 * loading) it is drawn invisibly, so the buy area keeps the height it has once the price arrives.
 */
@Immutable
data class ProUi(
    val phase: ProPhase,
    val plans: List<PlanUi>,
    val chosen: String?,
    val features: List<ProFeatureUi>,
    val heading: String,
    val eyebrow: String,
    val buyLabel: String,
    val termsLine: String?,
    val termsRoom: String? = null,
)

/** Every word the surface says that is not in [ProUi]. The kit has no strings of its own. */
@Immutable
data class ProLabels(
    val notNow: String,
    val close: String,
    val restore: String,
    val privacy: String,
    val terms: String,
    val manage: String,
    val done: String,
    /** The heading of an owned state ("Thanks for getting Pro"). */
    val thanks: String,
    /** "Pro lifetime" */
    val chipLifetime: String,
    /** "Pro monthly" */
    val chipMonthly: String,
    /** The buy button while pending: "Payment pending". */
    val buyPending: String,
    /** The buy button when there is no price: "Get Pro". */
    val buyPlain: String,
    /** Screen reader name of the buy spinner: "Buying". */
    val buying: String,
    /** The terms line while pending: "Pro turns on once Google Play confirms." */
    val pendingNote: String,
    /** The Restore link when nothing was found: "Nothing to restore". */
    val nothingToRestore: String,
    /** The Restore link while it checks: "Checking Google Play". */
    val checking: String,
    /** "Can't load the price" */
    val cantLoadPrice: String,
    /** "Check your connection" */
    val checkConnection: String,
    /** "Try again" */
    val retry: String,
    /** Screen reader name of the switching spinner: "Switching". */
    val switching: String,
    /** "Don't ask again", only for a Pro ask. Null shows no such link. */
    val dontAsk: String? = null,
    /** The buy button while the price loads: "Loading". Pass the app's own translation. */
    val buyLoading: String = "Loading",
    /** The price line of a plan card while the price loads: "Checking price". Pass the app's own translation. */
    val priceChecking: String = "Checking price",
)

/** What the taps do. [dontAsk] null shows no such link even when the label is set. */
@Immutable
class ProActions(
    val buy: () -> Unit,
    val notNow: () -> Unit,
    val restore: () -> Unit,
    val privacy: () -> Unit,
    val terms: () -> Unit,
    val manage: () -> Unit,
    val choose: (String) -> Unit,
    val done: () -> Unit,
    val close: () -> Unit,
    val switchToLifetime: () -> Unit,
    val retry: () -> Unit,
    val dontAsk: (() -> Unit)? = null,
)

// ---- the slots a state is made of ----

internal class ProSlots(
    val header: @Composable () -> Unit,
    val body: @Composable (compact: Boolean, scrolls: Boolean, snap: ProSnap?) -> Unit,
    val foot: @Composable (compact: Boolean) -> Unit,
)

private fun proSlots(ui: ProUi, labels: ProLabels, actions: ProActions, page: Boolean): ProSlots {
    val heading = if (ui.phase.isOwned) labels.thanks else ui.heading
    return ProSlots(
        header = { if (page) ProPageTopRow(ui.eyebrow, actions.close) else ProDialogHeader(ui.eyebrow, heading) },
        body = { compact, scrolls, snap -> ProBody(ui, labels, actions, heading, page, compact, scrolls, snap) },
        foot = { compact -> ProFoot(ui, labels, actions, page, compact) },
    )
}

/**
 * The free layout, whatever state is showing: the container is measured from this once. A price
 * that has not loaded is measured as a sample one and a missing terms line as [ProUi.termsRoom], so
 * the choice is made on the loaded layout.
 */
private fun freeUi(ui: ProUi, labels: ProLabels): ProUi {
    val plans = ui.plans.ifEmpty {
        listOf(
            PlanUi("a", labels.chipLifetime, "$9.99", " ", null, null, null),
            PlanUi("b", labels.chipMonthly, "$0.99", " ", null, null, null),
        )
    }.map { if (it.price == null) it.copy(price = "$9.99") else it }
    return ui.copy(
        phase = ProPhase.Idle,
        plans = plans,
        chosen = ui.chosen ?: plans.first().id,
        termsLine = ui.termsLine ?: ui.termsRoom,
    )
}

// ---- dialog or full page ----

private const val MODE_NONE = 0
private const val MODE_DIALOG = 1
private const val MODE_PAGE = 2

private const val CARD_MAX_WIDTH = 560
private const val CARD_SIDE = 22
private const val CARD_VERTICAL = 24
private const val CROWN_ROOM = 30
private const val MIN_BODY = 240

/**
 * The Pro surface: a dialog, or a full page when the screen is too small for the dialog.
 *
 * The container is decided once from the FREE layout (even when owned): a dialog when the body gets
 * at least 240 of room and, if the body scrolls, the heading fits in 2 lines; else a full page.
 * The answer is remembered for this screen size, text size and language, so every state uses the
 * same container, owned included, and a purchase never switches it while it is open.
 *
 * Dialog: corner 28, the crown turned 12 degrees over the top corner, a pinned header, a body that
 * scrolls under a 16 fade at the top and a 24 fade at the bottom, a pinned buy area. Full page: only
 * the top row (crown, eyebrow, close) and the buy area are pinned. When the pinned area would be
 * over 45% (or the body under 240) the terms line and the links move into the body.
 *
 * [onDismiss] is a tap outside the dialog or the Back button.
 *
 * A full page slides up from the bottom on [KitMotion.pageMs] with [KitMotion.decelerate] and slides
 * back down with [KitMotion.accelerate] (instant while [Kit.motionOn] is false). Close, Back, Done,
 * Not now and Don't ask again first slide it out, then call the app's callback, which should remove
 * the surface. The dialog does not move.
 */
@Composable
fun ProSurface(
    ui: ProUi,
    labels: ProLabels,
    actions: ProActions,
    onDismiss: () -> Unit,
) {
    val c = Kit.colors
    val type = Kit.type
    val cfg = LocalConfiguration.current
    val key = "${cfg.screenWidthDp}x${cfg.screenHeightDp}x${cfg.fontScale}x${cfg.locales[0].toLanguageTag()}"
    var mode by rememberSaveable(key) { mutableStateOf(MODE_NONE) }
    val scroll = rememberScrollState()
    val fade = remember { ProFade() }
    val snap = remember { ProSnap() }
    val measurer = rememberTextMeasurer()
    val headingStyle = remember(type) { type.proHeadingStyle() }
    val owned = ui.phase.isOwned

    // The full page slides up when it opens and back down before it goes. 1 is off the bottom edge.
    val motion = Kit.motion
    val motionOn = Kit.motionOn
    val slide = remember { Animatable(1f) }
    var leaving by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(mode) {
        if (mode != MODE_PAGE || leaving) return@LaunchedEffect
        if (motionOn) slide.animateTo(0f, tween(motion.pageMs, easing = motion.decelerate)) else slide.snapTo(0f)
    }
    // A full page runs the app's close only once it has slid out, so its content stays until then.
    // Back while it slides in turns it round; a second close while it slides out is the same close.
    val leave: (() -> Unit) -> Unit = { close ->
        if (!leaving) {
            leaving = true
            scope.launch {
                if (motionOn) slide.animateTo(1f, tween(motion.pageMs, easing = motion.accelerate)) else slide.snapTo(1f)
                close()
                // The app kept the surface: bring the page back rather than leave it hidden.
                repeat(2) { withFrameNanos { } }
                leaving = false
                if (motionOn) slide.animateTo(0f, tween(motion.pageMs, easing = motion.decelerate)) else slide.snapTo(0f)
            }
        }
    }
    val dismiss: () -> Unit = { if (mode == MODE_PAGE) leave(onDismiss) else onDismiss() }
    val pageActions = ProActions(
        buy = actions.buy,
        notNow = { leave(actions.notNow) },
        restore = actions.restore,
        privacy = actions.privacy,
        terms = actions.terms,
        manage = actions.manage,
        choose = actions.choose,
        done = { leave(actions.done) },
        close = { leave(actions.close) },
        switchToLifetime = actions.switchToLifetime,
        retry = actions.retry,
        dontAsk = actions.dontAsk?.let { dontAsk -> { leave(dontAsk) } },
    )

    Dialog(
        onDismissRequest = dismiss,
        properties = DialogProperties(
            dismissOnBackPress = true,
            dismissOnClickOutside = false,
            usePlatformDefaultWidth = false,
            decorFitsSystemWindows = false,
        ),
    ) {
        val window = (LocalView.current.parent as? DialogWindowProvider)?.window
        SideEffect {
            window?.setDimAmount(0f)
            window?.drawBehindSystemBars()
        }
        Box(
            Modifier
                .fillMaxSize()
                // The page and its own background move together; a dialog never moves.
                .graphicsLayer { translationY = if (mode == MODE_PAGE) slide.value * size.height else 0f }
                .background(
                    when (mode) {
                        MODE_PAGE -> c.page
                        MODE_DIALOG -> c.scrim
                        else -> Color.Transparent
                    },
                )
                .then(
                    if (mode == MODE_DIALOG) {
                        Modifier.clickable(
                            interactionSource = remember { MutableInteractionSource() },
                            indication = null,
                            onClick = dismiss,
                        )
                    } else {
                        Modifier
                    },
                )
                .safeDrawingPadding(),
        ) {
            SubcomposeLayout(Modifier.fillMaxSize()) { cons ->
                var decided = mode
                if (decided == MODE_NONE) {
                    decided = if (wantsPage(ui, labels, actions, cons.maxWidth, cons.maxHeight, measurer, headingStyle)) {
                        MODE_PAGE
                    } else {
                        MODE_DIALOG
                    }
                    mode = decided
                }
                val m = decided
                val placed = subcompose("host") {
                    if (m == MODE_PAGE) {
                        ProPinned(
                            slots = proSlots(ui, labels, pageActions, page = true),
                            page = true,
                            scroll = scroll,
                            fade = fade,
                            snap = snap,
                            owned = owned,
                            modifier = Modifier.fillMaxSize(),
                        )
                    } else {
                        ProDialogMode(proSlots(ui, labels, actions, page = false), scroll, fade, snap, owned)
                    }
                }.map { it.measure(cons) }
                layout(cons.maxWidth, cons.maxHeight) { placed.forEach { it.place(0, 0) } }
            }
        }
    }
}

/** True when the free layout does not suit a dialog on a screen of [w] x [h] pixels. */
private fun SubcomposeMeasureScope.wantsPage(
    ui: ProUi,
    labels: ProLabels,
    actions: ProActions,
    w: Int,
    h: Int,
    measurer: TextMeasurer,
    headingStyle: TextStyle,
): Boolean {
    val free = freeUi(ui, labels)
    val slots = proSlots(free, labels, actions, page = false)
    val cardW = minOf(CARD_MAX_WIDTH.dp.roundToPx(), w - 2 * CARD_SIDE.dp.roundToPx())
    val maxH = h - 2 * CARD_VERTICAL.dp.roundToPx() - CROWN_ROOM.dp.roundToPx()
    val parts = layoutParts("decide", slots, cardW, maxH, page = false, scroll = null, edge = Color.Unspecified, card = Color.Unspecified)
    if (!parts.scrolls) return false
    if (maxH - parts.header.height - parts.footUsed.height < MIN_BODY.dp.roundToPx()) return true
    val textW = cardW - 2 * 20.dp.roundToPx() - 58.dp.roundToPx()
    val lines = measurer.measure(
        text = free.heading,
        style = headingStyle,
        constraints = Constraints(maxWidth = textW.coerceAtLeast(0)),
    ).lineCount
    return lines > 2
}

@Composable
private fun ProDialogMode(
    slots: ProSlots,
    scroll: ScrollState,
    fade: ProFade,
    snap: ProSnap,
    owned: Boolean,
) {
    val c = Kit.colors
    val rtl = LocalLayoutDirection.current == LayoutDirection.Rtl
    Box(
        Modifier
            .fillMaxSize()
            .padding(horizontal = CARD_SIDE.dp, vertical = CARD_VERTICAL.dp),
        contentAlignment = Alignment.Center,
    ) {
        Box(Modifier.widthIn(max = CARD_MAX_WIDTH.dp).fillMaxWidth().padding(top = CROWN_ROOM.dp)) {
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    // Taps on the card are the card's own, not the scrim's.
                    .pointerInput(Unit) { detectTapGestures { } },
                shape = RoundedCornerShape(28.dp),
                color = c.card,
                border = BorderStroke(1.dp, c.edge),
            ) {
                ProPinned(
                    slots = slots,
                    page = false,
                    scroll = scroll,
                    fade = fade,
                    snap = snap,
                    owned = owned,
                    modifier = Modifier.fillMaxWidth(),
                )
            }
            ProCrown(
                size = 60.dp,
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .offset(x = (-16).dp, y = (-26).dp)
                    .rotate(if (rtl) -12f else 12f),
            )
        }
    }
}

// ---- the three parts: pinned header, scrolling body, pinned foot ----

private class Parts(
    val header: Placeable,
    val bodyNat: Placeable,
    val foot: Placeable,
    val footC: Placeable?,
    val scrolls: Boolean,
    val compact: Boolean,
) {
    val footUsed: Placeable get() = if (compact && footC != null) footC else foot
}

private fun Modifier.headerLine(scroll: ScrollState?, edge: Color): Modifier =
    if (scroll == null) {
        this
    } else {
        drawWithContent {
            drawContent()
            if (scroll.value > 0) {
                val t = 1.dp.toPx()
                drawRect(edge, Offset(0f, size.height - t), Size(size.width, t))
            }
        }
    }

private fun Modifier.footStyle(scroll: ScrollState?, page: Boolean, edge: Color, card: Color): Modifier =
    if (scroll == null) {
        this
    } else {
        this
            .then(if (page) Modifier.background(card) else Modifier)
            .drawWithContent {
                drawContent()
                if (page || (scroll.maxValue > 0 && scroll.value < scroll.maxValue)) {
                    drawRect(edge, Offset.Zero, Size(size.width, 1.dp.toPx()))
                }
            }
    }

/**
 * Measures header, the body at its natural height and the foot, and decides whether the body
 * scrolls and whether the terms and links move into it ("compact"): the pinned area over 45%, or
 * (in a dialog) under 240 left for the body.
 */
private fun SubcomposeMeasureScope.layoutParts(
    id: String,
    slots: ProSlots,
    w: Int,
    maxH: Int,
    page: Boolean,
    scroll: ScrollState?,
    edge: Color,
    card: Color,
): Parts {
    val fixed = Constraints(minWidth = w, maxWidth = w)
    val h = subcompose("$id-h") {
        Box(Modifier.fillMaxWidth().headerLine(scroll, edge)) { slots.header() }
    }.first().measure(fixed)
    val bn = subcompose("$id-bn") {
        Box(Modifier.fillMaxWidth()) { slots.body(false, false, null) }
    }.first().measure(fixed)
    val f = subcompose("$id-f") {
        Box(Modifier.fillMaxWidth().footStyle(scroll, page, edge, card)) { slots.foot(false) }
    }.first().measure(fixed)
    val scrolls = h.height + bn.height + f.height > maxH
    var compact = false
    var fc: Placeable? = null
    if (scrolls) {
        fc = subcompose("$id-fc") {
            Box(Modifier.fillMaxWidth().footStyle(scroll, page, edge, card)) { slots.foot(true) }
        }.first().measure(fixed)
        val tooTall = f.height > 0.45f * maxH
        val tight = !page && maxH - h.height - f.height < MIN_BODY.dp.roundToPx()
        compact = tooTall || tight
    }
    return Parts(h, bn, f, fc, scrolls, compact)
}

/**
 * Header on top, the scrolling body in the middle, the foot pinned under it. A dialog is as tall
 * as its content up to the room it has; a page fills it.
 */
@Composable
private fun ProPinned(
    slots: ProSlots,
    page: Boolean,
    scroll: ScrollState,
    fade: ProFade,
    snap: ProSnap,
    owned: Boolean,
    modifier: Modifier,
) {
    val c = Kit.colors
    SubcomposeLayout(modifier) { cons ->
        val w = cons.maxWidth
        val maxH = if (cons.hasBoundedHeight) cons.maxHeight else Int.MAX_VALUE / 4
        val parts = layoutParts("show", slots, w, maxH, page, scroll, c.edge, c.card)
        val fill = page || parts.scrolls
        val room = if (fill) (maxH - parts.header.height - parts.footUsed.height).coerceAtLeast(0) else parts.bodyNat.height
        val body = subcompose("show-body") {
            ProBodyHost(scroll, fade, snap, parts.scrolls, owned) {
                slots.body(parts.compact, parts.scrolls, snap)
            }
        }.first().measure(Constraints(minWidth = w, maxWidth = w, minHeight = room, maxHeight = room))
        val foot = parts.footUsed
        val total = if (page) maxH else parts.header.height + body.height + foot.height
        layout(w, total) {
            parts.header.place(0, 0)
            body.place(0, parts.header.height)
            foot.place(0, total - foot.height)
        }
    }
}

// ---- the scrolling body: fades, and the opening position ----

/** The custom fades of the opening position; they last until the first scroll. */
internal class ProFade {
    var snapY by mutableIntStateOf(-1)
    var t0 by mutableFloatStateOf(0f)
    var t1 by mutableFloatStateOf(0f)
    var fb by mutableFloatStateOf(0f)
    var fs by mutableFloatStateOf(0f)
}

/**
 * Content fades into the pinned areas: 16 at the top once it has scrolled, 24 at the bottom while
 * there is more. The opening position can widen a fade so a block cut by an edge is hidden whole, or
 * drop the bottom one (a negative [ProFade.fb]) when a plan block only just fits.
 */
private fun Modifier.proFadeMask(scroll: ScrollState, fade: ProFade): Modifier = this
    .graphicsLayer { compositingStrategy = CompositingStrategy.Offscreen }
    .drawWithContent {
        drawContent()
        val h = size.height
        if (h <= 0f) return@drawWithContent
        val v = scroll.value
        val more = v < scroll.maxValue
        val custom = fade.snapY >= 0 && abs(v - fade.snapY) <= 1
        val top = if (v <= 0) 0f else if (custom) fade.t1 else 16.dp.toPx()
        val top0 = if (v <= 0) 0f else if (custom) fade.t0 else 0f
        val bot = if (!more) 0f else if (custom && fade.fb < 0f) 0f else if (custom && fade.fb > 0f) fade.fb else 24.dp.toPx()
        val ramp = if (more && custom && fade.fs > 0f) fade.fs else bot
        if (top <= 0f && bot <= 0f) return@drawWithContent
        val stops = ArrayList<Pair<Float, Color>>()
        if (top > 0f) {
            stops += 0f to Color.Transparent
            stops += (top0 / h).coerceIn(0f, 1f) to Color.Transparent
            stops += (top / h).coerceIn(stops.last().first, 1f) to Color.Black
        } else {
            stops += 0f to Color.Black
        }
        if (bot > 0f) {
            val s = ((h - bot) / h).coerceIn(stops.last().first, 1f)
            stops += s to Color.Black
            stops += ((h - bot + ramp) / h).coerceIn(s, 1f) to Color.Transparent
            stops += 1f to Color.Transparent
        } else {
            stops += 1f to Color.Black
        }
        drawRect(
            brush = Brush.verticalGradient(colorStops = stops.toTypedArray(), startY = 0f, endY = h),
            blendMode = BlendMode.DstIn,
        )
    }

/**
 * The scrolling box of the body. When it scrolls, it opens with the plan block whole in view and whole
 * features at the top edge ([ProSnap.plan]). Until the user drags it, the opening position is
 * redone whenever a block, the viewport or the scroll range changes (the window insets arrive after
 * the first frame, the price load fails), so it never stays on a stale layout. When Pro turns owned
 * it goes back to the top.
 */
@Composable
private fun ProBodyHost(
    scroll: ScrollState,
    fade: ProFade,
    snap: ProSnap,
    scrolls: Boolean,
    owned: Boolean,
    content: @Composable () -> Unit,
) {
    val density = LocalDensity.current
    LaunchedEffect(scrolls, owned) {
        if (!scrolls) {
            fade.snapY = -1
            return@LaunchedEffect
        }
        // let the first layout finish so every block knows where it sits
        repeat(2) { withFrameNanos { } }
        var dragged = false
        launch {
            scroll.interactionSource.interactions.collect { if (it is DragInteraction.Start) dragged = true }
        }
        var first = true
        snapshotFlow { Triple(snap.version, snap.viewportH, scroll.maxValue) }.collectLatest {
            if (!first) withFrameNanos { }
            first = false
            // the user took over: the opening position is left alone from then on
            if (dragged) return@collectLatest
            val plan = snap.plan(scroll.maxValue, owned, density)
            scroll.scrollTo(plan.y)
            fade.t0 = plan.t0
            fade.t1 = plan.t1
            fade.fb = plan.fb
            fade.fs = plan.fs
            fade.snapY = scroll.value
        }
    }
    Box(
        Modifier
            .fillMaxWidth()
            .proFadeMask(scroll, fade)
            .onGloballyPositioned { snap.viewportH = it.size.height.toFloat() }
            .verticalScroll(scroll),
    ) {
        Box(
            Modifier
                .fillMaxWidth()
                .onGloballyPositioned {
                    if (snap.content !== it) {
                        snap.content = it
                        snap.version++
                    }
                },
        ) { content() }
    }
}
