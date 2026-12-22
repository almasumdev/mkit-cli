# mkit command reference

Generated from the command registry (mkit 0.16.x). Do not edit by hand: run `python scripts/gen_docs.py`.

Global options, accepted before or after any command: `--json`, `--human`, `--project PATH`, `--dry-run`, `--strict`, `--hold-review`, `--yes --confirm PACKAGE`, `--no-color`.

## Risk classes

| Class | Meaning |
|---|---|
| read | looks only, changes nothing |
| plan | reads remote state and shows a diff, changes nothing |
| write | changes local files/git or a non-user-facing remote thing |
| publish | changes what users, testers or Play review see; always confirmed |

## Develop

| Command | Risk | What |
|---|---|---|
| `bump` | write | Bump the version name and code (and commit it, unless --no-commit) |
| `devices` | read | List attached devices and emulators |
| `emu` | read | Start an Android emulator (cold boot) and wait for it |
| `gradle` | write | Run Gradle tasks with the right JDK and folder (lint, clean, test, profiles...) |
| `logs` | read | Follow the app's logcat (Shift+R restarts the app) |
| `run` | read | Build, install and launch the app on a device |
| `studio` | read | Open this app in Android Studio |
| `version` | read | Show this app's version, as the version file has it |

### mkit bump

`write`

Project selection with `[use]` is `core.bump`.

Bump the version name and code (and commit it, unless --no-commit)

```
mkit bump [level] [--no-commit]
```

| Argument | What |
|---|---|
| `level` | which part of the name (one of major, minor, patch) (default patch) |
| `--no-commit` | change the file only |

Examples:

```
mkit bump
mkit bump minor
mkit bump --no-commit
mkit bump --dry-run
```

### mkit devices

`read`

Project selection with `[use]` is `core.devices`.

List attached devices and emulators

```
mkit devices
```

### mkit emu

`read`

Project selection with `[use]` is `core.emu`.

Start an Android emulator (cold boot) and wait for it

```
mkit emu [avd] [--list]
```

| Argument | What |
|---|---|
| `avd` | emulator name (default: ask, or the only one) |
| `--list` | only list the emulators |

Examples:

```
mkit emu
mkit emu Pixel_8_API_35
mkit emu --list
```

### mkit gradle

`write`

Project selection with `[use]` is `core.gradle`.

Anything a project did through Gradle before, with the JDK mkit picks and from the Gradle root (android/ for Flutter apps). Output streams as-is.

```
mkit gradle <tasks...>
```

| Argument | What |
|---|---|
| `tasks` | Gradle tasks and flags, passed through as-is |

Examples:

```
mkit gradle :app:lintDebug
mkit gradle clean
mkit gradle :app:testDebugUnitTest
mkit gradle :app:generateBaselineProfile
```

### mkit logs

`read`

Project selection with `[use]` is `core.logs`.

Follows the debug install by default, the same one `mkit run` puts on the device; Shift+R restarts that app. -r switches to the release install.

```
mkit logs [--device DEVICE] [--all] [-r|--release]
```

| Argument | What |
|---|---|
| `--device` | adb serial (or iOS UDID) to use when several are attached |
| `--all` | the whole device log, not just this app's |
| `-r, --release` | the release (Play) install instead of the debug one |

### mkit run

`read`

Project selection with `[use]` is `core.run`.

Flutter apps run through `flutter run`: r hot reload, R hot restart, q quit, logs in the same terminal. Native apps are built with Gradle, installed and opened; -l then follows logcat, where Shift+R builds and installs the current code and restarts the app. On a Mac, -i runs a Flutter app on an iPhone (-p) or a booted simulator (-e), and so does a plain `mkit run` when no Android device is attached but an iOS one is. Without a terminal, an iPhone gets a release build (a debug Flutter app will not start without flutter attached) and a simulator a debug one.

```
mkit run [-p|--phone] [-e|--emulator] [-i|--ios] [-c|--clean] [-t|--test] [-r|--release] [-l|--logs] [--install] [--device DEVICE]
```

| Argument | What |
|---|---|
| `-p, --phone` | use a physical phone |
| `-e, --emulator` | use a running emulator (iOS: a booted simulator) |
| `-i, --ios` | Flutter apps on a Mac: an iPhone or simulator instead of Android |
| `-c, --clean` | first-install state: uninstall for every user and wipe backup first |
| `-t, --test` | run the project's tests on the device instead |
| `-r, --release` | build the release variant |
| `-l, --logs` | native apps: follow this app's logcat afterwards (Shift+R rebuilds, installs and restarts) |
| `--install` | Flutter apps: build, install and open without attaching (no hot reload); used automatically when not at a terminal |
| `--device` | adb serial (or iOS UDID) to use when several are attached |

Examples:

```
mkit run
mkit run -p
mkit run -c -p
mkit run -r
mkit run -t
mkit run --install -l
mkit run -i
mkit run -i -e
```

### mkit studio

`read`

Project selection with `[use]` is `core.studio`.

Opens the folder Android Studio should have: the repo root for a Flutter app, where the Flutter plugin gives Dart analysis, hot reload and the device list, with android/ indexed underneath. -a opens android/ on its own instead, a plain Gradle project for native work (manifests, AGP, Gradle plugins) with no Dart support. Native apps open at their Gradle root either way. Studio is left running when mkit exits.

```
mkit studio [-a]
```

| Argument | What |
|---|---|
| `-a` | Flutter apps: open the android/ Gradle project instead |

