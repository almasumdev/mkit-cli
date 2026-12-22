# Project feature catalog

Generated from catalog revision 1. See [selection rules](config.md).

## Presets

All presets include essential commands. The default is `minimal-v1`.
The legacy preset follows configured tables and existing defaults.
The Compose standard excludes source. Integrity follows ownership.

| Preset | Compatible kinds | Starting selection |
|---|---|---|
| `minimal-v1` | android, android-wear, flutter | essential only |
| `legacy-v1` | android, android-wear, flutter | table defaults |
| `compose-standard-v1` | android, android-wear | ui except ui.kit |
| `compose-kit-v1` | android, android-wear | ui |
| `android-v1` | android | core, release.deploy.play, release.status, release.checks, store.whatsnew |
| `wear-v1` | android-wear | core, release.deploy.play, release.status, release.checks, store.whatsnew |
| `flutter-v1` | flutter | core, release.deploy.play, release.status, release.checks, store.whatsnew |
| `flutter-ios-v1` | flutter | core, release.deploy.play, release.status, release.checks, store.whatsnew, release.deploy.testflight, release.testflight |
| `full-v1` | android, android-wear, flutter | core, release, store, firebase, inapp, ui, stats, support |

## Development

| ID | Purpose | Kinds | Tables | Default | Since |
|---|---|---|---|---|---|
| `core` | Build, run and inspect the app locally. | all |  | essential | 1 |
| `core.bump` | Change app version for local development. | all |  | off | 1 |
| `core.devices` | List devices for local development. | all |  | off | 1 |
| `core.doctor` | Check project readiness for local development. | all |  | essential | 1 |
| `core.emu` | Start an emulator for local development. | all |  | off | 1 |
| `core.features` | Inspect features for local development. | all |  | essential | 1 |
| `core.gradle` | Run Gradle tasks for local development. | all |  | off | 1 |
| `core.init` | Create project settings for local development. | all |  | essential | 1 |
| `core.logs` | Read device logs for local development. | all |  | off | 1 |
| `core.run` | Run on a device for local development. | all |  | off | 1 |
| `core.studio` | Open Android Studio for local development. | all |  | off | 1 |
| `core.use` | Choose features for local development. | all |  | essential | 1 |
| `core.version` | Read app version for local development. | all |  | essential | 1 |

## Releases

| ID | Purpose | Kinds | Tables | Default | Since |
|---|---|---|---|---|---|
| `release` | Build and deliver releases to testers or stores. | all |  | off | 1 |
| `release.checks` | Choose optional release note checks. | all |  | off | 1 |
| `release.checks.note-style` | Check wording and punctuation. | all |  | off | 1 |
| `release.checks.notes-changed` | Check for changes since the last release. | all |  | off | 1 |
| `release.deploy` | Upload builds on the selected stores. | all |  | off | 1 |
| `release.deploy.play` | Upload builds on Google Play. | all | play | off | 1 |
| `release.deploy.testflight` | Upload builds for iOS. | flutter | appstore | off | 1 |
| `release.git` | Choose which Git actions run during a release. | all |  | off | 1 |
| `release.git.push` | Push release commits to the upstream branch. | all |  | off | 1 |
| `release.git.snapshot` | Commit everything before the version bump. | all |  | off | 1 |
| `release.hooks` | Run configured release hooks. | all | hooks | off | 1 |
| `release.notify` | Send configured messages after a release. | all | notify.telegram | off | 1 |
| `release.promote` | Promote releases on the selected stores. | all |  | off | 1 |
| `release.promote.appstore` | Promote releases for iOS. | flutter | appstore | off | 1 |
| `release.promote.play` | Promote releases on Google Play. | all | play | off | 1 |
| `release.rollout` | Adjust a Play production rollout. | all | play | off | 1 |
| `release.share` | Share an internal build on Play. | all | play | off | 1 |
| `release.status` | Read release status on configured stores. | all |  | off | 1 |
| `release.testflight` | List or upload builds and set testing notes. | flutter | appstore | off | 1 |

## Store setup

