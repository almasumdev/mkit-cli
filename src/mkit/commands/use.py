"""Catalog discovery and project feature configuration."""
from dataclasses import asdict

from .. import catalog as cat, company, guides, platforms, setup, uikit
from ..errors import MkitError, UsageError
from ..features import PIPELINE, known, matches
from ..registry import REGISTRY, Arg, command, group

group('use', 'Choose project features and review catalog changes')


def _report(project):
    selection = project.selection
    commands, problems, warnings = [], {}, {}
    targets = {action: [platform for platform, key in options.items()
                        if selection.on(key) and project.has(platforms.FEATURES[platform])]
               for action, options in cat.TARGETS.items()}
    kit_problem = None
    if not selection.legacy:
        for step in sorted(set().union(*PIPELINE.values())):
            if selection.on(step):
                wrong, lacking = selection.pipeline_issues(step)
                if wrong or (lacking and selection.named(step)):
                    problems[step] = wrong + lacking
                elif lacking:
                    warnings[step] = lacking
        if selection.gate:
            try:
                uikit.require_clean(project)
            except MkitError as error:
                kit_problem = f'{error.message}. Run mkit ui sync.'
                problems['ui check'] = [kit_problem]
            for problem in uikit.gradle_problems(project):
                problems.setdefault('ui check', []).append(f"{problem['file']} {problem['message']}")
    for name in sorted(REGISTRY):
        key = cat.command_id(name)
        if key and not selection.on(key):
            continue
        blocking, absent, skipped = selection.requirements(name)
        if name == 'deploy' and kit_problem:
            blocking.append(kit_problem)
        if blocking:
            problems[name] = blocking
        elif absent:
            warnings[name] = absent        # on with a preset, never configured: cannot run, nothing is wrong
        else:
            commands.append(name)
            if skipped:
                warnings[name] = skipped   # runs, without the steps that have no table
    if not selection.legacy:
        # An ID the owner named needs its own table, whatever command it belongs to.
        for key in sorted(selection.enabled):
            if selection.named(key) and key not in problems and (missing := selection.missing_tables(key)):
                problems[key] = missing
    ready_guides = []
    for name in guides.GUIDES:
        if not guides.selected(name, project):
            continue
        if issues := guides.problems(name, project):
            problems['guide ' + name] = issues
        else:
            ready_guides.append(name)
    report = {'platform': project.kind, 'preset': selection.preset, 'catalog': selection.revision,
            'legacy': selection.legacy, 'features': [selection.describe(k) for k in cat.CATALOG],
            'commands': commands, 'problems': problems, 'warnings': warnings, 'targets': targets,
            'guides': ready_guides,
            'guide_sections': sorted(k for k in selection.enabled if 'guide' in known(k).enforcement),
            'ui': {'deploy_gate': selection.gate,
                   'cleanup_available': (not selection.legacy and not selection.kit and project.has('ui')
                                         and (project.root / uikit.LOCK_FILE).is_file()),
                   'full_kit': selection.full_kit,
                   'selection': sorted(selection.kit), 'modules': sorted(selection.kit_modules),
                   'requested_files': sorted(f for key in selection.kit_modules for f in known(key).files)}}
    if project.company_state != 'legacy':
        report['company'] = company.report(project)
    return report


@command('features', 'Show effective project features and configuration gaps', risk='read')
def features(ctx, args):
    result = _report(ctx.project)
    if not ctx.out.json:
        ctx.out.table([(r['id'], 'on' if r['selected'] else 'off', r['reason']) for r in result['features']],
                      ('feature', 'state', 'why'))
        for text in unconfigured(result['warnings']):
            ctx.out.warn(text)
    return result


def unconfigured(warnings):
    """One line per set of tables, so six commands that all need one table read as one."""
    groups = {}
    for name, tables in warnings.items():
        groups.setdefault(tuple(tables), []).append(name)
    return [f'{", ".join(names)} {"is" if len(names) == 1 else "are"} on but not configured (needs {"/".join(tables)}). '
            'Configure the missing settings in mkit.toml, or exclude the features from [use].' for tables, names in groups.items()]


@command('use list', 'List feature IDs or frozen presets', risk='read', needs_project=False,
         args=(Arg('level', 'group or module', kind='positional', nargs='?'),
               Arg('presets', 'show presets and their contents', kind='flag')))
