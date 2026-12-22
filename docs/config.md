# mkit.toml reference

One file per app, at the app's root, committed. It says what the app is and
which features it uses. Secrets never go here.

## Choosing features

New projects start with `minimal-v1`. Keep the version requirement at the top
of the file, before any table. The selection comes only from this project.

```toml
requires = ">=0.10.0"

[app]
kind = "android"
package = "com.example.app"

[use]
catalog = 1
preset = "minimal-v1"
include = ["release.deploy.play", "release.checks.*", "ui.settings"]
exclude = ["release.checks.note-style"]

[play]
```

An empty `[use]` starts with essential discovery, setup and version information.
A group or module includes its descendants. `ui.rows` and `ui.rows.*` are
equivalent. Only a trailing `.*` is valid. The most specific explicit selector
wins over broader choices and the preset. Opposite choices at equal depth fail.
App kind limits compatible features. The store tables configure access, and each
release command uses only its selected and configured targets.

Read [the catalog](groups.md) or run `mkit use list --presets`. Presets and
wildcards are frozen to their revisions. Omitting catalog means revision 1.
Use `mkit guide setup` for the owner questionnaire. Preview a selection with
`mkit use apply --select ui.settings --dry-run`, then replace the last flag with
`--write`. Each supplied list replaces that list. Naming a preset resets both
lists unless supplied with it. The writer preserves comments, pins the catalog
and raises `requires`. `mkit use update --json` shows migrations and new choices.
Use `--yes` only for additions already covered by the preset. Other additions
need the owner's decision and an explicit `--write`. No setup command syncs files.

`release.git.snapshot` stages and commits all pending changes. With it off,
deploy requires a clean tree. `release.git.push` controls the final push.
`release.checks.notes-changed` and `release.checks.note-style` are independent
of store length limits. Firebase rules and update documents have separate
manual and deploy choices. Remote Config and signing fingerprints are separate.

For projects using `[use]`, select each operation you intend to run. Deploy
checks selected steps before committing changes. Rules need `[firebase]`,
`rules = true`, deployment inputs, the Firebase CLI and the service account.
The update document needs `firebase.update_doc` and the service account.
Notifications need `[notify.telegram]` and a valid Telegram credential.
Disabled steps stay silent. A step that only came with a preset (`full-v1`),
a parent ID or a wildcard, and has no table, is skipped and reported as "on but
not configured" instead of failing; only an ID you named exactly must have its
table. A table that is present but wrong (a misspelled setting or channel) is always
an error, never a skip. Run `mkit features` and `mkit use validate` to
see missing tables, composite command requirements, unsynced sources and
guide overrides that need feature markers. These commands run offline.
Run `mkit doctor` to check credentials and tools.

A pinned catalog rejects newer explicit IDs. Run `mkit use update` to
review them first. A renamed or split ID inherits the old selection,
including wildcard choices from its previous group. Engine maintenance
commands such as `mkit self update` work even if this app requires a newer version.

### Selecting Compose files

`ui.rows` selects design guidance. `ui.kit.rows` selects Kotlin source.
Android and Android Wear support Compose. Flutter supports guidance.
Use `mkit guide ui --anyway` for the complete reference.

```toml
requires = ">=0.10.0"

[app]
kind = "android"

[use]
catalog = 1
include = ["ui.kit.rows", "ui.kit.notice", "ui.lint", "ui.text.text-limit"]

[ui]
kit = "compose"

[ui.scope]
settings = ["app/src/main/java/example/settings/**/*.kt"]
```