Examples:

```
mkit studio
mkit studio -a
```

### mkit version

`read`

Project selection with `[use]` is `core.version`.

Show this app's version, as the version file has it

```
mkit version
```

## Release

| Command | Risk | What |
|---|---|---|
| `deploy` | publish | Bump, build and release to Play (internal by default) and TestFlight |
| `promote` | publish | Move a tested release on: to another Play track, or TestFlight to App Store review |
| `rollout` | publish | Change a staged production rollout: a percentage, halt, resume or complete |
| `share` | write | Build the release bundle and get an internal app sharing link |
| `status` | read | What every Play track, TestFlight and the App Store hold |

### mkit deploy

`publish`

Project selection with `[use]` is `release.deploy.play or release.deploy.testflight`.

Releases to every store this app has switched on: [play] to a Play track, [appstore] to TestFlight. --platform android|ios releases to one. iOS builds need macOS with Xcode; on another machine, or a Mac that cannot sign for the team, an app with both stores ships Android and skips iOS with a warning. `none` releases the version already in the file without a bump commit: to send a store the version the other one already has. Play refuses to commit while changes are in review (a declaration, for example) unless --in-review cancel says to cancel them. Owned kit edits and missing selected files block deploy before the bump. Review `mkit ui sync --dry-run` before syncing.

```
mkit deploy [level] [--track TRACK] [--rollout ROLLOUT] [--same-notes] [--in-review IN_REVIEW] [--platform PLATFORM]
```

| Argument | What |
|---|---|
| `level` | version bump; none ships the version already in the file (one of major, minor, patch, none) (default patch) |
| `--track` | Play track to release to (one of internal, closed, open, prod) (default internal) |
| `--rollout` | Play production only: staged rollout percentage, e.g. 20 |
| `--same-notes` | ship the release note unchanged from the last release |
| `--in-review` | Play: when changes are already in review (a declaration, for example), error stops, cancel cancels them and sends everything again (one of error, cancel) (default error) |
| `--platform` | android (Google Play), ios (App Store) or both; default: every store this app has switched on (one of android, ios, both) |

Examples:

```
mkit deploy
mkit deploy minor
mkit deploy --dry-run
mkit deploy --platform ios
mkit deploy none --platform ios
mkit deploy --yes --confirm com.example.app
```

### mkit promote

`publish`

Project selection with `[use]` is `release.promote.play or release.promote.appstore`.

Play: points the destination track at what the source track holds, with its release name and notes. iOS (prod only): makes or reuses the App Store version for the build, attaches it, writes What's New from what its TestFlight testers were told, and submits it for review; [appstore] release says whether it goes live when approved (after_approval, the default) or by hand (manual). --hold-review (or [play] hold_review = true) commits the Play change without sending it for review: it waits in Play Console > Publishing overview until you send it. --notes whatsnew writes the release notes from [store] whatsnew_dir (the files deploy sends, style-checked like `mkit whatsnew check`) instead of copying the source release's, which a build uploaded by hand does not have. Play will not commit while changes are in review (a declaration, for example): --in-review cancel cancels them and sends everything again. To production, it first reads which countries the production track targets: with none, Play refuses the release, so mkit stops with exit 6: add them in Play Console > Production > Countries / regions. --dry-run only reports.

```
mkit promote [to] [--from FROM] [--rollout ROLLOUT] [--build BUILD] [--notes NOTES] [--in-review IN_REVIEW] [--platform PLATFORM]
```

| Argument | What |
|---|---|
| `to` | destination track (one of internal, closed, open, prod) (default prod) |
| `--from` | source track (one of internal, closed, open, prod) (default internal) |
| `--rollout` | Play production only: staged rollout percentage, e.g. 20 |
| `--build` | iOS: the TestFlight build number to submit (default: the newest processed one) |
| `--notes` | Play: whatsnew sets the release notes from the whatsnew files instead of copying the source release's (one of whatsnew) |
| `--in-review` | Play: when changes are already in review (a declaration, for example), error stops, cancel cancels them and sends everything again (one of error, cancel) (default error) |
| `--platform` | android (Google Play), ios (App Store) or both; default: every store this app has switched on (one of android, ios, both) |

Examples:

```
mkit promote
mkit promote closed
mkit promote prod --from closed --rollout 20
mkit promote --platform ios
mkit promote --platform ios --build 104
mkit promote prod --hold-review
mkit promote prod --notes whatsnew
mkit promote prod --in-review cancel
```

### mkit rollout

`publish`, needs `[play]` in mkit.toml

Project selection with `[use]` is `release.rollout`.

Change a staged production rollout: a percentage, halt, resume or complete

```
mkit rollout <action> [--track TRACK] [--in-review IN_REVIEW]
```

| Argument | What |
|---|---|
| `action` | a percentage like 50, or halt | resume | complete |
| `--track` | track with the staged release (default prod) |
| `--in-review` | Play: when changes are already in review (a declaration, for example), error stops, cancel cancels them and sends everything again (one of error, cancel) (default error) |

Examples:

```
mkit rollout 50
mkit rollout halt
mkit rollout complete
mkit rollout halt --in-review cancel
```

### mkit share

`write`, needs `[play]` in mkit.toml

Project selection with `[use]` is `release.share`.

Build the release bundle and get an internal app sharing link

```
mkit share [--no-build]
```

| Argument | What |
|---|---|
| `--no-build` | upload the bundle already built |

### mkit status

`read`

