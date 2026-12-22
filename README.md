# mkit

[![tests](https://github.com/almasumdev/mkit-cli/actions/workflows/tests.yml/badge.svg)](https://github.com/almasumdev/mkit-cli/actions/workflows/tests.yml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](https://github.com/almasumdev/mkit-cli/blob/main/LICENSE)

One command-line tool for everything around a mobile app that is not writing
it: build and install on a device, release to Google Play, TestFlight and the
App Store, keep the Play listing, screenshots, data safety and in-app products
in your repo, read installs, vitals, crashes and reviews, check search rank, and
drive the Firebase side (Firestore rules, Remote Config, an in-app update
document).

Android: Flutter and native Kotlin apps, including apps with a Wear OS module.
iOS: Flutter apps.

```bash
mkit deploy          # bump, build, upload to every store the app uses, notify, push
mkit promote         # move a build on: the next Play track, App Store review
mkit run -p          # build and install on the phone
mkit status          # what every track holds right now
mkit crashes         # what is breaking in production
```

A release is one command. `mkit deploy` bumps the version, commits it, builds
the bundle, uploads it with its mapping file and release notes, stages it on a
track, writes the update document, sends a message, and pushes — and if
anything fails before a store accepts the build, the version bump undoes itself
so the repo never claims a release that did not happen. An app on both stores
goes to both in the one command; if one cannot run, the other still ships and
mkit says what was skipped and why.

## Why it exists

Shipping a mobile app means a dozen small jobs that live in different places:
a build command, the Play Console, App Store Connect, the Firebase console, a
screenshot folder somebody renamed, a changelog nobody updated. Each is easy; together they are a
release day. mkit puts them behind one tool, with the app's settings in one
file, so the same release happens the same way every time — and so an AI agent
can run the safe parts without being handed your store passwords.

It was built to ship a small studio's apps and has been doing that for a while.
It is opinionated where opinions save time and configurable where apps really
differ.

## Install

Requires Python 3.11 or newer. [uv](https://docs.astral.sh/uv/) is the easiest
way in, and installs mkit as a command of its own rather than into a project:

```bash
uv tool install mkit-cli
mkit --version
```

With pipx: `pipx install mkit-cli`. With pip: `pip install mkit-cli`.

The latest from `main`, between releases:
`uv tool install git+https://github.com/almasumdev/mkit-cli`

`mkit self status` says whether a newer release is out, and `mkit self update`
gives the upgrade command for whichever of these installed it.

## Getting started

In an app's folder:

```bash
mkit init            # writes mkit.toml, asking what it cannot work out
mkit doctor          # what is configured, what is missing, and what to add
```

`mkit.toml` is the whole of an app's configuration:

```toml
[app]
name    = "My App"
kind    = "flutter"          # flutter | android | android-wear
package = "com.example.app"

[play]                       # switches Play features on

[store]                      # store listing, art and data safety in the repo
listing_dir = "store/listing"

[appstore]                   # switches the App Store on, beside or instead of [play]
```

Credentials never live in that file. A Google Play service account goes in
`.env` (per app) or `~/.mkit/.env` (shared), and an App Store Connect team API
key in `~/.mkit/.env`; `mkit doctor` names the exact key when one is missing, and
never prints a secret. Every setting is documented in
[docs/config.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/config.md).

## What it does

| | |
|---|---|
| **Develop** | `run`, `devices`, `logs`, `emu`, `studio`, `gradle`, `version`, `bump` |
| **Release** | `deploy`, `status`, `promote`, `rollout`, `share`, `testflight` |
| **Store** | `listing`, `whatsnew`, `datasafety`, `testers`, `art` |
| **Money** | `products`, `prices` |
| **Insight** | `stats`, `vitals`, `crashes`, `reviews`, `aso` |
| **Firebase** | `rules`, `config`, `remoteconfig`, `firebase` |
| **Set up** | `features`, `use`, `company`, `ui` |

Every command, flag and example: [docs/commands.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/commands.md),
generated from the code so it cannot describe a flag that does not exist.

Commands are classed by what they can change — `read`, `plan`, `write`,
`publish` — and anything in the `publish` class refuses to run without an
explicit confirmation naming the package.

Some things have no API and must be done in the Play Console or App Store
Connect. `mkit manual` lists them, so you know what is left rather than
discovering it at release time.

## iOS

For Flutter apps, `[appstore]` adds the App Store beside Play or on its own:

- `mkit deploy` builds the IPA and uploads it to TestFlight, with your what's new
  files as What to Test. `--platform ios` or `--platform android` narrows a call
  to one store, and `--dry-run` has Apple validate the IPA without uploading it.
- `mkit promote --platform ios` sends the newest processed build to App Store
  review, writing What's New from what its testers were told.
- `mkit status`, `mkit reviews list` and `mkit reviews reply` cover both stores.
- `mkit run -i` runs the app on an iPhone or a booted simulator.

Building and uploading needs macOS with Xcode. Everywhere else, an app on both
stores ships Android and skips iOS with a warning. The Play-side store commands
(`listing`, `datasafety`, `products`, `stats`, `vitals`) have no App Store
counterpart yet; `mkit manual` lists what to do in App Store Connect instead.

## Choosing features, companies and the UI kit

All three are optional:

- **Features.** A `[use]` table picks what a project uses, down to a single rule.
  `mkit features` shows the result and `mkit guide setup` explains it.
- **Companies.** `mkit company new` makes a profile per developer account, so one
  machine can ship for several without mixing their keys. mkit refuses to run when
  an app and its credentials do not belong together.
- **UI kit.** `mkit ui sync` copies a Jetpack Compose kit into a native Android app
  as source, and `mkit ui check` finds hand edits.

## Guides

Some things every app has to do, and every app that works them out alone does
differently: an About screen, asking for a rating, checking for updates, being
found on Play, answering users. mkit carries a guide for each, and fills it in
with your studio's details:

```bash
mkit guide              # the list
mkit guide about        # the About screen, with your email, developer page, links
mkit guide review       # when to ask for a rating, and what Play forbids around it
mkit guide pro          # asking free users to get Pro, without annoying them
```

Set your details once in `~/.mkit/config.toml` — `[studio]` for the facts,
`[about]` for which parts your About screen has and what it says — and every
guide, for every app, uses them. Anything not set shows as ‹key› and is listed.
Keep your own rules beside a guide in `[guide] house_dir`; they are appended
and win where they disagree. The keys are in
[docs/config.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/config.md#studio-details-mkit-guide).

They are written so an AI agent building the screen can follow them too:
`mkit guide about --json` returns the text.

## Working with AI agents

mkit answers in JSON whenever it is not attached to a terminal, with one
envelope on stdout and a documented exit code per outcome, so an agent can
branch on a result instead of reading prose. [AGENTS.md](https://github.com/almasumdev/mkit-cli/blob/main/AGENTS.md) is the
contract: which commands are safe to run unasked, which need a human to say so,
and what an agent must never do.

## Documentation

| | |
|---|---|
| [docs/commands.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/commands.md) | every command and flag |
| [docs/config.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/config.md) | `mkit.toml`, the App Store settings, the store and keyword files, credentials |
| [docs/about-screen.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/about-screen.md) | the About screen: its parts, words, marks and behaviour (`mkit guide about`) |
| [docs/in-app-review.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/in-app-review.md) | asking for a rating: when, where, and the rules Play enforces (`mkit guide review`) |
| [docs/pro-ask.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/pro-ask.md) | asking free users to get Pro: when, how often, what it says (`mkit guide pro`) |
| [docs/aso.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/aso.md) | being found on Play: the indexed fields, winnable keywords, the title |
| [docs/support-replies.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/support-replies.md) | answering users by email |
| [docs/setup.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/setup.md) | choosing the features a project uses (`mkit guide setup`) |
| [docs/ui-standard.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/ui-standard.md) | the UI standard and the kit part for each rule (`mkit guide ui`) |
| [docs/branches.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/branches.md) | git branches: what `dev` and `main` hold (`mkit guide branches`) |
| [docs/store.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/store.md) | the `store/` folder: what lives where, in every language |
| [docs/store-art.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/store-art.md) | screenshots and the feature graphic, built from real captures |
| [docs/in-app-update.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/in-app-update.md) | how an app should check for updates: Play first, your policy second |
| [docs/news-topics.md](https://github.com/almasumdev/mkit-cli/blob/main/docs/news-topics.md) | news and offer notifications over FCM topics |
| [AGENTS.md](https://github.com/almasumdev/mkit-cli/blob/main/AGENTS.md) | the agent contract |
| [CONTRIBUTING.md](https://github.com/almasumdev/mkit-cli/blob/main/CONTRIBUTING.md) | changing mkit, tests, versioning |
| [SECURITY.md](https://github.com/almasumdev/mkit-cli/blob/main/SECURITY.md) | what counts as a security bug here, and how to report it |

## Status and scope

Developed on Windows and macOS against real apps; Linux is less travelled. iOS
is the newer half, so expect it to have seen fewer releases than Android. The
test suite runs on all three systems against fake Play and App Store Connect
services — nothing in the tests touches a real account.

It does not: create an app in the Play Console or App Store Connect, answer
content rating, target audience or App Privacy questionnaires, manage tester
email lists on Play (the API only takes Google Groups), or publish for you when
managed publishing is on. `mkit manual` is the full list.

Issues and pull requests are welcome. If you use it for your own apps, I would
like to hear what broke.

## Licence

MIT. See [LICENSE](https://github.com/almasumdev/mkit-cli/blob/main/LICENSE).
