# Changelog

Every change is described here before it is released. Versions follow semantic
versioning (see CONTRIBUTING.md). An app states the oldest engine it works with
in `mkit.toml` (`requires = ">=0.3"`), and an older engine refuses to run for
it rather than doing the wrong thing.

## Unreleased

## 0.16.1 - 2026-12-23

Everything since 0.8.0. Existing projects keep working without changes: the new
tables and keys are all optional, except for the two changes listed first.

**Changed behaviour**

- `deploy`, `promote` and `rollout` no longer cancel changes that Play has in
  review. They stop with `CHANGES_IN_REVIEW` (exit 5) and commit nothing. Pass
  `--in-review cancel` to cancel the review and send everything again, which is
  what used to happen by itself.
- `mkit promote prod` first checks that the production track targets a country,
  and stops with exit 6 (`PRODUCTION_NO_COUNTRIES`) when it has none.

**Pick the features a project uses.** A `[use]` table in `mkit.toml` chooses
features by group, module or rule. `mkit features` shows what is on,
`mkit use apply --dry-run` previews a change and `mkit use update` reviews new
choices after an engine update. Without the table nothing changes. See
`mkit guide setup`.

**Company profiles.** One machine can hold the apps of several developer accounts
without mixing them. A profile is `~/.mkit/companies/<id>.toml` plus `<id>.env`,
and an app names it with `company = "<id>"`. Before a command touches a store,
Firebase or a key, mkit checks that the package, service accounts and projects
belong to that company, and refuses when they do not. New commands:
`mkit company list|show|new|bind|migrate|check`. A machine without a profile
behaves as before.

**A shared Jetpack Compose UI kit.** With a `[ui]` table, `mkit ui sync` copies the
kit into the app as source and `mkit ui check` finds hand edits (`--lint` adds UI
findings). It has rows, buttons, dialogs, sheets, notices, theme and language
pickers, an About page, update rows and a Pro page, and they adapt to big text and
small screens. An app can take single modules, or stay on an older kit with
`[ui] line`. A deploy stops when a synced kit file was edited by hand.

**Products and prices**

- Prices per country level (`[pricing.levels]`, `usd_by_level`) and exact local
  prices (`[product.prices]`, `[subscription.prices]`).
- Intro prices on a base plan: `intro_usd`, `intro_period`, `intro_id`.
- Offers that end at an exact price: `price_usd`, `price_usd_by_level`, `prices`.
- `state = "inactive"` switches a base plan off and keeps it off.
- `[pricing] ending = "9"`, in finer steps than `"99"`. Endings are now worked out
  from Play's exact conversion, so some prices differ by one step from 0.8.0.
  Read `mkit products plan` before you apply.

**Releases and builds**

- `mkit promote --notes whatsnew` takes the notes from the what's new files.
- `mkit promote` says "sent for review" when that is what happened, not "live".
- `app.dart_defines` reach every Flutter build mkit makes, and `app.flutter_sdk` pins
  the SDK it uses.
- `mkit firebase play-sha` finds the Play App Signing key by itself, and
  `mkit firebase sha-add --play` registers it.
- `--hold-review` stops with `HOLD_REVIEW_REFUSED` when Play does not allow it,
  and commits nothing.
- `mkit run -l` and `mkit logs`: Shift+R restarts at once on macOS and Linux.

**Guides.** New: `setup` and `branches`. `mkit guide ui` is now a full UI standard.

## 0.8.0 - 2026-12-11

**Hold a Play change before review.** The new global flag `--hold-review` (or
`[play] hold_review = true` in `mkit.toml`) commits every Play edit without
sending it for review: `listing apply`, `promote`, `deploy` and the rest save the
change, and it waits in Play Console > Publishing overview until you send it.
The output says "held: not sent for review", and the JSON result has
`held: true`.

**iOS, for Flutter apps.** This is the first public release with the App Store
in it. `[appstore]` in `mkit.toml` switches it on, beside or instead of `[play]`,
with one App Store Connect team API key for every app (`APP_STORE_CONNECT` in
`~/.mkit/.env`: `key_id`, `issuer_id`, `private_key`).

