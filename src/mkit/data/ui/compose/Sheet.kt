package mkit.ui

import android.os.Build
import android.view.View
import android.view.ViewGroup
import android.view.Window
import android.view.WindowInsetsController
import android.view.WindowManager
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.animate
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.Orientation
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.draggable
import androidx.compose.foundation.gestures.rememberDraggableState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.Stable
import androidx.compose.runtime.State
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.addPathNodes
import androidx.compose.ui.input.nestedscroll.NestedScrollConnection
import androidx.compose.ui.input.nestedscroll.NestedScrollSource
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.layout
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.lerp as lerpStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.unit.Velocity
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.lerp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.DialogWindowProvider
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

// The kit's one bottom sheet (docs/ui-guide, "Bottom sheet" and "Language"). One component, sized by
// its content: short content is a short sheet; content that does not fit, a search that takes focus
// or the keyboard makes it grow to the top and turn into a full page (corner 22 to 0, handle fades
// out, a close X comes in). Pulling down at the top of the list moves the whole sheet.

/** The sheet's top corner while it is still a sheet. */
private val SheetCorner = 22.dp

/** No sheet is wider than this. */
private val SheetMaxWidth = 560.dp

/** Side room of the list and the search field. */
private val SheetGutter = 16.dp

/** Handle: 10 above, the 38 x 4 bar, 8 under. */
private val HandleRoom = 22.dp
private val HandleTop = 10.dp
private val HandleWidth = 38.dp
private val HandleHeight = 4.dp

/** What the sheet keeps clear at the bottom: the navigation bar and the keyboard. */
private val SheetInsets: WindowInsets
    @Composable get() = KitBottomInsets.union(WindowInsets.ime.only(WindowInsetsSides.Bottom))

/** Release past this part of the sheet's height closes it. */
private const val CloseFraction = 0.25f

/** A fling down faster than this (dp per second) closes it. */
private val CloseFlingSpeed = 800.dp

/**
 * Closes the sheet the caller is in: `LocalSheetClose.current { onPick(x) }` slides the sheet away,
 * then calls the sheet's onDismiss, then the block. The first call wins, a second one does nothing.
 * Outside a [KitSheet] it just runs the block. Read it inside the `content` of a [KitSheet].
 */
val LocalSheetClose = staticCompositionLocalOf<(then: () -> Unit) -> Unit> { { it() } }

/** The search field of a sheet: its text, the change callback and the hint shown while empty. */
data class SheetSearch(
    val value: String,
    val onChange: (String) -> Unit,
    val placeholder: String,
)

