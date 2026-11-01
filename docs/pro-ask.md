# Asking for Pro

Free users rarely go looking for what Pro adds, so an app has to tell them. This
guide is for the one ask the user did not start: an occasional dialog that
explains Pro's benefits at a good moment. It covers when it may appear, how
often, what it says, and how it can be turned off. Read it with `mkit guide pro`.

The core rule:

```text
The ask is a good offer at a good moment, and the user can always say no.
Rules decide when it may appear. A bit of chance keeps it from feeling mechanical.
```

## Where Pro is offered

| Surface | Started by | This guide |
|---|---|---|
| A locked feature tapped | the user | opens the Pro screen, always. Not limited by anything here |
| The Pro row in Settings, the Pro tags | the user | always there (`mkit guide ui`) |
| **The occasional ask** | the app | everything below |

The ask's limits apply only to the ask. Someone who pressed `Don't ask again` can
still open Pro from Settings or a locked feature, because those are theirs to press.

## When it may appear

**At a moment the user got what they came for.** A list finished, a backup done,
a record saved. It can be the same moment `mkit guide review` calls a value moment.
The app calls one function there, and nothing else in the app knows about the ask:

```text
maybeAskForPro(moment)   ← called where the user got what they came for
```

Wait until the screen has settled. The dialog comes after the result, never on top
of it, and never in the way of the next thing the user is doing.

**An app whose value happens while it is closed** has no such moment: an alarm that
fired, a schedule that ran. It may ask when the app is opened, once its first screen
is ready and only if the user has not started doing anything yet.

**It never appears when** any of these is true:

- the user has Pro, by any route: bought it, a trial, or shared by someone else
- the user pressed `Don't ask again`
- the store's price has not loaded, or purchases are not available on this device
- first session, or onboarding not finished
- an error, crash or failed operation happened this session
- a dialog, sheet or keyboard is open, or a task is mid-flight
- anything else has already asked this session: the rating card or an update prompt
- a forced update is pending
- the user sent feedback or gave a low rating in the last 14 days
- a purchase failed or was cancelled this session

**One ask per session, whoever is asking.** When the rating card could fire at the
same moment, the card goes first: it comes around rarely, and Pro can wait for the
next session.

## How often

All of these come from Remote Config, with the same names in every app and the same
values compiled in, so a cold start with no network behaves correctly. The values
are starting points, not measured results; tune them per app.

| Key | Default | What it does |
|---|---|---|
| `pro_ask_enabled` | `true` | a kill switch that needs no release |
| `pro_ask_min_sessions` | `5` | the user should know the app first |
| `pro_ask_min_days_installed` | `3` | a day-one ask is too early |
| `pro_ask_cooldown_days` | `7` | the shortest gap between two asks |
| `pro_ask_max_per_month` | `2` | a ceiling regardless of everything above |
| `pro_ask_chance_percent` | `30` | once all the rules pass, how often it really shows |
| `pro_ask_quiet_after_closes` | `3` | closes in a row before it slows down |
| `pro_ask_quiet_cooldown_days` | `30` | the gap once it has slowed down |

**The chance is rolled once per session,** at the first moment every rule passes.
Rolling at every moment would turn 30% into almost always. A failed roll starts no
cooldown and counts as nothing; the next session rolls again.

An app opened rarely can raise the chance. An app opened many times a day should keep
it low, since the limits above are all it has.

## What the dialog says

A **dialog**, never a bottom sheet: one decision, centred, gone when it is made. Reuse
the app's own Pro screen if it has one, with the same plans and purchase code. Only the
top changes, and a second purchase flow is a second place for a price to be wrong.

Top to bottom, always in this order:

| # | Part | What it holds |
|---|---|---|
| 1 | **Mark** | the Pro crown and the product's name, small (`mkit guide ui`) |
| 2 | **Heading** | something true the user did, or what they would gain. One line or two |
| 3 | **One line** | how Pro helps from here |
| 4 | **Benefits** | three or four, one line each, each with an icon |
| 5 | **Plans** | the plans side by side, with prices from the store |
| 6 | **Main button** | one, filled |
| 7 | **The terms** | what it costs and how to cancel, directly under the button |
| 8 | **`Not now`** | as easy to see as anything on the screen |
| 9 | **Small links** | `Don't ask again`, `Restore purchase`, Privacy, Terms |

### The words

**The heading is about the user, not the product.** Never `Upgrade to Pro` or
`Go Premium`.

| Instead of | Write |
|---|---|
| `Upgrade to Pro` | `You've finished 12 shopping trips` |
| `Unlock premium features` | `Keep every backup, not just the latest` |
| `Don't miss out!` | `Pro makes the next one easier` |

**A number must be the user's own real count,** read at that moment, and big enough
to mean something. With no count worth saying, use the heading about what they gain.

**A benefit says what the user gets, not what the feature is called.**

| Feature name | Benefit |
|---|---|
| `Unlimited lists` | `As many lists as you like` |
| `Photo to list` | `Snap a recipe and get the items` |
| `Activity history` | `See who added or ticked what` |