def list_features(ctx, args):
    if args.presets:
        rows = [{'id': name, 'catalog': int(name.rsplit('-v', 1)[1]),
                 'platforms': cat.PRESET_KINDS.get(name, cat.KINDS),
                 'include': ids, 'exclude': ['ui.kit'] if name == 'compose-standard-v1' else []}
                for name, ids in cat.PRESETS.items()]
        if not ctx.out.json:
            for row in rows:
                ctx.out.line(f"{row['id']}  {', '.join(row['include'])}")
        return {'catalog': cat.REVISION, 'presets': rows}
    if args.level:
        known(args.level)
    rows = [dict(asdict(item), kind=item.kind) for key, item in cat.CATALOG.items()
            if not args.level or matches(key, args.level)]
    if not ctx.out.json:
        ctx.out.table([(r['id'], r['help']) for r in rows], ('feature', 'description'))
    return {'catalog': cat.REVISION, 'features': rows}


@command('use explain', 'Explain the winning selection for one feature', risk='read',
         args=(Arg('id', 'feature ID', kind='positional'),))
def explain(ctx, args):
    result = ctx.project.selection.describe(args.id)
    if not ctx.out.json:
        ctx.out.line(f"{args.id}  {'on' if result['selected'] else 'off'}  {result['reason']}")
        ctx.out.line(result['help'])
    return result


@command('use validate', 'Check feature selection and required tables offline', risk='read')
def validate(ctx, args):
    report = _report(ctx.project)
    problems, warnings = report['problems'], report['warnings']
    if problems and not ctx.project.selection.legacy:
        raise UsageError(', '.join(f'{name} needs {"/".join(tables)}' for name, tables in problems.items()),
                         code='BAD_CONFIG', hint='Add the required configuration or narrow [use].')
    for text in unconfigured(warnings):
        ctx.out.warn(text)
    if not ctx.out.json:
        ctx.out.line('Selection valid.' + (' Some features are on but not configured.' if warnings else ''))
    return {'valid': True, 'warnings': warnings}


@command('use questions', 'Get one level of paged choices for the owner', risk='read',
         description='Without a level, the first page set. On a machine with company profiles it also carries '
                     '"company": the question "Which company?" with each profile and "New company". Ask it '
                     'before any feature group; never choose the company from another project.',
         args=(Arg('level', 'group or module ID'),
               Arg('for', 'which choices to show', choices=('setup', 'update'), default='setup')))
def questions(ctx, args):
    result = setup.questions(ctx.project, args.level, getattr(args, 'for'))
    if not ctx.out.json:
        if result.get('company'):
            step = result['company']
            ctx.out.line(step['question'])
            for item in step['options']:
                ctx.out.line(f"{item['id']}  {item['label']}  {item['help']}")
        for page in result['pages']:
            for item in page['options']:
                ctx.out.line(f"{item['id']}  {item['label']}  {item['help']}")
            ctx.out.line('All  ' + ' '.join(page['all']['select']))
    return result


SELECT = Arg('select', 'selected IDs or trailing wildcards, space or comma separated, repeatable', nargs='+', csv=True)
WRITE = Arg('write', 'write the reviewed selection to mkit.toml', kind='flag')


@command('use apply', 'Preview or write the chosen feature set', risk='write', dry_run=True,
         args=(SELECT, Arg('exclude', 'excluded IDs or trailing wildcards, space or comma separated, repeatable',
                           nargs='+', csv=True),
               Arg('preset', 'frozen preset name or full'),
               Arg('company', 'company id to bind this app to (the answer to "Which company?")'), WRITE))
def apply(ctx, args):
    if ctx.dry_run == args.write:
        raise UsageError('Choose exactly one of --dry-run and --write.')
    return setup.apply(ctx, args.preset, args.select, args.exclude, args.write, args.company)


@command('use update', 'Review catalog changes and migrate project selections', risk='write', dry_run=True,
         args=(SELECT, WRITE))
def update(ctx, args):
    if (ctx.dry_run and (args.write or ctx.yes)) or (ctx.yes and (args.select or args.write)):
        raise UsageError('Use --yes alone or preview choices before --write.')
    result = setup.update(ctx, args.select, args.write, ctx.yes)
    if not ctx.out.json:
        for key in ('new', 'renames', 'splits', 'removed', 'deprecated'):
            if result[key]:
                ctx.out.line(f'{key}  {result[key]}')
    return result
