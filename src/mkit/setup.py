"""Agent question pages and local, reviewable project selection changes."""
import difflib
import json
import os
import re
import tempfile
from pathlib import Path
import tomllib

from . import __version__, catalog as cat, company, config
from .errors import MkitError, UsageError
from .features import Selection, covered, invalid, known, matches, selectors


def evidence(project):
    facts = {}
    for table in config.FEATURES:
        if project.has(table):
            facts[table] = f'[{table}] in mkit.toml'
    root = project.root
    for path, key in [('mkit-ui.lock', 'ui'), ('store', 'store'), ('ios', 'appstore'),
                      ('app/google-services.json', 'firebase'), ('android/app/google-services.json', 'firebase')]:
        if (root / path).exists():
            facts.setdefault(key, path)
    return facts


def additions(project):
    s = project.selection
    return [k for k, item in cat.CATALOG.items() if item.since > s.revision and s.fits(item)
            and k not in s.predecessors and k not in cat.ESSENTIAL and not matches(k, 'ui.integrity')]


def questions(project, level=None, mode='setup'):
    selection = project.selection
    if level:
        known(level)
    facts = evidence(project)
    eligible = [k for k, item in cat.CATALOG.items() if selection.fits(item)
                and k not in cat.ESSENTIAL and not matches(k, 'ui.integrity')]
    if mode == 'update':
        if selection.legacy:
            invalid('No [use] table. Run setup first.')
        new = additions(project)
        eligible = [k for k in eligible if any(matches(n, k) for n in new)]

    def children(parent):
        return [k for k in eligible if k.rpartition('.')[0] == (parent or '')]

    def node(key):
        item = known(key)
        tables = {t for child in eligible if matches(child, key) for t in known(child).requires}
        default = (not selection.legacy and mode == 'setup'
                   and any(selection.on(k) for k in eligible if matches(k, key)
                           and not children(k)))
        return {'id': key, 'label': item.label, 'help': item.help, 'default': default,
                'children': len(children(key)), 'fits': True,
                'evidence': [facts[t] for t in sorted(tables & facts.keys())]}

    keys = children(level)
    all_ids = [level + '.*'] if level else [k + '.*' for k in keys]
    pages = []
    for i in range(0, len(keys), 3):
        number = len(pages) + 1
        pages.append({'page': number, 'multiSelect': True, 'options': [node(k) for k in keys[i:i + 3]],
                      'all': {'label': 'All', 'select': all_ids},
                      'more': {'label': 'More', 'page': number + 1} if i + 3 < len(keys) else None})
    result = {'catalog': cat.REVISION, 'for': mode, 'level': level, 'pages': pages}
    step = company_step(project) if mode == 'setup' and not level else None
    if step:
        result['company'] = step
    return result


def company_step(project):
    """The first question of a setup on a machine with company profiles: which
    company this app belongs to. Never a guess from another project or a
    default, so every option is `default: false`. Absent on a machine with no
    profiles, which sets up exactly as before."""
    ids = company.list_ids()
    if not ids and project.company is None:
        return None
    options = []
    for found in ids:
        try:
            label = company.load_profile(found).name
        except MkitError:
            label = found
        options.append({'id': found, 'label': label, 'help': f'Bind this app to {label}.',
                        'default': False, 'selected': project.company is not None and project.company.id == found})
    options.append({'id': 'new', 'label': 'New company',
                    'help': 'None of these. Run `mkit company new <id> --json` for its questions.',
                    'default': False, 'selected': False})
    return {'question': 'Which company?', 'state': project.company_state,
            'bound': project.company.id if project.company is not None else None,
            'required': project.company_state in ('unbound', 'unknown'), 'multiSelect': False,
            'options': options,
            'then': 'mkit use apply --company <id> ... or mkit company bind <id>'}


def _replace(lines, start, end, key, value):
    """Replace one assignment in a known table, retaining inline and array comments."""
    pattern = re.compile(rf'^(\s*{key}\s*=\s*)')
    encoded = json.dumps(value)
    for i in range(start, end):
        match = pattern.match(lines[i])
        if not match:
            continue
        for j in range(i, end):
            chunk = '\n'.join(lines[i:j + 1])
            try:
                previous = tomllib.loads(chunk)[key]
            except tomllib.TOMLDecodeError:
                continue
            if previous != value:
                comments = re.findall(r'[ \t]*#[^\n]*', chunk)
                lines[i:j + 1] = [match[1] + encoded + ''.join(comments[:1]), *comments[1:]]
            return
        invalid(f'Cannot safely edit {key}')
    lines.insert(start, f'{key} = {encoded}')


