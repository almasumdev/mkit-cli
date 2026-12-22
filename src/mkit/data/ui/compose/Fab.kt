package mkit.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.core.MutableTransitionState
import androidx.compose.animation.core.VisibilityThreshold
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.Stable
import androidx.compose.runtime.State
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.painter.Painter
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.nestedscroll.NestedScrollConnection
import androidx.compose.ui.input.nestedscroll.NestedScrollSource
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalInspectionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp

/*
 * The floating action button (docs/plans/ui-room.md, K6). One button for every app: an extended pill
 * over a list on a roomy screen at least 380 dp wide, hidden while the list scrolls down, and moved
 * into the page bar (the app draws its own "+" there) on a narrower phone, at Snug, Tight and in a
 * short window.
 */

/**
 * What the button does right now. [Extended] is the pill with its word, [Icon] the 56 circle, [Hidden]
 * slid out of the way, [InBar] not floating at all: the page shows its own action in the page bar.
 */
enum class FabMode { Extended, Icon, Hidden, InBar }

/**
 * The pure rule behind [KitFabState.mode], so it can be tested with plain numbers. Only a Roomy screen
 * at least [KitRoom.FAB_FLOAT_FROM] dp wide floats the button: at Snug, and on a 360 phone at 1x, the
 * pill sat over the corner of a card at rest. [widthDp] is the window width in real dp, not room.
 *  - a [short] window, a window under 380 dp wide, a [RoomTier.Snug] or a [RoomTier.Tight] screen: [FabMode.InBar];
 *  - [endVisible] (the list's own add card is on screen): [FabMode.Hidden];
 *  - scrolling down: [FabMode.Hidden], except at the top of the list;
 *  - otherwise (at the top, or scrolling up): [FabMode.Extended].
 */
fun fabModeOf(
    tier: RoomTier,
    widthDp: Float,
    short: Boolean,
    endVisible: Boolean,
    atTop: Boolean,
    scrollingDown: Boolean,
): FabMode = when {
    short || tier != RoomTier.Roomy || widthDp < KitRoom.FAB_FLOAT_FROM -> FabMode.InBar
    endVisible -> FabMode.Hidden
    atTop -> FabMode.Extended
    scrollingDown -> FabMode.Hidden
    else -> FabMode.Extended
}

/** True when [key] is one of the items the list has on screen (a partly visible item counts). */
fun LazyListState.isKeyVisible(key: Any): Boolean =
    layoutInfo.visibleItemsInfo.any { it.key == key }

/**
 * What a [KitFab] and the list under it share: whether the list is at its top, whether its end item
 * (the add card, when the list has one) is on screen, which way the list last moved, and how tall the
 * extended button is. Make it with [rememberKitFabState], attach [kitFabScroll] to the list, give the
 * same state to [KitFab] and use [listBottom] as the list's bottom padding.
 */
@Stable
class KitFabState internal constructor(
    private val atTopState: State<Boolean>,
    private val endVisibleState: State<Boolean>,
    /** True when the list has an end item that is the add action itself (the button then hides near it). */
    val hasEndKey: Boolean,
) {
    /** True while the last scroll moved the list down (content moving up under the finger). */
    var scrollingDown: Boolean by mutableStateOf(false)
        internal set

    /** The height of the extended pill, in dp, as last measured (56 until it is shown). */
    var extendedHeight: Dp by mutableStateOf(56.dp)
        internal set

    val atTop: Boolean get() = atTopState.value
    val endVisible: Boolean get() = endVisibleState.value

    internal val connection = object : NestedScrollConnection {
        override fun onPostScroll(consumed: Offset, available: Offset, source: NestedScrollSource): Offset {
            if (consumed.y < -1f) scrollingDown = true else if (consumed.y > 1f) scrollingDown = false
            return Offset.Zero
        }
    }

    /** The mode for [room]. Use [mode] in composition. */
    fun modeFor(room: KitRoom): FabMode =
        fabModeOf(room.tier, room.widthDp, room.short, endVisible, atTop, scrollingDown)

    /** What the button does now, for the screen the kit is drawn on. */
    val mode: FabMode
        @Composable @ReadOnlyComposable get() = modeFor(Kit.room)

    /** True when the button is not floating: draw the action in the page bar instead. */
    val inBar: Boolean
        @Composable @ReadOnlyComposable get() = mode == FabMode.InBar
}

