"""docs/commands.md, generated from the command registry.

The reference is built from the same declarations the CLI is built from, so
it cannot describe a flag that does not exist. tests/test_docs.py fails when
the committed file is stale; `python scripts/gen_docs.py` rewrites it.
"""
from . import __version__, catalog
from .registry import GROUPS, REGISTRY, RISKS

RISK_NOTE = {
    'read': 'looks only, changes nothing',
    'plan': 'reads remote state and shows a diff, changes nothing',
    'write': 'changes local files/git or a non-user-facing remote thing',
    'publish': 'changes what users, testers or Play review see; always confirmed',
}

SECTIONS = (
    ('Develop', ('run', 'devices', 'logs', 'emu', 'studio', 'version', 'bump', 'gradle')),
    ('Release', ('deploy', 'status', 'promote', 'rollout', 'share')),
    ('Store', ('listing', 'whatsnew', 'datasafety', 'testers')),
    ('Money', ('products', 'prices')),
    ('Insight', ('stats', 'vitals', 'crashes', 'reviews', 'aso')),
    ('Firebase', ('rules', 'config', 'remoteconfig', 'firebase')),
    ('UI kit', ('ui',)),
    ('About mkit', ('features', 'use', 'company', 'doctor', 'commands', 'schema', 'manual', 'guide', 'init', 'self')),
)


def _usage(cmd):
    parts = [f'mkit {cmd.name}']
    for a in cmd.args:
        flag = f'--{a.name.replace("_", "-")}'
        if a.kind == 'positional':
            parts.append(f'[{a.name}]' if a.nargs in ('?', '*') else f'<{a.name}...>' if a.nargs == '...' else f'<{a.name}>')
        elif a.kind == 'flag':
            parts.append(f'[-{a.short}]' if a.short and not a.long
                         else f'[-{a.short}|{flag}]' if a.short else f'[{flag}]')
        else:
            parts.append(f'[{flag} {a.name.upper()}{"..." if a.nargs == "+" else ""}]')
    return ' '.join(parts)


def _section_of(name):
    head = name.split(' ')[0]
    for title, names in SECTIONS:
        if head in names:
            return title
    return 'Other'


def render():
    lines = [
        '# mkit command reference',
        '',
        f'Generated from the command registry (mkit {__version__.rsplit(".", 1)[0]}.x). '
        'Do not edit by hand: run `python scripts/gen_docs.py`.',
        '',
        'Global options, accepted before or after any command: `--json`, `--human`, '
        '`--project PATH`, `--dry-run`, `--strict`, `--hold-review`, `--yes --confirm PACKAGE`, `--no-color`.',
        '',
        '## Risk classes',
        '',
        '| Class | Meaning |',
        '|---|---|',
    ]
    lines += [f'| {r} | {RISK_NOTE[r]} |' for r in RISKS]
    by_section = {}
    for name in sorted(REGISTRY):
        by_section.setdefault(_section_of(name), []).append(REGISTRY[name])
    for title, _ in SECTIONS + (('Other', ()),):
        cmds = by_section.get(title)
        if not cmds:
            continue
        lines += ['', f'## {title}', '']
        lines += ['| Command | Risk | What |', '|---|---|---|']
        lines += [f'| `{c.name}` | {c.risk} | {c.summary} |' for c in cmds]
        for c in cmds:
            lines += ['', f'### mkit {c.name}', '', f'`{c.risk}`'
                      + (f', needs `[{"]`, `[".join(c.needs)}]` in mkit.toml' if c.needs else ''), '']
            key = catalog.command_id(c.name)
            if key:
                targets = catalog.TARGETS.get(c.name, {})
                selection = ' or '.join(targets.values()) if targets else key
                lines += [f'Project selection with `[use]` is `{selection}`.', '']
            text = c.description or c.summary
            # Collapse the whitespace rather than swapping newlines for spaces: a
            # source file checked out with CRLF leaves a stray carriage return in
            # the middle of the line, so the same command rendered differently on
            # Windows than on Linux and the committed reference could not be
            # current on both at once. CI found this the day it was switched on.
            summary = ' '.join(text.split('\n\n')[0].split())
            lines += [summary, '', '```', _usage(c), '```']
            if c.args:
                lines += ['', '| Argument | What |', '|---|---|']
                for a in c.args:
                    label = a.name if a.kind == 'positional' else f'--{a.name.replace("_", "-")}'
                    if a.short:
                        label = f'-{a.short}' if not a.long else f'-{a.short}, {label}'
                    extra = f' (one of {", ".join(a.choices)})' if a.choices else ''
                    extra += f' (default {a.default})' if a.default not in (None, False) else ''
                    lines.append(f'| `{label}` | {a.help}{extra} |')
            if c.examples:
                lines += ['', 'Examples:', '', '```'] + list(c.examples) + ['```']
    group_lines = [f'- `{g}`: {s}' for g, s in sorted(GROUPS.items())]
    lines += ['', '## Command groups', ''] + group_lines + ['']
    return '\n'.join(lines)


def render_groups():
    lines = ['# Project feature catalog', '',
             f'Generated from catalog revision {catalog.REVISION}. See [selection rules](config.md).', '',
             '## Presets', '', 'All presets include essential commands. The default is `minimal-v1`.',
             'The legacy preset follows configured tables and existing defaults.',
             'The Compose standard excludes source. Integrity follows ownership.', '',
             '| Preset | Compatible kinds | Starting selection |', '|---|---|---|']
    for name, keys in catalog.PRESETS.items():
        kinds = catalog.PRESET_KINDS.get(name, catalog.KINDS)
        selection = ', '.join(keys) or ('table defaults' if name == 'legacy-v1' else 'essential only')
        if name == 'compose-standard-v1':
            selection += ' except ui.kit'
        lines.append(f'| `{name}` | {", ".join(kinds)} | {selection} |')
    for group in (k for k in catalog.CATALOG if '.' not in k):
        lines += ['', f'## {catalog.CATALOG[group].label}', '',
                  '| ID | Purpose | Kinds | Tables | Default | Since |',
                  '|---|---|---|---|---|---|']
        for key, item in sorted(catalog.CATALOG.items()):
            if key.split('.')[0] != group:
                continue
            default = 'essential' if key in catalog.ESSENTIAL or key == 'core' else 'off'
            if key.startswith('ui.integrity'):
                default = 'owned files'
            kinds = 'all' if item.platforms == catalog.KINDS else ', '.join(item.platforms)
            purpose = item.help.split(' Automatically includes ')[0] if key in catalog.MODULES else item.help
            lines.append(f'| `{key}` | {purpose} | {kinds} | {", ".join(item.requires)} | {default} | {item.since} |')
    lines += ['', '## Compose module dependencies', '',
              'Each ID starts with `ui.kit.`. Sync follows all direct dependencies recursively.', '',
              '| Module | Kotlin files | Direct dependencies |', '|---|---|---|']
    for key, spec in sorted(catalog.MODULES.items()):
        deps = ', '.join(dep.removeprefix('ui.kit.') for dep in spec['deps']) or 'None'
        files = ', '.join(spec['files'])
        lines.append(f'| `{key.removeprefix("ui.kit.")}` | {files} | {deps} |')
    return '\n'.join(lines + [''])
