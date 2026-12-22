# The UI standard

This is how every app looks and behaves in the parts they all share: rows,
buttons, dialogs, sheets, section headings, page colours, Pro, About, updates
and ratings. One standard, so a studio's apps read as one studio.

This file is the rules and the numbers in words. The tables between the
`gen:ui-standard` markers are generated: do not edit them by hand.

Read it with `mkit guide ui`.

<!-- feature:ui.kit -->
## How an app gets it

For a native Android app with Jetpack Compose, the standard is code. The kit
(package `mkit.ui`) lives in the engine, in `src/mkit/data/ui/compose`, and
`mkit ui sync` copies it into the app as source, at
`app/src/main/java/mkit/ui`. The app compiles it with its own toolchain; there is
no library to depend on and nothing to configure in Gradle.

- **The synced folder is generated.** Never edit it in an app: `mkit ui check`
  reports a hand-edited file and `mkit deploy` refuses to release one. To change
  how something looks or behaves, change the kit in the engine, then run
  `mkit ui sync` in each app.
- **What stays in the app** is a bridge file (`ui/theme/<App>Kit.kt`) that holds
  the app's brand hue and primary colour and builds the kit's colours and
  strings from the app's own resources, plus all copy, the Pro features and
  prices, billing, and the code that talks to Play. The kit has no resources and
  no strings of its own: every label comes from the app.
- **`mkit ui check --lint`** lists what breaks the rules below: text that is cut
  off, colour literals outside the theme folder, Material `AlertDialog`, raw
  sheets and dialogs, the wrong back icon, an icon-font crown, em dashes in
  strings.

For a Flutter app there is no kit yet. Each section below says **Flutter: not
yet**: build to the same numbers with the app's own widgets. The rules that are
not about a component (colours in one place, Pro's mark, pickers that search,
tap areas) apply to every app, Flutter or native.

<!-- /feature:ui.kit -->
<!-- feature:ui.text.text-limit -->
## Text never cuts

Everything an app says is shown in full, at any text size, in any language. The
layout bends to the words; the words never bend to the layout.

- No `maxLines` and no ellipsis on app copy: titles, subtitles, buttons,
  headings, bar titles, sheet titles, links. Boxes grow. Long words break with a
  hyphen.
- The only text allowed to cut is the user's own data, such as a file or contact
  name, and it is marked as data in the code.
- A translation is never shortened to fit. Before merging, look at the screen at
  font scale 2.0 in the longest language the app ships (German or Russian).
- An icon in a label or a note is inline, as the first character of the text. The
  second line starts under the icon, not indented.

Compose: `mkit.ui.InlineIconText` (the icon inline in a label), `mkit.ui.InlineNote`
(notes and warnings; on a wash in a card: `mkit.ui.KitInlineWarn`), `TextStyle.kitText()` (the text defaults every kit text
shares: no font padding, centred line height).
Flutter: not yet.

<!-- /feature:ui.text.text-limit -->
<!-- gen:ui-standard:start text -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.text.text-limit -->
### Text never cuts

| Item | Value |
|---|---|
| App copy | no maxLines, no TextOverflow.Ellipsis: titles, subtitles, buttons, headings, bar titles, sheet titles, links |
| Containers | every height is wrap-content with a minimum (row 64, button 48 or 52, bar 48) |
| Buttons | label wraps as many lines as it needs, icon inline before the first word |
| Icon in a label | 1.15 x the label font size, centred on the cap height of line 1, 0.35 x font size after it; scales with the text |
| Icon in a message line | notes, warnings, Nothing to restore, Checking, price not loaded, owned chip: inline before the first word, same 1.15 x / cap / 0.35 rule; line 2 starts under the icon, no hanging indent; Compose: InlineTextContent |
| Feature line icon | 22 at 1x, scales with the text, centred on the first line |
| Two buttons side by side | if either label needs 2 lines, stack full width, main on top |
| Long words | words wrap whole, no hyphenation (Hyphens.None), never cut with an ellipsis |
| Allowed to cut | user data only, such as a file or contact name: 1 or 2 lines, marked as data |
| Before merging | test at fontScale 2.0 in the longest language (RU or DE) |
| Translations | never shortened to fit; the layout holds the real text |
<!-- /feature:ui.text.text-limit -->

<!-- gen:ui-standard:end text -->

<!-- feature:ui.rows -->
## Row

A row is one tappable line in a list: an icon tile, a title, an optional
subtitle, and something at the end. Rows sit on the page in a group with a
small gap and no dividers.

- The icon tile is the same size on every row, at every text size.
<!-- /feature:ui.rows -->
<!-- feature:ui.rows.control-drop -->
- At big text the row bends in two ways. When the text beside a switch, value or
  action pill would get too narrow, every such control on the screen moves under
  its text, together, so the screen stays consistent. When a row's text runs to
  three lines or more, the tile and the end item line up with the first line of
  the title.
- A status chip, a value or a pill that would add a line drops under the
  subtitle, at the text edge.
<!-- /feature:ui.rows.control-drop -->
<!-- feature:ui.rows -->
- A row that cannot be used is shown at 45% and has no ripple.