Project selection with `[use]` is `release.status`.

What every Play track, TestFlight and the App Store hold

```
mkit status [--platform PLATFORM]
```

| Argument | What |
|---|---|
| `--platform` | android (Google Play), ios (App Store) or both; default: every store this app has switched on (one of android, ios, both) |

Examples:

```
mkit status
mkit status --platform ios
```

## Store

| Command | Risk | What |
|---|---|---|
| `datasafety apply` | publish | Upload the data safety declaration (replaces the one on Play) |
| `datasafety build` | write | Write the data safety CSV from [datasafety] in mkit.toml |
| `datasafety check` | read | Check the data safety CSV (no upload) |
| `datasafety types` | read | Every data type a declaration can name |
| `listing apply` | publish | Push listing changes (only what differs) to Play |
| `listing plan` | plan | Show how the listing files differ from Play (changes nothing) |
| `listing pull` | read | Save the live listing (all locales) to a JSON backup |
| `testers set` | publish | Set the Google Groups on a testing track |
| `testers show` | read | Google Groups on each testing track |
| `whatsnew check` | read | Check the what's new files: lengths and locales |

### mkit datasafety apply

`publish`, needs `[play]`, `[store]` in mkit.toml

Project selection with `[use]` is `store.datasafety`.

Upload the data safety declaration (replaces the one on Play)

```
mkit datasafety apply
```

### mkit datasafety build

`write`, needs `[store]` in mkit.toml

Project selection with `[use]` is `store.datasafety`.

The 782 questions are the same for every app; only the answers differ.

```
mkit datasafety build [--show]
```

| Argument | What |
|---|---|
| `--show` | print the answers without writing the file |

Examples:

```
mkit datasafety build
mkit datasafety build --show
```

### mkit datasafety check

`read`, needs `[store]` in mkit.toml

Project selection with `[use]` is `store.datasafety`.

Check the data safety CSV (no upload)

```
mkit datasafety check
```

### mkit datasafety types

`read`

Project selection with `[use]` is `store.datasafety`.

What [datasafety.collected] accepts, so nobody has to guess a spelling.

```
mkit datasafety types
```

### mkit listing apply

`publish`, needs `[play]`, `[store]` in mkit.toml

Project selection with `[use]` is `store.listing`.

Sends only what differs between the files and Play. --hold-review (or [play] hold_review = true) commits it without sending it for review: it waits in Play Console > Publishing overview until you send it.

```
mkit listing apply [--text-only] [--images-only] [--locales LOCALES] [--resubmit]
```

| Argument | What |
|---|---|
| `--text-only` | only the text |
| `--images-only` | only the images |
| `--locales` | only these Play locales, comma separated, e.g. de-DE,es-ES (a staged rollout) |
| `--resubmit` | cancel a review already running and resubmit everything |

Examples:

```
mkit listing apply
mkit listing apply --text-only --dry-run
mkit listing apply --locales de-DE,es-ES,es-419,pt-BR
mkit listing apply --hold-review
```

### mkit listing plan

`plan`, needs `[play]`, `[store]` in mkit.toml

Project selection with `[use]` is `store.listing`.

Show how the listing files differ from Play (changes nothing)

```
mkit listing plan [--text-only] [--images-only] [--locales LOCALES]
```

| Argument | What |
|---|---|
| `--text-only` | only the text |
| `--images-only` | only the images |
| `--locales` | only these Play locales, comma separated, e.g. de-DE,es-ES (a staged rollout) |

Examples:

```
mkit listing plan
mkit listing plan --text-only
mkit listing plan --locales de-DE,es-ES
```

### mkit listing pull

`read`, needs `[play]` in mkit.toml

Project selection with `[use]` is `store.listing`.

Save the live listing (all locales) to a JSON backup

```
mkit listing pull [--out OUT]
```

| Argument | What |
|---|---|
| `--out` | file to write (default: a timestamped backup) |

### mkit testers set

`publish`, needs `[play]` in mkit.toml

Project selection with `[use]` is `store.testers`.

Set the Google Groups on a testing track

```
mkit testers set <track> <groups>
```

| Argument | What |
|---|---|
| `track` | testing track |
| `groups` | group emails |

### mkit testers show

`read`, needs `[play]` in mkit.toml

Project selection with `[use]` is `store.testers`.

Google Groups on each testing track

```
mkit testers show
```

### mkit whatsnew check

`read`, needs `[store]` in mkit.toml

Project selection with `[use]` is `store.whatsnew`.

Check the what's new files: lengths and locales

```
mkit whatsnew check
```

## Money

| Command | Risk | What |
|---|---|---|
| `prices convert` | read | Google Play's own local price for every region, from one price |
| `products apply` | publish | Create or update products, their offers and subscriptions to match the file, and activate them |
| `products list` | read | What Play holds: every one-time product and subscription |
| `products plan` | plan | Compare the products file with Play (changes nothing) |

### mkit prices convert

`read`, needs `[play]` in mkit.toml

Project selection with `[use]` is `store.prices`.

Google Play's own local price for every region, from one price

```
mkit prices convert <amount> [--currency CURRENCY]
```

| Argument | What |
|---|---|
| `amount` | price, tax exclusive, e.g. 4.99 |
| `--currency` | currency of the amount (default USD) |

Examples:

```
mkit prices convert 4.99
```

### mkit products apply

`publish`, needs `[play]`, `[store]` in mkit.toml

Project selection with `[use]` is `store.products`.

Create or update products, their offers and subscriptions to match the file, and activate them