def raise_floor(original, minimum):
    """Preserve the owner's TOML layout and leave stricter requirements alone."""
    text = original.decode('utf8')
    old = tomllib.loads(text)
    if config._version_tuple(old.get('requires', '')) >= config._version_tuple(minimum):
        return None
    lines = text.splitlines()
    end = next((i for i, line in enumerate(lines) if line.lstrip().startswith('[')), len(lines))
    _replace(lines, 0, end, 'requires', '>=' + minimum)
    newline = '\r\n' if '\r\n' in text else '\n'
    updated = newline.join(lines) + (newline if text.endswith('\n') else '')
    try:
        if tomllib.loads(updated) == dict(old, requires='>=' + minimum):
            return updated.encode('utf8')
    except tomllib.TOMLDecodeError:
        pass
    invalid(f'Cannot safely edit requires. Set it to ">={minimum}" before syncing.')


def _top(lines):
    """Where the top-level keys end: the first table header, or the end. An
    insertion above it moves it, so ask again after each _replace."""
    return next((i for i, line in enumerate(lines) if re.match(r'^\s*\[', line)), len(lines))


def render(text, old, use, company_id=None):
    """Only edit top-level requires, company and [use]. Reject any unintended semantic change."""
    newline = '\r\n' if '\r\n' in text else '\n'
    lines = text.splitlines()
    header = re.compile(r'^\s*\[')
    start = next((i for i, line in enumerate(lines) if re.match(r'^\s*\[\s*use\s*\]\s*(#|$)', line)), None)
    if start is None:
        if 'use' in old:
            invalid('Use a separate [use] table before editing')
        lines.extend(['', '[use]'])
        start = len(lines) - 1
    for key, value in reversed(use.items()):
        end = next((i for i in range(start + 1, len(lines)) if header.match(lines[i])), len(lines))
        _replace(lines, start + 1, end, key, value)
    expected = dict(old, requires='>=' + __version__, use=use)
    _replace(lines, 0, _top(lines), 'requires', '>=' + __version__)
    if company_id:
        _replace(lines, 0, _top(lines), 'company', company_id)
        expected['company'] = company_id
    updated = newline.join(lines) + (newline if text.endswith('\n') else '')
    try:
        actual = tomllib.loads(updated)
    except tomllib.TOMLDecodeError:
        invalid('Cannot safely edit this TOML layout')
    if actual != expected:
        invalid('Refusing to change unrelated settings')
    return updated


def bind_text(text, old, company_id):
    """Only edit top-level company and requires (raised to the first engine that
    reads company; a stricter floor stays)."""
    lines = text.splitlines()
    floor = company.MIN_ENGINE
    if config._version_tuple(old.get('requires', '')) > config._version_tuple(floor):
        floor = re.sub(r'[^\d.]', '', old['requires'])
    _replace(lines, 0, _top(lines), 'company', company_id)
    _replace(lines, 0, _top(lines), 'requires', '>=' + floor)
    newline = '\r\n' if '\r\n' in text else '\n'
    updated = newline.join(lines) + (newline if text.endswith('\n') else '')
    try:
        actual = tomllib.loads(updated)
    except tomllib.TOMLDecodeError:
        invalid('Cannot safely edit this TOML layout')
    if actual != dict(old, company=company_id, requires='>=' + floor):
        invalid('Refusing to change unrelated settings')
    return updated


def review(ctx, text, updated, write, extra=None):
    """The diff of one mkit.toml edit, printed, and written atomically when asked."""
    project = ctx.project
    path = project.root / config.PROJECT_FILE
    original = text.encode('utf8')
    diff = '\n'.join(difflib.unified_diff(text.splitlines(), updated.splitlines(), n=0,
                                           fromfile='mkit.toml', tofile='mkit.toml', lineterm=''))
    if diff:
        ctx.out.line(diff)
    if write and diff:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            temp = Path(tmp.name)
            tmp.write(updated.encode('utf8'))
        try:
            if path.read_bytes() != original or path.is_symlink():
                invalid('Cannot replace a link or a changed mkit.toml')
            temp.chmod(path.stat().st_mode)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    return {'diff': diff, 'written': bool(write and diff), **(extra or {})}