- `mkit deploy` releases to every store the app has switched on: Play as before,
  and TestFlight, with the what's new files set as What to Test. Every build runs
  before any upload, and the version bump is undone only while no store has the
  build. `--platform android|ios` releases to one store; `--dry-run` has App Store
  Connect validate the IPA without uploading it.
- `mkit deploy none` releases the version already in the file with no bump, to
  give one store the version the other already has.
- `mkit promote --platform ios` sends the newest processed TestFlight build (or
  `--build N`) to App Store review and writes What's New from what its testers
  were told. `[appstore] release = "manual"` holds the approved version for you to
  release by hand.
- `mkit status`, `mkit reviews list` and `mkit reviews reply` cover the App Store;
  every review now carries `store`.
- `mkit testflight builds`, `upload` and `notes`.
- `mkit run -i` runs the app on an iPhone (`-p`) or a booted simulator (`-e`).
  `mkit devices` lists iOS devices, and every row carries `platform`.
- `mkit doctor` checks the App Store Connect key, Xcode, the bundle id and team,
  and export compliance. `mkit manual` lists what only App Store Connect can do.
- On a Mac with no distribution certificate, mkit exports the archive itself with
  the App Store Connect key, so Xcode can use a cloud-managed certificate. When
  nothing may sign, deploy fails with `SIGNING`, Xcode's reasons and the ways to
  fix it.

**One store failing no longer stops the other.** When part of a command cannot
run, the rest goes ahead and that part is skipped with its reason (exit 7): a
failed iOS build still ships Android, nothing on TestFlight still promotes Play,
and `mkit status` still shows Play when App Store Connect cannot be read. Only
`--strict`, or a run left with nothing it can do, fails.

**Store art.** A pop page can stand on a photo: `photo` with `photo_tint` and
`photo_fade` on the hero, `photo_screen` to key the app's capture onto a phone's
green screen, photos on the feature graphic, and `shots = []` for a hero with no
phones. New `waves`, `radar`, `signals` and `contour` ornaments, plus `mascot_size`
and `mirror_pills`. The logo and name stay left to right on right-to-left pages.

**Prices.** `[pricing] ending = "99"` prices every region at its nearest 99 price,
and `"49/99"` also allows 49; rate-priced regions follow it too. Regions you do
not list keep their live prices, and `products plan` warns when Play prices
regions at a newer regions version than your file's. With an `ending`,
`whole_unit` currencies stay in whole units (INR at 97.5 is 99, never 97.99), and
currencies Play prices without decimals (JPY, KRW, HUF, VND, CLP and the like)
are treated as whole units on their own.

**Subscriptions with several base plans.** Repeat a `[[subscription]]` with the
same `id`, one entry per base plan (monthly and yearly, say). `products plan`
shows one subscription change listing its base plans and one trial change per
base plan; `apply` creates and activates them all. A free trial applied earlier
now follows its base plan into regions the plan gained since.

**ASO research.** Each market can set `exclude` (drop phrases holding these
words), `letters` (what autocomplete tries after each seed, for scripts other
than Latin) and `min_words`. Demand falls by a fixed step per extra letter, so
long phrases are no longer favoured. Install counts are read in the market's own
language and an unreadable one is left out instead of counted as zero; a phrase
that is a top-5 app's own title is marked `navigational`. `--market` runs save
`research-GL-YYYYMMDD.json`, so two runs on one day keep both.

**Guides.** `mkit guide ui` has a section on tap areas and press feedback: a
48dp touch area, no overlaps, and a ripple the shape of what you see.

**A guide for asking people to get Pro.** `mkit guide pro` covers the occasional
dialog that explains Pro's benefits to free users: when it may appear, how often,
what it says and in what order, the store rules on prices and trials, and the ways
out, `Not now` and `Don't ask again`.

**Fixes.** `mkit listing pull --out` creates the folder it names. `mkit self
status` no longer crashes on a branch that was never pushed. `mkit crashes`
showed no issues at all, because Play's error search answers nothing without a
time window; it now asks for the last 30 days (`--days`). A staged rollout keeps
the track's completed release beside it, so people outside the rollout keep
getting the old version instead of Play giving the staged one to everyone.
`listing plan` explains how to clear the Console task a language left on Play
but missing from the files keeps open.

