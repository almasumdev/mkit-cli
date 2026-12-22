"""Releasing: deploy, status, promote, rollout, Firestore rules, update doc.

deploy is one pipeline for every app and both stores. Each step runs only if
this app uses it (its table is in mkit.toml) and its credential is present:

    1 Preflight          tools, JDK, signing, store access, what will be skipped
    2 Snapshot           commit whatever was already uncommitted, on its own
    3 Bump               version name + code, committed on its own
    4 Firestore rules    [firebase] rules = true
    5 Build              [play] the release bundle(s), [appstore] the IPA;
                         [hooks] post_build
    6 Upload             [play] bundle, mapping, what's new -> track, commit;
                         [appstore] the IPA -> TestFlight, then What to Test
    7 Update doc         [firebase] update_doc
    8 Notify             [notify.telegram]; [hooks] post_deploy
    9 Push               the snapshot and bump commits, to the branch's upstream

Every store the app has switched on gets the release unless --platform names
one. Each store's build and upload is a step of its own, so an app on both
stores runs 11, and every build runs before any upload: an iOS build problem
stops the release before Play has it, not after. The one exception is signing
with no --platform named: when this Mac cannot sign for the team, iOS is
skipped with a warning and Android ships, as it does on a machine without
Xcode (--strict, or naming the platform, makes it a failure instead).

With a [ui] table in mkit.toml, deploy first checks the synced UI kit against
mkit-ui.lock: a hand-edited, missing or extra kit file stops it (KIT_EDITED)
before the bump, any build or any upload. Lint findings never block.

A failure before any store accepts the build undoes the bump commit (only if
it is still HEAD) and nothing ships. Once one store has it the build is live,
so later failures warn and the bump stays: the repo must keep tracking what
actually shipped. A TestFlight upload that fails after Play took the build is
sent again with `mkit testflight upload`.

--dry-run does the real builds, a real upload into a Play edit that is
validated and discarded, and App Store Connect's own validation of the IPA
without uploading it. No git commits (the version file is put back), no rules,
no Firestore write, no message.
"""
import contextlib
import re
import shutil
import tempfile
from pathlib import Path

from .. import company, hooks, kinds, notify, optional, platforms, safe_env, safety, toolchain, uikit
from ..cloud import appstore, auth, firebase, play
from ..errors import PARTIAL, CredentialMissing, MkitError, UsageError
from ..git import BUMP_PREFIX, Repo
from ..registry import Arg, command, group

_LOCAL = optional.load('local_extras')
TRACK_CHOICES = ('internal', 'closed', 'open', 'prod')
MANAGED_NOTE = 'managed publishing: publish by hand after approval'
LEVELS = ('major', 'minor', 'patch', 'none')
IN_REVIEW = Arg('in_review', 'Play: when changes are already in review (a declaration, for example), '
                'error stops, cancel cancels them and sends everything again',
                choices=tuple(play.IN_REVIEW_MODES), default='error')


def feature_ready(ctx, feature, secret=None, extra=None):
    """(ready, reason). Not ready + switched on = a skip with a warning."""
    if not ctx.project.has(feature):
        return False, None
    if secret and not ctx.secrets.has(secret):
        return False, f'{secret} is not set (add MKIT_{secret}_JSON_BASE64 to .env)'
    if extra:
        return extra()
    return True, None


def skip_or_fail(ctx, step, reason):
    """A switched-on step that cannot run: warn and go on, or fail if --strict."""
    if ctx.strict:
        raise MkitError(f'{step}: {reason}', code='STEP_SKIPPED',
                        hint='Without --strict this step is skipped with a warning.')
    ctx.out.skip(step, reason)


def _reason(error):
    """An error as one skip line: what went wrong, then how to fix it."""
    return f'{error.message.rstrip(".")}. {error.hint}' if error.hint else error.message


def _prepare_production(ctx, out, held):
    """What a release to production needs before Play takes it. Play refuses (403) a release to a track that
    targets no countries, so with none it stops here with exit 6. Returns True when managed publishing was
    turned on for this release. A dry run only reports."""
    have = play.production_countries(ctx)
    if have is not None and not have['countries'] and not have['rest_of_world']:
        if ctx.dry_run:
            out.warn('the production track targets no countries: Play will refuse this release. '
                     + (_LOCAL.COUNTRIES_ADVICE if _LOCAL else play.COUNTRIES_BY_HAND))
        elif not (_LOCAL and _LOCAL.set_countries(ctx, out)):
            raise play.no_countries(ctx)
    return bool(_LOCAL) and _LOCAL.managed_publishing(ctx, out, held)


def parse_percent(text):
    if text is None:
        return None
    value = float(str(text).rstrip('%'))
    if not 0 < value < 100:
        raise UsageError('rollout must be a percentage between 0 and 100 (exclusive)')
    return round(value / 100, 4)


def _rules_extra(ctx):
    if not ctx.project.section('firebase').get('rules'):
        return False, None
    try:
        toolchain.tool('firebase')
    except MkitError:
        return False, 'firebase CLI not found on PATH'
    return True, None


def _check_notification(ctx):
    data = ctx.secrets.json('TELEGRAM')
    if not (data.get('bot_token') and data.get('chat_id')):
        raise CredentialMissing('TELEGRAM needs bot_token and chat_id', code='BAD_TELEGRAM',
                                hint='Check MKIT_TELEGRAM_JSON_BASE64.')