| ID | Purpose | Kinds | Tables | Default | Since |
|---|---|---|---|---|---|
| `store` | Manage listings, products and testing. | all |  | off | 1 |
| `store.art` | Manage store artwork for the store. | all |  | off | 1 |
| `store.aso` | Manage search visibility for the store. | all | aso | off | 1 |
| `store.datasafety` | Manage data safety for the store. | all | store | off | 1 |
| `store.listing` | Manage store listing for the store. | all | play | off | 1 |
| `store.prices` | Manage local prices for the store. | all | play | off | 1 |
| `store.products` | Manage in-app products for the store. | all | play | off | 1 |
| `store.testers` | Manage test groups for the store. | all | play | off | 1 |
| `store.whatsnew` | Manage release notes for the store. | all | store | off | 1 |

## Firebase

| ID | Purpose | Kinds | Tables | Default | Since |
|---|---|---|---|---|---|
| `firebase` | Manage rules, app settings and signing keys. | all |  | off | 1 |
| `firebase.app-config` | Manage App configuration in Firebase. | all | firebase | off | 1 |
| `firebase.debug-app` | Manage Debug app in Firebase. | all | firebase | off | 1 |
| `firebase.remote-config` | Manage Remote Config in Firebase. | all | firebase | off | 1 |
| `firebase.rules` | Manage Firestore rules in Firebase. | all | firebase | off | 1 |
| `firebase.rules.command` | Publish rules directly in Firebase. | all | firebase | off | 1 |
| `firebase.rules.deploy` | Publish rules during deploy in Firebase. | all | firebase | off | 1 |
| `firebase.sha` | Manage Signing fingerprints in Firebase. | all | firebase | off | 1 |
| `firebase.update-doc` | Manage Update document in Firebase. | all | firebase | off | 1 |
| `firebase.update-doc.deploy` | Publish the version during deploy in Firebase. | all | firebase | off | 1 |
| `firebase.update-doc.set` | Write update settings in Firebase. | all | firebase | off | 1 |
| `firebase.update-doc.show` | Read update settings in Firebase. | all | firebase | off | 1 |

## In-app guidance

| ID | Purpose | Kinds | Tables | Default | Since |
|---|---|---|---|---|---|
| `inapp` | Choose which app experiences to document. | all |  | off | 1 |
| `inapp.about` | Read guidance on about screen. | all |  | off | 1 |
| `inapp.news` | Read guidance on news notifications. | all |  | off | 1 |
| `inapp.pro` | Read guidance on paid upgrades. | all |  | off | 1 |
| `inapp.review` | Read guidance on rating requests. | all |  | off | 1 |
| `inapp.update` | Read guidance on app updates. | all |  | off | 1 |

## User interface

