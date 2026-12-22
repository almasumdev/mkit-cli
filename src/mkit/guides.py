"""The guides: how an app should do the things every app has to do.

Each guide is a markdown file in docs/ that ships inside the package (as
mkit/_guides/, listed under force-include in pyproject.toml), so
`mkit guide about` works offline on any machine. A guide is written once, for
everyone, and a studio's own details are filled in from its settings:

    {{studio.name}}                 a value, from [studio] in mkit.toml or
                                    ~/.mkit/config.toml
    {{about.rating_heading}}        a value with a default in DEFAULTS, or
    {{studio.tagline|...}}          after the bar (never inside a table)
    {{app.name|<App>}}              the app, inside a project; <App> outside

A value that is not set renders as ‹studio.name›, visible, so a guide never
quietly prints a blank where a fact should be - and `unset` names every one.

Parts a studio can leave out are marked, and dropped when [about] parts does
not list them:

    <!-- part:ask -->            on its own line: up to <!-- /part:ask -->
    | 7 | ... | <!-- part:ask --> at the end of a line: that line only

A studio may keep rules of its own beside a guide - decisions that are true
for it and nobody else - in a house folder: the file of the same name, which is
appended after the guide under a heading saying it overrides what it
contradicts. By default that folder is docs/house in the engine's own git
checkout; [guide] house_dir points anywhere else. On a machine with company
profiles the default is off: a company names its own folder in its profile, and
the guides of an app that names no company carry no house rules at all.

An app may keep its own on top, in its own repo: docs/guides/<file> (or
[guide] app_dir), appended last and winning over both. An app that names a
guide in [guide] replace uses its own file alone.
"""
import os
import re
from pathlib import Path

from . import company, config, catalog, optional
from .errors import UsageError

_LOCAL = optional.load('local_extras')

# name -> (file, one-line description)
GUIDES = {
    'setup': ('setup.md', 'choose project features and review catalog updates'),
    'about': ('about-screen.md', 'the About screen: its parts, words, marks and behaviour'),
    'review': ('in-app-review.md', 'asking for a rating: when, where, and the rules Play enforces'),
    'pro': ('pro-ask.md', 'asking free users to get Pro: when, how often, what it says'),
    'update': ('in-app-update.md', 'checking for updates: Play decides, your policy says how hard to ask'),
    'aso': ('aso.md', 'being found on Play: the indexed fields, winnable keywords, the title'),
    'support': ('support-replies.md', 'answering users by email: plain text, every point, the sign-off'),
    'ui': ('ui-standard.md', 'the UI standard: rows, buttons, dialogs, sheets, colours, Pro, About, updates'),
    'store': ('store.md', 'the store/ folder: what lives where, in every language'),
    'art': ('store-art.md', 'screenshots and the feature graphic, from real captures'),
    'news': ('news-topics.md', 'news and offer notifications over FCM topics'),
    **(_LOCAL.GUIDES if _LOCAL else {}),
    'branches': ('branches.md', 'git branches: what dev and main hold, when to merge, what may be deleted'),
}

# No feature switches these off, and an app's or studio's own file needs no feature markers.
ALWAYS = frozenset({'setup', 'branches'})

ABOUT_PARTS = ('mark', 'name', 'version', 'what', 'rating', 'maker', 'ask', 'more_apps', 'footer')

# The words a guide uses when [about] does not reword them. Kept here rather
# than after a bar in the guide, because a bar inside a markdown table ends the
# cell and the guide would not read on GitHub.
DEFAULTS = {
    'about.rating_heading': 'Enjoying <App>?',
    'about.rating_line': 'Rate it on Google Play and support our work.',
    'about.maker_heading': 'Meet the developer',
    'about.ask': 'We design and build mobile apps. <App> is one of ours. If you have one in mind, '
                 'tell us about it.',
    'about.email_button': 'Start a project',
    'about.website_button': 'Website',
    'about.more_heading': 'More from us',
    'about.more_line': 'Everything we have on the store, in one place.',
    'support.signoff': 'The <App> team',
}