def _listing_url(ctx):
    return f'https://play.google.com/store/apps/details?id={ctx.project.package}'


def version_label(kind, moved):
    """"1.2.2 (8)" for what a promote moved, as deploy writes it.

    The name is the Play release name deploy sets (the version name), or Play's
    own default "8 (1.2.2)" for a release uploaded some other way; failing both,
    this checkout's version name when its code is the one that moved.
    """
    codes = [c for m in moved for c in m['versionCodes']]
    names = {m['name'] for m in moved if m.get('name')}
    name = names.pop() if len(names) == 1 else None
    if name and (default := re.fullmatch(r'\d+ \((.+)\)', name)):
        name = default.group(1)
    if not name:
        local_name, local_code = kind.current_version()
        if str(local_code) in codes:
            name = local_name
    joined = ', '.join(codes)
    return f'{name} ({joined})' if name else f'versionCode {joined}'



def _require_clean_tree(repo):
    if repo.dirty():
        raise UsageError('release.git.snapshot is off. Commit or stash pending changes before deploy.',
                         code='DIRTY_TREE')


def _notes_written_for_this_release(repo, project):
    """A note left as it was at the last release describes that release, not this one."""
    last = repo.last_release()
    if last and not repo.changed_since(last, project.path('store.whatsnew_dir')):
        raise UsageError(f"the what's new notes have not changed since the last release ({last[:7]})",
                         code='WHATSNEW_UNCHANGED',
                         hint="Write this release's changes in store/whatsnew first, or pass "
                              '--same-notes to ship them again on purpose.')


def _seal_ipa(project, ipa, expected, stack):
    """The IPA that gets uploaded. With no company: the file as built. Bound: a private copy, made
    after every hook has run and checked as the copy, so nothing can swap the file between the check
    and the upload. The folder is removed when `stack` closes."""
    if not safe_env.bound(project):
        return ipa
    folder = Path(tempfile.mkdtemp(prefix='mkit-ipa-'))
    stack.callback(shutil.rmtree, folder, True)
    sealed = folder / Path(ipa).name
    shutil.copy2(ipa, sealed)
    safe_env.require_ipa(project, sealed, expected)
    return sealed


def _where(android, ios, track):
    """What a release reaches: "internal testing", "TestFlight", or both."""
    return ' and '.join(([play.label(play.track_id(track))] if android else [])
                        + (['TestFlight'] if ios else []))


def _ios_preflight(ctx, kind):
    """An App Store Connect session for this app, after checking what would
    otherwise fail only once the IPA is built."""
    kind.require_ios()
    toolchain.tool('xcrun')
    client = appstore.Client(ctx)
    app = client.app()
    if not kind.declares_encryption():
        ctx.out.warn('ios/Runner/Info.plist has no ITSAppUsesNonExemptEncryption, so TestFlight holds '
                     'the build at "Missing Compliance" until it is answered in App Store Connect')
    return client, app


def _what_to_test(ctx, client, name, code, notes):
    """The release notes, on the TestFlight build as What to Test. Never fails
    the release: the build is on App Store Connect by the time this runs."""
    out = ctx.out
    if not notes:
        out.detail('no What to Test notes')
        return []
    try:
        texts = appstore.match_notes(notes, appstore.beta_locales(client))
        if not texts:
            out.detail("no what's new file matches a TestFlight language")
            return []
        minutes = float(ctx.project.get('appstore.wait_minutes', 10))
        out.detail(f'waiting for App Store Connect to list build {code} (up to {minutes:g} min)')
        build = appstore.wait_for_build(client, name, code, minutes)
        if not build:
            out.warn(f'build {code} was not listed after {minutes:g} min, so What to Test is not set; '
                     f'set it later with `mkit testflight notes --build {code}`')
            ctx.exit_code = PARTIAL
            return []
        appstore.set_build_notes(client, build['id'], texts)
        out.detail(f'What to Test for {len(texts)} language(s)')
        return sorted(texts)
    except Exception as e:
        out.warn(f'What to Test not set: {getattr(e, "message", None) or e}. '
                 f'Re-run: mkit testflight notes --build {code}')
        ctx.exit_code = PARTIAL
        return []


@command('deploy', 'Bump, build and release to Play (internal by default) and TestFlight',
         risk='publish',
         args=(Arg('level', 'version bump; none ships the version already in the file',
                   kind='positional', nargs='?', choices=LEVELS, default='patch'),
               Arg('track', 'Play track to release to', choices=TRACK_CHOICES, default='internal'),
               Arg('rollout', 'Play production only: staged rollout percentage, e.g. 20'),
               Arg('same_notes', 'ship the release note unchanged from the last release', kind='flag'),
               IN_REVIEW, platforms.ARG),
         examples=('mkit deploy', 'mkit deploy minor', 'mkit deploy --dry-run',
                   'mkit deploy --platform ios', 'mkit deploy none --platform ios',
                   'mkit deploy --yes --confirm com.example.app'),
         description='Releases to every store this app has switched on: [play] to a Play track, '
                     '[appstore] to TestFlight. --platform android|ios releases to one. iOS builds '
                     'need macOS with Xcode; on another machine, or a Mac that cannot sign for the '
                     'team, an app with both stores ships Android and skips iOS with a warning. `none` releases the version already in '
                     'the file without a bump commit: to send a store the version the other one '
                     'already has. Play refuses to commit while changes are in review (a '
                     'declaration, for example) unless --in-review cancel says to cancel them. '
                     'Owned kit edits and missing selected files block deploy before the bump. '
                     'Review `mkit ui sync --dry-run` before syncing.')
