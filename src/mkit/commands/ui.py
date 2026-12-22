"""`mkit ui`: the shared UI kit, copied into the app as source and checked there."""
from .. import uikit
from ..errors import FAILED, UsageError
from ..registry import Arg, command, group

group('ui', 'the shared UI kit: copy it into the app, check nothing was edited by hand')


@command('ui sync', 'Copy the shared UI kit into the app and write mkit-ui.lock',
         risk='write', needs=('ui',), dry_run=True,
         args=(Arg('cleanup', 'remove unchanged owned files after deselecting the entire kit', kind='flag'),),
         description='Copies selected Compose modules and their dependencies into [ui] kit_dir. '
                     'The full kit keeps the original lock. Partial kits record their selection in '
                     'format 2 and raise requires to at least 0.10.0. Review --dry-run before syncing. '
                     'Unowned or edited destinations stop the sync. '
                     'An explicit sync removes unchanged obsolete files and keeps edited leftovers. '
                     'With [ui] line = "X.Y.Z" it copies that pinned kit line in place of the newest kit.',
         examples=('mkit ui sync', 'mkit ui sync --dry-run'))
def ui_sync(ctx, args):
    if args.cleanup and not ctx.project.has('use'):
        raise UsageError('--cleanup requires [use] and an empty kit selection.')
    s = uikit.settings(ctx.project)
    plan = uikit.plan_sync(s)
    out = ctx.out
    if not ctx.dry_run:
        if ctx.project.has('use') and plan.deletes:
            out.detail('Removing unchanged owned files: ' + ', '.join(plan.deletes))
        uikit.apply_sync(s, plan)
    if plan.config_update is not None:
        verb = 'would raise' if ctx.dry_run else 'raised'
        out.detail(f'{verb} requires in mkit.toml to >={uikit.PARTIAL_FLOOR}')
    for name in plan.conflicts:
        out.warn(f'conflict: {name} is unowned or unsafe')
    if not plan.hashes and not args.cleanup:
        out.warn(f'the {s.kit} kit has no files yet, so there is nothing to copy')
    for name in plan.kept_edited:
        out.warn(f'{name} left the kit but was edited by hand, so it was kept; delete it yourself if you do not need it')
    if not out.json:
        verb = {'new': 'would add' if ctx.dry_run else 'added',
                'changed': 'would update' if ctx.dry_run else 'updated'}
        out.line(f'kit {s.kit} {plan.version}' + (' (pinned line)' if s.line else '') + f' -> {plan.kit_dir}'
                 + ('   dry run: nothing written' if ctx.dry_run else ''))
        for name, _, status in plan.writes:
            out.line(f'  {verb[status]}  {name}')
        if ctx.dry_run:
            for name in plan.unchanged:
                out.line(f'  kept  {name}')
        for name in plan.deletes:
            out.line(f'  {"would delete" if ctx.dry_run else "deleted"}  {name}')
        for name in plan.kept_edited:
            out.line(f'  kept (edited by hand)  {name}')
        out.line(f'  {len(plan.writes)} written, {len(plan.unchanged)} unchanged, {len(plan.deletes)} deleted'
                 + ('' if not plan.lock_changes else f', {uikit.LOCK_FILE} {"would change" if ctx.dry_run else "written"}'))
    result = plan.summary()
    result.update({'lock_changed': plan.lock_changes, 'dry_run': bool(ctx.dry_run)})
    if s.line:
        result['line'] = s.line
    return result


@command('ui check', 'Check the app\'s UI kit: hand edits, version behind, and with --lint the rule scan',
         risk='read', needs=('ui',),
         args=(Arg('lint', 'also scan the app\'s Kotlin and English strings for UI rule breaks (warnings)',
                   kind='flag'),),
         description='Checks owned files and selection coverage against mkit-ui.lock. '
                     'Checks Gradle dependencies for selected previews. Legacy projects also check '
                     'for extra files. Integrity failures block deploy. '
                     'Version drift and selected --lint findings are warnings. Set [ui.scope] '
                     'to limit lint to project-relative globs. An app pinned to a kit line '
                     '([ui] line) is checked against that line; being older than the newest kit '
                     'is only a remark.',
         examples=('mkit ui check', 'mkit ui check --lint'))
def ui_check(ctx, args):
    if ctx.project.has('use'):
        args.lint = args.lint and ctx.project.allows('ui.lint')
        if not ctx.project.selection.gate:
            findings = uikit.lint(ctx.project) if args.lint else []
            note = 'No kit checks selected.'
            ctx.out.line(note)
            for finding in findings:
                ctx.out.line(f"{finding['file']}:{finding['line']} {finding['message']}")
            return {'note': note, 'lint': {'ran': bool(args.lint), 'findings': findings},
                    'warnings': len(findings), 'errors': 0}
    s = uikit.settings(ctx.project)
    out = ctx.out
    hashes = uikit.check_hashes(ctx.project)
    version = uikit.version_status(s, hashes)
    problems = hashes.problems() + uikit.gradle_problems(ctx.project)
    findings = uikit.lint(ctx.project) if args.lint else []

    if version['note']:
        out.warn(version['note'])
    if findings:
        out.warn(f'{len(findings)} UI rule finding(s)')
    if problems:
        ctx.exit_code = FAILED

    if not out.json:
        out.line(f'kit {s.kit} in {s.kit_dir_rel}   synced {version["synced"] or "never"}, '
                 f'installed {version["installed"]}')
        if version.get('pinned'):
            out.line(f'  {version["pinned"]}', 'dim')
        if hashes.clean:
            out.line('  kit files match mkit-ui.lock')
        for p in problems:
            out.line(f'  {p["code"]}  {p["file"]}: {p["message"]}', 'red')
        if not hashes.clean:
            out.line('  Run `mkit ui sync`. To change a kit file, change it in mkit.', 'dim')
        if version['note']:
            out.line(f'  {version["note"]}', 'yellow')
        if args.lint:
            for f in findings:
                out.line(f'  {f["file"]}:{f["line"]}  {f["rule"]}  {f["message"]}', 'yellow')
            if not findings:
                out.line('  lint: no findings')

    return {'kit': s.kit, 'kit_dir': s.kit_dir_rel, 'lock': uikit.LOCK_FILE,
            'version': version, 'hashes': hashes.as_dict(), 'problems': problems,
            'lint': {'ran': bool(args.lint), 'findings': findings},
            'errors': len(problems), 'warnings': len(findings) + (1 if version['note'] else 0)}