```
mkit products apply
```

### mkit products list

`read`, needs `[play]` in mkit.toml

Project selection with `[use]` is `store.products`.

What Play holds: every one-time product and subscription

```
mkit products list
```

### mkit products plan

`plan`, needs `[play]`, `[store]` in mkit.toml

Project selection with `[use]` is `store.products`.

Compare the products file with Play (changes nothing)

```
mkit products plan
```

## Insight

| Command | Risk | What |
|---|---|---|
| `aso impact` | read | What a listing change did: store visitors and keywords before vs after a date |
| `aso rank` | read | Where the app ranks in Play search for each keyword, vs the last run |
| `aso research` | read | Find phrases people type and score which are worth targeting (mkit guide aso) |
| `aso score` | read | How beatable page one is for each keyword (weakest top-5 install count) |
| `crashes` | read | Top crash and ANR clusters with where they happen |
| `reviews list` | read | Reviews with text: Play from the last 7 days (the API limit), App Store all |
| `reviews reply` | publish | Reply to a review in public (Play 350 characters, App Store 5970) |
| `stats` | read | Installs, uninstalls, active devices, store conversion, ratings, countries |
| `vitals` | read | Crash and ANR rates per version (Play Developer Reporting API) |

### mkit aso impact

`read`, needs `[aso]`, `[play]` in mkit.toml

Project selection with `[use]` is `stats.aso-impact`.

What a listing change did: store visitors and keywords before vs after a date

```
mkit aso impact [--since SINCE] [--days DAYS]
```

| Argument | What |
|---|---|
| `--since` | the day the change went live, YYYY-MM-DD |
| `--days` | days to compare on each side (default 14) |

Examples:

```
mkit aso impact --since 2026-10-02
```

### mkit aso rank

`read`, needs `[aso]` in mkit.toml

Project selection with `[use]` is `store.aso`.

Where the app ranks in Play search for each keyword, vs the last run

```
mkit aso rank [--workers WORKERS]
```

| Argument | What |
|---|---|
| `--workers` | parallel requests (default 6) |

### mkit aso research

`read`, needs `[aso]` in mkit.toml

Project selection with `[use]` is `store.aso`.

Find phrases people type and score which are worth targeting (mkit guide aso)

```
mkit aso research [--market MARKET] [--top TOP] [--workers WORKERS]
```

| Argument | What |
|---|---|
| `--market` | only this country (gl), e.g. DE |
| `--top` | phrases to show per market (human output) (default 15) |
| `--workers` | parallel requests (default 3) |

Examples:

```
mkit aso research
mkit aso research --market DE
```

### mkit aso score

`read`, needs `[aso]` in mkit.toml

Project selection with `[use]` is `store.aso`.

How beatable page one is for each keyword (weakest top-5 install count)

```
mkit aso score [--workers WORKERS]
```

| Argument | What |
|---|---|
| `--workers` | parallel requests (default 6) |

### mkit crashes

`read`, needs `[play]` in mkit.toml

Project selection with `[use]` is `stats.crashes`.

Top crash and ANR clusters with where they happen

```
mkit crashes [--limit LIMIT] [--days DAYS]
```

| Argument | What |
|---|---|
| `--limit` | how many (default 10) |
| `--days` | how far back, in days (default 30) |

### mkit reviews list

`read`

Project selection with `[use]` is `stats.reviews.list`.

Reviews with text: Play from the last 7 days (the API limit), App Store all

```
mkit reviews list [--limit LIMIT] [--translate TRANSLATE] [--unanswered] [--platform PLATFORM]
```

| Argument | What |
|---|---|
| `--limit` | how many, per store (default 50) |
| `--translate` | Play: translate into this language, e.g. en |
| `--unanswered` | only reviews without a reply |
| `--platform` | android (Google Play), ios (App Store) or both; default: every store this app has switched on (one of android, ios, both) |

Examples:

```
mkit reviews list
mkit reviews list --unanswered
mkit reviews list --platform ios
```

### mkit reviews reply

`publish`

Project selection with `[use]` is `stats.reviews.reply`.

Reply to a review in public (Play 350 characters, App Store 5970)

```
mkit reviews reply <id> <text> [--platform PLATFORM]
```

| Argument | What |
|---|---|
| `id` | review id from `mkit reviews list` |
| `text` | the reply |
| `--platform` | android (Google Play), ios (App Store) or both; default: every store this app has switched on (one of android, ios, both) |

### mkit stats

`read`, needs `[play]` in mkit.toml

Project selection with `[use]` is `stats.installs`.

Installs, uninstalls, active devices, store conversion, ratings, countries

```
mkit stats [--days DAYS]
```

| Argument | What |
|---|---|
| `--days` | daily rows to show (human output) (default 14) |

### mkit vitals

`read`, needs `[play]` in mkit.toml

Project selection with `[use]` is `stats.vitals`.

Crash and ANR rates per version (Play Developer Reporting API)

```
mkit vitals [--days DAYS]
```

| Argument | What |
|---|---|
| `--days` | window in days (default 28) |

## Firebase