Every benefit must be real, in this app, today, and not something the free plan already
has. **The first benefit fits the moment:** after a finished list, the one about lists.
Three short lines beat six; the rest of what Pro adds can stay on the full Pro screen.

Write plainly, and write every line in every language the app ships. No exclamation
marks, and none of `unlock`, `supercharge`, `take it to the next level`.

### The price and the trial

Both stores check this, and it is where a dialog can get an app rejected:

- **Show the price the store gives,** never one written in the app. Local prices differ
  and change. If it has not loaded, there is no ask.
- **Say what is charged, how often, and how to cancel,** directly under the button:
  `Then $11.99 a year. Renews automatically. Cancel any time in Google Play.`
- **That line must be easy to read:** the page's normal text colour, at a size people
  can read. Google Play lists a hard-to-read price after a trial as a violation, along
  with a trial so prominent that people miss the charge that follows it.
- **Offer a trial only if the store says this user can have it.** Someone who has used
  theirs sees `Continue`, not `Start 3 days free`.
- **A discount is shown only while the store really has it.** Show an old price only if
  it was really charged, and an end date only if it is the real one.
- **Say plainly that Pro is optional,** which `Not now` does as long as it can be seen.

## The ways out

| Control | Does |
|---|---|
| `Not now` | closes; adds one to the closes in a row; the cooldown starts |
| Back, or a tap outside | the same as `Not now` |
| `Don't ask again` | closes; sets `pro_ask_opted_out`; the ask never appears again |
| The main button, then cancelled at the store | counts as `Not now`; no second ask this session |
| Bought | closes; the app thanks them once and gets out of the way |

`Don't ask again` asks for no confirmation. It is quiet and permanent, and it is honest:
somebody who has decided should not have to keep deciding. It loses a few sales from
people who might have changed their mind, and keeps those people's goodwill.

After `pro_ask_quiet_after_closes` closes in a row, the gap becomes
`pro_ask_quiet_cooldown_days`. Buying or opening the Pro screen by themselves resets it.

## What it never does

- **No fake urgency.** No countdown or `only today` unless the offer truly ends then.
- **No made-up numbers.** No invented user counts, reviews or `most popular`.
- **No hidden way out.** No close button that appears late, is faint, or is small.
- **No guilt.** Never `No thanks, I don't want to save time`.
- **No taking things away.** Nothing the user had stops working because they said no, and
  no free feature is held back until the ask is answered.
- **No asking after they said no,** beyond the limits above.
- **No full-screen takeover on launch,** and nothing between the user and what they came
  to do.

## State the app keeps

In backed-up preferences, so a reinstall is not treated as a new user:

| Key | Holds |
|---|---|
| `pro_ask_last_at` | when it last appeared |
| `pro_ask_month`, `pro_ask_count_month` | which month, and how many asks in it |
| `pro_ask_closes_in_row` | closes since the last buy or self-opened Pro screen |
| `pro_ask_opted_out` | the user pressed `Don't ask again` |

Sessions and days since install can share the counters of `mkit guide review`.

## Measuring it

Log `pro_ask_shown`, `pro_ask_closed`, `pro_ask_opted_out` and `pro_ask_bought`, each with
the moment that fired it. Read them together: more sales with many more opt-outs is
spending goodwill. Change one number at a time, or the results say nothing.

## How an app adapts this

| What | Where |
|---|---|
| Its moment and its heading | the app's code and strings |
| Its benefits, and which comes first at which moment | the app's code and strings |
| The numbers | `remoteconfig.template.json`, same key names in every app |
| Anything it does differently | `docs/guides/pro-ask.md` in the app's repo |

The look is the app's own: its colours, type and buttons. The order, the terms line, the
ways out and the never list are not per app.

## Testing

Use a debug switch that forces the ask, **off by default**, so nobody ships with it on or
meets it by surprise while working on something else. Then check:

1. It stays away during the first sessions, and for a Pro user.
2. With no network and no price loaded, nothing appears.
3. `Not now` starts the cooldown; `Don't ask again` ends the ask, and Settings still opens Pro.
4. It never appears in the same session as the rating card or an update prompt.
5. A store test account sees the real price and the right trial wording, and one that has
   used its trial does not see the trial.
6. The longest language still shows `Not now` and the terms line without scrolling.

Privacy and Terms go to `{{studio.privacy_url}}` and `{{studio.terms_url}}`. On iOS, Apple
requires a clear description of what the user gets for the price before asking them to
subscribe, so the benefits are not optional there either.

## Checklist

1. One `maybeAskForPro(moment)`, called from named moments, never on a timer.
2. The eight Remote Config keys, with defaults compiled in.
3. A real heading, and benefits that fit the moment, in every language.
4. Prices and trial wording from the store; the terms line under the button, easy to read.
5. `Not now` easy to see; `Don't ask again` works; the Pro row still opens Pro afterwards.
6. One ask per session across the card, updates and Pro.
7. The four Analytics events.