def deploy(ctx, args):
    out, project = ctx.out, ctx.project
    kind = kinds.for_project(project)
    repo = Repo(project.root)
    stores = platforms.chosen(project, args.platform, 'deploy')
    android, ios = 'android' in stores, 'ios' in stores
    rollout = parse_percent(args.rollout)
    if rollout and args.track != 'prod':
        raise UsageError('--rollout only applies to --track prod')
    if not android and (args.track != 'internal' or rollout):
        raise UsageError('--track and --rollout are Play settings; an iOS release goes to TestFlight')
    ios_skipped = None
    if ios and not platforms.can_build_ios():
        if not android or ctx.strict:
            platforms.require_mac('an iOS release')
        # A machine that cannot build iOS: Android still ships, and the skip
        # says how to give TestFlight the same version.
        ios, ios_skipped = False, ('needs macOS with Xcode; give TestFlight this version from a Mac '
                                   'with `mkit deploy none --platform ios`')
    old_name, old_code = kind.current_version()
    bump = args.level != 'none'
    where = _where(android, ios, args.track)
    subtitle = (f'{args.level} bump to {where}' if bump else f'{where}, no bump') \
        + (' (dry run)' if ctx.dry_run else '')
    legacy = not project.has('use')
    snapshot = project.allows('release.git.snapshot')
    rules = legacy or project.runs('firebase.rules.deploy')
    doc = legacy or project.runs('firebase.update-doc.deploy')
    notify_step = project.runs('release.notify') or project.runs('release.hooks')
    push = project.allows('release.git.push')
    final_steps = [name for name, enabled in [('Update doc', doc), ('Notify', notify_step), ('Push', push)]
                   if enabled]
    steps = 2 + snapshot + bool(rules) + len(final_steps)
    out.start(f'{project.name} deploy', steps + 2 * (android + ios), subtitle)

    # 1 -------------------------------------------------------------- preflight
    out.step('Preflight')
    company.preflight(ctx)   # before the snapshot, the bump and any upload; once per run
    if not repo.is_repo():
        raise MkitError(f'{project.root} is not a git repository', code='NO_GIT')
    if not snapshot:
        _require_clean_tree(repo)
    kit_checked = project.has('ui') if legacy else project.selection.gate
    if kit_checked:
        # Hand-edited kit files stop the release before any bump, build or upload.
        # Lint findings never block; only the lock hashes do.
        uikit.require_clean(project)
    if ios_skipped:
        skip_or_fail(ctx, 'iOS release', ios_skipped)
    jdk = None
    if android:
        auth.credentials(ctx, auth.PLAY, [auth.SCOPE_PUBLISHER])
        if not kind.signing_file():
            raise MkitError('no signing config found (key.properties / keystore.properties)',
                            code='NO_SIGNING', hint='Put the release keystore config in place, or set '
                                                    'signing under [app] in mkit.toml.')
        jdk = toolchain.find_jdk(project)
    if project.kind == 'flutter':
        toolchain.tool('flutter')
    client = asc_app = None
    if ios:
        client, asc_app = _ios_preflight(ctx, kind)
    notes = play.release_notes(project)
    if project.allows('release.checks.note-style'):
        play.check_note_style(notes)
    if project.allows('release.checks.notes-changed') and notes and not args.same_notes:
        _notes_written_for_this_release(repo, project)
    rules_ok = doc_ok = tg_ok = False
    rules_why = doc_why = tg_why = None
    if rules:
        rules_ok, rules_why = feature_ready(ctx, 'firebase', auth.FIREBASE, lambda: _rules_extra(ctx))
    if doc:
        doc_ok, doc_why = feature_ready(ctx, 'firebase', auth.FIREBASE,
                                        lambda: (bool(project.get('firebase.update_doc')), None))
    if project.runs('release.notify'):
        tg_ok, tg_why = feature_ready(ctx, 'notify.telegram', 'TELEGRAM')
        if not legacy or (ctx.strict and project.has('notify.telegram')):
            _check_notification(ctx)
            if not tg_ok:
                raise MkitError(tg_why or 'Configure notify.telegram', code='STEP_SKIPPED')

    # Legacy tables can enable only one Firebase step. Retain the original
    # skip reasons for optional steps, but surface strict failures now.
    if not legacy and (rules or doc) and not ctx.secrets.has(auth.FIREBASE):
        ctx.secrets.json(auth.FIREBASE)
    if rules and not rules_ok and (not legacy or (ctx.strict and rules_why)):
        raise MkitError(rules_why or 'Enable firebase.rules', code='STEP_SKIPPED')
    if doc and not doc_ok and (not legacy or (ctx.strict and doc_why)):
        raise MkitError(doc_why or 'Set firebase.update_doc', code='STEP_SKIPPED')
    if rules_ok:
        firebase.rules_preflight(ctx)
    elif doc_ok:
        firebase.project_id(ctx)
    if doc_ok:
        firebase.validate_document_path(ctx)
    if rules_ok or doc_ok:
        auth.credentials(ctx, auth.FIREBASE, [auth.SCOPE_DATASTORE] if doc_ok else [auth.SCOPE_CLOUD])

    hooks.run(ctx, 'pre_deploy', version_name=old_name, version_code=old_code)
    if kit_checked:
        uikit.require_clean(project)
    out.done('; '.join(([f'JDK {toolchain.java_major(jdk)}'] if jdk else [])
                       + (['UI kit matches mkit-ui.lock'] if kit_checked else [])
                       + ([f'App Store Connect: {asc_app["name"]}'] if ios else [])
                       + [f"{len(notes)} what's new locale(s)"]))

    if bump:
        new_name, new_code = kinds.bump_name(old_name, args.level), old_code + 1
    else:
        new_name, new_code = old_name, old_code
    safety.confirm(ctx, f'Release {project.name} {new_name} ({new_code}) to {where}',
                   [f'package {project.package}']
                   + ([f'bundle id {asc_app["bundleId"]}'] if ios else [])
                   + [f'from {old_name} ({old_code})' if bump else 'no version bump'])

    # 2-3 ----------------------------------------------------------- git + bump
    if snapshot:
        out.step('Snapshot pending changes')
        if ctx.dry_run:
            out.done('dry run: nothing committed')
        else:
            dirty = repo.snapshot()
            out.done('clean' if not dirty else f'{dirty} file(s) committed')
    else:
        _require_clean_tree(repo)  # A pre-deploy hook may have changed the index.
    out.step('Bump version')
    version_file = kind.version.path
    original = version_file.read_bytes()
    bump_head = None
    if bump:
        _, _, name, code = kind.bump(args.level)
        if not ctx.dry_run:
            bump_head = repo.commit_files([version_file], f'{BUMP_PREFIX}{name} (versionCode {code})')
        out.done(f'{old_name} ({old_code}) -> {name} ({code})')
    else:
        name, code = old_name, old_code
        out.done(f'kept {name} ({code})')

    version = f'{name} ({code})'
    result = {'from': {'versionName': old_name, 'versionCode': old_code},
              'versionName': name, 'versionCode': code,
              'track': play.track_id(args.track) if android else 'testflight',
              'platforms': (['android'] if android else []) + (['ios'] if ios else []),
              'dry_run': ctx.dry_run}
    stage = 'preflight'
    sealed = contextlib.ExitStack()   # private copies of the IPA, removed when the release is over
    shipped = []  # the stores that have accepted this build
    try:
        # 4 ---------------------------------------------------------- rules
        if rules:
            stage = 'Firestore rules'
            out.step('Deploy Firestore rules')
            if ctx.dry_run and rules_ok:
                out.detail('dry run: not deployed')
            elif rules_ok:
                fb_project, targets = firebase.deploy_rules(ctx)
                result['rules'] = {'project': fb_project, 'targets': targets}
            elif rules_why:
                skip_or_fail(ctx, 'Firestore rules', rules_why)
            out.done()

        # 5 ---------------------------------------------------------- builds, all before any upload
        if android:
            stage = 'the build'
            out.step('Build release bundle')
            built = kind.bundle(safe_env.build_env(ctx, JAVA_HOME=jdk))
            if not ios:
                hooks.run(ctx, 'post_build', version_name=name, version_code=code)
            out.done(', '.join(f'{m.label} {m.aab.stat().st_size / 1_000_000:.1f} MB' for m in built))
        if ios:
            stage = 'the iOS build'
            out.step('Build iOS app')
            try:
                ipa = kind.build_ipa(safe_env.build_env(ctx))
                if ipa is None:
                    out.detail('flutter could not sign the IPA; exporting with the App Store Connect key')
                    ipa = appstore.export_ipa(ctx, kind)
            except MkitError as e:
                # The iOS build failed (most often: this Mac cannot sign). Android
                # still ships, as it does off a Mac; an iOS-only deploy, or
                # --strict, makes it fatal.
                if not android or ctx.strict:
                    raise
                ios, ipa = False, None
                result['platforms'] = ['android']
                out.total -= 1  # no TestFlight upload step
                out.skip('iOS release', f'{e.message} {e.hint} Then give TestFlight this version '
                                        'with `mkit deploy none --platform ios`.')
            hooks.run(ctx, 'post_build', version_name=name, version_code=code)
            if ipa is not None:
                # Whatever the build and the hooks left in the IPA folder, it must be this app's: the
                # copy that is checked here is the file that is uploaded.
                ipa = _seal_ipa(project, ipa, asc_app['bundleId'], sealed)
            out.done(f'{ipa.name} {ipa.stat().st_size / 1_000_000:.1f} MB' if ipa else 'skipped')

        # 6 ---------------------------------------------------------- uploads
        if android:
            stage = 'the Play upload'
            out.step(f'Upload to Play ({play.label(play.track_id(args.track))})')
            uploads = play.upload_release(ctx, kind, args.track, notes=notes, dry_run=ctx.dry_run,
                                          rollout=rollout, release_name=name,
                                          in_review=play.IN_REVIEW_MODES[args.in_review])
            result['uploads'] = uploads
            result['held'] = play.hold_review(ctx) and not ctx.dry_run
            if not ctx.dry_run:
                shipped.append('android')
            out.done(('validated, discarded: ' if ctx.dry_run else '')
                     + ', '.join(f'{u["module"]} {u["versionCode"]}' for u in uploads))
        if ios:
            stage = 'the TestFlight upload'
            out.step('Upload to TestFlight')
            result['testflight'] = {'versionName': name, 'build': str(code)}
            try:
                if ctx.dry_run:
                    appstore.altool(ctx, 'validate', ipa, code)
                    result['testflight']['validated'] = True
                    out.done('validated by App Store Connect, not uploaded')
                else:
                    sent = appstore.altool(ctx, 'upload', ipa, code)
                    shipped.append('ios')
                    result['testflight']['delivery'] = sent['delivery']
                    result['testflight']['whatToTest'] = _what_to_test(ctx, client, name, code, notes)
                    out.done(f'build {code} sent; testers get it once Apple has processed it')
            except Exception as e:
                if not shipped:
                    raise
                message = getattr(e, 'message', None) or str(e)
                out.warn(f'TestFlight upload failed: {message}. Play has {version}; send the same '
                         'build with `mkit testflight upload`')
                result['testflight']['error'] = message
                ctx.exit_code = PARTIAL
                out.done()
    except BaseException as error:
        # BaseException: Ctrl+C during a build must undo the bump too.
        sealed.close()
        if ctx.dry_run:
            version_file.write_bytes(original)
        elif shipped:
            raise  # live on a store: the bump is what shipped and stays
        elif bump_head and repo.undo(bump_head):
            out.warn('version bump commit undone; nothing was released')
        if project.allows('release.notify') and not ctx.dry_run and isinstance(error, Exception):
            notify.send(ctx, notify.message(ctx, version, f'<b>Deploy failed</b> at {notify.esc(stage)}',
                                            [('Branch', repo.branch()), ('Error', getattr(error, 'message', str(error))[:300])]))
        if isinstance(error, Exception) and not isinstance(error, MkitError):
            raise auth.translate(error, 'Play') from None
        raise

    sealed.close()
    if ctx.dry_run:
        version_file.write_bytes(original)
        for step in final_steps:
            out.step(step)
            out.detail('dry run: not done')
            out.done()
        checked = ' and '.join((['Play'] if android else []) + (['App Store Connect'] if ios else []))
        out.finish(f'{version} validated on {checked}; nothing committed or released')
        return result

    # 7-8: the build is live. Failures from here on warn; the bump stays.
    #
    # Every exception, not only MkitError. The release is on Play by this line -
    # crashing now abandons the notify, the hooks and the closing summary over
    # something that no longer decides whether the release happened. A dropped
    # connection to Firestore did exactly that once, and printed a traceback
    # calling itself a bug in mkit.
    reached = _where('android' in shipped, 'ios' in shipped, args.track)
    held = 'android' in shipped and play.hold_review(ctx)
    if doc:
        out.step('Publish update doc')
        try:
            if doc_ok:
                result['update_doc'] = firebase.publish_version(ctx, name, code)
                out.detail(result['update_doc'])
            elif doc_why:
                skip_or_fail(ctx, 'Update doc', doc_why)
        except Exception as e:
            out.warn(f'update doc not written: {getattr(e, "message", None) or e}. '
                     f'Re-run: mkit config set --latest')
            ctx.exit_code = PARTIAL
        out.done()

    if notify_step:
        out.step('Notify')
        if project.runs('release.notify'):
            if tg_ok:
                # Both links on an internal release: testers open the first, and the
                # second is where it lands once promoted.
                sent = notify.send(ctx, notify.message(
                    ctx, version, f'Released to {reached}' + (' (held, not sent for review)' if held else ''),
                    [('Branch', repo.branch()), ('Commit', repo.head()),
                     ('Internal test', project.get('play.internal_testing_url')
                      if android and args.track == 'internal' else None),
                     ('Play Store', _listing_url(ctx) if android else None),
                     ('TestFlight', f'build {code}' if 'ios' in shipped else None)]))
                result['notified'] = sent
            elif tg_why:
                skip_or_fail(ctx, 'Notify', tg_why)
        try:
            hooks.run(ctx, 'post_deploy', version_name=name, version_code=code)
        except Exception as e:
            out.warn(f'post_deploy hook failed: {getattr(e, "message", None) or e}')
            ctx.exit_code = PARTIAL
        out.done()

    # 9: the commits that made this release, on the remote.
    #
    # Last, and never a failure: the release is live by now, so a push that
    # cannot go leaves the user with a one-line instruction rather than a
    # traceback on top of a successful deploy. It is the release's own history
    # though - a bump commit that exists on one machine is a version on Play
    # that nothing else can reproduce - so not pushing is a partial result, not
    # a silence.
    if push:
        out.step('Push')
        if legacy and not project.get('app.push_after_deploy', True):
            out.done('off for this app')
        elif (pushed := repo.push())[0]:
            result['pushed'] = pushed[1]
            out.done(f'{repo.branch()} -> {pushed[1]}')
        else:
            out.warn(f'not pushed: {pushed[1]}')
            ctx.exit_code = PARTIAL
            out.done()

    if out.skipped and not ctx.exit_code:
        ctx.exit_code = PARTIAL
    out.finish(f'Released {version} to {reached}' + (f' ({play.HELD_NOTE})' if held else ''))
    if push and not result.get('pushed'):
        out.line('Not pushed: git push', 'dim')
    return result