| Command | Risk | What |
|---|---|---|
| `config set` | publish | Write the in-app update document: latest version, block old builds, nudge delay |
| `config show` | read | Show the in-app update document |
| `firebase config` | write | Download google-services.json for this app |
| `firebase debug-app` | write | Register the debug build's package with Firebase, then pull the config |
| `firebase play-sha` | read | Show Play App Signing's SHA-1/SHA-256 and whether Firebase has them |
| `firebase sha` | read | SHA fingerprints registered for this app in Firebase |
| `firebase sha-add` | write | Register a signing SHA-1/SHA-256 with Firebase, or with --play every Play App Signing key (then pull the config) |
| `remoteconfig apply` | publish | Publish the template file as the live Remote Config |
| `remoteconfig plan` | plan | Compare the template file with the live Remote Config |
| `remoteconfig pull` | write | Save the live Remote Config template to the template file |
| `remoteconfig rollback` | publish | Make an earlier Remote Config version live again |
| `remoteconfig versions` | read | Recent Remote Config versions |
| `rules` | publish | Deploy Firestore rules and indexes |

### mkit config set

`publish`, needs `[firebase]` in mkit.toml

Project selection with `[use]` is `firebase.update-doc.set`.

Write the in-app update document: latest version, block old builds, nudge delay

```
mkit config set [--latest] [--latest-build LATEST_BUILD] [--latest-version-name LATEST_VERSION_NAME] [--min-supported-build MIN_SUPPORTED_BUILD] [--nudge-after-days NUDGE_AFTER_DAYS]
```

| Argument | What |
|---|---|
| `--latest` | publish the current version as the latest |
| `--latest-build` | set latestBuild explicitly (e.g. what Play already has) |
| `--latest-version-name` | set latestVersionName explicitly, with --latest-build |
| `--min-supported-build` | block every build below this versionCode (0 = none) |
| `--nudge-after-days` | days an update must be known before the app mentions it |

Examples:

```
mkit config set --latest
mkit config set --latest-build 12 --latest-version-name 1.2.0
mkit config set --min-supported-build 42
mkit config set --min-supported-build 0
```

### mkit config show

`read`, needs `[firebase]` in mkit.toml

Project selection with `[use]` is `firebase.update-doc.show`.

Show the in-app update document

```
mkit config show
```

### mkit firebase config

`write`, needs `[firebase]` in mkit.toml

Project selection with `[use]` is `firebase.app-config`.

Download google-services.json for this app

```
mkit firebase config [--out OUT]
```

| Argument | What |
|---|---|
| `--out` | where to write it (default: the Android app module) |

### mkit firebase debug-app

`write`, needs `[firebase]` in mkit.toml

Project selection with `[use]` is `firebase.debug-app`.

For a debug build type with an applicationIdSuffix: Firebase, and the google-services Gradle plugin, only accept packages registered in the project. Registers it when missing, adds this computer's debug key (SHA-1 and SHA-256, for Google sign-in) and writes google-services.json. Safe to run again.

```
mkit firebase debug-app
```

### mkit firebase play-sha

`read`, needs `[play]`, `[firebase]` in mkit.toml

Project selection with `[use]` is `firebase.sha`.

Asks Play for the APKs it generated from the newest uploaded bundle, reads the signing certificate of one per key (its SHA-256 comes from Play, its SHA-1 from the APK, read with apksigner from the Android SDK) and compares both with what Firebase has. The APK is downloaded to a temporary folder and deleted. Changes nothing.

```
mkit firebase play-sha [--version-code VERSION_CODE]
```

| Argument | What |
|---|---|
| `--version-code` | the bundle to read the keys from (default: the newest uploaded) |

### mkit firebase sha

`read`, needs `[firebase]` in mkit.toml

Project selection with `[use]` is `firebase.sha`.

SHA fingerprints registered for this app in Firebase

```
mkit firebase sha
```

### mkit firebase sha-add

`write`, needs `[firebase]` in mkit.toml

Project selection with `[use]` is `firebase.sha`.

Register a signing SHA-1/SHA-256 with Firebase, or with --play every Play App Signing key (then pull the config)

```
mkit firebase sha-add [sha] [--play] [--version-code VERSION_CODE]
```

| Argument | What |
|---|---|
| `sha` | fingerprint, with or without colons |
| `--play` | register Play App Signing's keys (found through Play) instead of a fingerprint |
| `--version-code` | the bundle to read the keys from (default: the newest uploaded) |

### mkit remoteconfig apply

`publish`, needs `[firebase]` in mkit.toml

Project selection with `[use]` is `firebase.remote-config`.

Publish the template file as the live Remote Config

```
mkit remoteconfig apply
```

### mkit remoteconfig plan

`plan`, needs `[firebase]` in mkit.toml

Project selection with `[use]` is `firebase.remote-config`.

Compare the template file with the live Remote Config

```
mkit remoteconfig plan
```

### mkit remoteconfig pull

`write`, needs `[firebase]` in mkit.toml

Project selection with `[use]` is `firebase.remote-config`.

Save the live Remote Config template to the template file

```
mkit remoteconfig pull
```

### mkit remoteconfig rollback

`publish`, needs `[firebase]` in mkit.toml

Project selection with `[use]` is `firebase.remote-config`.

Make an earlier Remote Config version live again

```
mkit remoteconfig rollback <version>
```

| Argument | What |
|---|---|
| `version` | version number |

### mkit remoteconfig versions

`read`, needs `[firebase]` in mkit.toml

Project selection with `[use]` is `firebase.remote-config`.

Recent Remote Config versions

```
mkit remoteconfig versions [--limit LIMIT]
```

| Argument | What |
|---|---|
| `--limit` | how many (default 10) |

### mkit rules

`publish`, needs `[firebase]` in mkit.toml

Project selection with `[use]` is `firebase.rules.command`.