# Only these placeholders ever resolve: the public identity and display fields,
# named one by one. Anything else (a token, a key, an alias such as
# `support.apikey`, any other MKIT_* setting) stays as written, so a guide kept
# in a repo cannot print a secret through `{{telegram.json_base64}}`.
PUBLIC_KEYS = frozenset({
    'studio.name', 'studio.tagline', 'studio.email', 'studio.website', 'studio.privacy_url',
    'studio.terms_url', 'studio.play_developer_id', 'studio.developer', 'studio.developer_role',
    'studio.portfolio', 'studio.photo',
    'about.rating_heading', 'about.rating_line', 'about.maker_heading', 'about.ask', 'about.email_button',
    'about.website_button', 'about.more_heading', 'about.more_line',
    'support.signoff',
    'app.name', 'app.package', 'app.kind', 'play.package',
})


def public_placeholder(key):
    """Whether `{{key}}` may be filled in: an exact public display field."""
    return key in PUBLIC_KEYS


_PLACEHOLDER = re.compile(r'\{\{\s*([a-z_]+(?:\.[a-z0-9_]+)+)\s*(?:\|([^}]*))?\}\}')
_BLOCK_OPEN = re.compile(r'^\s*<!--\s*part:([a-z_]+)\s*-->\s*$')
_BLOCK_CLOSE = re.compile(r'^\s*<!--\s*/part:([a-z_]+)\s*-->\s*$')
_LINE_PART = re.compile(r'<!--\s*part:([a-z_]+)\s*-->\s*$')

_ENGINE = Path(__file__).resolve().parent


def _locate(filename):
    """The guide inside the package (an install), else in the checkout's docs/."""
    for candidate in (_ENGINE / '_guides' / filename, _ENGINE.parents[1] / 'docs' / filename):
        if candidate.is_file():
            return candidate
    return None


def settings(project):
    """A get(dotted, default) over env, the project, the company profile, then
    ~/.mkit/config.toml. A company's identity never comes from the machine file:
    with profiles on the machine, and no project or none bound, an identity key
    is simply unset."""
    if project is not None:
        return project.get_safe
    user_file = config.home() / 'config.toml'
    user = config._read_toml(user_file) if user_file.is_file() else {}
    guarded = company.profiles_exist()

    def get(dotted, default=None):
        if guarded and company.is_identity(dotted):
            return default
        env = os.environ.get('MKIT_' + dotted.replace('.', '_').upper())
        if env is not None:
            return env
        value = config._dig(user, dotted)
        return default if value is None else value
    return get


def _note(warnings, text):
    if warnings is not None and text not in warnings:
        warnings.append(text)


def canonical_house(value, declaring_dir):
    """The one canonical spelling of a house rules folder: `~` expanded, a
    relative path resolved against the folder of the file that declares it
    (`declaring_dir`), symlinks resolved. None when the path is relative and
    there is no declaring folder. The company check and the guides both use it,
    so the path that was checked is the path that is read."""
    path = Path(os.path.expanduser(str(value).strip()))
    if not path.is_absolute():
        if declaring_dir is None:
            return None
        path = Path(declaring_dir) / path
    return Path(os.path.realpath(path))


def _inside(path, folder):
    path, folder = os.path.normcase(str(path)), os.path.normcase(str(folder))
    return path == folder or path.startswith(folder.rstrip('\\/') + os.sep)


def _declared_house(project):
    """(value, folder it was declared in, kind) of the winning guide.house_dir. A
    relative path means relative to the file that declares it, never the working
    folder; an environment variable has no file, so its base is None."""
    guarded = company.profiles_exist()
    if project is not None:
        layer = next(iter(project.layers('guide.house_dir')), None)
        if layer is None or layer.value in (None, ''):
            return None
        bases = {'env': None, 'project': project.root, 'machine': config.home(),
                 'company': project.company.path.parent if project.company is not None else None}
        return layer.value, bases.get(layer.kind), layer.kind
    env = os.environ.get('MKIT_GUIDE_HOUSE_DIR')
    if env:
        return env, None, 'env'
    if guarded:
        return None
    user_file = config.home() / 'config.toml'
    value = config._dig(config._read_toml(user_file), 'guide.house_dir') if user_file.is_file() else None
    return (value, config.home(), 'machine') if value else None