@command('status', 'What every Play track, TestFlight and the App Store hold', risk='read',
         args=(platforms.ARG,), examples=('mkit status', 'mkit status --platform ios'))
def status(ctx, args):
    out = ctx.out
    targets = platforms.chosen(ctx.project, args.platform)
    result = {}
    if 'android' in targets:
        rows = play.status(ctx)
        if not out.json:
            if len(targets) > 1:
                out.heading('Google Play')
            out.table([(r['track'], r['status'], ', '.join(r['versionCodes']) or '-', r['name'] or '',
                        f'{r["userFraction"] * 100:g}%' if r['userFraction'] else '',
                        f'{r["notes"]} notes' if r['notes'] else '') for r in rows],
                      ('track', 'status', 'versionCode', 'name', 'rollout', "what's new"))
        result['tracks'] = rows
    if 'ios' in targets:
        try:
            data = appstore.status(appstore.Client(ctx))
        except MkitError as e:
            # Play's tracks still show when App Store Connect cannot be read.
            if 'android' not in targets or ctx.strict:
                raise
            out.skip('App Store', _reason(e))
            return result
        if not out.json:
            out.heading(f'App Store   {data["app"]["bundleId"]}')
            rows = [('TestFlight', b['version'] or '?', b['build'], b['state'] + (' (expired)' if b['expired'] else ''),
                     (b['uploaded'] or '')[:10]) for b in data['testflight']]
            rows += [('App Store', v['version'], v['build'] or '-', v['state'], (v['created'] or '')[:10])
                     for v in data['versions']]
            out.table(rows or [('-', '', '', 'nothing uploaded yet', '')],
                      ('where', 'version', 'build', 'state', 'date'))
        result['appstore'] = data
    return result