| ID | Purpose | Kinds | Tables | Default | Since |
|---|---|---|---|---|---|
| `ui` | Choose design guidance, checks and Compose files. | all |  | off | 1 |
| `ui.about` | Read design guidance for about. | all |  | off | 1 |
| `ui.buttons` | Read design guidance for buttons. | all |  | off | 1 |
| `ui.chips` | Read design guidance for chips. | all |  | off | 1 |
| `ui.colours` | Read design guidance for colours. | all |  | off | 1 |
| `ui.colours.raw-colour` | Use theme colours in the UI guide. | all |  | off | 1 |
| `ui.copy` | Read design guidance for copy. | all |  | off | 1 |
| `ui.copy.em-dash` | Avoid long dashes in the UI guide. | all |  | off | 1 |
| `ui.dialog` | Read design guidance for dialog. | all |  | off | 1 |
| `ui.dialog.material-dialog` | Use the shared dialog in the UI guide. | all |  | off | 1 |
| `ui.drawer` | Read design guidance for drawer. | all |  | off | 1 |
| `ui.fab` | Read design guidance for fab. | all |  | off | 1 |
| `ui.grid` | Read design guidance for grid. | all |  | off | 1 |
| `ui.heading` | Read design guidance for heading. | all |  | off | 1 |
| `ui.icons` | Read design guidance for icons. | all |  | off | 1 |
| `ui.icons.back-icon` | Choose the back arrow in the UI guide. | all |  | off | 1 |
| `ui.icons.crown-icon` | Choose the Pro crown in the UI guide. | all |  | off | 1 |
| `ui.inline-warn` | Read design guidance for inline warn. | all |  | off | 1 |
| `ui.integrity` | Always check owned source before release. | all |  | owned files | 1 |
| `ui.integrity.kit-edited` | Mandatory when the kit is owned. | all |  | owned files | 1 |
| `ui.kit` | Sync selected Compose modules and their dependencies. | android, android-wear | ui | off | 1 |
| `ui.kit.about` | Request About.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.buttons` | Request Buttons.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.chips` | Request Chips.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.dialog` | Request Dialog.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.fab` | Request Fab.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.grid` | Request Grid.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.heading` | Request SectionHeading.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.icons` | Request KitIcons.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.inline-warn` | Request InlineWarn.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.notice` | Request Notes.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.page-bar` | Request PageBar.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.play-store` | Request PlayStore.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.previews` | Request KitPreviews.kt. Requires a Gradle implementation dependency on androidx.compose.ui:ui-tooling-preview. | android, android-wear | ui | off | 1 |
| `ui.kit.pro` | Request ProContainer.kt, ProParts.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.pro-banner` | Request ProBanner.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.pro-marks` | Request ProMarks.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.rating` | Request Rating.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.required-update` | Request RequiredUpdate.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.row-layout` | Request RowLayout.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.rows` | Request Row.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.screen` | Request KitScreen.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.sheet` | Request Sheet.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.surfaces` | Request KitSurfaces.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.text` | Request InlineIconText.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.theme` | Request KitTheme.kt, KitColors.kt, KitType.kt, KitRoom.kt, KitMotion.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.theme-card` | Request ThemeCard.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.tile-row` | Request TileRow.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.touch` | Request Tap.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.trailing` | Request Trailing.kt. | android, android-wear | ui | off | 1 |
| `ui.kit.update` | Request Update.kt. | android, android-wear | ui | off | 1 |
| `ui.lint` | Scan Kotlin and English strings for selected UI rules. | android, android-wear |  | off | 1 |
| `ui.notice` | Read design guidance for notice. | all |  | off | 1 |
| `ui.notice.action-placement` | Place notice actions in the UI guide. | all |  | off | 1 |
| `ui.overlays` | Read design guidance for overlays. | all |  | off | 1 |
| `ui.overlays.raw-overlay` | Use shared overlays in the UI guide. | all |  | off | 1 |
| `ui.page-bar` | Read design guidance for page bar. | all |  | off | 1 |
| `ui.play-store` | Read design guidance for play store. | all |  | off | 1 |
| `ui.previews` | Read design guidance for previews. | all |  | off | 1 |
| `ui.pro` | Read design guidance for pro. | all |  | off | 1 |
| `ui.pro-banner` | Read design guidance for pro banner. | all |  | off | 1 |
| `ui.pro-marks` | Read design guidance for pro marks. | all |  | off | 1 |
| `ui.rating` | Read design guidance for rating. | all |  | off | 1 |
| `ui.required-update` | Read design guidance for required update. | all |  | off | 1 |
| `ui.row-layout` | Read design guidance for row layout. | all |  | off | 1 |
| `ui.rows` | Read design guidance for rows. | all |  | off | 1 |
| `ui.rows.control-drop` | Move controls below narrow text in the UI guide. | all |  | off | 1 |
| `ui.rows.line-rule` | Align long rows in the UI guide. | all |  | off | 1 |
| `ui.screen` | Read design guidance for screen. | all |  | off | 1 |
| `ui.settings` | Read design guidance for settings. | all |  | off | 1 |
| `ui.settings.appearance` | Theme and language in the UI guide. | all |  | off | 1 |
| `ui.settings.feedback` | Rating, sharing and feedback in the UI guide. | all |  | off | 1 |
| `ui.settings.groups` | Group related rows in the UI guide. | all |  | off | 1 |
| `ui.settings.pro-first` | Put the Pro row first in the UI guide. | all |  | off | 1 |
| `ui.settings.update-row` | Show available updates in the UI guide. | all |  | off | 1 |
| `ui.sheet` | Read design guidance for sheet. | all |  | off | 1 |
| `ui.surfaces` | Read design guidance for surfaces. | all |  | off | 1 |
| `ui.text` | Read design guidance for text. | all |  | off | 1 |
| `ui.text.text-limit` | Let text wrap in the UI guide. | all |  | off | 1 |
| `ui.theme` | Read design guidance for theme. | all |  | off | 1 |
| `ui.theme-card` | Read design guidance for theme card. | all |  | off | 1 |
| `ui.tile-row` | Read design guidance for tile row. | all |  | off | 1 |
| `ui.touch` | Read design guidance for touch. | all |  | off | 1 |
| `ui.trailing` | Read design guidance for trailing. | all |  | off | 1 |
| `ui.update` | Read design guidance for update. | all |  | off | 1 |

## Reports and reviews

| ID | Purpose | Kinds | Tables | Default | Since |
|---|---|---|---|---|---|
| `stats` | Inspect usage, stability and user feedback. | all |  | off | 1 |
| `stats.aso-impact` | Inspect search performance. | all | play | off | 1 |
| `stats.crashes` | Inspect crash reports. | all | play | off | 1 |
| `stats.installs` | Inspect install counts. | all | play | off | 1 |
| `stats.reviews` | Inspect store reviews. | all |  | off | 1 |
| `stats.reviews.list` | Read user reviews from configured stores. | all |  | off | 1 |
| `stats.reviews.reply` | Post a public reply to a review. | all |  | off | 1 |
| `stats.vitals` | Inspect app health. | all | play | off | 1 |

## Customer support

| ID | Purpose | Kinds | Tables | Default | Since |
|---|---|---|---|---|---|
| `support` | Choose guidance for answering users. | all |  | off | 1 |
| `support.replies` | Read guidance for support email. | all |  | off | 1 |

## Compose module dependencies

Each ID starts with `ui.kit.`. Sync follows all direct dependencies recursively.

| Module | Kotlin files | Direct dependencies |
|---|---|---|
| `about` | About.kt | buttons, icons, page-bar, rating, row-layout, screen, text, theme, touch |
| `buttons` | Buttons.kt | row-layout, text, theme, touch |
| `chips` | Chips.kt | icons, row-layout, text, theme |
| `dialog` | Dialog.kt | buttons, text, theme |
| `fab` | Fab.kt | pro-marks, screen, text, theme, touch |
| `grid` | Grid.kt | None |
| `heading` | SectionHeading.kt | text, theme |
| `icons` | KitIcons.kt | None |
| `inline-warn` | InlineWarn.kt | buttons, icons, notice, row-layout, theme, touch |
| `notice` | Notes.kt | icons, row-layout, text, theme, touch |
| `page-bar` | PageBar.kt | icons, text, theme, touch |
| `play-store` | PlayStore.kt | None |
| `previews` | KitPreviews.kt | about, buttons, chips, dialog, fab, grid, heading, icons, inline-warn, notice, page-bar, pro, pro-banner, pro-marks, rating, required-update, row-layout, rows, screen, sheet, surfaces, text, theme, theme-card, touch, update |
| `pro` | ProContainer.kt, ProParts.kt | buttons, icons, notice, pro-marks, rows, sheet, text, theme, touch |
| `pro-banner` | ProBanner.kt | icons, pro-marks, row-layout, text, theme, touch |
| `pro-marks` | ProMarks.kt | icons, row-layout, text, theme, touch |
| `rating` | Rating.kt | buttons, dialog, icons, theme, touch |
| `required-update` | RequiredUpdate.kt | buttons, icons, notice, text, theme, update |
| `row-layout` | RowLayout.kt | touch |
| `rows` | Row.kt | buttons, chips, icons, pro-marks, row-layout, text, theme, touch |
| `screen` | KitScreen.kt | page-bar, theme |
| `sheet` | Sheet.kt | icons, screen, text, theme, touch |
| `surfaces` | KitSurfaces.kt | None |
| `text` | InlineIconText.kt | None |
| `theme` | KitTheme.kt, KitColors.kt, KitType.kt, KitRoom.kt, KitMotion.kt | None |
| `theme-card` | ThemeCard.kt | icons, surfaces, text, theme, touch |
| `tile-row` | TileRow.kt | row-layout, theme |
| `touch` | Tap.kt | None |
| `trailing` | Trailing.kt | row-layout, text, theme |
| `update` | Update.kt | buttons, dialog, icons, rows, text, theme, touch |