/**
 * The state for a list page. [endKey] is the key of the list's end item when that item is itself the
 * add action (Demo's add card): while it is on screen the button hides, and the list keeps no room
 * under it for the button.
 */
@Composable
fun rememberKitFabState(list: LazyListState, endKey: Any? = null): KitFabState {
    val atTop = remember(list) {
        derivedStateOf { list.firstVisibleItemIndex == 0 && list.firstVisibleItemScrollOffset == 0 }
    }
    val endVisible = remember(list, endKey) {
        derivedStateOf { endKey != null && list.isKeyVisible(endKey) }
    }
    return remember(list, endKey) { KitFabState(atTop, endVisible, endKey != null) }
}

/** The state for a page that scrolls as one column. It has no end item, so the button never rests on one. */
@Composable
fun rememberKitFabState(scroll: ScrollState): KitFabState {
    val atTop = remember(scroll) { derivedStateOf { scroll.value == 0 } }
    val endVisible = remember { mutableStateOf(false) }
    return remember(scroll) { KitFabState(atTop, endVisible, false) }
}

/** Watches the scroll of what is under it and tells [state] which way it moves. Put it on the list or its parent. */
fun Modifier.kitFabScroll(state: KitFabState): Modifier = nestedScroll(state.connection)

/**
 * The bottom padding a list gives itself so its last item is never under the button: just the system
 * insets and [KitSpacing.fabClear] when the button is in the bar or the list has its own end item,
 * otherwise also the extended button's height and its margin.
 */
@Composable
fun KitFabState.listBottom(): Dp {
    val insets = KitBottomInsets.asPaddingValues().calculateBottomPadding()
    return if (hasEndKey || inBar) {
        insets + Kit.space.fabClear
    } else {
        insets + extendedHeight + Kit.space.fabMargin + Kit.space.fabClear
    }
}

private val IconSize = 56.dp
private val ExtendedGlyph = 20.dp
private val IconGlyph = 24.dp

/** The Pro crown's dark disc, last in the button, and the crown on it. */
private val CrownDisc = 32.dp
private val CrownGlyph = 18.dp
private val CrownGap = 10.dp

/** The room after the disc: the same 12 the disc has around it in the middle of the 56 circle. */
private val CrownEnd = 12.dp

/**
 * The floating button. Align it inside a Box that fills the page (`Modifier.align(Alignment.BottomEnd)`):
 * it keeps [KitSpacing.page] from the end and [KitSpacing.fabMargin] above the navigation bar itself.
 *
 *  - [FabMode.Extended]: a primary pill, the 20 dp glyph and [text] ([Kit.type].button), 16 at the
 *    start and 20 at the end, at least [minHeight] high (the text wraps, it is never cut);
 *  - [FabMode.Icon]: a 56 circle with the glyph only, [text] is its screen-reader name;
 *  - [FabMode.Hidden] and [FabMode.InBar]: nothing is drawn.
 *
 * [shown] is the page's own switch (false hides it whatever the mode). The button starts hidden and
 * slides in, so it does not blink in before the list under it has laid out; a preview starts shown.
 * Give [icon] or [iconPainter]; with neither the button stays a pill. [crown] (the action is locked or
 * over a free limit) puts the gold Pro crown inside the button, last: a 32 dark disc 10 after the word
 * with 12 at the end, and in [FabMode.Icon] the disc takes the glyph's place. Nothing hangs off a corner.
 */