@command('promote', 'Move a tested release on: to another Play track, or TestFlight to App Store review',
         risk='publish',
         args=(Arg('to', 'destination track', kind='positional', nargs='?', choices=TRACK_CHOICES,
                   default='prod'),
               Arg('from', 'source track', choices=TRACK_CHOICES, default='internal'),
               Arg('rollout', 'Play production only: staged rollout percentage, e.g. 20'),
               Arg('build', 'iOS: the TestFlight build number to submit (default: the newest processed one)',
                   type=int),
               Arg('notes', "Play: whatsnew sets the release notes from the whatsnew files instead of "
                            "copying the source release's", choices=('whatsnew',)),
               IN_REVIEW, platforms.ARG),
         examples=('mkit promote', 'mkit promote closed', 'mkit promote prod --from closed --rollout 20',
                   'mkit promote --platform ios', 'mkit promote --platform ios --build 104',
                   'mkit promote prod --hold-review', 'mkit promote prod --notes whatsnew',
                   'mkit promote prod --in-review cancel'),
         description='Play: points the destination track at what the source track holds, with its '
                     'release name and notes. iOS (prod only): makes or reuses the App Store version '
                     'for the build, attaches it, writes What\'s New from what its TestFlight testers '
                     'were told, and submits it for review; [appstore] release says whether it goes '
                     'live when approved (after_approval, the default) or by hand (manual). '
                     '--hold-review (or [play] hold_review = true) commits the Play change without '
                     'sending it for review: it waits in Play Console > Publishing overview until you '
                     'send it. --notes whatsnew writes the release notes from [store] whatsnew_dir '
                     '(the files deploy sends, style-checked like `mkit whatsnew check`) instead of '
                     "copying the source release's, which a build uploaded by hand does not have. "
                     'Play will not commit while changes are in review (a declaration, for example): '
                     '--in-review cancel cancels them and sends everything again. To production, it first '
                     'reads which countries the production track targets: with none, Play refuses the '
                     'release, '
                     + (_LOCAL.PROMOTE_TO_PRODUCTION if _LOCAL else
                        'so mkit stops with exit 6: add them in Play Console > Production > Countries / '
                        'regions. ')
                     + '--dry-run only reports.')