## 0.5.0 — 2026-10-23

**An app can keep its own version of any guide.** A file named like the guide
in the app's repo — `docs/guides/about-screen.md`, `docs/guides/app-ui.md`, or
under `[guide] app_dir` — is added after the guide and the studio's own rules,
under *This app's own rules*, and wins over both. `[guide] replace = ["ui"]` in
the app's `mkit.toml` makes that file the whole guide. Placeholders work in it,
`{{app.name}}` included, and `mkit guide --json` reports `app` and `replaced`.

## 0.4.0 — 2026-10-23

**Guides.** `mkit guide` reads the guides every app follows — the About screen,
in-app review, in-app updates, ASO, support replies, app UI, the store folder,
store art, news notifications — filled in with your studio's details from
`[studio]`, `[about]` and `[support]` in `~/.mkit/config.toml` or an app's
`mkit.toml`. They ship inside the package, so they work offline. Anything not
set shows as ‹key› and is listed; `--raw` gives the guide as written.

- **The About screen is yours to shape.** `[about] parts` picks which of its
  nine parts an app has, and every line it says has an `[about]` key with a
  default.
- **Your own rules beside a guide.** A file of the same name in
  `[guide] house_dir` is appended under *This studio's own rules*, and wins
  where the two disagree.
- Five guides are new to this repo: about-screen, in-app-review, aso,
  support-replies and app-ui.

**`--dry-run` can no longer quietly make the change.** `mkit init --dry-run`
wrote every file it was meant to preview, and twelve other write-class commands
ignored the flag the same way: `bump` committed, `share` uploaded, `firebase
sha-add` changed the Firebase project. Commands now declare whether they
support a dry run, and the CLI refuses `--dry-run` for any that do not — exit 2,
`NO_DRY_RUN` — before anything runs. `init` and `bump` preview for real. Every
publish-class command already honoured it and still does.

- `mkit commands --json` reports `dry_run` per command, so an agent can tell in
  advance which commands it can rehearse.

## 0.3.1 — first public release

mkit shipped a small studio's Android apps for a year before this; this is that
tool, with the studio's own house style and private services taken out. What is
here is the engine.

**Release.** `mkit deploy` in one command: preflight, a commit for whatever was
already uncommitted, the version bump in its own commit, Firestore rules, the
release build, the upload with mapping and release notes, the in-app update
document, a Telegram message, and a push. A failure before Play accepts the
build undoes the bump commit — and only if it is still at HEAD, so it can never
drop someone else's work. `promote`, `rollout` and `share` move a build on from
there.

**Store.** The listing, what's new, screenshots, the feature graphic, data
safety and in-app products all live in the repo, in every language, with `plan`
showing the difference against Play before `apply` sends it. `mkit art build`
draws the screenshots from real device captures.

**Insight.** `stats`, `vitals`, `crashes`, `reviews`, and `aso rank` /
`aso score` for where an app sits in Play search.

**Firebase.** Firestore rules, Remote Config (`plan`, `apply`, `pull`,
`rollback`), and an in-app update document the app reads at startup.

**Devices.** `run` builds and installs on a phone or emulator, `logs` follows
just that app, `studio` opens the project in Android Studio.

**Getting started.** `mkit init` writes `mkit.toml` and a commented `.env`
naming every credential, where it comes from and how to encode it; an existing
`.env` is never replaced, not even with `--force`. `mkit doctor` says what is
configured, what is broken, and which store commands an app cannot run because
it has no file for them. `mkit manual` lists the Play Console steps that have no
API — including production access for a new personal account and App access
credentials for an app behind a sign-in.

**Staying current.** `mkit self status` says whether a newer release is on PyPI,
and `mkit self update` names the upgrade command for whichever of uv, pipx or
pip installed it.

**For agents.** JSON output off a terminal, one envelope per run, an exit code
per outcome, a risk class per command, and a confirmation that publish-class
commands will not run without.

**Built and tested** on Linux, macOS and Windows against Python 3.11 and 3.13,
with a check that the generated command reference matches the code on every
platform. Releases publish to PyPI from a version tag through trusted
publishing, with no token stored anywhere.