@Composable
fun KitFab(
    state: KitFabState,
    text: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    icon: ImageVector? = null,
    iconPainter: Painter? = null,
    crown: Boolean = false,
    minHeight: Dp = 56.dp,
    shown: Boolean = true,
) {
    val mode = state.mode
    val visible = shown && (mode == FabMode.Extended || mode == FabMode.Icon)
    // What the button looks like while it slides away, so it does not change shape on the way out.
    val look = remember { LastLook() }
    if (mode == FabMode.Extended || mode == FabMode.Icon) look.mode = mode
    val hasGlyph = icon != null || iconPainter != null
    val iconOnly = look.mode == FabMode.Icon && hasGlyph

    val preview = LocalInspectionMode.current
    val transition = remember { MutableTransitionState(preview && visible) }
    transition.targetState = visible

    val c = Kit.colors
    val density = LocalDensity.current
    val style = Kit.type.button.kitText()
    // Motion from Kit.motion: the slide is on the size spring (a scroll can turn it round half way), the
    // fades on fadeInMs and fadeOutMs, and the pill to circle change on the size spring. The button's own
    // slide in is not held by a KitMotionGate: it starts hidden on purpose (see above).
    val motion = Kit.motion
    AnimatedVisibility(
        visibleState = transition,
        modifier = modifier
            .windowInsetsPadding(KitBottomInsets)
            .padding(end = Kit.space.page, bottom = Kit.space.fabMargin),
        enter = fadeIn(motion.fadeInSpec()) + slideInVertically(motion.sizeSpec(IntOffset.VisibilityThreshold)) { it / 2 },
        exit = fadeOut(motion.fadeOutSpec()) + slideOutVertically(motion.sizeSpec(IntOffset.VisibilityThreshold)) { it / 2 },
    ) {
        Row(
            Modifier
                .shadow(3.dp, CircleShape)
                .tap(CircleShape, onClick = onClick)
                .background(c.primary)
                // With the crown the pill opens and closes from its end: the disc is 12 from the end in
                // both looks, so it stands still while the pill grows or shrinks beside it.
                .animateContentSize(
                    motion.sizeSpec(IntSize.VisibilityThreshold),
                    if (crown) Alignment.CenterEnd else Alignment.TopStart,
                )
                .onSizeChanged {
                    if (!iconOnly) state.extendedHeight = with(density) { it.height.toDp() }
                }
                .then(
                    if (iconOnly) {
                        Modifier.size(IconSize)
                    } else {
                        Modifier
                            .heightIn(min = minHeight)
                            .padding(start = 16.dp, end = if (crown) CrownEnd else 20.dp, top = 8.dp, bottom = 8.dp)
                    },
                ),
            horizontalArrangement = if (iconOnly) Arrangement.Center else Arrangement.Start,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            val glyph = if (iconOnly) IconGlyph else ExtendedGlyph
            // In the icon-only look the glyph (or the crown's disc) is the whole button, so it carries the name.
            val glyphName = if (iconOnly) text else null
            if (!(iconOnly && crown)) {
                if (icon != null) {
                    Icon(icon, contentDescription = glyphName, modifier = Modifier.size(glyph), tint = c.onPrimary)
                } else if (iconPainter != null) {
                    Icon(iconPainter, contentDescription = glyphName, modifier = Modifier.size(glyph), tint = c.onPrimary)
                }
            }
            if (!iconOnly) {
                if (hasGlyph) Spacer(Modifier.width(8.dp))
                // Long words wrap beside the disc and never push it out.
                Text(text, if (crown) Modifier.weight(1f, fill = false) else Modifier, style = style, color = c.onPrimary)
                if (crown) Spacer(Modifier.width(CrownGap))
            }
            if (crown) {
                Box(
                    Modifier
                        .size(CrownDisc)
                        .background(ProGold.Ink, CircleShape)
                        .then(if (glyphName != null) Modifier.semantics { contentDescription = glyphName } else Modifier),
                    contentAlignment = Alignment.Center,
                ) { ProCrown(CrownGlyph) }
            }
        }
    }
}

private class LastLook { var mode: FabMode = FabMode.Extended }
