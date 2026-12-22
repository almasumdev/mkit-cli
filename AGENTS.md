# mkit for AI agents

Read this before running mkit in any app.

## The release rule

**Never run a release or publish command unless the user asked for that
exact action in this conversation.** Not to test, not to verify a change,
not as a "safe" dry run.

Release and publish commands:

| Command | Changes |
|---|---|
| `deploy` (including `deploy --dry-run`) | builds, bumps and commits the version, uploads to Play and TestFlight |
| `promote`, `rollout` | what users on a track get; `promote` also sends an iOS build to App Store review |
| `testflight upload`, `testflight notes` | a build and its notes handed to TestFlight testers |
| `listing apply`, `datasafety apply`, `testers set` | the store listing and testing setup |
| `products apply` | in-app products and prices |
| `rules`, `config set`, `remoteconfig apply`, `remoteconfig rollback` | the live Firebase project |
| `reviews reply` | a public reply |
| `bump`, `share` | the app's version commit; a build handed to testers |

`deploy --dry-run` is on the list because it bumps and builds, uploads a
full bundle to Play, has App Store Connect validate the IPA and takes
minutes; it is still release work.

When the user does ask:

1. Say exactly what will happen (app, version, track, what changes).
2. Run the plan form first where there is one (`listing plan`,
   `products plan`, `remoteconfig plan`) and show the result.
3. Run it with `--yes --confirm <package>`. The engine refuses without both
   when it is not at a terminal (exit 6). `safety.no_prompt` does not change
   this: it only spares a person at a terminal the typed confirmation. Approval covers that one action;
   the next publish needs a new one.

## Free to run

Everything else, when it helps the task: `doctor`, `status`, `version`,
`commands`, `schema`, `manual`, `self status`, `devices`, `listing plan`,
`products plan`, `remoteconfig plan`, `whatsnew check`, `datasafety check`,
`stats`, `vitals`, `crashes`, `reviews list`, `aso rank`, `aso score`,
`config show`, `testers show`, `products list`, `prices convert`,
`firebase sha`, `firebase play-sha`, `remoteconfig versions`, `testflight builds`.

`run` builds and installs on a device (Android, or an iPhone or simulator
with `-i`): only when the user wants the app on a device, and only on the
device they mean.

With both `[play]` and `[appstore]`, `deploy`, `promote` and `reviews reply`
reach both stores unless `--platform` names one: say which stores in step 1.

`studio` opens a window on the user's screen: only when they ask for it.

## Git branches

Read `mkit guide branches` before creating, merging or deleting a branch in an
app repo. It works in any app, with no feature switched on.

## Set up or update a project

1. Run `mkit init` only for a new project. Read `mkit features --json` and `mkit guide setup`. If the owner names a preset or says `full`, use `mkit use apply --preset NAME` and skip questions.
2. Ask the owner **Which company?** before any feature question, also when a preset is named, whenever `mkit company list` shows profiles (`mkit use questions --json` returns it as `company`: each profile plus New company). Never guess the company from another project, the folder, the package name or the last command, and do not preselect one. An app of another company is never a hint. Bind the answer with `mkit company bind ID`, or pass `--company ID` to `mkit use apply`. For New company run `mkit company new ID --json`, ask its questions one by one, then run it again with `--set` for each answer and `--write`. On a machine with no profiles, skip this step. An app that names no company is refused by every command that touches identity, keys, a store or a release.
3. For regular setup, run `mkit use questions --json`. Ask the owner with your checkbox tool (`multiSelect`), up to four questions per call. Use each page's one to three options plus All. Follow More as a page link. All uses `all.select` across the level. Defaults and evidence are suggestions. Never decide for the owner.
4. Ask groups first, then run the same command with `--level ID` for each chosen group. Ask modules, then offer rules for each chosen module with children. All completes that branch. Pass only final choices, using the module ID for all its rules.
5. Preview `mkit use apply --select IDS --dry-run` or the preset command with `--dry-run`. Include any `--exclude IDS`. Show the diff, then repeat with `--write` in place of `--dry-run`. Use `minimal-v1` for an explicitly empty setup.
6. For updates, run `mkit use update --json`. Show migrations and the diff. If the preset covers all additions, run `mkit use update --yes`. Otherwise ask only the new choices using the same pages and `use questions --for update --level ID --json`. Preview `mkit use update --select IDS --dry-run`, then use `--write`. Omit `--select` if the owner declines all additions.
7. Run `mkit use validate` and `mkit features --json`. Consult command schemas and selected guides. Leave disabled features alone. Setup never authorizes a release.

## Discover, don't guess

- `mkit commands --json`: every command with its risk class, needed
  features, and a JSON Schema of its input.
- `mkit schema <command> --json`: one command in detail.
- `mkit doctor --json`: which features this app uses and what is broken.
- `mkit manual`: what only Play Console or App Store Connect can do. Tell the
  user; don't look for a workaround.
- Reference: `docs/commands.md`, `docs/config.md`.

## Output contract

Off a terminal mkit prints JSON on its own. stdout is exactly one envelope:

```json
{"ok": true, "command": "...", "exit": 0, "result": {}, "warnings": [], "skipped": []}
{"ok": false, "command": "...", "exit": 3, "error": {"code": "...", "message": "...", "hint": "...", "retryable": false}}
```

stderr has one JSON event per line (`step`, `done`, `detail`, `warn`,
`skipped`, `upload`, `log`). Branch on `exit`; follow `error.hint`.

| exit | meaning | what to do |
|---|---|---|
| 0 | ok | |
| 1 | failed | read `error`, report it |
| 2 | usage | fix the arguments |
| 3 | credential missing | tell the user which key `hint` names; never ask for the secret itself |
| 4 | not found | |
| 5 | conflict: remote changed, edit expired, already in review | re-run the plan, then ask again |
| 6 | needs confirmation | stop and ask the user |
| 7 | done, with skipped steps | report what `skipped` lists |
| 10 | plan found differences | show the diff |

## The UI kit

A Compose app with selected kit modules or a legacy `[ui]` table carries the shared UI kit as
source in `app/src/main/java/mkit/ui`.

- That folder is generated. Never edit it in an app: `mkit ui check` reports a
  hand edit and `mkit deploy` stops on one.
- To change the kit, change it in mkit (`src/mkit/data/ui/compose`), then run
  `mkit ui sync --dry-run` and review the plan before `mkit ui sync` in the app.
- `mkit ui check --lint` lists the rule breaks. `mkit guide ui` is the standard
  the kit follows.

## Changing mkit itself

Changes go in the engine, never in an app's copy; follow
CONTRIBUTING.md (tests, regenerated docs, changelog, version).

Never read, print or copy `.env` files or credentials. Never commit them.