def promote(ctx, args):
    out, project = ctx.out, ctx.project
    if project.has('use') and project.runs('release.notify'):
        _check_notification(ctx)
    source = getattr(args, 'from')
    rollout = parse_percent(args.rollout)
    if rollout and args.to != 'prod':
        raise UsageError('--rollout only applies when promoting to prod')
    targets = platforms.chosen(project, args.platform, 'promote')
    android, ios = 'android' in targets, 'ios' in targets
    ios_note = None
    if ios and (args.to != 'prod' or source != 'internal'):
        if not android or args.platform == 'ios':
            raise UsageError('an iOS build goes one way, from TestFlight to App Store review: '
                             'mkit promote --platform ios')
        ios, ios_note = False, f'{play.label(play.track_id(args.to))} is a Play track; iOS left as it is'
    if ios and rollout and not android:
        raise UsageError('--rollout is for Play; the App Store has no percentage rollout')
    if args.build is not None and not ios:
        raise UsageError('--build picks an iOS build, and this promote has no iOS part')
    notes_override = None
    if args.notes:
        if not android:
            raise UsageError('--notes sets Play release notes, and this promote has no Play part')
        notes_override = play.release_notes(project)
        if not notes_override:
            raise UsageError('--notes whatsnew found no whatsnew files',
                             hint='Put whatsnew-<locale> files in the folder [store] whatsnew_dir '
                                  'points to, as `mkit deploy` reads them.', code='NO_WHATSNEW')
        if project.allows('release.checks.note-style'):
            play.check_note_style(notes_override)
    kind = kinds.for_project(project)
    src, dst = play.label(play.track_id(source)), play.label(play.track_id(args.to))
    client = build = plan = ios_skipped = None
    if ios:
        # What can be done is done: when iOS has nothing to submit, or App Store Connect refuses,
        # Play still moves on and iOS is skipped with the reason. Only --strict, or a promote with
        # no Play part, makes it fatal.
        try:
            client = appstore.Client(ctx)
            build = appstore.find_build(client, args.build)
            plan = appstore.plan_submission(client, build)
            release = appstore.release_type(project)
        except MkitError as e:
            if not android or ctx.strict:
                raise
            ios, ios_skipped = False, _reason(e)
    ios_label = f'{plan["version"]} ({build["build"]})' if ios else ''

    action = (f'Promote {project.name} from {src} to {dst}' + (f' at {rollout * 100:g}%' if rollout else '')
              if android else f'Promote {project.name}:')
    changes = []
    if ios:
        action += f'{" and" if android else ""} submit {ios_label} for App Store review'
        changes = [f'bundle id {client.app()["bundleId"]}',
                   f'App Store version {plan["version"]}: '
                   + (f'reused ({plan["reuse"]["state"]})' if plan['reuse'] else 'new'),
                   'goes live ' + ('when Apple approves it' if release == 'AFTER_APPROVAL'
                                   else 'when released by hand in App Store Connect')]
    safety.confirm(ctx, action, changes)
    subtitle = ' and '.join(([f'{src} to {dst}'] if android else [])
                            + (['TestFlight to App Store review'] if ios else []))
    notify_step = project.runs('release.notify') or project.runs('release.hooks')
    out.start(f'{project.name} promote', notify_step + android + ios, subtitle + (' (dry run)' if ctx.dry_run else ''))
    held = android and play.hold_review(ctx) and not ctx.dry_run
    result = {'promoted': [], 'dry_run': ctx.dry_run, 'held': held, 'managed_publishing': False}
    labels, codes = [], []
    managed = False
    if android:
        out.step(f'Promote from {src}')
        if ios_note:
            out.detail(ios_note)
        if ios_skipped:
            out.skip('App Store review', ios_skipped)
        prepared = {}
        try:
            moved = play.promote(ctx, kind, source, args.to, rollout, ctx.dry_run,
                                 notes=notes_override, in_review=play.IN_REVIEW_MODES[args.in_review],
                                 prepare=lambda: prepared.update(managed=_prepare_production(ctx, out, held)))
        except MkitError as e:
            if not ios or ctx.strict:
                raise
            android, moved = False, None
            out.skip(f'Promote from {src}', _reason(e))
        managed = prepared.get('managed', False)
        if moved is not None:
            codes += [c for m in moved for c in m['versionCodes']]
            version = version_label(kind, moved)
            labels.append(version)
            result['promoted'] = moved
            result['managed_publishing'] = managed
        out.done(version if android else 'skipped')
    if ios:
        out.step('Submit for App Store review')
        if rollout:
            out.detail('--rollout is for Play; the App Store releases to everyone')
        try:
            tested = appstore.build_notes(client, build['id'])
            notes = [{'language': locale, 'text': text} for locale, text in tested.items() if text]
            if not notes:
                notes = play.release_notes(project)
                if notes:
                    out.warn("the TestFlight build has no What to Test, so What's New comes from the "
                             'whatsnew files in this checkout')
            result['appstore'] = dict(appstore.submit(client, plan, notes, release, ctx.dry_run),
                                      dry_run=ctx.dry_run)
        except MkitError as e:
            if not android or ctx.strict:
                raise
            ios = False
            out.skip('App Store review', _reason(e))
        if ios:
            codes.append(str(build['build']))
            labels.append(ios_label)
        out.done(ios_label if ios else 'skipped')
    # What the Play change is now: in review (managed publishing on, or changes were in review and sent again),
    # not live. Managed publishing holds an approved release until it is published by hand.
    review = bool(android and not held and not ctx.dry_run and (managed or args.in_review == 'cancel'))
    review_note = f' ({MANAGED_NOTE})' if managed else ''
    result['sent_for_review'] = review
    if notify_step:
        out.step('Notify')
        if not ctx.dry_run:
            headline = ' and '.join(([f'Promoted to {dst} from {src}'
                                      + (f', {rollout * 100:g}% rollout' if rollout else '')
                                      + (' (held, not sent for review)' if held else '')
                                      + (f', sent for review{review_note}' if review else '')] if android else [])
                                    + ([f'{ios_label} submitted for App Store review'] if ios else []))
            if project.runs('release.notify'):
                notify.send(ctx, notify.message(ctx, labels[0], headline,
                                                [('Play Store', _listing_url(ctx) if android and args.to == 'prod' else None)]))
            hooks.run(ctx, 'post_promote', version_code=', '.join(codes))
        out.done()
    finished = ([f'{labels[0]} sent for review{review_note}' if review else
                 f'{labels[0]} {"validated for" if ctx.dry_run else "held, not sent for review, on" if held else "live on"} {dst}']
                if android else []) \
        + ([f'{ios_label} {"ready to submit" if ctx.dry_run else "in App Store review"}'] if ios else [])
    if out.skipped and not ctx.exit_code:
        ctx.exit_code = PARTIAL
    out.finish('; '.join(finished))
    return result