Deploy Firestore rules and indexes

```
mkit rules
```

## UI kit

| Command | Risk | What |
|---|---|---|
| `ui check` | read | Check the app's UI kit: hand edits, version behind, and with --lint the rule scan |
| `ui sync` | write | Copy the shared UI kit into the app and write mkit-ui.lock |

### mkit ui check

`read`, needs `[ui]` in mkit.toml

Project selection with `[use]` is `ui`.

Checks owned files and selection coverage against mkit-ui.lock. Checks Gradle dependencies for selected previews. Legacy projects also check for extra files. Integrity failures block deploy. Version drift and selected --lint findings are warnings. Set [ui.scope] to limit lint to project-relative globs. An app pinned to a kit line ([ui] line) is checked against that line; being older than the newest kit is only a remark.

```
mkit ui check [--lint]
```

| Argument | What |
|---|---|
| `--lint` | also scan the app's Kotlin and English strings for UI rule breaks (warnings) |

Examples:

```
mkit ui check
mkit ui check --lint
```

### mkit ui sync

`write`, needs `[ui]` in mkit.toml

Project selection with `[use]` is `ui.kit`.

Copies selected Compose modules and their dependencies into [ui] kit_dir. The full kit keeps the original lock. Partial kits record their selection in format 2 and raise requires to at least 0.10.0. Review --dry-run before syncing. Unowned or edited destinations stop the sync. An explicit sync removes unchanged obsolete files and keeps edited leftovers. With [ui] line = "X.Y.Z" it copies that pinned kit line in place of the newest kit.

```
mkit ui sync [--cleanup]
```

| Argument | What |
|---|---|
| `--cleanup` | remove unchanged owned files after deselecting the entire kit |

Examples:

```
mkit ui sync
mkit ui sync --dry-run
```

## About mkit

| Command | Risk | What |
|---|---|---|
| `commands` | read | List every command with its risk class and what it needs |
| `company bind` | write | Name the company of this app in mkit.toml |
| `company check` | read | Run every company cross-check for this app (changes nothing) |
| `company list` | read | List the company profiles on this machine |
| `company migrate` | write | Move this machine's identity and company secrets into a company profile |
| `company new` | write | Create a company profile: ask the questions, then write it |
| `company show` | read | Show one company profile, with its secrets masked |
| `doctor` | read | Check tools, settings and credentials for this project |
| `features` | read | Show effective project features and configuration gaps |
| `guide` | read | How an app should do what every app has to do, filled in with your studio's details |
| `init` | write | Link this app folder to mkit (mkit.toml + launchers) |
| `manual` | read | What only Play Console or App Store Connect can do (no API), as a checklist |
| `schema` | read | Input schema and details of one command |
| `self status` | read | The engine's version, how it was installed, and whether a newer one exists |
| `self update` | write | Update mkit: pull an editable checkout, or name the upgrade command |
| `use apply` | write | Preview or write the chosen feature set |
| `use explain` | read | Explain the winning selection for one feature |
| `use list` | read | List feature IDs or frozen presets |
| `use questions` | read | Get one level of paged choices for the owner |
| `use update` | write | Review catalog changes and migrate project selections |
| `use validate` | read | Check feature selection and required tables offline |

### mkit commands

`read`

Every registered command. In JSON mode each entry carries a JSON Schema of its input, so an agent can build a valid call without reading help text.

```
mkit commands
```

Examples:

```
mkit commands
mkit commands --json
```

### mkit company bind

`write`

Project selection with `[use]` is `core.use`.

Writes company = "<id>" at the top of mkit.toml, shows the diff, and raises requires to 0.11.0 so an older engine, which would ignore the binding, refuses the app. Then runs every cross-check and reports the ones that fail; a failing check blocks the app's other commands until the profile or the app is fixed. --dry-run only shows the diff.

```
mkit company bind <id> [--force]
```

| Argument | What |
|---|---|
| `id` | company id |
| `--force` | move an app that is bound to another company |

Examples:

```
mkit company bind acme
mkit company bind acme --dry-run
```

### mkit company check

`read`

Project selection with `[use]` is `core.use`.

Checks, from files and the keys this app would use, that nothing of another company is in play: the package starts with a prefix of the company, the Play and Firebase service-account keys belong to its projects, the Firebase project in mkit.toml, firebase.json and .firebaserc is one of its, the Play Console account and developer and the house rules folder are its own. Each mismatch says what and where the value came from. allow_foreign in mkit.toml names exceptions; they are listed here and in every report. Exit 1 when a check fails. These checks also run before any command that writes or releases.

```
mkit company check
```

Examples:

```
mkit company check
mkit company check --json
```

### mkit company list

`read`

Project selection with `[use]` is `core.use`.

Each profile lives in ~/.mkit/companies/<id>.toml with its secrets in <id>.env. Inside an app folder it also says which company the app names. Works with no binding: it is discovery.

```
mkit company list
```

Examples:

```
mkit company list
mkit company list --json
```

### mkit company migrate

`write`

Project selection with `[use]` is `core.use`.

For a machine that holds one company today. Moves the [studio], [about] and [support] tables and guide house_dir from ~/.mkit/config.toml into ~/.mkit/companies/<id>.toml, and the Play, App Store Connect, Firebase and Telegram secrets from ~/.mkit/.env into <id>.env. The machine files keep tool preferences. Without --write it lists field names only (no values) and changes nothing. The Google project ids found in the moved keys are listed too. Only the ones named with --trust-project go into [google] projects; the rest stay out and are listed as untrusted, so a key of another company is flagged by `company check` instead of being accepted. A relative house folder becomes an absolute path. With --write it first copies both machine files to ~/.mkit/backups/ (private), builds every new file aside and checks it, and only then moves them in; if that fails the machine files are put back. Afterwards every app needs `mkit company bind <id>`.