def house_folder(project, warnings=None):
    """The folder of this studio's own rules, or None. With company profiles it
    is the bound company's own folder and nothing else: a different one (set in
    mkit.toml or the environment) is left out with a warning."""
    declared = _declared_house(project)
    if not company.profiles_exist():
        if declared:
            # As it always was: relative to the working folder.
            return Path(declared[0]).expanduser()
        return _ENGINE.parents[1] / 'docs' / 'house'
    # The engine checkout's own docs/house is one studio's rules: with company
    # profiles each company names its own folder or has none.
    if not declared:
        return None
    value, base, kind = declared
    if project is None or project.company is None:
        _note(warnings, f'House rules ({value}) were left out: this app is not bound to a company. '
                        'Run `mkit company bind <id>`.')
        return None
    profile = project.company
    named = profile.value('guide.house_dir')
    expected = canonical_house(named, profile.path.parent) if named else None
    actual = canonical_house(value, base)
    if expected is not None and actual is not None and os.path.normcase(str(actual)) == os.path.normcase(str(expected)):
        return expected
    if actual is not None and (('guide.house_dir', str(value)) in company.exceptions(project)):
        return actual            # named in allow_foreign on purpose
    _note(warnings, f'House rules ({value}) were left out: that is not company {profile.id}\'s own house '
                    'rules folder' + ('' if named else ' (the profile has none)') + '.')
    return None


def house_file(filename, project, warnings=None):
    folder = house_folder(project, warnings)
    if folder is None:
        return None
    found = folder / filename
    if not found.is_file():
        return None
    if company.profiles_exist():
        real = Path(os.path.realpath(found))
        if not _inside(real, Path(os.path.realpath(folder))):
            _note(warnings, f'House rules file {filename} was left out: it is a link to outside the house folder.')
            return None
        return real
    return found


def _keep_parts(text, enabled):
    """Drop the parts not in `enabled` (None keeps every one) and every marker."""
    def keep(part):
        return enabled is None or part in enabled
    out, skipping = [], None
    for line in text.split('\n'):
        opened = _BLOCK_OPEN.match(line)
        if opened:
            if not keep(opened.group(1)):
                skipping = opened.group(1)
            continue
        closed = _BLOCK_CLOSE.match(line)
        if closed:
            if skipping == closed.group(1):
                skipping = None
            continue
        if skipping:
            continue
        inline = _LINE_PART.search(line)
        if inline:
            if not keep(inline.group(1)):
                continue
            line = _LINE_PART.sub('', line).rstrip()
        out.append(line)
    return '\n'.join(out)


def app_file(filename, project, warnings=None):
    """The app's own version of a guide, in its repo: docs/guides/ unless [guide] app_dir says.
    With company profiles the folder must be inside this project (symlinks
    resolved) and comes from mkit.toml only: no machine or environment setting
    can point an app at another company's rules."""
    if project is None:
        return None
    if not company.profiles_exist():
        folder = project.root / project.get('guide.app_dir', 'docs/guides')
        found = folder / filename
        return found if found.is_file() else None
    named = config._dig(project.data, 'guide.app_dir')
    relative = str(named).strip() if isinstance(named, str) and named.strip() else 'docs/guides'
    root = Path(os.path.realpath(project.root))
    folder = Path(os.path.realpath(root / relative))
    if not _inside(folder, root):
        _note(warnings, f'The app rules folder ({relative}) was left out: it is outside this app.')
        return None
    found = Path(os.path.realpath(folder / filename))
    if not found.is_file():
        return None
    if not _inside(found, root):
        _note(warnings, f'The app rules file {filename} was left out: it is a link to outside this app.')
        return None
    return found


def _append(text, heading, note, extra):
    return (text.rstrip('\n') + f'\n\n---\n\n## {heading}\n\n*{note}*\n\n'
            + extra.strip() + '\n')


_MARK = re.compile(r'^\s*<!-- (/?)feature:([a-z0-9.-]+) -->\s*$')


def selected(name, project):
    if not project or not project.has('use') or name in ALWAYS:
        return True
    if name == 'ui':
        return any(k.startswith('ui.') and 'guide' in catalog.CATALOG[k].enforcement
                   for k in project.selection.enabled)
    return project.allows(catalog.GUIDES[name])


def problems(name, project):
    if project and project.has('use') and selected(name, project):
        try:
            render(name, project, raw=True)
        except UsageError as error:
            return [error.message]
        except FileNotFoundError as error:
            return [str(error)]
    return []


def available(name, project):
    return selected(name, project) and not problems(name, project)


