"""TestFlight: the builds, sending an IPA again, and What to Test.

`mkit deploy` covers the usual path (bump, build, upload, What to Test).
These are for the steps around it: a TestFlight upload that failed after Play
already had the build, notes that could not be written while Apple was still
processing, and a look at more builds than `mkit status` shows.
"""
from pathlib import Path

from .. import kinds, platforms, safe_env, safety
from ..cloud import appstore, play
from ..errors import NotFound
from ..registry import Arg, command, group

group('testflight', 'TestFlight: builds, upload, What to Test')


@command('testflight builds', 'Uploaded iOS builds, newest first, and whether testers can have them',
         risk='read', needs=('appstore',),
         args=(Arg('limit', 'how many', type=int, default=20),))
def testflight_builds(ctx, args):
    rows = appstore.builds(appstore.Client(ctx), args.limit)
    if not ctx.out.json:
        if not rows:
            ctx.out.line('no builds uploaded yet')
        ctx.out.table([(b['version'] or '?', b['build'], b['state'] + (' (expired)' if b['expired'] else ''),
                        (b['uploaded'] or '')[:16].replace('T', ' '),
                        {True: 'yes', False: 'no', None: 'not answered'}[b['encryption']])
                       for b in rows], ('version', 'build', 'state', 'uploaded', 'encryption'))
    return {'builds': rows}


@command('testflight upload', 'Send a built IPA to TestFlight (the last one built, unless --ipa)',
         risk='publish', needs=('appstore',),
         args=(Arg('ipa', 'path to the .ipa (default: the newest in build/ios/ipa)'),),
         examples=('mkit testflight upload', 'mkit testflight upload --dry-run'),
         description='For an upload `mkit deploy` could not finish, without building again: the '
                     'version and build number come from inside the IPA. --dry-run has App Store '
                     'Connect validate the IPA and uploads nothing. What to Test is set with '
                     '`mkit testflight notes` once the build is listed.')
def testflight_upload(ctx, args):
    platforms.require_mac('uploading an IPA')
    kind = kinds.for_project(ctx.project)
    ipa = Path(args.ipa) if args.ipa else kind.last_ipa()
    if not ipa or not ipa.is_file():
        raise NotFound('no IPA to upload' + (f' at {ipa}' if ipa else ' in build/ios/ipa'),
                       hint='`mkit deploy --platform ios` builds and uploads one.', code='NO_IPA')
    version, build = appstore.ipa_version(ipa)
    # The bundle id inside the file, not the one the config hopes for: that is the app Apple gets.
    # A company's app must be its own (configured id and company prefix) before anything is sent.
    configured = appstore.bundle_id(ctx.project)
    real = safe_env.require_ipa(ctx.project, ipa, configured)
    # A company's app shows the id read from the file; with no company the text is what it always was.
    shown = f'bundle id {real} (inside the IPA)' if real is not None else f'bundle id {configured}'
    safety.confirm(ctx, f'Upload {ctx.project.name} {version} ({build}) to TestFlight', [shown, str(ipa)])
    out = ctx.out
    out.start(f'{ctx.project.name} TestFlight upload', 1, f'{version} ({build})'
              + (' (dry run)' if ctx.dry_run else ''))
    out.step('Validate' if ctx.dry_run else 'Upload')
    sent = appstore.altool(ctx, 'validate' if ctx.dry_run else 'upload', ipa, build)
    out.done(f'{ipa.stat().st_size / 1_000_000:.1f} MB')
    out.finish(f'{version} ({build}) ' + ('validated; nothing uploaded' if ctx.dry_run
                                          else 'sent; testers get it once Apple has processed it'))
    return {'ipa': str(ipa), 'versionName': version, 'build': build, 'delivery': sent['delivery'],
            'dry_run': ctx.dry_run}


@command('testflight notes', "Set a build's What to Test from the what's new files", risk='publish',
         needs=('appstore',),
         args=(Arg('build', "build number (default: this checkout's version code)", type=int),),
         examples=('mkit testflight notes', 'mkit testflight notes --build 104',
                   'mkit testflight notes --dry-run'),
         description="The same files Play's release notes come from ([store] whatsnew_dir), one per "
                     'language, matched to the languages the app has on TestFlight.')
def testflight_notes(ctx, args):
    client = appstore.Client(ctx)
    number = args.build if args.build is not None else kinds.for_project(ctx.project).current_version()[1]
    build = appstore.find_build(client, number)
    notes = play.release_notes(ctx.project)
    if not notes:
        raise NotFound("no what's new files", hint='Set [store] whatsnew_dir and write one per language.',
                       code='NO_NOTES')
    if ctx.project.allows('release.checks.note-style'):
        play.check_note_style(notes)
    texts = appstore.match_notes(notes, appstore.beta_locales(client))
    if not texts:
        raise NotFound("no what's new file matches a TestFlight language", code='NO_NOTES')
    safety.confirm(ctx, f'Set What to Test on {ctx.project.name} build {build["build"]}', sorted(texts))
    changed = appstore.set_build_notes(client, build['id'], texts, ctx.dry_run)
    if not ctx.out.json:
        ctx.out.line(f'build {build["build"]}: ' + (', '.join(changed) or 'already up to date')
                     + (' (dry run, nothing written)' if ctx.dry_run and changed else ''))
    return {'build': build['build'], 'changed': changed, 'dry_run': ctx.dry_run}