```
mkit company migrate [--from-machine FROM_MACHINE] [--name NAME] [--prefix PREFIX...] [--trust-project TRUST_PROJECT...] [--write]
```

| Argument | What |
|---|---|
| `--from-machine` | the id of the company to create from what the machine holds today |
| `--name` | company name, when the machine config has no studio.name |
| `--prefix` | package prefixes of the company, for example com.example |
| `--trust-project` | Google project id this company owns, taken into [google] projects (several ids after one flag, or comma separated) |
| `--write` | do it (without it only the field names are listed) |

Examples:

```
mkit company migrate --from-machine acme
mkit company migrate --from-machine acme --prefix com.example --write
mkit company migrate --from-machine acme --prefix com.example --trust-project acme-prod --write
```

### mkit company new

`write`

Project selection with `[use]` is `core.use`.

Without --write it changes nothing: with --json it returns the questions in the style of `use questions` (pages of options, each with id, label, help, required), plus the profile the answers so far would make. Ask the owner each question, then run it again with --set for every answer and --write. Add the secrets to the .env beside the profile yourself, or move them from the machine with `company migrate`.

```
mkit company new <id> [--set SET...] [--write]
```

| Argument | What |
|---|---|
| `id` | company id: lower case letters, digits, - and _ |
| `--set` | answers as KEY=VALUE; a list takes comma separated values |
| `--write` | write the profile (without it the questions and a preview are shown) |

Examples:

```
mkit company new acme --json
mkit company new acme --set name="Acme Apps" packages.prefixes=com.example --write
```

### mkit company show

`read`

Project selection with `[use]` is `core.use`.

Prints the identity of the profile and the NAMES of its secrets. A secret is shown as *** with, for a service account, only the project and the account email it belongs to. Nothing that signs a request is ever printed.

```
mkit company show <id>
```

| Argument | What |
|---|---|
| `id` | company id |

Examples:

```
mkit company show acme
```

### mkit doctor

`read`

Project selection with `[use]` is `core.doctor`.

Check tools, settings and credentials for this project

```
mkit doctor
```

Examples:

```
mkit doctor
mkit doctor --json
```

### mkit features

`read`

Project selection with `[use]` is `core.features`.

Show effective project features and configuration gaps

```
mkit features
```

### mkit guide

`read`

How an app should do what every app has to do, filled in with your studio's details

```
mkit guide [name] [--anyway] [--raw]
```

| Argument | What |
|---|---|
| `name` | which guide; leave it out for the list (one of setup, about, review, pro, update, aso, support, ui, store, art, news, branches) |
| `--anyway` | read the full reference regardless of project selection |
| `--raw` | the guide as written, placeholders and all |

Examples:

```
mkit guide
mkit guide about
mkit guide review --json
mkit guide about --raw
```

### mkit init

`write`

Project selection with `[use]` is `core.init`.

Link this app folder to mkit (mkit.toml + launchers)

```
mkit init [path] [--kind KIND] [--preset PRESET] [--package PACKAGE] [--name NAME] [--force]
```

| Argument | What |
|---|---|
| `path` | app folder (default: current folder) |
| `--kind` | override the detected kind (one of flutter, android, android-wear) |
| `--preset` | start with a named preset or full |
| `--package` | override the detected package id |
| `--name` | override the detected app name |
| `--force` | overwrite existing mkit.toml and launchers |

Examples:

```
mkit init
mkit init ../my_app --name MyApp
mkit init --dry-run
```

### mkit manual

`read`

In an app folder, only the stores it has switched on; anywhere else, both.

```
mkit manual
```

Examples:

```
mkit manual
mkit manual --json
```

### mkit schema

`read`

Input schema and details of one command

```
mkit schema <name>
```

| Argument | What |
|---|---|
| `name` | command name, e.g. "deploy" or "listing plan" |

Examples:

```
mkit schema deploy --json
mkit schema listing plan
```

### mkit self status

`read`

The engine's version, how it was installed, and whether a newer one exists

```
mkit self status
```

### mkit self update

`write`

Update mkit: pull an editable checkout, or name the upgrade command

```
mkit self update
```

### mkit use apply

`write`

Project selection with `[use]` is `core.use`.

Preview or write the chosen feature set

```
mkit use apply [--select SELECT...] [--exclude EXCLUDE...] [--preset PRESET] [--company COMPANY] [--write]
```

| Argument | What |
|---|---|
| `--select` | selected IDs or trailing wildcards, space or comma separated, repeatable |
| `--exclude` | excluded IDs or trailing wildcards, space or comma separated, repeatable |
| `--preset` | frozen preset name or full |
| `--company` | company id to bind this app to (the answer to "Which company?") |
| `--write` | write the reviewed selection to mkit.toml |

### mkit use explain

`read`

Project selection with `[use]` is `core.use`.

Explain the winning selection for one feature

```
mkit use explain <id>
```

| Argument | What |
|---|---|
| `id` | feature ID |

### mkit use list

`read`

Project selection with `[use]` is `core.use`.

List feature IDs or frozen presets

```
mkit use list [level] [--presets]
```