This selection copies 12 files. See the [module graph](groups.md#compose-module-dependencies)
or run `mkit use questions --level ui.kit` for dependencies. Explicitly
excluding a required module fails with the dependency chain. Select
`ui.kit.previews` for previews or `ui.kit.*` for everything.
For previews, add `implementation("androidx.compose.ui:ui-tooling-preview")`
to the app module. The Compose BOM supplies the version. A debug-only
dependency leaves release builds unable to compile `KitPreviews.kt`.
`ui check` and `use validate` look for the dependency in the module's
Gradle file, including aliases from `gradle/libs.versions.toml`.

1. Review `mkit ui sync --dry-run` for additions, retained files, removals,
   edits and conflicts. A selection write alone never touches Kotlin.
2. Run `mkit ui sync` to apply the plan. Existing unowned destinations stop
   the sync. An edited destination also stops the sync. Move your changes
   aside or restore the generated copy from version control first.
   Every lock entry must match a file and hash shipped for that kit version.
   Only unchanged owned files are removed. Edited leftovers stay in place
   and leave the lock. After deselecting every module, use `mkit ui sync
   --cleanup --dry-run` and then `mkit ui sync --cleanup` to remove old copies.
3. Commit the generated files and `mkit-ui.lock`. Full kits retain the original
   lock bytes. Partial sync reads the original lock and writes format 2 with
   the requested IDs and the SHA-256 hashes of all files in the closure.
   It raises `requires` in `mkit.toml` to at least `>=0.10.0`. Commit that
   change with the lock. A failed sync restores the previous files.
4. Run `mkit ui check`. Owned files and selection coverage gate deploy.
   Unrelated files are ignored in projects using `[use]`. If a lock goes
   missing, restore it from version control before syncing.

`mkit ui check --lint` runs the selected lint rules when `ui.lint` is on.
The example checks text wrapping only. Each `[ui.scope]` entry names a list
of project-relative globs. Lint uses their union within the normal Kotlin
and English strings locations. Omit the table for the whole app module.
Lint is advisory and works without synced sources.

## Existing projects without [use]

A table switches a feature on. Leave it out and every step that uses it is
skipped without a word, because the app does not use it. If a table is there
but its credential is missing, a pipeline skips the step with a warning
(`--strict` makes that a failure) and a command asking for it directly exits
3 with the key to add.

Settings are layered, first match wins: command flags, `MKIT_*` environment
variables (`MKIT_APP_PACKAGE` for `app.package`), this file, the company profile
(see [Companies](#companies-several-developer-accounts-on-one-machine)),
`~/.mkit/config.toml`, built-in defaults. Without a company profile on the
machine there is no profile layer and nothing else changes.

```toml
requires = ">=0.2"            # oldest engine this app works with

[app]
name = "Tally"                # used in output and Telegram messages
kind = "flutter"              # flutter | android | android-wear
package = "com.example.app"
activity = ".MainActivity"    # optional
module = "app"                # native: Gradle module of the phone app
wear_module = "wear"          # android-wear: Gradle module of the watch app
version_file = "..."          # override: pubspec.yaml / version.properties / build.gradle(.kts)
signing = "key.properties"    # override where the release signing config is
java_home = "..."             # pin a JDK (default: first JDK 17-24 found)
flutter_sdk = "..."           # pin a Flutter SDK folder for this app (default: flutter on PATH)
dart_defines = { API_URL = "https://..." }  # Flutter: --dart-define values for every build (run, deploy, IPA)
studio = "..."                # pin Android Studio (default: the usual install paths)
debug_suffix = ".debug"       # optional: where debug builds install; read from Gradle when unset
log_tags = ["flutter:V"]      # logcat filter for run -l and logs; empty = whole logcat
push_after_deploy = true      # push the release commits when deploy finishes (default true)

[play]                        # Google Play: upload, tracks, listing, products, reviews, vitals
internal_testing_url = "..."  # shown in the deploy message
upload_timeout = 600          # seconds per upload request
upload_chunk_mb = 4
hold_review = false           # true: every Play commit waits in Publishing overview until you send it (same as --hold-review)
reports_bucket = "..."        # override MKIT_PLAY_REPORTS_BUCKET for this app

[appstore]                    # iOS (Flutter apps): TestFlight, App Store review, reviews
bundle_id = "com.example.app" # default: the Runner target's PRODUCT_BUNDLE_IDENTIFIER in Xcode
team_id = "ABCDE12345"        # default: the Xcode project's DEVELOPMENT_TEAM
release = "after_approval"    # or "manual": the approved version waits for Release in App Store Connect
wait_minutes = 10             # how long deploy waits for the build to be listed, to set What to Test
export_options = "..."        # optional: the app's own ExportOptions.plist (default: automatic signing)

[store]                       # store files kept in the repo
listing_dir = "store/listing"       # <code>.md: three fenced blocks (title, short, full); default docs/store-listing
art_dir = "store"                     # feature/<code>.png, screenshots/<code>/, wear/<code>/
icon = "store/icon.png"               # 512x512 PNG (default art_dir/icon.png); may point at android/app/src/main/ic_launcher-playstore.png
whatsnew_dir = "distribution/whatsnew" # whatsnew-<play-locale>, 500 characters max
datasafety = "store/datasafety.csv"   # built by `datasafety build`, see below
products = "store/products.toml"      # in-app products and subscriptions
backup_dir = "console"                # where `listing pull` writes backups
# Optional, for apps that keep one set of art rather than one per language:
feature = "console/assets/feature-1024x500.png"   # one feature graphic for every language
screenshots = "console/assets/screenshots/phone"  # one screenshots folder for every language
wear_screenshots = "console/assets/screenshots/wear"
art_locales = ["en-US"]               # only these listings get art; the others inherit it

[store.locales]               # listing file code -> Play locale(s)
en = ["en-US"]
es = ["es-419", "es-ES"]      # one text, two listings

[store.details]               # optional: contactEmail, contactWebsite, contactPhone, defaultLanguage

[firebase]                    # this app's Firebase project
project = "my-project"        # must match the Firebase service account's project
rules = true                  # deploy firestore.rules / indexes before each build
update_doc = "config/app"     # the in-app update document written after each release
remote_config = "remoteconfig.template.json"
deploy = ["firestore:rules"]  # override what `rules` deploys

[notify.telegram]             # Telegram message after deploy and promote

[aso]
keywords = "console/aso/keywords.toml"
results_dir = "console/aso"   # default: next to the keywords file

[art]                         # store art: mkit art init / check / build (docs/store-art.md)
dir = "store/art"             # default: shots/, captions/<code>.json, art.toml
out = "store"                 # default: [store] art_dir, where mkit listing reads images
browser = "..."               # override: a Chromium to draw with (default: Edge or Chrome)

[hooks]                       # this app's own scripts, run at fixed points
pre_deploy = "python console/check.py"
post_build = "..."
post_deploy = "..."
post_promote = "..."

[ui]                          # the shared UI kit, copied in as source (mkit ui sync / check)
kit = "compose"               # which kit; only "compose" exists so far
kit_dir = "app/src/main/java/mkit/ui"   # where the kit files go, must end in mkit/ui (default: <app.module>/src/main/java/mkit/ui)
theme_dir = "app/src/main/java/com/example/app/ui/theme"   # optional: the one folder where Color(0x...) is allowed
# line = "0.4.9"              # optional: pin a kit line in place of the newest kit (full kit only)

[safety]                      # usually in ~/.mkit/config.toml, for every app
no_prompt = ["deploy", "promote"]  # a person at a terminal is not asked to type the name
```

Without `[use]`, `[ui]` switches on the shared UI kit. Without the table, `mkit ui sync` and `mkit ui check` stop with
`FEATURE_OFF`. `mkit ui sync` copies the kit's `.kt` files into `kit_dir` under a generated-file header and
writes `mkit-ui.lock` beside `mkit.toml` (the kit version and a sha256 per file; commit it). `kit_dir` and
`theme_dir` are folders inside the app, relative to `mkit.toml`; `kit_dir` must end in `mkit/ui`. The kit folder is generated: change a kit
file in mkit and sync again, never in the app. `mkit ui check` fails (exit 1) on a hand-edited, missing or
extra file in `kit_dir`; with `--lint` it also lists, as warnings, `file:line  rule  message` for Kotlin
under `src/main/java` and em dashes in `res/values/strings.xml`. `Color(0x...)` is allowed only under
`theme_dir`. A line (or the line after a `// mkit-ui: data` comment) with `maxLines` or
`TextOverflow.Ellipsis` is accepted when it shows user data.

`line` pins the app to a kit line: a full copy of an older kit that mkit keeps in
`src/mkit/data/ui/lines/<kit>/<line>/`, for an app that takes one change without the
releases in between (lines 0.4.9 and 0.4.10 are kit 0.4.8 with a 56 or a 48 page bar). `mkit ui sync` then copies
that line, `mkit ui check` and the deploy gate verify the files against it, and being older than
the newest kit is only a remark, not a warning. A line serves the full kit, so it cannot be
combined with a `[use]` kit selection. An unknown line stops with `BAD_CONFIG`. Remove the key
and sync to follow the newest kit again.

`safety.no_prompt` only drops the typed confirmation for a person at a
terminal; the command still prints what it is about to change. Off a terminal
(an agent, a script) those commands still refuse without `--yes --confirm`.

## Companies (several developer accounts on one machine)

One machine can run the apps of several companies, each with its own developer
account, keys, Firebase projects and house rules. No identity, account, key,
rule or project of one company is ever used for an app of another, even when a
setting is missing or wrong: mkit fails closed.

Each company is two files in `~/.mkit/companies/` (or `$MKIT_HOME/companies/`):

- `<id>.toml`: identity, no secrets.
- `<id>.env`: its secrets (the Play, Firebase and App Store Connect keys,
  Telegram, the Play reports bucket), in the same `.env` format as always.

```toml
# ~/.mkit/companies/acme.toml
name = "Acme Apps"                  # shown as "company: Acme Apps (acme)" before every write and release

[studio]                            # what [studio] holds on a machine without profiles
name = "Acme Apps"
email = "hello@example.com"
play_developer_id = "1234567890123456789"

[about]                             # optional: the About wording ([about], [support] work as above)
[guide]
house_dir = "~/acme/house"          # this company's own guide rules; without it a guide has none

[play]
console_account = "dev@example.com" # the Google account of its Play Console
console_developer = "Acme Apps"     # developer name or id, when the account has several

[google]
projects = ["acme-prod", "acme-dev"]  # the Firebase and Cloud project ids it owns

[packages]
prefixes = ["com.example"]          # every app starts with one (whole segments: com.example.app, not com.examplefoo)

[appstore]                          # needed for any App Store Connect key
issuer_ids = ["00000000-0000-0000-0000-000000000000"]
team_ids = ["ABCDE12345"]           # optional: the Apple teams; when listed, an app's team must be one of them

[telegram]                          # optional
chat_ids = ["-1001234567890"]       # the chats this company may write to

```

An app names its company at the top of its `mkit.toml`, never inferred from the
app, folder, shell or last command:

```toml
requires = ">=0.11.0"
company = "acme"
allow_foreign = []                  # named exceptions, see below
```

`mkit company bind <id>` writes it, shows the diff and raises `requires` to
0.11.0, so an older engine (which would ignore `company`) refuses the app.

**What changes once any profile exists**

| Layer | Meaning |
|---|---|
| `MKIT_*` environment | for an identity key it must equal what the project or company says, or it is refused (`ENV_FOREIGN`) |
| the app's `mkit.toml` | |
| the company profile | any key; this is where identity lives |
| `~/.mkit/config.toml` | an allowlist of tool preferences only (see below). Never identity, signing or a target |
| defaults | |

Identity keys are `[studio]`, `[about]`, `[support]`, `guide.house_dir`, and the
Play Console account and developer. They come from the app or
its own profile only. The machine `.env` stops supplying company secrets:
they come from the environment, the app's `.env` or `<id>.env`. The default
house rules in the engine checkout are off.

The machine file keeps only these keys: `safety.*`, `art.browser`, `app.java_home`, `app.flutter_sdk` and the `play.upload_*`
tuning keys. Everything else in it (signing, `app.*`, the package, Firebase,
`[studio]`, hooks, the Play app id) is dropped, so it can never reach an app of
another company. A machine with no profile reads the whole file as before. The
machine `.env` is not opened at all for a company secret.

**The companies folder fails closed.** Any `.toml` or `.env` in it that is badly
named (`Acme.toml`, `.env`), unreadable, not UTF-8, not valid TOML, or whose `id`
differs from its file name stops every command with `BAD_COMPANY_PROFILES`; it
never counts as "no profiles". `mkit company list`, `show` and `check` print each
problem. Files with other extensions are ignored.

An app with no `company` on such a machine is refused (`NO_COMPANY`, with the
fix `mkit company bind <id>`) by every command that touches identity, accounts,
keys, Firebase, a store, a release or the guides. Discovery and setup still
work: `doctor`, `features`, `commands`, `use ...`, `guide setup`, `guide branches`, the local
development commands and `company ...`. An unknown company id is an error.

**Cross-checks.** Before any such command does its work (so before a release
bumps, snapshots or uploads, and before any network write), mkit checks the
app against its company. Each mismatch says what, and where the value came from:

- the package (`app.package`, `play.package`) starts with a package prefix, whatever
  its source: the app, the environment or the profile itself
- the iOS bundle id (`appstore.bundle_id`, or the one the Xcode project or the
  Android package gives) starts with a package prefix; the Apple team
  (`appstore.team_id`) is in `[appstore] team_ids` when the profile lists them
- the Play, Firebase keys: `project_id` and the project of `client_email` are in
  `[google] projects`
- an App Store Connect key in use by an app with `[appstore]` names an issuer in
  `[appstore] issuer_ids`. A profile with no list refuses every App Store Connect
  command (`NO_APPSTORE_ISSUERS`): add the issuer id there
- Telegram: a `MKIT_TELEGRAM_*` from the shell replaces the company's own only when
  its chat id is in `[telegram] chat_ids`; otherwise it is ignored (doctor and
  `company check` say so) and the app or company `.env` is used. When the profile
  lists chat ids, the chat in use must be in the list
- the Play reports bucket (from `play.reports_bucket`, `MKIT_PLAY_REPORTS_BUCKET` or
  `PLAY_REPORTS_BUCKET`, the same lookup `stats` uses) is `pubsite_prod_<id>` or
  `pubsite_prod_rev_<id>` of the company's Play developer; any other name fails
- the Firebase project in `mkit.toml`, `firebase.json`, `.firebaserc` and every
  `google-services.json` under the app module (`app.module`, `app.wear_module`, and
  `android/` for Flutter), variant and flavor folders included, is in
  `[google] projects`. A file that cannot be read fails
- console.account, console.developer and `studio.play_developer_id` of the app
  are the company's
- `guide.house_dir` is the company's

A value from the environment is checked as well as one from the file. Case is
ignored for emails, hostnames and package ids only; names, ids and paths are exact.
The credential files a check reads are the ones the command then uses: each key is
read once per command.

A child process (a build, a hook) on such a machine inherits the shell environment
without any credential: Google, Firebase, App Store, Telegram and `MKIT_*` secrets,
`ORG_GRADLE_PROJECT_*` properties whose name has password, pass, key, store, secret
or token in it, and the usual signing names (`KEYSTORE_PASSWORD`, `KEY_PASSWORD`...).
App-prefixed build variables stay. A bound app's Firebase key reaches a child as a
private copy of the key the checks read. Once mkit has seen the profiles in a run,
deleting the folder does not bring the full environment back. Two different numeric
Play developer ids in one profile (`play.console_developer` and
`studio.play_developer_id`) are a `COMPANY_CONFLICT`. A profile or `.env` that is a
link is refused. With `[appstore] team_ids`, an IPA signed for another team is refused.

`bump` needs a company and passes the cross-checks. `mkit gradle` runs without them
only for local tasks (`assemble*`, `compile*`, `test*`, `lint*`, `clean`, `build`,
`tasks`, `help`, `dependencies`, `projects`, with plain logging flags); any other
task, and any with publish, upload or distribution in its name, is gated like a release.
`allow_foreign` names exceptions, one exact field and value each, for example
`allow_foreign = ["package=com.other.app", "firebase.project=shared-proj"]`.
Fields: `package`, `bundle_id`, `team_id`, `telegram.chat_id`, `play_key.project_id`, `play_key.client_email`,
`firebase_key.project_id`, `firebase_key.client_email`, `app_store_key.issuer_id`,
`play.reports_bucket`, `firebase.project`, `firebaserc`, `firebase.json`,
`google-services.json`, `console.account`, `console.developer`,
`studio.play_developer_id`, `guide.house_dir`. An allowed exception is shown on
every report and header; `mkit company check` lists entries that matched nothing.

Error codes: `NO_COMPANY` (no binding), `UNKNOWN_COMPANY`, `COMPANY_MISMATCH` (a
check failed), `NO_APPSTORE_ISSUERS` (an App Store Connect key and no issuer list),
`BAD_COMPANY_PROFILES` (a bad file in the companies folder), `COMPANY_CONFLICT`, `IPA_TEAM_UNKNOWN`, `ENV_FOREIGN`, `FLAG_FOREIGN`.
`mkit features --json` lists an environment value the company refused under
`rejected_overrides`, apart from the effective `identity`.

Reports: write and release commands print `company: Acme Apps (acme)  app:
com.example.app` first, every JSON envelope carries `company`, and
`mkit features --json` shows the company with where each identity value came from.

**Commands**

```
mkit company list                          profiles, and which one this app names
mkit company show <id>                     one profile; secrets are shown as ***
mkit company new <id> [--set K=V ...]      the questions (--json), then --write
mkit company bind <id> [--dry-run]         write company = "<id>" with its diff
mkit company migrate --from-machine <id>   move today's identity and secrets (preview first)
mkit company check                         every cross-check for this app; exit 1 on a failure
```

**A machine with one company today.** `mkit company migrate --from-machine acme
--prefix com.example` lists, by field name, what would move and changes nothing.
Run it again with `--write`: it copies `config.toml` and `.env` to
`~/.mkit/backups/company-acme-<time>/`, moves `[studio]`, `[about]`, `[support]`,
`guide.house_dir` into `acme.toml`, the company
secrets into `acme.env`, and the Google projects named by the moved keys into
`[google] projects`. Then in each app run `mkit company bind acme` and
`mkit company check`. A machine with no profile behaves as it always did.

## Studio details (mkit guide)

`mkit guide <name>` fills its guides in from these. They are the same for every
app, so they usually live in `~/.mkit/config.toml`; an app's `mkit.toml` wins
where it differs. On a machine with company profiles they live in each
company's profile instead (see Companies above). Anything a guide needs and you have not set shows as ‹key›,
and the command lists them.

```toml
[studio]
name = "Acme Apps"
tagline = "Small tools, done properly."
email = "hello@acme.dev"            # users and clients write here
website = "https://acme.dev"
privacy_url = "https://acme.dev/privacy"
terms_url = "https://acme.dev/terms"
play_developer_id = "1234567890123456789"   # the id in your Play developer page URL
developer = "Ada Example"
developer_role = "Mobile app developer at Acme Apps"
portfolio = "https://ada.example"
photo = "https://github.com/ada-example.png?size=460"

[about]                       # the About screen (mkit guide about)
# The parts it has, in this order; leave one out to drop it. Default: all nine.
parts = ["mark", "name", "version", "what", "rating", "maker", "ask", "more_apps", "footer"]
# Its words; <App> stands for the app's name. Each has a default.
rating_heading = "Enjoying <App>?"
rating_line = "Rate it on Google Play and support our work."
maker_heading = "Meet the developer"
ask = "We design and build mobile apps. <App> is one of ours. If you have one in mind, tell us about it."
email_button = "Start a project"
website_button = "Website"
more_heading = "More from us"
more_line = "Everything we have on the store, in one place."

[support]                     # replies to users (mkit guide support)
signoff = "The <App> team"    # the line above the email address

[guide]
house_dir = "~/studio/house"  # this studio's own rules, one file per guide
# In an app's mkit.toml:
# app_dir = "docs/guides"     # this app's own rules (the default)
# replace = ["ui"]            # guides this app does its own way, start to finish
```

A guide is read in three layers, each winning over the one before:

1. **The guide** — the same for everyone.
2. **The studio's rules** — `house_dir/<file>`: its worked examples, a look its
   apps share, a rule it chose differently. Appended under *This studio's own
   rules*. Without `house_dir`, mkit looks in `docs/house/` beside its own
   source checkout.
3. **The app's rules** — `<app>/docs/guides/<file>` in the app's own repo, or
   `app_dir`. Appended last, under *This app's own rules*: its own layout idea,
   a part it does differently, the components to use. An app that lists the
   guide in `replace` uses its file alone, and neither layer above is read.

The file is named like the guide's: `about-screen.md`, `ui-standard.md`,
`in-app-review.md` — `mkit guide` lists them. Placeholders work in all three,
`{{app.name}}` included.

## Store listing file

`listing_dir/<code>.md`, any text around three fenced blocks:

````markdown
## Title
```
Tally: Family Shopping List
```
## Short description
```
One shared list for the whole family, synced as you shop.
```
## Full description
```
...
```
````

## Data safety

Play's data safety form is 782 questions, and the API takes the same CSV the
Console's import accepts. There is no API that reads the current answers back -
`applications.dataSafety` is POST only - so the declaration lives in the repo,
next to the code it describes.

The question set ships with the engine. An app declares only its answers:

```toml
[store]
datasafety = "docs/data-safety/myapp.csv"   # where `datasafety build` writes it

[datasafety]
collects             = true    # does the app collect or share any of the types below
encrypted_in_transit = true    # default true
deletion             = "no"    # "yes" | "no" | "auto"; how a user can ask for deletion
account_creation     = "none"  # "none" | "password" | "other_auth" |
                               # "password_other_auth" | "oauth" | "other"; a list is fine
outside_app_accounts = false   # default false; only asked when account_creation = "none"
account_deletion_url = ""      # a page for deleting an account: Play requires it
                               # whenever account_creation is not "none"
deletion_url         = ""      # a page for deleting data: required with deletion = "yes"

[datasafety.collected]
# data type = the purposes it is collected for. A type left out is declared
# as NOT collected - the file says what the app does, nothing is true by omission.
crash_logs       = ["app_functionality", "analytics"]
diagnostics      = ["app_functionality", "analytics"]
app_interactions = ["analytics"]
device_ids       = ["app_functionality", "analytics"]
```

Purposes: `app_functionality`, `analytics`, `developer_communications`,
`fraud_prevention`, `advertising`, `personalization`, `account_management`.

`mkit datasafety types` lists every data type with the names it answers to - a
short alias, the name from Play's own label, and the raw `PSL_` id all work, so
there is nothing to guess.

A type that is shared, ephemeral, or that the user can turn off takes the long
form instead of a bare list:

```toml
[datasafety.collected.photos]
purposes  = ["app_functionality"]
shared    = ["analytics"]   # also shared with others, for these purposes
collected = false           # only shared (straight from the device to a third
                            # party); default true: sent off the device is collected
ephemeral = true            # processed in memory, never stored; default false
optional  = true            # the user can opt out in the app; default false
```

Then:

```
mkit datasafety build     # write the CSV from the answers above
mkit datasafety check     # nothing REQUIRED left blank
mkit datasafety apply     # upload it (replaces what Play holds; asks first)
```

Google handles some things the app never sees, and those are not declared:
purchases made through Play Billing, and the platform's own backup. A
permission is not collection either - an app that asks for location to scan for
Bluetooth devices, and never reads a location, does not declare location.

**The declaration is what Play publishes and holds the developer to**, so it
follows the code: an SDK added is a line added here. To see what Play holds
right now, export it from the Console (`mkit manual` names the page) - nothing
else can read it back.

## products.toml

```toml
regions_version = "2022/02"

[pricing]
pin_nominal = ["USD", "EUR", "GBP"]   # 4.99 stays 4.99 in these currencies
whole_unit = ["INR", "BDT"]           # prices like 499, not 4.99
[pricing.rates]                        # units per USD; refresh by hand
INR = 94.79
[pricing.regions]                      # currency -> regions priced explicitly
INR = ["IN"]

[[product]]
id = "pro_lifetime"
usd = 4.99
title = "Pro"
description = "One payment, Pro forever."

[[product.offer]]                      # a discount offer on the product above
id           = "launch"                # offerId: a-z, 0-9, hyphens; starts with a letter or digit
discount_pct = 50                      # 1..99 percent off, in every region the product sells in
start        = "2026-11-01"            # optional; UTC midnight (a full ISO datetime also works)
end          = "2026-12-31"            # required; after start
tags         = ["launch"]              # optional offer tags the billing library returns
# purchase_option = "buy"              # optional; default below

[[subscription]]
id = "pro_monthly"
base_plan = "monthly"
period = "P1M"
usd = 0.99
grace = "P7D"
account_hold = "P30D"
title = "Pro, monthly"
description = "Cancel any time."
benefits = ["Unlimited layouts"]
trial = "P3D"                         # optional: free for 3 days first (P7D, P1W, P1M ...)
trial_id = "free-trial"               # optional offer id, default free-trial
intro_usd = 0.49                      # optional: first period at this USD price (see Intro price)
intro_period = "P1M"                  # how long the intro price lasts (P1W, P1M, P3M, P1Y ...)
intro_id = "intro"                    # optional offer id, default intro
```

One subscription can have several base plans (monthly and yearly, say): repeat
the `[[subscription]]` with the same `id`, one entry per base plan, each with its
own `base_plan`, `period`, `usd`, `grace`, `account_hold`, `trial`, `trial_id`, `intro_usd`,
`intro_period` and `intro_id`.

```toml
[[subscription]]
id = "ai_plan"
base_plan = "monthly"
period = "P1M"
usd = 2.99
title = "AI"
trial = "P3D"

[[subscription]]
id = "ai_plan"
base_plan = "yearly"
period = "P1Y"
usd = 19.99
title = "AI"
trial = "P3D"
```

The entries are merged into one subscription. Everything that is not
per base plan (`title`, `description`, `benefits`, `language`, `listings`) has to
be the same in every entry, or the file is refused with the name of the field that
differs. A `base_plan` id can appear once per subscription. `plan` shows one
`subscription` change that lists its base plans, then one trial change per base plan
(`ai_plan/monthly/free-trial`; Play keeps offers per base plan, so two plans can
both have a `free-trial`). `apply` creates the subscription once with all its base
plans, activates each, then creates each trial. A base plan added to the file later
is added to the Play subscription and activated; base plans already on Play keep
their prices as for any other subscription.

Every local price is the smallest amount ending in 99 worth at least the USD
anchor. A product or subscription is sold in every region Play sells in:
a region not listed keeps the price it already has on Play, or, where Play
does not sell it yet, gets Play's own conversion of the USD price (held at
the nominal amount in the `pin_nominal` currencies). Play's "other regions"
price only reaches markets it adds later, so each region is sent.
`products apply` never deletes anything: not products, not offers, not
regions.

`ending` under `[pricing]` prices every region from the file instead: Play's
conversion of the USD price, rounded up to the next price with that ending,
nominal in the `pin_nominal` currencies. `"99"`: `3.79` to `3.99`, `110` to
`199` (whole units from 100 up). `"49/99"` also allows 49, so the price stays
closer to the conversion: `1.39` to `1.49`, `110` to `149`, `1400` to `1449`,
and from 10,000 up 499 or 999 (`18000` to `18499`). `"9"` is the next price
ending in 9 at the amount's own scale, with finer steps: x.x9 under 10, x.49 or
x.99 under 100, then ...9, ...99 and ...999 (`0.97` to `0.99`, `1.71` to `1.79`,
`103` to `119`, `1480` to `1499`). It never goes below the conversion and never
ends in 09 (`1.02` to `1.19`, `401` to `419`). It replaces what Play
charges now, so `plan` lists every region that moves. `pin_nominal` currencies
keep the USD number as is (`1.99` stays `1.99`). `whole_unit` currencies stay in
whole units with an ending, so INR at `97.5` is `99` (never `97.99`), `46.2` is
`49` under `"49/99"`, and `110` is `149` (or `199` under `"99"`). Currencies
Play prices without decimals (JPY, KRW, HUF, VND, CLP and the like) are treated
as `whole_unit` automatically: JPY `350` is `399`. The conversion is compared
exactly, never rounded to the cent first (`0.891` is above `0.89`, so `"9"` gives
`0.99`), and a price that would pass the end of its tier takes the next tier's
ending (`99.999` is `119` under `"9"`, `199` under `"99"`, not `100.49`).
Play's highest price per currency is respected: KRW tops out at 600,000, so a
price the ending would push past it (`600999`) steps down to the largest price
with the ending that fits (`599999`), and `plan` warns. The limits known are in
`MAX_PRICE` in `cloud/money.py`. Under `"9"` a whole-unit
price is 9, 19 ... 99 below 100, and from 100 up the same as for other currencies
(`97.5` is `99`, `103` is `119`, `350` is `359`).

With `"9"` two things differ. Every product is scaled from Play's conversion of
$100, tax included, instead of its own conversion, because Play prices small
amounts to its own price points (Kenya: $0.99 is 100 shillings, $4.99 is 800),
so every product gets the same rate. The scaling is exact (no float, no early
rounding): a reference of 89.90 euros for $100 makes $0.99 worth 0.89001, which
is `0.99`, not `0.89`. And USD is the anchor price: it keeps the
file's number even with `pin_nominal = []`, and the EUR price for markets Play
adds later is that same number when there is no EUR rate. The other endings still
need a USD rate when nothing is pinned. Regions listed under
`[pricing.regions]` with a rate in `[pricing.rates]` follow the same ending
from that rate (market rates keep every price close to the USD one and never
under it).
Fields Play holds that the file does not model (a purchase option's
withdrawal right, a base plan's offer tags) are kept on every update.

### Country levels and exact prices

A product or a base plan can charge less in some countries, and an exact number
where the computed one is not the price you want.

```toml
[pricing.levels]                  # name -> Play region codes; a region in no level uses `usd`
middle = ["BR", "MX"]
lower  = ["IN", "BD"]

[[product]]
id = "pro_lifetime"
usd = 9.99
usd_by_level = { middle = 6.99, lower = 3.99 }
title = "Pro"
[product.prices]                  # exact local price by region; wins over everything
GB = 8.99
IN = 399

[[product.offer]]
id = "launch"
price_usd = 4.99                  # instead of discount_pct: the price paid during the offer
price_usd_by_level = { middle = 3.49, lower = 1.99 }
prices = { GB = 4.49, IN = 199 }  # exact offer price by region
end = "2027-01-31"
```

- Order, per region: the exact price, else the level's USD price, else `usd`.
  A USD price becomes local money by the rules above (rates, `ending`,
  `pin_nominal`, whole units, Play's maximum).
- A region only Play prices (not under `[pricing.regions]`) gets the level's
  price too: Play's conversion of `usd` scaled by level price / `usd`, then the
  ending; a `pin_nominal` currency takes the level's number. This replaces what
  Play charges there now, with or without an `ending`. If Play converts no price
  for such a region, it keeps its price and `plan` warns.
- An exact price needs the region under `[pricing.regions]` (that gives its
  currency), at most two decimals, and none for currencies without decimals.
- Each region under `[pricing.regions]` must have the currency Play charges there
  (its converter's, or the current price's where it converts none). With levels,
  exact prices or `price_usd` a mismatch is refused (`BAD_PRODUCTS`) before
  anything changes; other files get a warning.
- A `[[subscription]]` entry takes `usd_by_level` and `[subscription.prices]` the
  same way, each for its own base plan. The price for markets Play adds later
  stays on `usd`. A level's price replaces what Play charges new subscribers;
  people already subscribed are Play's business (mkit migrates no one). Not
  together with `intro_usd` on the same base plan (`BAD_PRODUCTS`).
- A `discount_pct` offer takes that percentage off each region's own price.

```toml
[[subscription]]
id = "pro_monthly"
base_plan = "monthly"
period = "P1M"
usd = 2.99
usd_by_level = { middle = 1.99, lower = 0.99 }
title = "Pro, monthly"
[subscription.prices]
IN = 99
```

### Base plans kept off

`state = "inactive"` on a `[[subscription]]` entry (default `"active"`) keeps
that base plan off sale. `plan` shows `deactivate` when Play has it active, and
nothing when it is inactive, a draft or not there. Its price, trial and intro
price are not planned or sent, it is never created, and `apply` never switches
it back on. People who already subscribe keep it. To sell it again, take the
line out: the next apply activates it.

### Free trials

`trial` on a `[[subscription]]` puts a free-trial offer on its base plan: free
for that long, then the base plan's price. It is sold in every region the base
plan is, and only to someone who has never subscribed to any of the app's
subscriptions, so a trial on monthly and on yearly is still one trial per
person. `plan` shows it as `create`, a changed length as `update`, a draft as
`activate`; apply creates or updates it, then activates it. The app has to buy
with the trial's offer token to start it (Play only returns the offer to
people it applies to).

### Intro price

`intro_usd`, `intro_period` and `intro_id` on a `[[subscription]]` put an intro-price
offer on its base plan: for `intro_period` the price is `intro_usd` instead of `usd`,
then the base plan's price. The length is the intro's own, not a billing period:
`P1W` on a monthly plan is one discounted week, then the monthly price.

```toml
[[subscription]]
id = "pro_monthly"
base_plan = "monthly"
period = "P1M"
usd = 0.99
title = "Pro, monthly"
intro_usd = 0.49       # must be above 0 and below usd
intro_period = "P1M"   # ISO 8601: P1W, P1M, P3M, P1Y ...
intro_id = "intro"     # optional offer id (a-z, 0-9, hyphens), default intro
```

- One phase, one time (`recurrenceCount = 1`), at a fixed price per region. Each
  region is priced like the plan itself: the file's own price, else Play's conversion
  of `intro_usd`, with `[pricing] ending` and `pin_nominal` applied the same way.
  Unlike the plan, a price Play holds now is not kept, so a changed `intro_usd`
  always shows. The offer is sold in every region the base plan is. A region whose
  intro price is not below the plan's price there gets a warning.
- Only for new customers: someone who never had this subscription (Play's
  "new customer acquisition", this subscription only). A free `trial` is a separate
  offer with its own id, so both can be on one base plan; they must not share an id.
- `plan` shows it as `create` when missing, `update` when the price, length or
  regions differ (`ai_plan/monthly/intro` when a subscription has several base plans),
  `activate` for a draft, and nothing when it matches. `apply` creates or updates it,
  then activates it. It never deletes: removing the keys leaves the offer on Play.
- A bad `intro_usd` (not a number, under 0.01 or not below `usd` once rounded to cents),
  `intro_period` or `intro_id`, or an `intro_id` equal to the trial's, is refused before
  Play is called (exit 2, `BAD_PRODUCTS`). So is a plan where a region's intro price is
  not below that region's plan price, or a region the plan sells in that has no intro
  price: `plan` stops with the region named and nothing is sent.
- `plan` also reports an offer whose targeting, tags, new-subscriber availability or
  billing phases differ from the file, and a free trial whose id Play holds as a paid
  phase. Tags added in Play Console are kept. Currencies without decimals (JPY, KRW and
  the like) are always priced in whole units.
- The app has to buy with the intro offer's token to use it.

### Discount offers

A `[[product.offer]]` under a `[[product]]` is a limited-time discount on that
product's purchase option (Play's one-time product offers).

- **How much**: exactly one of `discount_pct` and `price_usd`.
- **Regions**: the offer is sold in every region the purchase option is
  available in on Play, plus any the file prices. With `discount_pct` every
  region gets the same relative discount (`discount_pct = 50` is half price,
  rounded by Play to the local billable unit).
- **Exact offer prices** (`price_usd`, `price_usd_by_level`, `prices`): each
  region's offer price is worked out like its normal price (exact, else level,
  else `price_usd`), and Play is sent the amount off: the normal price this
  apply leaves on Play minus the offer price, in the region's currency. So the
  buyer pays exactly the offer price. Every offer price must be below the
  region's normal price, or the file is refused (`BAD_PRODUCTS`): for the
  regions under `[pricing.regions]` before Play is asked anything, for the
  others before anything is changed. `plan` shows the normal and the offer
  price per region (`prices` in JSON, `changes.price` as from and to). An offer
  whose `end` has passed is not edited just because prices moved. For a region
  only Play prices, the offer price is scaled from Play's conversion, not from
  the rounded normal price.
- **Left off the offer**: with `price_usd`, levels or exact prices, a region the
  product sells in but the offer does not is a change when the file prices it,
  and otherwise a warning (Play may refuse to bill an offer there).
- **Purchase option**: `purchase_option` if set; otherwise the product's own
  option (`option`, default `buy`) when Play has it or is about to; otherwise
  the product's only option on Play, or its legacy-compatible buy option.
- **plan** diffs by offer id: discount or offer price, missing regions,
  start/end, tags and state. `create` and `update` are followed by activation (Play stores new
  offers as DRAFT); an offer that only needs switching on shows as `activate`.
  `start` is compared only when the file sets it.
- **apply** changes a product's price, then right away creates or updates its
  offers and activates them; base plans are switched off last. If an offer fails
  after the price changed, the error says the new price is live and names the
  offer; nothing is rolled back. It never deletes or
  deactivates an offer: taking an offer out of the file leaves it on Play (end it
  in Play Console, or let `end` pass).
- A change to a live offer is sent as an update. If Play refuses to edit an
  active offer, apply stops with exit 5 (`OFFER_ACTIVE`): deactivate it in
  Play Console and use a new offer id, or put the file back to the live terms.
- A new or changed offer whose `end` has already passed is refused (exit 2,
  `OFFER_ENDED`), and an ended offer is never activated; `end` as a bare date is
  the start of that day, UTC; a malformed offer is refused before Play is called (exit 2,
  `BAD_PRODUCTS`).
- Offers reach only apps on Play Billing Library 8 or later, through
  `ProductDetails.getOneTimePurchaseOfferDetailsList()`. An app on an older
  library still sells at the full price.
- An engine older than the one that added offers ignores `[[product.offer]]`,
  so an app that uses them should raise `requires` in `mkit.toml`. The same for
  `usd_by_level`, `[product.prices]` and `state`: an older engine ignores them
  and would apply `usd` everywhere and switch an inactive base plan on.

## Store art (art.toml)

`<[art] dir>/art.toml` holds an app's slides, the boxes to erase from its
captures, its font, mascot and colours. `mkit art init` writes a starter with
every key explained; [store-art.md](store-art.md) is the full recipe.

| Key | What |
|---|---|
| `reference` | captions file every language is measured against (default `en`) |
| `font_dir`, `font` | folder with `<font>-Regular/-Medium/-SemiBold/-Bold.ttf`, and the family name |
| `mascot` | SVG or PNG for the hero, the feature graphic and the notification icon |
| `[status_bar]` | `height` and `erase` boxes of the phone's own status bar, in capture pixels |
| `[shots.<name>]` | `erase` boxes for anything private in one capture |
| `[theme.light]`, `[theme.dark]` | colours (`bg1`, `bg2`, `line`, `ink`, `sub`, `accent`, `tile`, ...); default green |
| `[script_fonts]` | fallback font by listing code |
| `[[slide]]` | `id`, `shot` (or `shots` = three for `kind = "landscape"`), `notify`, `dark`, `offset` |
| `[feature]` | `shot` for the feature graphic |

## Keywords file (ASO)

```toml
[[market]]
lang = "en"
hl = "en_US"      # Play UI language
gl = "US"         # country
keywords = ["shopping list", "grocery list"]   # tracked by `aso rank` / `aso score`
seeds = ["grocery list", "shared list"]         # optional: what `aso research` types (default: keywords)
topic = ["grocery", "list", "shopping"]         # optional: a found phrase must hold one (default: the seeds' words)
exclude = ["game", "ringtone"]                    # optional: a found phrase holding any of these is dropped
letters = "abcdefghijklmnopqrstuvwxyz"            # optional: tried after each seed (default a-z for Latin seeds, none otherwise; set it for another script)
min_words = 2                                     # optional: 1 for languages written without spaces, and compounds
```

## Secrets

| Key | File | What |
|---|---|---|
| `MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64` | `~/.mkit/.env` | Play service account (all apps) |
| `MKIT_APP_STORE_CONNECT_JSON_BASE64` | `~/.mkit/.env` | App Store Connect team API key (all apps): `{"key_id", "issuer_id", "private_key"}`, the last being the `.p8` text |
| `MKIT_TELEGRAM_JSON_BASE64` | `~/.mkit/.env` | `{"bot_token", "chat_id"}` |
| `MKIT_PLAY_REPORTS_BUCKET` | `~/.mkit/.env` | Play bulk reports bucket |
| `MKIT_FIREBASE_SERVICE_ACCOUNT_JSON_BASE64` | `<app>/.env` | this app's Firebase project |

Any `*_JSON_BASE64` key also works as `*_FILE=path`. The shell environment
beats the app's `.env`, which beats `~/.mkit/.env`.

## Two stores

`[play]` and `[appstore]` are independent: an app has either or both. `deploy`,
`status`, `promote` and `reviews` work on every store the app has switched on;
`--platform android` or `--platform ios` narrows one call to one store.

- **One version.** A Flutter app's Info.plist reads the pubspec version
  (`$(FLUTTER_BUILD_NAME)`, `$(FLUTTER_BUILD_NUMBER)`), so one bump is the
  Play versionCode and the iOS build number, and neither store is ever given a
  number twice.
- **One set of notes.** The `whatsnew-<locale>` files become Play's what's
  new, TestFlight's What to Test, and, when the build is promoted, the App
  Store's What's New. Play locale codes are matched to App Store ones
  (`zh-CN` to `zh-Hans`, `en-US` serving `en-GB` when there is no `en-GB`).
- **Where iOS builds.** Building and uploading needs macOS with Xcode. On
  another machine, or on a Mac that cannot sign for the app's team, `deploy`
  ships Android and skips iOS with a warning; send TestFlight that same version,
  once signing works, with `mkit deploy none --platform ios`. Naming the
  platform (`--platform both`) or `--strict` makes a signing failure fatal.
  Reading App Store Connect (`status`, `reviews`, `promote --platform ios`)
  works anywhere.
- **Export compliance.** Put `ITSAppUsesNonExemptEncryption` in
  `ios/Runner/Info.plist` (`false` for an app that only uses HTTPS and the
  platform's crypto). Without it every TestFlight build waits for that answer
  by hand; `mkit doctor` says so.