def _filter(text, selection, marked_only=False, within=None):
    """`within` keeps only the sections whose feature starts with it (and drops unmarked text)."""
    lines, stack = [], []
    for line in text.splitlines(keepends=True):
        marker = _MARK.fullmatch(line)
        if marker:
            closing, key = marker.groups()
            if closing:
                if not stack or stack.pop() != key:
                    raise UsageError(f'Unbalanced feature marker {key}', code='BAD_GUIDE')
            else:
                stack.append(key)
        elif selection is None or (
                selection.on(stack[-1]) and (within is None or stack[-1].startswith(within))
                if stack else not (marked_only or within)):
            lines.append(line)
    if stack:
        raise UsageError(f'Unclosed feature marker {stack[-1]}', code='BAD_GUIDE')
    return ''.join(lines)


def render(name, project=None, raw=False, anyway=False):
    """The guide as text, filled in for this studio and app. Returns (text, info).

    Three layers, each winning over the one before: the guide, the studio's
    house rules, the app's own file. An app that lists the guide in
    [guide] replace uses its own file alone.
    """
    if not anyway and not selected(name, project):
        raise UsageError(f'{catalog.GUIDES[name]} guidance is off. Use mkit guide {name} --anyway '
                         'to read the full reference.', code='FEATURE_OFF')
    selection = project.selection if project and project.has('use') and not anyway else None
    filename, _ = GUIDES[name]
    path = _locate(filename)
    if path is None:
        raise FileNotFoundError(filename)
    get = settings(project)
    warnings = []
    app = app_file(filename, project, warnings)
    replaced = app is not None and name in (get('guide.replace') or ())

    def scoped(extra):
        value = extra.read_text(encoding='utf-8')
        if selection and name not in ALWAYS and '<!-- feature:' not in value:
            raise UsageError(f'Unscoped guide {extra}. Add feature markers or read with --anyway.',
                             code='UNSCOPED_GUIDE')
        return _filter(value, selection) if project and project.has('use') else value

    if replaced:
        text, house = scoped(app), None
    else:
        text = path.read_text(encoding='utf-8')
        if name == 'ui' and anyway and (supplement := _locate('ui-sections.md')):
            text += '\n' + supplement.read_text(encoding='utf-8')
        if name == 'ui' and selection:
            text = _filter(text, selection, marked_only=True).strip() + '\n'
            supplement = _locate('ui-sections.md')
            if supplement:
                text += _filter(supplement.read_text(encoding='utf-8'), selection, marked_only=True)
            for other, rule in [('review', 'feedback'), ('update', 'update-row')]:
                if selection.on('ui.settings.' + rule):
                    related = GUIDES[other][0]
                    extra = app_file(related, project, warnings)
                    sources = [extra] if extra and other in (get('guide.replace') or ()) else [
                        _locate(related), house_file(related, project, warnings), extra]
                    for source in filter(None, sources):
                        value = source.read_text(encoding='utf-8')
                        if '<!-- feature:' not in value:
                            raise UsageError(f'Unscoped guide {source}. Ask the owner which sections apply.',
                                             code='UNSCOPED_GUIDE')
                        text += '\n' + _filter(value, selection, marked_only=True, within='ui.settings.')
        else:
            # The Settings excerpts also belong to the standalone review and update guides.
            text = _filter(text, None)
        house = house_file(filename, project, warnings)
        if house:
            text = _append(text, "This studio's own rules",
                           'Kept by this studio, beside the guide above. Where the two disagree, '
                           'these win.', scoped(house))
        if app:
            text = _append(text, "This app's own rules",
                           "Kept in this app's repo. Where they disagree with anything above, "
                           'they win.', scoped(app))
    if warnings:
        text = text.rstrip('\n') + '\n\n> Left out: ' + ' '.join(warnings) + '\n'
    info = {'guide': name, 'file': str(app if replaced else path),
            'house': str(house) if house else None, 'app': str(app) if app else None,
            'replaced': replaced, 'unset': [], 'blocked': [], 'warnings': warnings}
    if raw:
        return text, info

    parts = get('about.parts') if name == 'about' else None
    text = _keep_parts(text, set(parts) if parts is not None else None)

    unset, blocked = [], []

    def fill(match):
        key, default = match.group(1), match.group(2)
        if not public_placeholder(key):
            if key not in blocked:
                blocked.append(key)
            return match.group(0)
        if default is None:
            default = DEFAULTS.get(key)
        value = get(key)
        if value not in (None, ''):
            return str(value)
        if default is not None:
            return default
        if key not in unset:
            unset.append(key)
        return f'‹{key}›'

    info['unset'], info['blocked'] = unset, blocked
    return _PLACEHOLDER.sub(fill, text), info