@command('rollout', 'Change a staged production rollout: a percentage, halt, resume or complete',
         risk='publish', needs=('play',),
         args=(Arg('action', 'a percentage like 50, or halt | resume | complete', kind='positional'),
               Arg('track', 'track with the staged release', default='prod'), IN_REVIEW),
         examples=('mkit rollout 50', 'mkit rollout halt', 'mkit rollout complete',
                   'mkit rollout halt --in-review cancel'))
def rollout(ctx, args):
    action = args.action.lower()
    fraction = None
    if action not in ('halt', 'resume', 'complete'):
        fraction = parse_percent(action)
        action = 'set'
    what = {'set': f'set rollout to {fraction * 100:g}%' if fraction else '', 'halt': 'halt the rollout',
            'resume': 'resume the rollout', 'complete': 'roll out to 100%'}[action]
    safety.confirm(ctx, f'{ctx.project.name}: {what} on {args.track}')
    result = play.rollout(ctx, args.track, action, fraction, ctx.dry_run,
                          in_review=play.IN_REVIEW_MODES[args.in_review])
    if not ctx.out.json:
        pct = f'{result["userFraction"] * 100:g}%' if result.get('userFraction') else '100%'
        ctx.out.line(f'{result["track"]}: versionCode {", ".join(result["versionCodes"])} '
                     f'{result["status"]} {pct}' + (' (dry run, nothing committed)' if ctx.dry_run else ''))
    return dict(result, dry_run=ctx.dry_run)