def bind(ctx, company_id, write):
    """`company = "<id>"` into mkit.toml, with its diff, and requires raised."""
    project = ctx.project
    path = project.root / config.PROJECT_FILE
    text = path.read_bytes().decode('utf8')
    if tomllib.loads(text) != project.data:
        invalid('mkit.toml changed during planning. Run the command again.')
    return review(ctx, text, bind_text(text, project.data, company_id), write, {'company': company_id})


def proposal(ctx, use, write, company_id=None):
    project = ctx.project
    path = project.root / config.PROJECT_FILE
    original = path.read_bytes()
    text = original.decode('utf8')
    if tomllib.loads(text) != project.data:
        invalid('mkit.toml changed during planning. Run the command again.')
    Selection(config.Project(project.root, dict(project.data, use=use), project.user))
    updated = render(text, project.data, use, company_id)
    return review(ctx, text, updated, write, {'use': use, **({'company': company_id} if company_id else {})})


def preset_name(name):
    return 'full-v1' if name == 'full' else name


def chosen_company(project, named):
    """The company a setup writes: the one asked for, which must exist and must
    not silently replace the one this app is bound to. On a machine with
    profiles an unbound app needs one: a setup never leaves it unbound."""
    if named:
        company.load_profile(named)
        if project.company is not None and project.company.id != named:
            raise UsageError(f'this app is bound to {project.company.id}, not {named}', code='CONFLICT',
                             hint=f'Use `mkit company bind {named} --force` to move it, and read the diff.')
        return None if project.company is not None else named
    if project.company_state in ('unbound', 'unknown'):
        raise company.no_company(project)
    return None


def apply(ctx, preset, include, exclude, write, named=None):
    to_bind = chosen_company(ctx.project, named)
    old = ctx.project.section('use')
    if not preset and include is None and exclude is None:
        invalid('Supply --select, --exclude or --preset')
    if 'use' in ctx.project.data and ctx.project.selection.revision < cat.REVISION:
        invalid('Run mkit use update before changing selections')
    use = dict(old, catalog=cat.REVISION, preset=preset_name(preset or old.get('preset', 'minimal-v1')))
    for side, values in [('include', include), ('exclude', exclude)]:
        if values is not None or (preset and side in old):
            use[side] = values or []
    return proposal(ctx, use, write, to_bind)


def update(ctx, choices, write, yes):
    p = ctx.project
    s = p.selection
    if s.legacy:
        invalid('No [use] table. Run setup first.')
    old = p.section('use')
    use = dict(old, catalog=cat.REVISION)
    for side in ('include', 'exclude'):
        if side in use:
            use[side] = selectors(old, side)
    # Pin inherited choices that would change under the new namespace.
    for key in s.predecessors:
        current = Selection(config.Project(p.root, dict(p.data, use=use), p.user))
        if current.on(key) != s.on(key):
            use.setdefault('include' if s.on(key) else 'exclude', []).append(key)
    new = additions(p)
    if choices:
        for choice in selectors({'include': choices}, 'include'):
            if not any(matches(k, choice.removesuffix('.*')) for k in new):
                invalid(f'{choice} is not an update choice')
    pending = [k for k in new if not covered(s.preset, k)]
    if yes and pending:
        raise UsageError('New features need owner choices. Run mkit use update --json.',
                         code='FEATURE_OFF')
    # Re-evaluate old wildcards at the new revision. Pin every unanswered new
    # choice off, including descendants of a previously selected group.
    for key in new:
        wanted = any(matches(key, c.removesuffix('.*')) for c in choices or [])
        if not pending and choices is None and covered(s.preset, key):
            winner = s.selector(key)
            wanted = not winner or winner[0] == 'include'
        candidate = Selection(config.Project(p.root, dict(p.data, use=use), p.user))
        if candidate.on(key) != wanted:
            use.setdefault('include' if wanted else 'exclude', []).append(key)
    affected = {v.removesuffix('.*') for side in ('include', 'exclude') for v in old.get(side, [])}
    result = {'from_catalog': s.revision, 'catalog': cat.REVISION, 'new': new,
              'questions': questions(p, mode='update'), 'needs_choice': pending}
    for name in ('renames', 'splits', 'removed', 'deprecated'):
        result[name] = {k: v for k, v in getattr(cat, name).items()
                        if any(matches(k, a) for a in affected) or s.on(k) or k in s.predecessors.values()}
    result.update(proposal(ctx, use, write or yes))
    return result