<!-- /feature:ui.rows -->
<!-- feature:ui.rows.control-drop -->
Compose: `mkit.ui.KitRow` with `RowTrailing` (None, Chevron, Switch, Value,
Status, Pill, ProTag), `pro = true` for the crown after the title, `titleTag`
for a text tag such as "New", `mkit.ui.RowGroup`, `mkit.ui.IconTile`,
`mkit.ui.StatusChip`, `mkit.ui.UnderControlScope` (the screen-wide "controls
under the text" decision).
<!-- /feature:ui.rows.control-drop -->
<!-- feature:ui.rows -->
Flutter: not yet.

<!-- /feature:ui.rows -->
<!-- gen:ui-standard:start row -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.rows -->
### Row

| Item | Value |
|---|---|
| Min height | 64 |
| Padding | 14 all sides at Roomy and Snug, 12 at Tight (Kit.space.cardPad) |
| Corner | 16 |
| Edge | 1 |
| Gap between rows | 8 |
| Dividers | none |
<!-- /feature:ui.rows -->

<!-- feature:ui.rows -->
### Inside

| Item | Value |
|---|---|
| Icon tile | 36 at 1x: title line + subtitle line; corner 11/36, glyph 19/36 of the tile |
| Same size | the same on every row of a screen, also title-only rows. It grows with the text: 36 x the text growth, capped at 1.5x (54), Kit.space.rowTile. 1x is always 36 |
| Tile fill | accent wash |
| Glyph | 19/36 of the tile, primary |
| Warn tile | warn tone |
| Tile to text | Roomy 14 at 1x, grows with the text, capped at 16; Snug 12; Tight 10 (Kit.space.tileGap) |
| Text to end | Roomy 12, Snug 10, Tight 8 (Kit.space.endGap) |
| Title | 15 / 600, wraps in full |
| Text on the tile | text block trimmed to cap height and baseline, centred on the tile within 1 |
| Too long | title and subtitle wrap in full and the row grows; a long word that does not fit moves whole to the next line, no hyphenation (Hyphens.None), never an ellipsis |
| User data | a file or contact name may cut to 1 or 2 lines; mark it as data |
| Tile and trailing | centred in the row |
<!-- feature:ui.rows.control-drop -->
| Chip or value | stays beside the text, at any text size, unless that would push the title or subtitle onto an extra line, or leave fewer than 10 title characters; then it drops under the subtitle, at the text start. The row decides alone, never with the screen; the tile stays at the start |
<!-- /feature:ui.rows.control-drop -->
<!-- feature:ui.rows.control-drop -->
| Action pill | stays beside the text at the end side; the big-text rule moves it, under the text at the text start, for its own row only, and so does a title that needs a second line beside it, or a text column (title and subtitle) that needs more than 3 lines beside it, at Snug and Tight |
<!-- /feature:ui.rows.control-drop -->
| Subtitle | 12.5 / 400 |
| Value | 12.5 / 500 |
<!-- /feature:ui.rows -->

<!-- feature:ui.rows.control-drop -->
### Big text

| Item | Value |
|---|---|
| When | the row's own title really cannot fit beside its switch, action pill, progress or spinner: it needs more lines there than maxLinesBeside (Roomy and Snug 2, Tight 1), or it needs a second line and fewer than 16 of its characters fit. A title that fits on one line beside the control stays beside it |
| Then | that row's control moves to its own line under the text, at the text start. Each row decides alone: another row on the screen never moves it, so a short title keeps its switch beside it and uses the room |
| Gap above | 0.6 x the subtitle font |
| Chevron | stays at the right of the title |
| Value | stays beside the title like at 1x ( Language .... Phone language > ) unless it would add a line or leave fewer than 10 title characters; then it drops under the subtitle at the text edge and the chevron stays at the right of the title |
| Status chip | drops under the subtitle, at the text edge, when it would add a line or leave fewer than 10 title characters |
| Action pill | beside the text, centred like other end items; by the rule above it moves to its own line under the text, at the text start |
| Tile | with a control under the text: aligns to the top, centred on the anchor lines (see 3 or more lines). With a dropped value or chip: the line rule below, the dropped line counted; past the tile cap (text over 1.5x) a dropped chip puts the tile on the anchor lines too |
<!-- /feature:ui.rows.control-drop -->

<!-- feature:ui.rows.line-rule -->
### 3 or more lines

| Item | Value |
|---|---|
<!-- feature:ui.rows.control-drop -->
| When | title + subtitle + a dropped value or chip line add up to 3 or more lines; a switch, pill, progress or spinner line moved under never counts |
<!-- /feature:ui.rows.control-drop -->
| Tile | stays at the start, aligns to the top, centred on the anchor lines |
| Anchor lines | a one-line title with a subtitle: the title and the first subtitle line (cap top to that line's baseline), the block a 2-line row centres on. The tile, the title and the first subtitle line sit exactly where a 2-line row puts them (at 1x: tile 14, title 13, subtitle 34, a 64 row), and the second subtitle line and any dropped line just run below (78 for a 2-line subtitle). A title that wraps, or a title alone: the first title line's cap height, so a long title keeps the tile at the top on its first line and it never floats mid-card |
| Bigger text | the anchor lines may be taller than the tile: the tile centres on them and their cap top sits at the card padding, as in a 2-line row with bigger text |
| Tight padding | 12 with the 1x tile leaves tile + padding under the 64 minimum: a 2-line row centres in the 64, so the anchor lines do too (tile 14, like the rows beside it), and only the lines below add height |
| Switch or chevron | follows the tile's middle |
| 1 or 2 lines | the tile, the title + subtitle block (cap top to last baseline) and the end item centre on each other, also when the block is taller than the tile (bigger text): the row is as tall as the block. A dropped value or chip is one more line, and the block then runs to the bottom of that line (Language with Phone language under it: 2 lines, centred). The same rule as the Tile row |
| End item beside the text | same anchor as the tile |
| Chip past the tile cap | a dropped status chip with text over 1.5x: the tile has stopped growing (54) while the chip keeps growing, so centred it would float in the gap between the title and the chip. The tile aligns to the top on the anchor lines, as with 3 or more lines |
<!-- feature:ui.rows.control-drop -->
| A control moved under | a switch, pill, progress or spinner on its own line under the text: the tile aligns to the top on the anchor lines, at any line count, so it never sits over the control; the control stays 0.6 x the subtitle font under the last line |
<!-- /feature:ui.rows.control-drop -->
| Inline tag | a New tag on the title line never moves the anchor; the cap height of the title text counts |
| Same rule, bigger tile | the Pro banner header and the About maker row use exactly this rule with their 48 tile and chevron (the banner tile grows to the row tile past 48, 54 at 1.5x and over): 1 or 2 lines centre on the block even when it is taller than the tile, 3+ lines centre on the anchor lines (a one-line title + the first line under it, else the first title line). The band under the banner never counts. Sheet picker rows have no tile: at 3+ lines the check centres on the first title line |
<!-- feature:ui.rows.control-drop -->
| Value or chip | drops under the subtitle if it adds a line or leaves fewer than 10 title characters; gap 0.6 x the subtitle font (8 at 1x) |
<!-- /feature:ui.rows.control-drop -->
| Chip padding | 4 vertical, 10 horizontal at 1x, scales with the text |
| Never | an inline icon in the title; every row keeps its tile at the start |
<!-- /feature:ui.rows.line-rule -->

<!-- feature:ui.rows.line-rule -->
### 3 or more lines: build

| Item | Value |
|---|---|
<!-- feature:ui.rows.control-drop -->
| Measure | SubcomposeLayout or a custom Layout: 1. row with the end item, 2. drop the end item if it adds a line, 3. count the lines |
<!-- /feature:ui.rows.control-drop -->
| Alignment | 3+ lines: Alignment.Top for tile and end item, offset so their centre is the middle of the anchor lines: a one-line title with a subtitle, from the title cap top to the first subtitle baseline; else the first line cap height (topAnchorBottom in RowLayout.kt, shared by rows, KitTileRow, the Pro banner and the maker row) |
| Tile size | Kit.space.rowTile: 36.dp at 1x, x the text growth up to 1.5x (54.dp), in dp not sp; corner 11/36, glyph 19/36 of the tile |
<!-- feature:ui.rows.control-drop -->
| Big text | each control row measures its own beside layout: title lines > maxLinesBeside, or a second line with fewer than 16 title characters fitting, moves that row's control under. No screen-wide state |
<!-- /feature:ui.rows.control-drop -->
<!-- feature:ui.rows.control-drop -->
| Under | Column: text, then Spacer(0.6 x subtitle size), then the control at the text start |
<!-- /feature:ui.rows.control-drop -->
| Title centring | LineHeightStyle(alignment = Center, trim = Both), includeFontPadding = false |
<!-- /feature:ui.rows.line-rule -->

<!-- feature:ui.tile-row -->
### Tile row, KitTileRow

| Item | Value |
|---|---|
| What | a card header: a large lead, the title, an extra block (chips, a status line) and an end item (plus, switch) |
| Lead | a square of Kit.space.leadLarge (Roomy 54, Snug 48, Tight 40), so the icon shrinks with the room |
| Title width | row width less padding, lead, tile gap, and the end item with its end gap |
| Extra width | first the same as the title (beside the end item); if its one-line width does not fit there, from the text start to the row end, so it runs under the end item. extraUnderEnd = false (and asRow) keeps it beside the end item, wrapping there |
| Anchor, one for both | the lead and the end item centre on the same line, by the line rule. Lines = the title lines + 1 for an extra that is one row beside the end item (2 if taller). 1 or 2 lines with the extra beside the end item: both centre on the title + extra block, even when it is a little taller than the lead. 3 or more lines: the lead sits at the top and centres on the anchor lines, a one-line title + the extra's first row (where a 2-line tile row puts them, the rest runs below) or the first title line when the title wraps; the end item centres on the same anchor. An extra that runs under the end item: always the first title line, so the end item never sits over the extra |
| End item touch box | 48, may reach into the card padding |
| No lead | lead = null: the end item takes the anchor. 1 or 2 lines: it centres on the block (cap top to the bottom); 3 or more: on the anchor lines. If it reaches above the title, the title moves down. For an art at the title's end, such as a status hub |
| gap | one value for both gaps (lead to text, text to end item); unset keeps Kit.space tileGap and endGap |
<!-- feature:ui.rows.control-drop -->
| Control under, controlTitle | the end item is a control (a switch). It moves under the text, at the text start, when this title beside it needs more than Kit.room.maxLinesBeside lines or is cramped (fewer than 16 of its characters fit and it is longer). Read from intrinsics, so it cannot flip. The text then runs to the row end, the lead centres on the anchor lines, and the control sits 0.6 x the subtitle font (the title font with no extra) under the last baseline, placed by its visible part (Modifier.visualVertical, for example a switch's 32 track) |
<!-- /feature:ui.rows.control-drop -->
| asRow | the pixels of a centred Row, for app headers that were one: 1 or 2 lines centre the lead, the title + extra box and the end item by their boxes; 3 or more use the rule above, and the title never starts above the content top. The extra never runs under the end item (it implies extraUnderEnd = false) |
| extraUnderEnd | true by default. False: the extra always stays beside the end item, in the narrow width, and wraps there; it never runs under it. The line count then decides as usual: name + a status that fits = 2 lines, all three centre; a status that wraps to 2 lines = 3 lines, the lead and the end item on the name + the status's first row, as in the 2-line card. For a short title and a status line beside a switch (a profile card) |
| Build | one custom Layout, each child measured once (the verdicts read intrinsics), FirstBaseline for the cap top (0.7 x font size), placeRelative for RTL, text never cut. Every option is off by default, so a caller that sets none keeps its pixels (TileRowSameTest) |
<!-- /feature:ui.tile-row -->

<!-- feature:ui.trailing -->
### Trailing

| Item | Value |
|---|---|
| Chevron | 20, onSurfaceVariant |
| Switch | 52 x 32 |
| Status chip | 26 at least, padding 4 / 10, scales with the text |
| Pro tag | crown 20, box 28, touch 48 |
| Pro in the title | a row whose end item is taken (a switch): the crown alone, 20 at 1x, centred on the title line, inline after the title, grows and wraps with it; silent, the row reads "title, Pro"; never a PRO text tag |
| Small pill | 32 high, touch 48 |
<!-- /feature:ui.trailing -->

<!-- feature:ui.rows -->
### States

| Item | Value |
|---|---|
| Disabled | 45%, no ripple |
| Ripple | row shape |
<!-- /feature:ui.rows -->

<!-- feature:ui.icons -->
### Icon line

| Item | Value |
|---|---|
| Icon line | 18.67 on the 256 grid, about 7.3% of the icon size; 1.75 at 24, 1.46 at 20; never set per screen |
| Small tick | same rule, never under 1 |
| Filled glyphs | no line |
<!-- /feature:ui.icons -->

<!-- gen:ui-standard:end row -->

<!-- feature:ui.buttons -->
## Buttons

A button is at least 48 high, or 52 for a page's main action. Its label wraps as
many lines as it needs, and the button grows with it. Two buttons side by side
stack to full width, main one on top, as soon as either label needs two lines.

Compose: `mkit.ui.KitButton` (kinds Main, Quiet, Tonal, Danger, Outline),
`mkit.ui.Pill`, `mkit.ui.ButtonPair`.
Flutter: not yet.

<!-- /feature:ui.buttons -->
<!-- gen:ui-standard:start buttons -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.buttons -->
### Buttons

| Item | Value |
|---|---|
| Height | 48 |
| Corner | 12 |
| Label | 15 / 600 |
| Gap | 10 |
| Quiet, left | surfaceVariant |
| Main, right | primary |
| Danger | error fill |
<!-- /feature:ui.buttons -->

<!-- gen:ui-standard:end buttons -->

<!-- feature:ui.touch -->
## Tap areas and press feedback

Every custom tappable thing (a stepper's minus and plus, a pill, a chip, a round
icon button, a close X, a tile) follows the same rules. A screen never
hand-rolls a tap on a custom shape: it uses the one shared tappable component.

- **The touch area is at least 48 by 48 dp**, even when what you see is smaller
  (a 28dp circle). The extra room is invisible space around the visible shape,
  never a bigger visible shape.
- **Touch areas never overlap.** Two buttons side by side split the space
  between them; a tap always lands on the one nearest the finger.
- **The press highlight is the visible shape.** Same size, same corners: a round
  button gets a round ripple, a pill a pill-shaped one, a rounded tile one with
  its corners. Never a square on something round, never a ripple bigger than the
  thing or spilling past its card.
- **Disabled means no tap and no ripple**, and the muted look of the app.
- **It says what it is:** a button role and a label (Less, More, Close) for
  screen readers.
- **Check it on a device:** hold a press on each new tappable thing and look at
  the highlight, and tap near its edges and between neighbours.

Compose: `mkit.ui.tap` (the modifier) and `mkit.ui.TapBox` (the 48dp box with
the ripple on the visible shape).
Flutter: not yet. Put the ink on a `Material` (or `Ink`) with the shape, give the
`InkWell` the same `borderRadius` or `customBorder`, and get a small visual's
48dp hit area from padding around it.

<!-- /feature:ui.touch -->
<!-- feature:ui.dialog.material-dialog -->
## Dialog

A dialog asks a question with a few answers. It is the kit's own frame, never
the platform's `AlertDialog`, and its buttons stack when a label is too wide.
A choice from a list is a bottom sheet, not a dialog.

Compose: `mkit.ui.KitDialog` with `DialogButtons`.
Flutter: not yet.

<!-- /feature:ui.dialog.material-dialog -->
<!-- gen:ui-standard:start dialog -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.dialog -->
### Frame

| Item | Value |
|---|---|
| Corner | 24 |
| Edge | 1, outlineVariant |
| Padding | 24 |
| Max width | 560 |
| Side inset | 22 |
| Scrim tap | closes |
<!-- /feature:ui.dialog -->

<!-- feature:ui.dialog -->
### Text

| Item | Value |
|---|---|
| Title | 18 / 700 |
| Body | 14, line 19 |
| Title to body | 8 |
| Body to buttons | 22 |
<!-- /feature:ui.dialog -->

<!-- feature:ui.dialog -->
### Layout

| Item | Value |
|---|---|
| Label too wide | stack, main on top |
| 3 answers | main on top, extra \| quiet |
<!-- /feature:ui.dialog -->

<!-- feature:ui.dialog.material-dialog -->
### Never

| Item | Value |
|---|---|
| Material AlertDialog | **no** |
| Own dialog frames | **no** |
<!-- /feature:ui.dialog.material-dialog -->

<!-- gen:ui-standard:end dialog -->

<!-- feature:ui.heading -->
## Section heading and spacing

Rows are grouped under short section headings, in capitals, in the app's accent
ink. Groups are made by space, not by boxes: a heading sits close to what it
names and far from what it does not. Every list page starts with the shared page
bar: the back arrow is `arrow_back_ios_new`, the title wraps in full, and the
bar takes the page colour with no line and no shadow. Content that scrolls under
it tints the bar slightly.

Compose: `mkit.ui.KitScreen` (a list page: bar, scrolling content, gutters),
`mkit.ui.PageBar`, `mkit.ui.SectionHeading`, `mkit.ui.VersionLine`.
Flutter: not yet.

<!-- /feature:ui.heading -->
<!-- gen:ui-standard:start heading -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.heading -->
### Heading

| Item | Value |
|---|---|
| Type | 12 / 700 |
| Case | capitals |
| Tracking | 0.6sp |
| Colour | primaryInk |
| Above | 24 |
| First, under the banner | 24 |
| Below | 8 |
| Side inset | 4 |
<!-- /feature:ui.heading -->

<!-- feature:ui.heading -->
### Version line

| Item | Value |
|---|---|
| Text | v1.2.3, 12.5 |
| Above | 24 |
| Below | 8 |
<!-- /feature:ui.heading -->

<!-- gen:ui-standard:end heading -->

<!-- gen:ui-standard:start spacing -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.page-bar -->
### Page bar and the gap under it

| Item | Value |
|---|---|
| Bar | 48 at least, grows with a big title; same colour as the page, no line |
| Bar title | wraps in full, the bar grows; never cut |
| Landscape | the title, the buttons and the page under them stay clear of a side navigation bar and a camera cutout (KitBarInsets, KitSideInsets); the bar's colour still fills the width |
| Items in the bar | 48 touch boxes, the update icon and a quiet pill (32 face) fit the 48 row; only the title or a bigger font grows the bar |
| Search in the bar | takes the title's place in the same row: back arrow, the typed words on the title's 24 line, a clear X; same ground and scroll tint, no line, no box; opening or closing it never changes the height |
| Content scrolled under it | tinted: page mixed with 6% primary light, 8% dark; no shadow, no line |
| Warm apps in dark | Warm hues: neutral 1D1D1D (page L plus 0.055, no chroma); light keeps the 6% mix |
| Title text in the bar | ends 12 above the bar bottom |
| Measure gaps from | the title text, not the bar edge |
| belowBar | 8, every list page: 20 seen from the title |
| heroTop | 4, About only: 16 seen from the title to the mark |
| A heading first | its 24 above drops, belowBar stands |
<!-- /feature:ui.page-bar -->

<!-- gen:ui-standard:end spacing -->

<!-- feature:ui.settings -->
### Settings

<!-- /feature:ui.settings -->
<!-- feature:ui.settings.groups -->
- **Groups under section headers.** Rows that belong together form a group;
  groups sit under short section headers.
<!-- /feature:ui.settings.groups -->
<!-- feature:ui.settings.pro-first -->
- **The Pro row** comes first, on its own, as the gold banner (see Pro below).
<!-- /feature:ui.settings.pro-first -->
<!-- feature:ui.settings.feedback -->
- **The rating, share and feedback rows** are those of `mkit guide review`; the
  update row and the version line at the very foot are those of `mkit guide update`.
<!-- /feature:ui.settings.feedback -->
<!-- feature:ui.settings.appearance -->
- **An app with colour themes** puts the light/dark choice and the colour choice
  together, one after the other in the same place. A locked colour can be tried
  on before buying; leaving Settings ends the try-on.

<!-- /feature:ui.settings.appearance -->
<!-- feature:ui.icons -->
### Icons in cards and rows

- **An icon at a card's edge sits evenly.** The gap from the card's start edge to
  the icon (an icon tile, an app icon) is the same as the gap above it, and
  below it when the card is one row.
- **An app's icon is shown the way the phone shows it**: the launcher icon as the
  system draws it, at full size, in the phone's own icon shape. No extra circle
  clip, ring or tile behind it. The placeholder while it loads is the same size
  and shape, without a letter.
- **One line weight for every icon.** An outline icon's line is 18.67 on the 256 grid, about 7.3% of the icon's size, at every size: 1.75 at 24, 1.46 at 20, 1.39 at 19. The line scales with the icon and is never set by hand per screen. A check mark in a small disc (a chosen tick, a picker check) follows the same rule but never draws thinner than 1. Filled glyphs (the crown, a filled star, the Pro seal) have no line. Progress rings are not icons and keep their own stroke (the update ring is 2.5).

<!-- /feature:ui.icons -->
<!-- feature:ui.theme -->
## Room: text size and width

Big text and a narrow phone take the same thing from a screen: room. The kit
measures it once, as the window width divided by how much the body text grew
(the real font scale), and sorts it into three tiers: Roomy, Snug and Tight.
At 1x text the room is the window width, so a 360 or 411 phone is Roomy and
nothing moves. At 1.3x a phone is Snug, at 2x it is Tight.

- **Spacing follows the tier.** Page gutters, card padding, the tile to text
  gap and the space around headings come from `Kit.space`, not from numbers in a
  screen. The row tile is 36 at 1x on every tier and grows with the text up to
  54 (`Kit.space.rowTile`).
- **Controls follow the tier too.** A note's action and a Pill row's pill sit
  beside their words when the words fit on two lines (one on Tight), and a Pill
  row's pill when the text beside it is at most three lines (title one line at
  Snug and Tight). Otherwise they go under, at the end side.
- **The floating button gives way.** Only Roomy floats it, as a pill. At Snug and
  Tight, and in a short window, the add action moves into the page bar. A list
  keeps its bottom clear with `listBottom()`.
- **A grid counts columns by room**, not by device: big text gives one column.
- **A screen never reads the width or the font scale for layout.** It asks
  `Kit.room` and `Kit.space`.

Compose: `mkit.ui.Kit.room`, `mkit.ui.Kit.space`, `mkit.ui.NoticeBar`,
`mkit.ui.KitInlineWarn` (a warning line inside a card), `Modifier.touchReach`,
`mkit.ui.KitBesideOrUnder`, `mkit.ui.KitGrid`, `mkit.ui.KitFab` with
`mkit.ui.rememberKitFabState`, `kitFabScroll` and `listBottom()`.
Flutter: not yet.

<!-- /feature:ui.theme -->
<!-- gen:ui-standard:start room -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.theme -->
### Tiers

| Item | Value |
|---|---|
| Room | the window width in dp divided by g, how much 15sp grew in dp (15sp in dp / 15, so the real font scale) |
| Roomy | room 340 or more |
| Snug | room 260 to 339 |
| Tight | room under 260 |
| At 1x | g is 1, so room is the width: 360 and 411 are Roomy and nothing moves |
| Small phone, 360 wide | 1x Roomy, 1.3x Snug (277), 2x Tight |
| Normal phone, 411 wide | 1x Roomy, 1.3x Snug (316), 2x Tight |
| Short window | a window lower than 480 (a landscape phone); the floating button moves into the bar |
| Floating button | floats only on a Roomy screen at least 380 dp wide; anything else puts the add action in the page bar |
| Where it is read | Kit.room and Kit.space, set once by KitTheme from the window and the font scale |
| A screen reading the width or font scale itself | **no** |
<!-- /feature:ui.theme -->

<!-- feature:ui.theme -->
### Kit.space, Roomy / Snug / Tight

| Item | Value |
|---|---|
| page | 16 / 16 / 12, left and right gutter of a page |
| belowBar | 8 / 8 / 8, under the page bar |
| cardPad | 14 / 14 / 12, inside a row or card |
| tileGap | 14 at 1x and up to 16 as the text grows / 12 / 10, tile to text |
| endGap | 12 / 10 / 8, text to the end items |
| cardGap | 8 / 8 / 8, between the rows of a group |
| sectionTop | 24 / 20 / 16, above a section heading that is not the first |
| leadLarge | 54 / 48 / 40, a large leading art beside text |
| fabMargin | 16 / 16 / 16, the floating button from the screen edge |
| fabClear | 16 / 16 / 16, the clear space a list keeps by the floating button |
| Row tile | 36 at 1x on every tier, grows with the text up to 54 (rowTile) |
<!-- /feature:ui.theme -->

<!-- feature:ui.theme -->
### Kit.room flags

| Item | Value |
|---|---|
| maxLinesBeside | Roomy 2, Snug 2, Tight 1: the lines a note may take beside its action before the action goes under |
| Pill row | Roomy: the pill stays beside the text at any line count; Snug and Tight: under the text as soon as the title needs a second line beside it, or the title and subtitle together need more than 3 lines beside it |
| artBeside | true at Roomy and Snug, false at Tight: art that sits beside text goes above it |
| Display titles | at Tight the page bar title, the sheet full title and the About name are capped at 1.5 x their 1x size; 1x and 1.3x are unchanged |
| Text cut to fit a tier | **no** |
<!-- /feature:ui.theme -->

<!-- feature:ui.fab -->
### Floating button, KitFab

| Item | Value |
|---|---|
| Roomy and 380 dp wide or more | extended pill with its word, at 56 high at least; hides while the list scrolls down, shows again scrolling up |
| Under 380 dp wide, Snug, Tight, or a short window | no floating button: the page draws its own add action in the page bar (state.inBar). On a 360 phone at 1x the pill covered a card corner at rest |
| Its own add card on screen | when the list has an end item that is the add action, the button hides while that item is visible |
| Position | page gutter from the end, fabMargin above the navigation bar |
| Icon only | the 56 round look exists in KitFab (named for a screen reader with the pill words) but the kit rule no longer picks it |
| List bottom | listBottom(): the system inset and fabClear, plus the pill height and fabMargin when a pill can sit over the last row |
| Pro lock | optional: the gold crown sits inside the button, last. A 32 disc in 2B1D05 with an 18 crown, 10 after the word, 12 at the end; in the 56 round look the disc takes the glyph's place. Nothing hangs off a corner |
<!-- /feature:ui.fab -->

<!-- feature:ui.notice -->
### Notice bar, NoticeBar

| Item | Value |
|---|---|
| Card | card ground, 1 edge, corner 14, at least 56 high, full width, no shadow |
| Start bar | 4 wide, full height on the start side (mirrored in RTL), follows the rounded corners; Info primaryInk, Warn warn, Error error |
| Title | 15 / 600 in the level colour, never cut; the level icon is its first character, 1.15 em, same colour |
| Body | optional, 12.5 in sub, 2 under the title |
| Space | 16 from the start edge (bar 4 plus 12), 12 above and below the text; 12 at the end, 0 when there is an X |
<!-- feature:ui.notice.action-placement -->
| Action | outlined button: 36 visible, 48 touch, sides 14, corner 12, 1.5 line in outline on the card ground, 13.5 / 600 ink label, ripple on its shape, 8 from the text |
<!-- /feature:ui.notice.action-placement -->
| Close X | after the action: 44 x 48 touch, 32 round ripple, 18 glyph in sub |
| Whole card | optional tap, ripple clipped to the card shape |
<!-- feature:ui.notice.action-placement -->
| Big text | the action moves under the text, 10 below it at the text start, when the title needs more than maxLinesBeside lines beside the controls or fewer than 16 characters fit there; the X stays top end on the first title line. maxLinesBeside is Kit.room's by default; a notice may set its own (NoticeBar(maxLinesBeside = 1)): the action then stays beside only while the title fits on that many lines, else it goes under the same way |
<!-- /feature:ui.notice.action-placement -->
| Stack | 8 between two notices, 12 after the last (NoticeGapStack, NoticeGapAfter) |
<!-- /feature:ui.notice -->

<!-- feature:ui.inline-warn -->
### In-card warning, KitInlineWarn

| Item | Value |
|---|---|
| Wash | warnWash (Error: the error colour at 14%; Info: the accent wash), corner 12, at least 32 high (Info 36), fills the content width and stays inside the content edge, no bleed |
| Inside | 12 start and end, 8 top and bottom at 1x; both grow with the text by one factor, up to 1.5x: 18 and 12 at 2x |
| Text | InlineNote: 12.5 / 600, line 17, ink; the tone icon is its first character (Info: in primaryInk), 1.15 em, 0.35 em gap, no hanging indent; never cut |
| Whole line tap (onClick) | chevron 20 in the tone colour (Info: primaryInk), 8 after the text, mirrored in RTL; centred on the text for 1 or 2 lines, on the first line from 3 |
| Opens in place (expanded) | the chevron points down and turns to point up while it is open; screen readers say expanded or collapsed |
| Its touch | at least 48 high, reaching above and below the wash (touchReach); ripple is the wash shape; role Button, the text is the label |
| Action under (action) | a kit Pill 8 under the text at the text start, 32 visible, its 48 touch box reaching into the gap and the bottom padding; the line itself is not tappable |
| Room around it | at least 8 visible above and below; 16 when the neighbour also has a touch box that reaches out |
| Reaching touch box, touchReach | a control reports only what you see (a switch 32, a pill 32) and its 48 box reaches into the space around it |
<!-- /feature:ui.inline-warn -->

<!-- feature:ui.grid -->
### Grid, KitGrid

| Item | Value |
|---|---|
| Columns | floor((width / g + gap) / (minCell + gap)), at least 1 and at most maxColumns (2 unless the call says more) |
| minCell | 120 in room dp, so big text gives fewer columns |
| gap | 8 |
| Cells of a row | all as tall as the tallest cell of that row |
| Last row | keeps the cell width, a lone cell does not stretch |
| RTL | the first cell is at the start side, mirrored |
<!-- /feature:ui.grid -->

<!-- gen:ui-standard:end room -->

<!-- feature:ui.kit -->
## Motion

Everything in the kit that moves takes its timing and curve from one set of
tokens, `KitMotion`, so an app's own screens and the kit move the same way. The
app passes its own set to `KitTheme(motion = ...)` and reads it as `Kit.motion`;
with none it gets the defaults below.

| Token | Default and use |
|---|---|
| `pageMs` | 300: a page or a step sliding across (`pageSpec`) |
| `swapMs` | 200: a small swap, and every colour or alpha change (`valueSpec`, on `emphasized`) |
| `fadeInMs`, `fadeOutMs` | 180 and 100, linear (`fadeInSpec`, `fadeOutSpec`) |
| `swapInDelayMs` | 60: the new content of a swap waits this long |
| `emphasized`, `decelerate`, `accelerate` | the Material 3 emphasized curves |
| `sizeSpec` | a spring with no bounce, medium-low stiffness: every size and position change |
| `appear`, `disappear` | fade plus height, for something that comes and goes in a column |
| `swap()`, `cover()` | text that changes in place; a whole card or row that changes state |

The rules every kit part keeps:

- The first frame never moves. What a part shows when it is first composed is
  there at once; only later changes animate.
- Nothing changes at rest. Once a change has run, sizes, paddings and colours
  are exactly what they were before the kit had motion.
- Colour and alpha never overshoot (a tween); size and position use the spring,
  so a new target half way picks up smoothly. No scale, no bounce.
- Every animation is a Compose tween or spring, so the phone's animator duration
  scale applies: with animations off they all end at once. The one exception is
  the download ring while it spins: it is a sign that work goes on, so it keeps
  turning.
- `KitMotionGate(ready)` keeps everything inside still until one frame after
  the page's first data is in, so a page fills in at once.

What moves:

| Part | Motion |
|---|---|
| `KitRow` | title, subtitle, value and tile crossfade when they change; the height follows on the spring; a line that appears in a row on screen fades in |
| `RowGroup` | a row that comes or goes takes its gap with it (the gap before a row is never more than that row's height); `RowGroup(items, keyOf) { }` opens new rows and closes removed ones in place |
| `KitButton` | colours move on an enabled change; the label, the spinner and an inline icon swap; the height follows |
| `StatusChip` | the fill moves to the new tone; text and icon crossfade and the size follows |
| `ThemeCard` | the ring and the tick fade from the old choice to the new one; the swatch ring too |
| `NoticeBar`, `KitInlineWarn` | the level colour moves; the text and icon crossfade and the height follows |
| `UpdateRow`, `UpdateIcon` | the row opens and closes with the update and a new step covers the old one; the icon's steps crossfade |
| `KitFab` | slide on the spring, fades on the fade tokens, the pill to circle change on the spring |
| `PageBar` | the lift colour on `valueSpec` |
| Update ring | the fill on the spring; the spinning ring turns on the frame clock, also with animations off |
| Row download | the ring and the percent swap in place with a short fade; a new percent only changes the digits |
| `KitSheet` | slides up on `pageMs` with `decelerate`, away on `swapMs` with `accelerate`, grows to a page on the spring; the finger's pull keeps its own physics |

For an app's own screens the kit has the same helpers it uses: `KitReveal`
(come and go), `KitSwap` (text in place), `KitCoverSwap` (a card that changes
state), `kitMotionColor` and `kitMotionAlpha`. All of them are instant inside a
closed gate.
<!-- /feature:ui.kit -->

<!-- feature:ui.colours.raw-colour -->
## Colours

### Colours from one place

Every colour an app draws is defined in its theme folder and nowhere else.

| Kind | Where |
|---|---|
| Follows the theme and palette | the palette file: one complete set per palette, light and dark |
| Never changes with the theme | `fixed_colors.dart` (or the native app's equivalent) |
| The framework's own (Material `ColorScheme`, Compose `ColorScheme`) | mapped from the palette set by the theme builder |

Widgets read colours through the app's token accessor (a context extension in
Flutter, a `CompositionLocal` in Compose) and the framework's widgets get them
through the colour scheme the builder maps them into. A widget never writes a
colour literal: in Flutter no `Color(0x...)`, `Color.fromRGBO`, `Color.fromARGB`
or `Colors.<name>` (only `Colors.transparent`); in Compose no `Color(0x...)`.

**The rule is a test, not a convention.** Each Flutter app carries one that walks
its source, skips the theme folder, generated files and comment lines, and fails
on any colour literal, naming the file and line. Write it once and copy it to
each app, changing only the folder name. For Compose apps, `mkit ui check --lint`
finds `Color(0x` outside the theme folder.

**One complete set per palette.** Every palette, in light and in dark, is one
full colour set: the ground, the inks from strongest to faintest, the card, the
lines, the primary fill and the ink on it, the icon tile and its glyph, the
accent and its soft wash, danger, the warning colour, and whatever else the app
draws with. The theme builder and the token class only map that set; neither
writes a colour of its own. An app with one palette has one set per brightness,
and the same rule.

**Two inks for the primary colour.** A primary colour dark enough to carry white
text as a button is often too dark to read as text on a dark ground. So a set
carries an ink for the primary colour used as text or an icon (a price, a check,
a cursor, a focused field, a text button), and one for the glyph on an icon tile,
separate from the fill. Fills (buttons, switches, a selected dot) keep the
primary. Where the two are the same colour, the set simply says so twice.

**What goes in the fixed colours, and nothing else:** the brand (a mascot, the
intro slides), Pro's gold, other companies' marks in their own colours, shadows
and scrims, and colours fixed by what they sit on (white on a red swipe, ink on a
photo). A colour that ought to change with the palette is in the palette set,
even if today it happens to be the same in every palette.

<!-- /feature:ui.colours.raw-colour -->
<!-- feature:ui.colours -->
### The page colour rule

The page, the card and the lines are not picked by hand. They come from one rule:
the hue of the app's primary colour, in OKLCH, with a small fixed chroma and
fixed lightness steps. Each app gives its hue; the rule gives every surface. The
table has the numbers. A built value must match the table within
1 of 255 per channel.

Compose: `mkit.ui.KitSurfaces.of(hue, dark, primary)` computes the surfaces;
`mkit.ui.KitColors` is the full set an app passes to `mkit.ui.KitTheme`;
`mkit.ui.ProGold` is the fixed gold.
Flutter: not yet.

<!-- /feature:ui.colours -->
<!-- gen:ui-standard:start colours -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.colours -->
### Page colours, one rule

| Item | Value |
|---|---|
| Colour space | OKLCH; the tint takes the hue of the app's primary |
| Hue | the app's own primary hue, kept in its bridge file |
| Tint, light | chroma 0.007; warm hues (red to yellow) half, 0.0035 |
| Tint, dark | chroma 0.013; warm hues half, 0.0065 |
| Light page | L 0.972 |
| Light card | white |
| Light edge | page L minus 0.062, tint x 1.5 |
| Dark page | L 0.178 |
| Dark card | page L plus 0.045 |
| Dark edge | card L plus 0.075 |
| Bar | the page colour, no line, no shadow |
| Bar, scrolled | page mixed with 6% primary (light), 8% (dark); no line, no shadow |
| Bar, scrolled, warm dark | Warm hues: neutral 1D1D1D, page L plus 0.055, no chroma |
| Dialog, sheet | the card; a dark dialog that sits a step above the card keeps that step, same tint |
| Sub text | L 0.495 light, 0.770 dark; chroma 0.020 / 0.016, warm half |
| Ink | each app keeps its own |
<!-- /feature:ui.colours -->

<!-- feature:ui.colours -->
### Off switch

| Item | Value |
|---|---|
| Track | surface variant fill, 2 outline edge |
| Thumb | 16, outline |
| Outline | 3:1 or more against the card |
| Light outline, when 3:1 needs it | 6B788A |
<!-- /feature:ui.colours -->

<!-- gen:ui-standard:end colours -->

<!-- feature:ui.sheet -->
## Bottom sheet

A choice from a list (a language, a currency, a list to move to) is a bottom
sheet. A question with a few answers is a dialog.

- **One frame** for every sheet in the app: its handle, its title, its body. One
  component, not one per sheet.
- **A long list has search.** Any picker with more than about a dozen choices
  opens with a search field and stays clear of the keyboard. Matching: a language
  by its own name, its English name or a code prefix; a currency by code, sign,
  name or country. Nothing found is one plain line saying so, not an empty sheet.
- **The chosen row is marked one way in every picker** of the app, in its own
  colours. Two pickers that mark it two ways is the bug.
- Tapping a row applies it and closes the sheet; there is no Done button.
- **Text fields follow the typed text.** Every kit text input (the search field
  and any other) sets `textDirection = TextDirection.Content` and keeps
  `TextAlign.Start`, so Arabic or Hebrew typed in an English app runs right to
  left, and English typed in an Arabic app runs left to right, each from its own
  start.

Compose: `mkit.ui.KitSheet`, `mkit.ui.PickerRow`, `mkit.ui.SearchField`
(with `SheetSearch`).
Flutter: not yet.

<!-- /feature:ui.sheet -->
<!-- gen:ui-standard:start sheet -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.sheet -->
### One sheet, sized by its content

| Item | Value |
|---|---|
| Type to pick | **none: the sheet decides** |
| Content fits | stays a sheet, as tall as its content |
| Content does not fit | grows to the top inset, full screen |
| Same 10 sounds | full on 360 x 640, a sheet on 412 x 915 |
| Long list, large font, keyboard | full screen |
| Search field focused | grows to full screen |
| Top corner | 22, animates to 0 at full |
| Handle | 38 x 4, fades out at full |
| Full title bar | 64, close X 48 at start |
| Max width | 560 |
| Title | 17 / 700, 20 at full |
| Gutter | 16 |
| Over 12 choices | search field |
<!-- /feature:ui.sheet -->

<!-- feature:ui.sheet -->
### Closing, in every state

| Item | Value |
|---|---|
| Pull down at the list top | the whole sheet follows the finger |
| Release past 25% of its height | closes |
| Fast fling down | closes |
| Otherwise | springs back |
| Full screen | pull works the same; X is extra |
| Scrim tap, Back | close |
| Mouse wheel up at the list top | pulls the sheet down the same way |
<!-- /feature:ui.sheet -->

<!-- feature:ui.sheet -->
### Picker row

| Item | Value |
|---|---|
| Height | 58 |
| Corner | 13 |
| Padding | 12 |
| Chosen | wash, title 800 |
| Check | 22 disc, 16 check |
| Tap | applies and closes |
| 3+ lines | the check centres on the first title line; 1 or 2 lines it stays centred |
<!-- /feature:ui.sheet -->

<!-- feature:ui.sheet -->
### Build notes

| Item | Value |
|---|---|
| Component | ModalBottomSheet |
| Partly expanded state | skipPartiallyExpanded = true |
| Pull at the list top | nestedScroll connection hands overscroll to the sheet |
| Full screen | sheet height reaches the top inset |
| Corner | animates 22 to 0 with the height |
| Handle | alpha fades to 0 |
| Keyboard | imePadding; the sheet grows |
| Back | closes the sheet |
<!-- /feature:ui.sheet -->

<!-- gen:ui-standard:end sheet -->

<!-- feature:ui.settings.appearance -->
## Theme and language

Appearance comes first in Settings: a theme card (System, Light, Dark), then,
for an app with colour themes, a row of swatches under it. The language row sits
right under the card, shows the language's own name, and opens a searchable
sheet that starts with "Phone language".

The card starts with its title, "Theme". The chosen ring goes round the picture
only, never round the label. The tap is the picture and its label together, one
target per choice, 48 or more, and its ripple is the ring's shape. The ring is
there (see-through) when not chosen, so picking one never moves anything. Its
corners nest: picture 10, a 2 gap, then the 2 ring at 12 inside and 14 outside,
drawn unclipped so its edges stay clean on the dark picture too. The choice that
follows the phone is labelled "System", never "Same as phone".

Compose: `mkit.ui.ThemeCard` (with `ThemeMode`, `Swatch`, `ThemeLabels`),
`mkit.ui.LanguageSheet` (with `Lang`), `mkit.ui.KitTheme`.
Flutter: not yet.

<!-- /feature:ui.settings.appearance -->
<!-- gen:ui-standard:start theme -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.settings.appearance -->
### Theme card

| Item | Value |
|---|---|
| Place | first in Appearance |
| Title | Theme, above the pictures |
| Choices | System, Light, Dark |
| Picture | 80 high, corner 10 |
| Chosen ring | 2, primary, a 2 gap, corner 14 (picture 10 + gap 2 + ring 2), round the picture only, never the label |
| Tap area | the picture and its label together, one target per option, at least 48; the ripple is the ring's shape; the 10 gap between options has no touch |
| Not chosen | the same 2 ring, see-through: no size change between states |
| Labels | System, Light, Dark (never Same as phone) |
| Tick disc | 20 |
| Tap | switches at once |
<!-- /feature:ui.settings.appearance -->

<!-- feature:ui.settings.appearance -->
### Colour row, optional

| Item | Value |
|---|---|
| Under | a 1 divider |
| Swatches | 6, size 32 |
| Locked | Pro crown on the swatch |
| Locked tap | try on until you leave |
<!-- /feature:ui.settings.appearance -->

<!-- feature:ui.settings.appearance -->
### Language

| Item | Value |
|---|---|
| Row | right under the card |
| Value | its own name |
| Opens | long sheet |
| Search | Search languages |
| First | Phone language |
| Rows | own name, English below |
| Chosen | wash, 800, check disc |
| Tap | applies and closes |
| Done button | **none** |
<!-- /feature:ui.settings.appearance -->

<!-- gen:ui-standard:end theme -->

<!-- feature:ui.pro -->
## Pro

Pro is the studio's product, so its mark is the same in every app: **one crown,
drawn, in one gold.**

- **The shape** is one crown, drawn in code on a 24-unit grid, never an icon
  font's crown (`workspace_premium` and the like): three points with round tips
  over a band, solid, one colour, the jewel and the gap above the band cut through
  it (even-odd).

  ```text
  body (even-odd):  M3.6 8.2 7.7 11.7 12 5.4 16.3 11.7 20.4 8.2 18.7 16.2H5.3Z
                    M12 11.2 13.6 13 12 14.8 10.4 13Z
  tips:             circles r1.6 at (3.6, 6.9) and (20.4, 6.9), r1.7 at (12, 3.9)
  band:             rounded rect from (4.8, 18) to (19.2, 20.8), corner 1.4
  ```

  One component per app draws it: an icon widget in Flutter, a composable in
  Compose.
- **The colour** is Pro gold, `#E3A93C`: a fixed colour, the same in light and
  dark and in every palette. A mark of the product that changed with the theme
  would read as two marks.
- **The tag** beside anything the free plan lacks is the drawn crown alone in Pro
  gold: no word `PRO`, no outline, no fill. The crown is 20dp; the 28dp
  round area around it is what ripples, inside a 48dp touch box. Tapping it opens
  the Pro dialog, and the app records where it was tapped as the source. Shown
  only while Pro is not owned.
- **Crown sizes at normal text:** 20dp on rows, row buttons, sheet options and
  tiles (the tag, the crown after a row title, a crown inside a locked row's
  tile). 16dp only inside a small chip, such as an app chip on a picker. A crown
  inside running text (a note, a message line) follows the inline icon rule, not
  the tag size: 1.15 x the text, centred on line 1, line 2 under it
  (`InlineIconText`).
- **On a control** (the floating button, a small chip) the crown sits inside it, as
  the last thing in it. Nothing hangs off a corner. The floating button at a free
  limit carries an 18dp crown on a 32dp dark disc (`#2B1D05`), 10dp after the word
  with 12dp at the end; when the button is only a circle the disc takes the plus's
  place. A small chip carries its 16dp crown 5dp after the text, on the chip's own
  ground. The one crown that is still a small mark on something is a locked colour
  swatch's, 13dp on an 18dp disc: a swatch has no room inside.
- **A row whose end item is taken** (a switch, a value) carries the crown
  inline at the end of its title line instead: a 20dp crown at normal text
  size, centred on the title line, growing and wrapping with the title. It is
  not a tap of its own; the row's tap or switch opens the Pro dialog. Screen readers hear the title, then
  "Pro", and the crown itself is silent. A text tag that says `PRO` is never used.
- **Where the crown stands alone:** a locked colour theme's swatch, a locked
  action's icon, the Pro screen's header, in gold. Inside a filled button it takes
  the button's own ink instead (the floating button keeps it gold, on its dark
  disc). On a row whose other rows have icon tiles, it sits
  on the row's usual tile in the tile's glyph colour, so it lines up with the rest.
- **The Settings row** is the banner: one card in Pro's gold, the same in both
  themes and every palette. The whole card is one tap and opens Pro; nothing
  inside it is tappable on its own. Free: a head row (a crown tile, the name, one
  line, a chevron) and under it a band of Pro feature pictures, `+N` for the rest,
  and the price in a pill. Owned: the head row alone, with the owned seal on the
  crown tile: a dark rosette in Pro's ink, ringed in gold, with a gold tick
  (`ProSeal`, the one owned mark). The pictures are hidden from screen readers, so the card reads as one
  item, with its price.
- **The Pro dialog or page** is one surface. It measures the free state once and
  chooses a dialog or a full page; every state on that phone setup keeps that
  choice, so a purchase never makes it jump.

When and how an app asks free users to get Pro: `mkit guide pro`.

Compose: `mkit.ui.ProCrown`, `mkit.ui.ProTag`, `mkit.ui.OwnedChip`,
`mkit.ui.ProBanner` (with `BannerState`), `mkit.ui.ProSurface` (with `ProUi`,
`ProLabels`, `ProActions`, `ProPhase`; billing stays in the app).
Flutter: not yet.

<!-- /feature:ui.pro -->
<!-- gen:ui-standard:start pro -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.settings.pro-first -->
### Settings banner

| Item | Value |
|---|---|
| Gold | F0C266, E3A93C, D4932A |
| Corner | 16 |
| Padding | 14; start and end are the rows' card padding (Kit.space.cardPad, 12 at Tight) |
| Crown tile | 48, corner 14, crown 28, 2B1D05; with bigger text it is the row tile when that is bigger (54 at 1.5x and over, never smaller than the rows under it), corner and crown scale with it (14/48, 28/48) |
| Text start | the rows' text start (card padding + row tile + tile gap), so the title lines up with the Settings rows under it; only when the 48 tile would leave less than 10 before it (1x up to about 1.15x) the text keeps its 1x place, 14 after the tile (76, the rows are at 64) |
| Title / line | 17 / 700, 13 |
| Price band | 44 at 1x, grows with the text, only when not owned; cream at 42% on the gold, padding 8 |
| Header anchor | the row rule with the 48 tile. 1 or 2 lines: the tile, the text block (cap top to last baseline) and the chevron centre on each other, also when the block is taller than the 48 tile (bigger text): the header is as tall as the block. 3+ lines: the tile and the chevron centre on the anchor lines, a one-line title + the first line under it (where a 2-line header puts them, the rest runs below), else the first title line. The band never counts |
| Feature icons | Ink glyph in a circle of Ink at 12%: glyph 16 x text size (up to 1.5), circle = glyph + 12 (28 at 1x), 4 between; the +N count is the same Ink, 13 / 700 |
| Band too narrow | always one row: the price keeps its natural width, the icons get the rest, and the ones that do not fully fit hide from the end while +N grows; only a price that cannot fit even alone goes to its own line |
| Price pill | Ink, cream label 15 / 700, 30 high, never wraps; without a loaded price it says See Pro, whenever the card can be tapped and is not owned |
| Crown watermark | 112 at 8%, behind the text; when a title or subtitle line reaches it, it shrinks toward the chevron corner (down to 56), else it is left out |
| Offer | old price struck in the band, line says the end date |
| Owned | the owned seal (ProSeal) on the tile, no band: a 24 ten-lobe rosette in Ink, ringed in Gold2, with a Gold1 tick, hanging 8 off the bottom end corner |
<!-- /feature:ui.settings.pro-first -->

<!-- feature:ui.pro -->
### Same in every state

| Item | Value |
|---|---|
| Corner | 28 |
| Crown | 60, turned 12deg |
| Buy | 52 pill, crown 20, 15 / 700 |
| Not now | 48 tonal, 15 / 600 |
| Links | 44, 13.5 / 600, one centred row with dots, wraps only when needed |
| Links that wrap | Privacy · Terms together on the last line, the rest above (Manage in Google Play, then Privacy · Terms); never one word alone on a line, at any text size |
| Messages | never a new box: they take the plan area, the terms line or the Restore link |
| Height | the same in every free state |
| Owned chip | 28, gold |
| Body | scrolls when it does not fit, ends in a 24 fade |
| Buy area | pinned, a 1 line shows while the body scrolls under it |
| Pinned too tall | over 45%, or under 240 left for the content: terms and links move into the body first |
| Dialog or page | measured on the free state, as loaded (a sample price and terms line while the price loads): dialog when body room is 240 or more and, if the body scrolls, the heading fits in 2 lines; else full page. Every state on that setup uses the same one, owned included; a purchase keeps it |
| Edges at open | whole lines and whole paragraphs only, in every state, owned too |
| Full page | only the top row (crown, eyebrow, X) and the buy area are pinned; the heading scrolls with benefits and plans |
| Opens at | the plans in view; no half line sits at the top or bottom edge |
| Heading | always whole, never cut |
| Under a pinned header | 16 fade at the top of the scrolling part |
| Plan cards | equal height, the price never wraps; too narrow for the words: one per line, price at the end |
| Price loading | the price line says Checking price (14 / 500, sub, on the price's 24 line, no animation) and the price takes its place; line 1 is at least 18, the badge's height; buy is grey and off and says Loading; the terms line keeps its room with a sample price; nothing moves when the price arrives |
<!-- /feature:ui.pro -->

<!-- feature:ui.pro-marks -->
### Locked mark

| Item | Value |
|---|---|
| Crown | 20 gold on rows, row buttons, sheet options and tiles; 16 only inside a small chip |
| Box | 28, ripple |
| On a control | inside it, last, never on a corner: 18 on the floating button's 32 dark disc, 16 after a small chip's text (5 gap) |
| Colour swatch | 13 on its 18 disc |
| In running text | the inline icon rule, not the tag size: 1.15 x the text, centred on line 1, line 2 under it (InlineIconText) |
| Touch | 48 |
| Word PRO | **never** |
<!-- /feature:ui.pro-marks -->

<!-- feature:ui.pro -->
### Full page, big apps

| Item | Value |
|---|---|
| Top row | crown 24, eyebrow, X 48 |
| Bottom | pinned: buy, Not now, links |
<!-- /feature:ui.pro -->

<!-- gen:ui-standard:end pro -->

<!-- feature:ui.about -->
## About

The About screen is the same in every app: the app's mark, name and version, a
rating row, the maker, an ask, a link to the studio's other apps, and a quiet
footer. The layout, spacing, sizes and marks are the tables below. The words,
the studio's own details and what each control opens are in `mkit guide about`.

Compose: `mkit.ui.AboutScreen` (with `AboutApp`, `AboutRating`, `AboutStudio`,
`AboutFooter`), `mkit.ui.RatingStars`, `mkit.ui.PlayStore.openListing`.
Flutter: not yet.

<!-- /feature:ui.about -->
<!-- gen:ui-standard:start about -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.about -->
### 1 The app, centred

| Item | Value |
|---|---|
| Mark | launcher foreground layer only |
| Size | art 80 on its longer side |
| Tile, background, shadow, glow | **none** |
| Ground | plain page ground, as every screen |
| Check | the mark reaches 3:1 against its page in every theme |
| Recoloured copy | used when the launcher foreground does not: the themes where the foreground fails the 3:1 check |
| Top of mark | heroTop 4 under the bar, painted top |
| Seen from the title | 16, title text to mark |
| Mark to name | 12 |
| Name | 26 / 700, line 30 |
| Version | v1.2.3, 13, no box |
| Version to line | 6 |
| Line | one sentence, 15, 16 to 16, balanced |
<!-- /feature:ui.about -->

<!-- feature:ui.about -->
### 2 Rating, centred

| Item | Value |
|---|---|
| Container | none, on the page ground |
| Title | Enjoying `<App>`?, 17 / 700 |
| Title to stars | 8 |
| Stars row | 16 to 16, 5 equal cells, 48 high |
| Star | hollow 36, outline token, 3:1 |
| Filled star | gold E3A93C, edge 1.5 A8740F light, same gold dark |
| Press or drag | fills to the finger |
| Drag off or cancel | clears, rates nothing |
| Where a rating goes | the app decides where each rating goes (see the studio's own rules) |
| Number or count | **never** |
<!-- /feature:ui.about -->

<!-- feature:ui.about -->
### 3 Studio, left-aligned

| Item | Value |
|---|---|
| Container | none, on the page ground |
| Left edge | 16: photo, ask, buttons share it |
| Maker row | min 64; 1 or 2 lines: the photo, the name + role block and the chevron centre on each other, also when the block is taller than the 48 photo (bigger text): the row is as tall as the block. 3+ lines: photo and chevron centre on the anchor lines, a one-line name + the first role line, else the first name line, as the row |
| Ripple | corner 14, reaches 8 into the margins |
| Photo | 48 round, at 16 |
| Photo to text | 14 |
| Name / role | 16 / 600, 13, wrap in full |
| Chevron | 20, right edge at 16 |
| Row to ask | 8 |
| Ask | We build apps like `<App>`. Have one in mind? |
| Ask type | 14, onSurfaceVariant, balanced |
| Ask to buttons | 12 |
| Start a project | primary pill 52, mail 18 |
| Website | tonal pill 52, globe 18 |
| Layout | Start a project and Website side by side on one line, half the width each (ButtonPair); More apps full width below them |
| Stacks when | either label would need 2 lines in half the width at the current text size: Start a project on top, then Website, nothing cut |
| Gap between Start a project and Website | 10, the ButtonPair gap, side by side or stacked |
| Buttons to More apps | 12 |
| More apps | pill 52, no border, full width |
| Fill | onSurface 6% light, 10% dark |
| Label | More apps on Google Play, 15 / 600, onSurface |
| Play mark | 20, never tinted |
| Long translation | wraps as many lines as it needs, the pill grows, corner stays 26 |
| Icon | inline before the first word, icon and label centred together |
<!-- /feature:ui.about -->

<!-- feature:ui.about -->
### 4 Footer

| Item | Value |
|---|---|
| Privacy, Terms | text buttons, 48 touch; when they wrap, each link stays whole and balanced, never one word alone on a line |
| Copyright | © year from the clock, studio |
| Copyright type | 12.5, onSurfaceVariant, 4.5:1 |
| Below the copyright | 16, then the nav bar inset |
| All rights reserved | **never** |
<!-- /feature:ui.about -->

<!-- feature:ui.about -->
### Spacing, groups by space alone

| Item | Value |
|---|---|
| Bar | 48, page colour; tinted when scrolled |
| heroTop | 4, bar bottom to painted top (16 seen from the title) |
| Gutter | 16, every element, both sides |
| Hero to rating | 28 |
| Rating to studio | 16 (30 seen) |
| An app's own block | optional, one group between the rating and the studio (extra): 20 under the stars, 16 over the studio, inside the gutter, centred; its title is the rating title, 17 / 700; without it nothing moves |
| Studio to footer | 24 (39 seen) |
| Inside a group | 2 to 12 |
| Fits | 360 x 760, no scroll |
| Room to spare | the whole page centres between the bar and the bottom inset; too tall, it scrolls from the top |
| Cards, fills, edges, dividers | **none** |
| Bar | shared PageBar |
<!-- /feature:ui.about -->

<!-- feature:ui.about -->
### Build notes

| Item | Value |
|---|---|
| Stars | 5 separate 48 controls |
| Star labels | 1 star to 5 stars |
| Maker row | one button |
| Maker label | `<name>`, `<role>`, opens website |
| Photo, chevron | decorative, no label |
| Feedback dialog | modal, Back closes |
| After the dialog | focus returns to the star |
| RTL | start and end, not left and right |
| RTL mirror | back arrow, chevron |
| RTL stars | fill from the start side |
| Text | in sp |
| Rows, buttons | grow with font scale and long text |
| Too tall | page scrolls |
| Icon mark | 3:1 against its page, every theme |
| Mark fails | ship a recoloured copy for that theme |
<!-- /feature:ui.about -->

<!-- gen:ui-standard:end about -->

<!-- feature:ui.update -->
## Update and review

An optional update is only an icon in the page bar, plus a row in Settings. It
never pops anything up by itself. A required update is a full screen, and only
when the app sets a minimum build. When and how an app asks for a rating is
`mkit guide review`; how an update is found and how hard to ask is
`mkit guide update`.

Compose: `mkit.ui.UpdateIcon`, `mkit.ui.UpdateRow` (with `UpdateUi`),
`mkit.ui.RestartDialog`, `mkit.ui.RequiredUpdateScreen`,
`mkit.ui.RatingStars`, `mkit.ui.ReviewFallbackDialog`,
`mkit.ui.FeedbackAskDialog`. The app decides where each rating goes.
Flutter: not yet.

<!-- /feature:ui.update -->
<!-- gen:ui-standard:start update -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.update -->
### App-bar icon

| Item | Value |
|---|---|
| Glyphs | the apps' own set: update, ring, restart |
| Touch | 48 |
| Ripple | 40 |
| Glyph | 22 |
| Waiting | update glyph in the ink |
| Dot | 10, accent |
| Dot inset | 10, ring 2 |
| Downloading | 22 ring, stroke 2.5 |
| Ready | restart glyph, primary ink |
| Ready tap | Restart to update? |
| Dialog text | Version 1.3.0 is ready. `<App>` restarts in a few seconds. |
| Dialog buttons | Later \| Restart |
<!-- /feature:ui.update -->

<!-- feature:ui.settings.update-row -->
### Settings row, last in Support

| Item | Value |
|---|---|
| Waiting | Version X, New tag, Update pill |
| Starting | Downloading…, the 22 ring spins at the end until Play reports bytes; it turns with animations off too |
| Downloading | Downloading…, the percent alone at the end, 12.5 / 600 in the ink, tabular digits, the locale's format |
| Percent box | end-aligned, as wide as 100%, so the title never re-wraps |
| Ring to percent | swaps in place with a short fade |
| Ready | Restart pill |
| Icons | the same glyphs as the bar, 19; 16 in the pill |
| No update | no row |
<!-- /feature:ui.settings.update-row -->

<!-- feature:ui.settings.update-row -->
### Rules

| Item | Value |
|---|---|
| Pops up on its own | **never** |
| Version line | v1.2.3 at the foot |
<!-- /feature:ui.settings.update-row -->

<!-- feature:ui.rating -->
### Review fallback

| Item | Value |
|---|---|
| When | Play card cannot show |
| Frame | shared dialog |
| Stars | 34, hollow, gold with edge when filled |
| Drag off or cancel | clears, rates nothing |
| Buttons | Never \| Not now, quiet |
| Where a rating goes | the app decides where each rating goes (see the studio's own rules) |
<!-- /feature:ui.rating -->

<!-- gen:ui-standard:end update -->

<!-- feature:ui.drawer -->
## Side drawer

A side drawer is the app's menu: a list of destinations that slides in from the
edge. It holds places to go, not settings or actions.

- **Only the menu scrolls.** The header (app or account card, status) stays at
  the top and the foot (version line, if any) stays at the bottom. The list of
  groups between them is the only part that scrolls. On a short screen the
  header never scrolls away. One exception, by space and not by screen: when
  the fixed header and foot would leave the list less than about three rows
  (160), the whole drawer scrolls as one column. That covers a landscape phone
  and large text.
- **Groups are named for what they hold**, one or two plain words (for example
  "Your home", "Organise", "App"). Never "More", "Other" or "Misc".
- **Help in the drawer is help only**: the FAQ and how-to. Rating, sharing and
  feedback stay in Settings (see `mkit guide review`), not under Help.
- **One row per destination.** Two pages are two rows: categories and rooms are
  two rows, not one combined row.

<!-- /feature:ui.drawer -->
<!-- gen:ui-standard:start drawer -->
<!-- Generated. Do not edit by hand. -->

<!-- feature:ui.drawer -->
### Side drawer

| Item | Value |
|---|---|
| Header | fixed, at the top: the app or account card and its status |
| List | **the only part that scrolls** |
| Foot | fixed, at the bottom: the version line, if any |
| Short screen | the header never scrolls away |
| Too little room | the exception: when the fixed header and foot leave the list less than about three rows (160), the whole drawer scrolls as one column. Covers landscape and large text |
| Group name | what it holds, one or two plain words (Your home, Organise, App); never More, Other or Misc |
| Help | help only: the FAQ and how-to; rating, sharing and feedback stay in Settings |
| Destinations | one row per destination: two pages are two rows |
<!-- /feature:ui.drawer -->

<!-- gen:ui-standard:end drawer -->

## Checklist, every app

<!-- feature:ui.colours.raw-colour -->
1. No colour literal outside the theme folder, and the test or lint that proves it.
<!-- /feature:ui.colours.raw-colour -->
<!-- feature:ui.colours -->
2. One complete colour set per palette and brightness; the builder only maps.
<!-- /feature:ui.colours -->
<!-- feature:ui.icons.crown-icon -->
3. Pro gold in the fixed colours, the drawn crown everywhere Pro is marked, no
   icon-font crown left, and the Pro tag the crown alone, with no word or outline.
<!-- /feature:ui.icons.crown-icon -->
<!-- feature:ui.sheet -->
4. Language and currency pickers search, and every picker marks the choice the
   same way.
<!-- /feature:ui.sheet -->
<!-- feature:ui.touch -->
5. Every custom tappable thing goes through the one shared tappable component:
   48dp touch area, no overlaps, the ripple the visible shape.
<!-- /feature:ui.touch -->
<!-- feature:ui.text.text-limit -->
6. No app text is cut off at font scale 2.0 in the longest language.
<!-- /feature:ui.text.text-limit -->
<!-- feature:ui.kit -->
7. In a Compose app, `mkit ui check --lint` is clean and the synced `mkit/ui`
   folder has no hand edits.
<!-- /feature:ui.kit -->