/**
 * A bottom sheet, drawn in its own full-screen window over a scrim. Not a Material ModalBottomSheet.
 *
 * - As tall as its content (title row and [content]); when [content] needs more than the screen
 *   leaves under the status bar, the search takes focus, or the keyboard shows, it grows to the top
 *   inset and becomes a full page. It never shrinks back while it is open.
 * - Corner 22 animates to 0 at full height; the 38 x 4 handle fades; the title goes 17 to 20 and a
 *   close X comes in at the start.
 * - Never wider than 560, centred. System bars and the keyboard are cleared inside.
 * - Closing, in every state: pull down on the handle, the title, or the list when it is at its top;
 *   release past 25% of the sheet's height, or a fast fling down, closes it; otherwise it springs
 *   back. A tap on the scrim and Back close it too. There is no Done button.
 * - Rows go in [content] ([PickerRow] or your own). Close from a row with [LocalSheetClose].
 *
 * [footer] is pinned at the bottom of the sheet, under the list, above the navigation bar and the
 * keyboard (16 at the sides, 8 above, 16 below): buttons that stay visible while the list scrolls.
 * The list then ends at the footer and carries no inset of its own.
 *
 * [onDismiss] is called once the sheet has slid away.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun KitSheet(
    onDismiss: () -> Unit,
    title: String,
    modifier: Modifier = Modifier,
    search: SheetSearch? = null,
    footer: (@Composable () -> Unit)? = null,
    content: LazyListScope.() -> Unit,
) {
    val scope = rememberCoroutineScope()
    val dismiss = rememberUpdatedState(onDismiss)
    val motion = Kit.motion
    val state = remember { SheetState(scope, dismiss) }
    state.motion = motion
    Dialog(
        onDismissRequest = { state.close() },
        properties = DialogProperties(
            dismissOnBackPress = true,
            dismissOnClickOutside = false,
            usePlatformDefaultWidth = false,
            decorFitsSystemWindows = false,
        ),
    ) {
        SheetWindow(dark = Kit.colors.dark)
        SheetBody(state, title, modifier, search, footer, content)
    }
}

/** Everything the gestures and animations of one open sheet share. */
@Stable
private class SheetState(
    private val scope: CoroutineScope,
    private val dismiss: State<() -> Unit>,
) {
    /** 1 = below the screen, 0 = in place. */
    val enter = Animatable(1f)

    /** 0 = a sheet, 1 = a full page. */
    val full = Animatable(0f)

    /** How far (px) the finger has pulled the sheet down. */
    var dragY by mutableFloatStateOf(0f)

    /** The sheet has needed full height once: it stays full. */
    var latched by mutableStateOf(false)

    /** Last measured height (px) of the sheet, and its height as a short sheet. */
    var height = 0f
    var natural = 0

    /** A fling down faster than this (px/s) closes. Set from the density. */
    var flingClose = 2000f

    var closing = false
        private set
    private var job: Job? = null

    /** The app's motion tokens: the slide in and away and the growth to a full page take their timing from them. */
    var motion = KitMotion()

    fun pull(delta: Float) {
        if (closing) return
        job?.cancel()
        dragY = (dragY + delta).coerceAtLeast(0f)
    }

    /** Lifting the finger: a quarter of the height or a fast fling closes, else it springs back. */
    fun settle(velocity: Float) {
        if (closing) return
        if (dragY > height * CloseFraction || velocity > flingClose) {
            close()
        } else if (dragY > 0f) {
            job?.cancel()
            job = scope.launch {
                animate(dragY, 0f, 0f, spring(dampingRatio = 0.9f, stiffness = 400f, visibilityThreshold = 0.5f)) { v, _ -> dragY = v }
                dragY = 0f
            }
        }
    }

    /** Slides the sheet away, then calls the caller's onDismiss, then [then]. The first call wins. */
    fun close(then: () -> Unit = {}) {
        if (closing) return
        closing = true
        job?.cancel()
        job = scope.launch {
            try {
                val to = max(height, 1f)
                animate(dragY, to, 0f, tween(motion.swapMs, easing = motion.accelerate)) { v, _ -> dragY = v }
            } finally {
                withContext(NonCancellable) {
                    dismiss.value()
                    then()
                }
            }
        }
    }

    /** Pull at the top of the list moves the sheet; a fling down from there closes it. */
    val connection = object : NestedScrollConnection {
        override fun onPreScroll(available: Offset, source: NestedScrollSource): Offset {
            if (closing || source != NestedScrollSource.UserInput) return Offset.Zero
            // Pushing back up while the sheet is pulled down: the sheet goes back first.
            if (available.y < 0f && dragY > 0f) {
                val used = min(-available.y, dragY)
                job?.cancel()
                dragY -= used
                return Offset(0f, -used)
            }
            return Offset.Zero
        }

        override fun onPostScroll(consumed: Offset, available: Offset, source: NestedScrollSource): Offset {
            if (closing || source != NestedScrollSource.UserInput || available.y <= 0f) return Offset.Zero
            // The list is at its top and the finger keeps going down: the whole sheet follows.
            job?.cancel()
            dragY += available.y
            return Offset(0f, available.y)
        }

        override suspend fun onPreFling(available: Velocity): Velocity {
            if (closing || dragY <= 0f) return Velocity.Zero
            settle(available.y)
            return available
        }

        override suspend fun onPostFling(consumed: Velocity, available: Velocity): Velocity {
            if (!closing && consumed.y == 0f && available.y > flingClose) {
                close()
                return available
            }
            return Velocity.Zero
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun SheetBody(
    state: SheetState,
    title: String,
    modifier: Modifier,
    search: SheetSearch?,
    footer: (@Composable () -> Unit)?,
    content: LazyListScope.() -> Unit,
) {
    val c = Kit.colors
    val list = rememberLazyListState()
    val statusBars = WindowInsets.statusBars
    val imeVisible = WindowInsets.isImeVisible
    state.flingClose = with(LocalDensity.current) { CloseFlingSpeed.toPx() }

    // Grow to full: content that does not fit, a focused search, the keyboard. Never back.
    val overflow by remember { derivedStateOf { list.canScrollForward || list.canScrollBackward } }
    LaunchedEffect(overflow) { if (overflow) state.latched = true }
    LaunchedEffect(imeVisible) { if (imeVisible) state.latched = true }
    // Slides up on pageMs with the decelerate curve, away on swapMs with the accelerate one, and grows to
    // a full page on the size spring. The finger's pull and the spring back keep their own physics.
    val motion = Kit.motion
    LaunchedEffect(Unit) {
        state.enter.animateTo(0f, tween(motion.pageMs, easing = motion.decelerate))
    }
    val latched = state.latched
    LaunchedEffect(latched) { state.full.animateTo(if (latched) 1f else 0f, motion.sizeSpec(0.001f)) }

    val dragState = rememberDraggableState { delta -> state.pull(delta) }
    val closeLabel = Kit.strings.close

    CompositionLocalProvider(LocalSheetClose provides { then -> state.close(then) }) {
        Box(modifier.fillMaxSize()) {
            // The scrim fades in with the slide and out with the pull.
            Box(
                Modifier
                    .fillMaxSize()
                    .drawBehind {
                        val pulled = (state.dragY / max(state.height, 1f)).coerceIn(0f, 1f)
                        val a = (1f - state.enter.value) * (1f - pulled)
                        drawRect(c.scrim.copy(alpha = c.scrim.alpha * a))
                    }
                    .pointerInput(Unit) { detectTapGestures(onTap = { state.close() }) },
            )
            Column(
                Modifier
                    .align(Alignment.BottomCenter)
                    .widthIn(max = SheetMaxWidth)
                    .fillMaxWidth()
                    .sheetSize(state, statusBars)
                    .graphicsLayer {
                        translationY = state.dragY + state.enter.value * size.height
                        val corner = SheetCorner.toPx() * (1f - state.full.value)
                        shape = RoundedCornerShape(topStart = corner, topEnd = corner, bottomEnd = 0f, bottomStart = 0f)
                        clip = true
                    }
                    .background(c.card)
                    // The sheet swallows taps, so a tap on its bare parts does not reach the scrim.
                    .pointerInput(Unit) { detectTapGestures { } },
            ) {
                // The status bar stays above the page it becomes.
                Spacer(
                    Modifier.layout { _, constraints ->
                        val h = (statusBars.getTop(this) * state.full.value).roundToInt()
                        layout(constraints.maxWidth, h) { }
                    },
                )
                // Handle and title: what pulls the sheet down.
                Column(
                    Modifier
                        .fillMaxWidth()
                        .draggable(
                            state = dragState,
                            orientation = Orientation.Vertical,
                            onDragStopped = { velocity -> state.settle(velocity) },
                        ),
                ) {
                    Box(
                        Modifier
                            .fillMaxWidth()
                            .layout { measurable, constraints ->
                                val h = (HandleRoom.toPx() * (1f - state.full.value)).roundToInt()
                                val p = measurable.measure(constraints.copy(minHeight = 0, maxHeight = max(h, 0)))
                                layout(p.width, h) { p.place(0, 0) }
                            }
                            .graphicsLayer { alpha = 1f - state.full.value }
                            .clipToBounds()
                            // A screen reader reaches the handle: it closes the sheet.
                            .semantics(mergeDescendants = true) {
                                contentDescription = closeLabel
                                onClick(label = closeLabel) {
                                    state.close()
                                    true
                                }
                            },
                        contentAlignment = Alignment.TopCenter,
                    ) {
                        Box(
                            Modifier
                                .padding(top = HandleTop)
                                .size(width = HandleWidth, height = HandleHeight)
                                .clip(CircleShape)
                                .background(c.outline),
                        )
                    }
                    SheetHead(title = title, full = { state.full.value }, onClose = { state.close() })
                }
                if (search != null) {
                    Box(
                        Modifier
                            .fillMaxWidth()
                            .padding(start = SheetGutter, end = SheetGutter, bottom = 10.dp)
                            // Focus (a hardware keyboard shows no IME) grows the sheet too.
                            .onFocusChanged { if (it.hasFocus) state.latched = true },
                    ) {
                        SearchField(search.value, search.onChange, search.placeholder)
                    }
                }
                Box(
                    Modifier
                        .weight(1f, fill = latched)
                        .fillMaxWidth()
                        .nestedScroll(state.connection)
                        .then(if (footer == null) Modifier.windowInsetsPadding(SheetInsets) else Modifier),
                ) {
                    LazyColumn(
                        state = list,
                        modifier = Modifier.fillMaxWidth(),
                        contentPadding = PaddingValues(
                            start = SheetGutter,
                            end = SheetGutter,
                            bottom = if (footer == null) 24.dp else 8.dp,
                        ),
                        verticalArrangement = Arrangement.spacedBy(2.dp),
                        content = content,
                    )
                }
                if (footer != null) {
                    Box(
                        Modifier
                            .fillMaxWidth()
                            .windowInsetsPadding(SheetInsets)
                            .padding(start = SheetGutter, end = SheetGutter, top = 8.dp, bottom = 16.dp),
                    ) { footer() }
                }
            }
        }
    }
}

/**
 * The sheet's height: as tall as its content up to the room under the status bar. Once it has gone
 * full ([SheetState.latched]) it grows from that height to the whole window by [SheetState.full].
 * Read at measure time, so a frame of the animation does not recompose.
 */
private fun Modifier.sheetSize(state: SheetState, statusBars: WindowInsets): Modifier =
    layout { measurable, constraints ->
        val f = state.full.value
        val top = statusBars.getTop(this)
        val window = constraints.maxHeight
        val cap = (window - top).coerceAtLeast(0)
        val placeable = if (!state.latched && f == 0f) {
            val p = measurable.measure(constraints.copy(minHeight = 0, maxHeight = cap))
            state.natural = p.height
            p
        } else {
            val natural = if (state.natural > 0) min(state.natural, window) else cap
            val h = (natural + (window - natural) * f).roundToInt().coerceIn(0, window)
            measurable.measure(constraints.copy(minHeight = h, maxHeight = h))
        }
        state.height = placeable.height.toFloat()
        layout(placeable.width, placeable.height) { placeable.place(0, 0) }
    }

/**
 * The title row. As a sheet: 34 high, title 17 / 700 at 16 from the start. As a page: 64 high, the
 * close X (48 touch) at the start, title 20 / 700. [full] runs 0 to 1 between them.
 */
@Composable
private fun SheetHead(title: String, full: () -> Float, onClose: () -> Unit) {
    val c = Kit.colors
    val f = full()
    val style = lerpStyle(Kit.type.sheetTitle, Kit.type.sheetTitleFull, f).kitText()
    Row(
        Modifier
            .fillMaxWidth()
            .heightIn(min = lerp(34.dp, 64.dp, f))
            .padding(start = lerp(SheetGutter, 4.dp, f), end = SheetGutter),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (f > 0f) {
            Box(
                Modifier
                    .width(52.dp * f)
                    .wrapContentWidth(Alignment.Start, unbounded = true)
                    .graphicsLayer { alpha = f },
            ) {
                TapBox(
                    visible = 40.dp,
                    shape = CircleShape,
                    onClick = onClose,
                    label = Kit.strings.close,
                    touch = 48.dp,
                ) {
                    Icon(KitIcons.close, contentDescription = null, modifier = Modifier.size(22.dp), tint = c.ink)
                }
            }
        }
        Text(
            text = title,
            style = style,
            color = c.ink,
            modifier = Modifier
                .weight(1f)
                .padding(bottom = 12.dp * (1f - f))
                .semantics { heading() },
        )
    }
}

/**
 * The window of a sheet: no platform dim (the sheet draws its own scrim), no window animation, the
 * whole screen, transparent bars with icons that match the theme.
 */
@Composable
private fun SheetWindow(dark: Boolean) {
    val view = LocalView.current
    SideEffect {
        val window = view.dialogWindow() ?: return@SideEffect
        window.clearFlags(WindowManager.LayoutParams.FLAG_DIM_BEHIND)
        window.setDimAmount(0f)
        window.setWindowAnimations(0)
        window.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
        window.drawBehindSystemBars()
        if (Build.VERSION.SDK_INT >= 29) window.isNavigationBarContrastEnforced = false
        // Bar icons: dark icons on a light theme. Framework calls only, the kit has no AndroidX core.
        if (Build.VERSION.SDK_INT >= 30) {
            val mask = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS or
                WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS
            window.insetsController?.setSystemBarsAppearance(if (dark) 0 else mask, mask)
        } else {
            @Suppress("DEPRECATION")
            run {
                var flags = window.decorView.systemUiVisibility
                val light = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR or
                    (if (Build.VERSION.SDK_INT >= 26) View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR else 0)
                flags = if (dark) flags and light.inv() else flags or light
                window.decorView.systemUiVisibility = flags
            }
        }
    }
}

/**
 * Lets a dialog window paint its own colour under the status and navigation bars. Without
 * FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS a dialog window that covers the bars gets them drawn plain black
 * by the system (the colours below are then ignored), which shows as a black strip above a sheet
 * that has grown to a full page.
 */
internal fun Window.drawBehindSystemBars() {
    @Suppress("DEPRECATION")
    run {
        clearFlags(
            WindowManager.LayoutParams.FLAG_TRANSLUCENT_STATUS or
                WindowManager.LayoutParams.FLAG_TRANSLUCENT_NAVIGATION,
        )
        addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS)
        statusBarColor = android.graphics.Color.TRANSPARENT
        navigationBarColor = android.graphics.Color.TRANSPARENT
    }
}

/** The window a dialog's content is drawn in. */
private fun View.dialogWindow(): Window? {
    var parent: Any? = this
    while (parent is View) {
        (parent as? DialogWindowProvider)?.let { return it.window }
        parent = parent.parent
    }
    return null
}

/**
 * The pill search field of a sheet or a page: 48 high, fully rounded, filled with the quiet surface,
 * a 20 search glyph in sub, text 15 / 400. No clear button. Give it the side room yourself
 * ([KitSheet] does for its [SheetSearch]).
 */
@Composable
fun SearchField(
    value: String,
    onChange: (String) -> Unit,
    placeholder: String,
    modifier: Modifier = Modifier,
) {
    val c = Kit.colors
    val style = Kit.type.button.copy(fontWeight = FontWeight.Normal).kitText()
    Row(
        modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(24.dp))
            .background(c.surfaceVariant)
            .padding(horizontal = 16.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(SearchGlyph, contentDescription = null, modifier = Modifier.size(20.dp), tint = c.sub)
        BasicTextField(
            value = value,
            onValueChange = onChange,
            modifier = Modifier
                .weight(1f)
                .heightIn(min = 48.dp)
                .semantics { contentDescription = placeholder },
            singleLine = true,
            // The typed text runs in its own direction (Arabic or Hebrew right to left), still from the start.
            textStyle = style.copy(color = c.ink, textAlign = TextAlign.Start, textDirection = TextDirection.Content),
            cursorBrush = SolidColor(c.primary),
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            decorationBox = { inner ->
                Box(contentAlignment = Alignment.CenterStart) {
                    if (value.isEmpty()) Text(placeholder, style = style, color = c.sub)
                    inner()
                }
            },
        )
    }
}

/** Material "search" on the 24 grid (the kit has no search glyph of its own). */
private val SearchGlyph: ImageVector by lazy {
    ImageVector.Builder(
        name = "search",
        defaultWidth = 24.dp,
        defaultHeight = 24.dp,
        viewportWidth = 24f,
        viewportHeight = 24f,
    )
        .addPath(
            pathData = addPathNodes(
                "M15.5 14h-.79l-.28-.27C15.41 12.59 16 11.11 16 9.5 16 5.91 13.09 3 9.5 3S3 5.91 3 9.5 5.91 16 9.5 16c1.61 0 3.09-.59 4.23-1.57l.27.28v.79l5 4.99L20.49 19l-4.99-5zm-6 0C7.01 14 5 11.99 5 9.5S7.01 5 9.5 5 14 7.01 14 9.5 11.99 14 9.5 14z",
            ),
            fill = SolidColor(Color.Black),
        )
        .build()
}

/**
 * One choice in a sheet: no tile. The tint starts at the list's gutter (corner 13), 12 inside at the
 * sides, at least 58 high, so the whole row is the touch area and the ripple is the row's shape.
 * [title] is 15 / 500 (800 when [chosen]); [subtitle] is 12.5 in sub. Both wrap fully. The chosen row
 * has the wash and a 22 disc with a 16 check at the end (primary, onPrimary); the other rows take
 * no room for it. At 3 or more lines in all the disc centres on the first title line (the text stays
 * centred in the row); at 1 or 2 lines it stays centred. Close the sheet from [onClick] with
 * [LocalSheetClose].
 *
 * [leading] is an item at the start (an app icon, 36, gets a 14 gap after it) and [trailing] an item
 * before the tick (a play button, 12 gap). The 3 or more lines rule holds for both: they centre on
 * the first title line's cap height, never above the row's top padding; at 1 or 2 lines they stay
 * centred in the row.
 */
@Composable
fun PickerRow(
    title: String,
    chosen: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    subtitle: String? = null,
    leading: (@Composable () -> Unit)? = null,
    trailing: (@Composable () -> Unit)? = null,
) {
    val c = Kit.colors
    val density = LocalDensity.current
    val shape = RoundedCornerShape(13.dp)
    val titleStyle = Kit.type.title
        .copy(fontWeight = if (chosen) FontWeight.ExtraBold else FontWeight.Medium, lineHeight = 20.sp)
        .kitText()
    val subStyle = Kit.type.subtitle.copy(lineHeight = 17.sp).kitText()
    var titleLines by remember { mutableIntStateOf(1) }
    var subLines by remember(subtitle) { mutableIntStateOf(0) }
    // From the top of the title to the middle of its first line's cap height, in px.
    var capMid by remember { mutableFloatStateOf(0f) }
    val top3 = titleLines + subLines >= 3
    val capRatio = 0.711f
    Row(
        modifier
            .fillMaxWidth()
            .tap(shape = shape, role = Role.RadioButton, onClick = onClick)
            .then(if (chosen) Modifier.background(c.wash) else Modifier)
            .semantics { selected = chosen }
            .heightIn(min = 58.dp)
            .padding(horizontal = 12.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        val anchor = if (top3) Modifier.align(Alignment.Top) else Modifier
        if (leading != null) {
            Box(anchor.capAnchored(top3) { capMid }) { leading() }
            Spacer(Modifier.width(14.dp))
        }
        Column(Modifier.weight(1f)) {
            Text(
                text = title,
                style = titleStyle,
                color = c.ink,
                onTextLayout = { r ->
                    titleLines = r.lineCount
                    val size = with(density) { titleStyle.fontSize.toPx() }
                    capMid = r.getLineBaseline(0) - capRatio * size / 2f
                },
            )
            if (subtitle != null) {
                Text(
                    text = subtitle,
                    style = subStyle,
                    color = c.sub,
                    onTextLayout = { subLines = it.lineCount },
                )
            }
        }
        if (trailing != null) {
            Spacer(Modifier.width(12.dp))
            Box(anchor.capAnchored(top3) { capMid }) { trailing() }
        }
        if (chosen) {
            val disc = 22.dp
            Spacer(Modifier.width(12.dp))
            Box(
                anchor
                    .capAnchored(top3) { capMid }
                    .size(disc)
                    .background(c.primary, CircleShape),
                contentAlignment = Alignment.Center,
            ) {
                Icon(KitIcons.check, contentDescription = null, modifier = Modifier.size(16.dp), tint = c.onPrimary)
            }
        }
    }
}

/**
 * With [active] the item is placed so its centre sits at [capMid] px from the row's content top
 * (never above it): the 3 or more lines anchor of [PickerRow]. The item keeps its own size.
 */
private fun Modifier.capAnchored(active: Boolean, capMid: () -> Float): Modifier =
    if (!active) {
        this
    } else {
        layout { measurable, constraints ->
            val p = measurable.measure(constraints)
            val y = (capMid() - p.height / 2f).coerceAtLeast(0f).roundToInt()
            layout(p.width, p.height) { p.place(0, y) }
        }
    }

/** What [LanguageSheet] reports when the first row, the phone's own language, is picked. */
const val KitPhoneLanguage = "phone"

/** One language: its code, its own name (Deutsch) and its English name (German). */
@Immutable
data class Lang(
    val code: String,
    val ownName: String,
    val englishName: String,
)

/**
 * The language picker (docs/ui-guide, "Language"): a long sheet with a search, the phone's language
 * first, then one row per language with its own name and the English name under it (left out when
 * the two are the same). The search finds a word in either name or the start of the code. Tapping a
 * row closes the sheet and then calls [onPick] with the code ([KitPhoneLanguage] for the first
 * row). [chosenCode] is a language code, or [KitPhoneLanguage] (or empty) when the phone's language
 * is used. [phoneSubtitle] is the name of the phone's language, shown under the first row. [noMatch]
 * builds the one line shown when nothing matches ("No language matches "x".").
 */
@Composable
fun LanguageSheet(
    langs: List<Lang>,
    chosenCode: String,
    phoneLabel: String,
    searchLabel: String,
    title: String,
    onPick: (String) -> Unit,
    onDismiss: () -> Unit,
    modifier: Modifier = Modifier,
    phoneSubtitle: String? = null,
    noMatch: ((query: String) -> String)? = null,
) {
    var typed by rememberSaveable { mutableStateOf("") }
    val query = typed.trim()
    val shown = remember(langs, query) {
        if (query.isEmpty()) {
            langs
        } else {
            langs.filter {
                it.ownName.contains(query, ignoreCase = true) ||
                    it.englishName.contains(query, ignoreCase = true) ||
                    it.code.startsWith(query, ignoreCase = true)
            }
        }
    }
    val phoneShown = query.isEmpty() || phoneLabel.contains(query, ignoreCase = true)
    val phoneChosen = chosenCode.isEmpty() || chosenCode == KitPhoneLanguage
    KitSheet(
        onDismiss = onDismiss,
        title = title,
        modifier = modifier,
        search = SheetSearch(typed, { typed = it }, searchLabel),
    ) {
        if (phoneShown) {
            item(key = "kit-phone-language") {
                val close = LocalSheetClose.current
                PickerRow(
                    title = phoneLabel,
                    chosen = phoneChosen,
                    onClick = { close { onPick(KitPhoneLanguage) } },
                    subtitle = phoneSubtitle,
                )
            }
        }
        items(shown, key = { it.code }) { lang ->
            val close = LocalSheetClose.current
            PickerRow(
                title = lang.ownName,
                chosen = !phoneChosen && lang.code == chosenCode,
                onClick = { close { onPick(lang.code) } },
                subtitle = lang.englishName.takeIf { it.isNotEmpty() && it != lang.ownName },
            )
        }
        if (!phoneShown && shown.isEmpty() && noMatch != null) {
            item(key = "kit-no-language") {
                Text(
                    text = noMatch(query),
                    style = Kit.type.dialogBody.kitText(),
                    color = Kit.colors.sub,
                    modifier = Modifier.fillMaxWidth().padding(horizontal = 4.dp, vertical = 18.dp),
                )
            }
        }
    }
}