| Argument | What |
|---|---|
| `level` | group or module |
| `--presets` | show presets and their contents |

### mkit use questions

`read`

Project selection with `[use]` is `core.use`.

Without a level, the first page set. On a machine with company profiles it also carries "company": the question "Which company?" with each profile and "New company". Ask it before any feature group; never choose the company from another project.

```
mkit use questions [--level LEVEL] [--for FOR]
```

| Argument | What |
|---|---|
| `--level` | group or module ID |
| `--for` | which choices to show (one of setup, update) (default setup) |

### mkit use update

`write`

Project selection with `[use]` is `core.use`.

Review catalog changes and migrate project selections

```
mkit use update [--select SELECT...] [--write]
```

| Argument | What |
|---|---|
| `--select` | selected IDs or trailing wildcards, space or comma separated, repeatable |
| `--write` | write the reviewed selection to mkit.toml |

### mkit use validate

`read`

Project selection with `[use]` is `core.use`.

Check feature selection and required tables offline

```
mkit use validate
```

## Other

| Command | Risk | What |
|---|---|---|
| `art build` | write | Draw the screenshots and feature graphic for each language |
| `art check` | read | Line counts of every language against the reference (text only, no images) |
| `art init` | write | Set up store art: the art folder, [art] in mkit.toml, .gitignore lines |
| `testflight builds` | read | Uploaded iOS builds, newest first, and whether testers can have them |
| `testflight notes` | publish | Set a build's What to Test from the what's new files |
| `testflight upload` | publish | Send a built IPA to TestFlight (the last one built, unless --ipa) |

### mkit art build

`write`, needs `[art]` in mkit.toml

Project selection with `[use]` is `store.art`.

Writes <art_dir>/screenshots/<code>/01_<slide>.png ... and <art_dir>/feature/<code>.png, the files `mkit listing plan --images-only` compares with Play. Nothing is uploaded.

```
mkit art build [codes] [--keep-pages]
```

| Argument | What |
|---|---|
| `codes` | listing codes (default: every captions file) |
| `--keep-pages` | keep the HTML pages and print where |

Examples:

```
mkit art build
mkit art build en ar
mkit art build en --keep-pages
```

### mkit art check

`read`, needs `[art]` in mkit.toml

Project selection with `[use]` is `store.art`.

Each caption block must wrap to as many lines as in the reference language and stay inside its box; each file must have the reference's keys, one [accent] per title and no dashes, arrows or bullets. The reference itself, when named, is held to its boxes and line caps (a pop title is at most two lines; a pill stays on the page). The pages are laid out in the browser but no image is made, so a translation can be fitted in seconds.

```
mkit art check [codes]
```

| Argument | What |
|---|---|
| `codes` | listing codes (default: every captions file) |

Examples:

```
mkit art check
mkit art check de ar ja
```

### mkit art init

`write`

Project selection with `[use]` is `store.art`.

Creates <dir>/shots/, <dir>/captions/en.json and <dir>/art.toml from the starter files, adds [art] to mkit.toml and keeps the built images out of git. Only what is missing is written.

```
mkit art init
```

Examples:

```
mkit art init
```

### mkit testflight builds

`read`, needs `[appstore]` in mkit.toml

Project selection with `[use]` is `release.testflight`.

Uploaded iOS builds, newest first, and whether testers can have them

```
mkit testflight builds [--limit LIMIT]
```

| Argument | What |
|---|---|
| `--limit` | how many (default 20) |

### mkit testflight notes

`publish`, needs `[appstore]` in mkit.toml

Project selection with `[use]` is `release.testflight`.

The same files Play's release notes come from ([store] whatsnew_dir), one per language, matched to the languages the app has on TestFlight.

```
mkit testflight notes [--build BUILD]
```

| Argument | What |
|---|---|
| `--build` | build number (default: this checkout's version code) |

Examples:

```
mkit testflight notes
mkit testflight notes --build 104
mkit testflight notes --dry-run
```

### mkit testflight upload

`publish`, needs `[appstore]` in mkit.toml

Project selection with `[use]` is `release.testflight`.

For an upload `mkit deploy` could not finish, without building again: the version and build number come from inside the IPA. --dry-run has App Store Connect validate the IPA and uploads nothing. What to Test is set with `mkit testflight notes` once the build is listed.

```
mkit testflight upload [--ipa IPA]
```

| Argument | What |
|---|---|
| `--ipa` | path to the .ipa (default: the newest in build/ios/ipa) |

Examples:

```
mkit testflight upload
mkit testflight upload --dry-run
```

## Command groups

- `art`: store screenshots and feature graphic, built from captures and captions
- `aso`: search rank, keyword research and listing impact
- `company`: Company profiles: keep each developer account's identity and keys apart
- `config`: the in-app update document (config/app)
- `datasafety`: the data safety declaration
- `firebase`: Firebase app settings (SHA fingerprints, google-services.json)
- `listing`: store listing text, images and contact details
- `prices`: Google Play's regional prices
- `products`: one-time products, their offers, and subscriptions
- `remoteconfig`: Firebase Remote Config template
- `reviews`: Play and App Store reviews: read and reply
- `self`: the mkit engine itself: version, updates
- `testers`: Google Groups on testing tracks
- `testflight`: TestFlight: builds, upload, What to Test
- `ui`: the shared UI kit: copy it into the app, check nothing was edited by hand
- `use`: Choose project features and review catalog changes
- `whatsnew`: release notes (what's new) files