@command('rules', 'Deploy Firestore rules and indexes', risk='publish', needs=('firebase',))
def rules(ctx, args):
    targets = firebase.deploy_targets(ctx)
    project = firebase.project_id(ctx)
    safety.confirm(ctx, f'Deploy {", ".join(targets)} to Firebase project {project}')
    if ctx.dry_run:
        ctx.out.line(f'dry run: would deploy {", ".join(targets)} to {project}')
        return {'project': project, 'targets': targets, 'dry_run': True}
    ctx.out.start(f'{ctx.project.name} rules', 1, project)
    ctx.out.step('Deploy ' + ', '.join(targets))
    firebase.deploy_rules(ctx)
    ctx.out.done()
    ctx.out.finish(f'live on {project}')
    return {'project': project, 'targets': targets}


group('config', 'the in-app update document (config/app)')


@command('config show', 'Show the in-app update document', risk='read', needs=('firebase',))
def config_show(ctx, args):
    path = firebase.update_doc_path(ctx)
    doc = firebase.get_document(ctx, path)
    if not ctx.out.json:
        ctx.out.heading(f'{firebase.project_id(ctx)}/{path}')
        for k, v in sorted(doc.items()):
            ctx.out.line(f'  {k:18} {v}')
        if not doc:
            ctx.out.line('  (no document yet)')
    return {'path': path, 'document': doc}


@command('config set', 'Write the in-app update document: latest version, block old builds, nudge delay',
         risk='publish', needs=('firebase',),
         args=(Arg('latest', 'publish the current version as the latest', kind='flag'),
               Arg('latest_build', 'set latestBuild explicitly (e.g. what Play already has)', type=int),
               Arg('latest_version_name', 'set latestVersionName explicitly, with --latest-build'),
               Arg('min_supported_build', 'block every build below this versionCode (0 = none)', type=int),
               Arg('nudge_after_days', 'days an update must be known before the app mentions it', type=int)),
         examples=('mkit config set --latest', 'mkit config set --latest-build 12 --latest-version-name 1.2.0',
                   'mkit config set --min-supported-build 42',
                   'mkit config set --min-supported-build 0'))
def config_set(ctx, args):
    values = {}
    if args.latest:
        name, code = kinds.for_project(ctx.project).current_version()
        values.update(latestBuild=code, latestVersionName=name)
    if (args.latest_build is None) != (args.latest_version_name is None):
        raise UsageError('pass --latest-build and --latest-version-name together')
    if args.latest_build is not None:
        values.update(latestBuild=args.latest_build, latestVersionName=args.latest_version_name)
    if args.min_supported_build is not None:
        values['minSupportedBuild'] = args.min_supported_build
    if args.nudge_after_days is not None:
        values['nudgeAfterDays'] = args.nudge_after_days
    if not values:
        raise UsageError('nothing to set; pass --latest, --latest-build/--latest-version-name, '
                         '--min-supported-build or --nudge-after-days')
    path = firebase.update_doc_path(ctx)
    safety.confirm(ctx, f'Write {path} in {firebase.project_id(ctx)}',
                   [f'{k} = {v}' for k, v in values.items()])
    if ctx.dry_run:
        return {'path': path, 'would_set': values, 'dry_run': True}
    from datetime import datetime, timezone
    firebase.patch_document(ctx, path, dict(values, updatedAt=datetime.now(timezone.utc)))
    if not ctx.out.json:
        ctx.out.line(f'{path}: ' + ', '.join(f'{k}={v}' for k, v in values.items()), 'green')
    return {'path': path, 'set': values}
