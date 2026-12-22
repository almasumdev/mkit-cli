"""Company profiles: keep the identity and keys of each developer account apart.

One machine can run apps of several companies (developer accounts or studios).
Nothing of company A may ever be used for an app of company B: not its name,
Play account, service-account key, Firebase project or house rules, not even
when a setting is missing or wrong. So the engine fails closed.

A company is two files in `~/.mkit/companies/` (or `$MKIT_HOME/companies/`):

    <id>.toml     identity: name, [studio], [about], [support], [guide] house_dir,
                  [play] console_account / console_developer, [google] projects
                  (the Firebase and Cloud project ids it owns), [packages] prefixes
    <id>.env      its secrets: the Play, Firebase and App Store Connect keys,
                  Telegram, the Play reports bucket

A project names its company with a top-level `company = "<id>"` in mkit.toml
(`mkit company bind <id>`). Nothing is ever inferred from the app's name, the
shell, the folder or the last command.

    no profile on the machine     legacy: everything works as before
    profiles, project bound       identity from the project or its own profile only
    profiles, project not bound   every command that touches identity, accounts,
                                  keys, Firebase, a store, a release or the guides
                                  refuses, and says `mkit company bind <id>`

Profile keys the checks read beyond identity: [packages] prefixes (Android package
and iOS bundle id), [google] projects, [appstore] issuer_ids (required for any App
Store Connect key in use) and team_ids, [telegram] chat_ids (a shell Telegram key
may stand in for the company's only if its chat is listed), [play] studio ids.
The companies folder fails closed: a badly named, unreadable or invalid .toml or
.env in it is an error (BAD_COMPANY_PROFILES), never "no profiles".

Cross-checks (`check`) run before any such command does its work, so before a
release bumps, snapshots or uploads, and before any write to a network service.
"""
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from . import config, optional
from .errors import MkitError, UsageError

_LOCAL = optional.load('local_extras')
ID = re.compile(r'^[a-z0-9][a-z0-9_-]{0,39}$')
_PACKAGE_KEYS = frozenset({'app.package', 'play.package', 'appstore.bundle_id'})
MIN_ENGINE = '0.11.0'

# Identity: who the company is. These keys never come from the machine file
# once profiles exist.
IDENTITY_PREFIXES = ('studio.', 'about.', 'support.')
IDENTITY_KEYS = ('guide.house_dir', 'console.account', 'console.developer', 'console.profile_directory')
# Where the profile keeps what the project calls console.*
ALIASES = {
    'console.account': 'play.console_account',
    'console.developer': 'play.console_developer',
    'console.profile_directory': 'play.console_profile_directory',
}
# Every identity key mkit reads, for the "where did this come from" report.
KNOWN_IDENTITY = (
    'studio.name', 'studio.tagline', 'studio.email', 'studio.website', 'studio.privacy_url',
    'studio.terms_url', 'studio.play_developer_id', 'studio.developer', 'studio.developer_role',
    'studio.portfolio', 'studio.photo', 'support.signoff', 'guide.house_dir',
    'console.account', 'console.developer', 'console.profile_directory',
)

# Secrets that belong to a company. The machine .env never supplies them once
# profiles exist.
_SCOPED = re.compile(r'^(?:MKIT_)?(?:(?:PLAY_SERVICE_ACCOUNT|APP_STORE_CONNECT|FIREBASE_SERVICE_ACCOUNT|TELEGRAM)'
                     r'(?:_JSON_BASE64|_FILE)?|PLAY_REPORTS_BUCKET)$')

# Commands that never touch identity, accounts, keys, a store or a release:
# discovery, local development and setup. Everything else is gated. A new
# command is gated until it is listed here.
OPEN_COMMANDS = frozenset({
    'commands', 'schema', 'manual', 'doctor', 'features', 'init', 'version',
    'run', 'devices', 'emu', 'logs', 'studio', 'ui check', 'ui sync',
    'datasafety types',
})
OPEN_GROUPS = frozenset({'company', 'use', 'self'})

# `bump` is gated (it commits to the app's repo) and `gradle` is open only for
# the local tasks below: any other task can publish, upload or distribute.
_GRADLE_TASK = re.compile(r'^(?:(?:assemble|compile|test|lint)[A-Za-z0-9_]*|clean|build|tasks|help|dependencies|projects)$')
_GRADLE_NEVER = re.compile(r'publish|upload|appdistribution|deploy|distribut|playstore', re.I)
_GRADLE_FLAGS = frozenset({'-i', '--info', '-d', '--debug', '-w', '--warn', '-q', '--quiet', '-s', '--stacktrace',
                           '-S', '--full-stacktrace', '--no-daemon', '--daemon', '--offline', '--continue',
                           '--rerun-tasks', '--build-cache', '--no-build-cache', '--parallel', '--no-parallel',
                           '--configure-on-demand', '--refresh-dependencies', '-m', '--dry-run'})
_GRADLE_VALUE_FLAGS = frozenset({'--tests', '--max-workers'})
_GRADLE_PREFIX_FLAGS = ('--console=', '--warning-mode=')

# The only keys ~/.mkit/config.toml may supply once the machine has company
# profiles: tool preferences, never identity, signing, targets or Play ids.
MACHINE_PREFS = ('safety.', 'art.browser', 'app.java_home', 'app.flutter_sdk',
                 'play.upload_workers', 'play.upload_timeout', 'play.upload_chunk_mb',
                 *(_LOCAL.MACHINE_PREFS if _LOCAL else ()))


def open_commands(*names):
    """A command module with static, identity-free commands lists them here."""
    global OPEN_COMMANDS
    OPEN_COMMANDS = OPEN_COMMANDS | frozenset(names)


def is_identity(dotted):
    return dotted in IDENTITY_KEYS or dotted.startswith(IDENTITY_PREFIXES)


def machine_allowed(dotted):
    """Whether the machine config.toml may supply this key on a machine with profiles."""
    return not is_identity(dotted) and dotted.startswith(MACHINE_PREFS)


def safe_gradle(tasks):
    """True when every task is a local one (assemble, compile, test, lint, clean,
    build) with no publish, upload or distribution in its name, and every flag is
    a plain logging or speed flag. Anything else may reach a store."""
    tasks = list(tasks or [])
    if not tasks:
        return False
    skip = False
    named = 0
    for token in tasks:
        if skip:
            skip = False
            continue
        if not isinstance(token, str):
            return False
        if token.startswith('-'):
            if token in _GRADLE_VALUE_FLAGS:
                skip = True
            elif token not in _GRADLE_FLAGS and not token.startswith(_GRADLE_PREFIX_FLAGS):
                return False
            continue
        task = token.rsplit(':', 1)[-1]
        if not _GRADLE_TASK.fullmatch(task) or _GRADLE_NEVER.search(task):
            return False
        named += 1
    return named > 0 and not skip


def company_secret(key):
    """Whether a .env key (or MKIT_* variable) is one of a company's secrets."""
    return bool(_SCOPED.match(key))


# ---------------------------------------------------------------- profiles

def companies_dir():
    return config.home() / 'companies'


_PROFILE_FILE = re.compile(r'^(.*)\.(toml|env)$', re.IGNORECASE)


def scan():
    """([id, ...], [problem, ...]) for the companies folder. Every file in it that
    ends in .toml or .env is looked at: a file that is badly named (`Acme.toml`),
    unreadable, not valid TOML or not UTF-8 is a problem, never "no profiles"."""
    folder = companies_dir()
    try:
        os.lstat(folder)
    except FileNotFoundError:
        return [], []                 # nothing there: a machine with no profiles
    except OSError as error:          # present but cannot be looked at: never "legacy"
        return [], [f'{folder} cannot be read ({type(error).__name__})']
    if not folder.is_dir():
        return [], [f'{folder} is not a folder']
    try:
        entries = sorted(folder.iterdir())
    except OSError as error:
        return [], [f'{folder} cannot be read ({type(error).__name__})']
    ids, problems = [], []
    for path in entries:
        match = _PROFILE_FILE.fullmatch(path.name)
        if not match:
            continue
        stem, ext = match.group(1), match.group(2)
        if ext != ext.lower() or not ID.fullmatch(stem):
            problems.append(f'{path} is not a valid company file name: use <id>.toml and <id>.env, '
                            'the id lower case letters, digits, - and _')
            continue
        if linked(path):
            problems.append(f'{path} is a link: a profile must be a real file in the companies folder')
            continue
        if not path.is_file():
            problems.append(f'{path} is not a file')
            continue
        try:
            if ext == 'toml':
                data = config._read_toml(path)
                if 'id' in data and data['id'] != stem:
                    problems.append(f'{path} says id = "{data["id"]}" but the file is named {stem}')
                    continue
                ids.append(stem)
            else:
                path.read_bytes().decode('utf-8-sig')
        except UsageError as error:
            problems.append(error.message)
        except (OSError, UnicodeDecodeError) as error:
            problems.append(f'{path} cannot be read ({type(error).__name__})')
    if ids or problems:
        _SEEN.add(os.path.normcase(str(folder)))
    return sorted(ids), problems


_SEEN = set()      # folders in which this process has seen profiles (or a bad folder)


def profiles_seen():
    """Whether this process has ever found profiles (or a bad folder) here. Once true
    it stays true: removing the folder in the middle of a command restores nothing."""
    return os.path.normcase(str(companies_dir())) in _SEEN


def linked(path):
    """A symbolic link or a Windows junction: a profile file must be a real file."""
    path = Path(path)
    return path.is_symlink() or bool(getattr(path, 'is_junction', lambda: False)())


def profile_problems():
    """What is wrong with the companies folder, for the commands that report it."""
    return scan()[1]


def list_ids():
    ids, problems = scan()
    if problems:
        more = f' (and {len(problems) - 1} more)' if len(problems) > 1 else ''
        raise UsageError(f'the company profiles on this machine are not usable: {problems[0]}{more}',
                         hint=f'Fix or remove the file in {companies_dir()}. While it is there, mkit '
                              'refuses to guess which companies exist.',
                         code='BAD_COMPANY_PROFILES', lines=problems)
    return ids


def profiles_exist():
    return bool(list_ids())


@dataclass
class Profile:
    id: str
    path: Path
    data: dict = field(default_factory=dict)

    @property
    def env_path(self):
        return self.path.with_suffix('.env')

    @property
    def name(self):
        return str(self.data.get('name') or config._dig(self.data, 'studio.name') or self.id)

    def value(self, dotted):
        return config._dig(self.data, ALIASES.get(dotted, dotted))

    def items(self, dotted):
        found = config._dig(self.data, dotted)
        return [str(v).strip() for v in found] if isinstance(found, list) else []

    @property
    def prefixes(self):
        return self.items('packages.prefixes')

    @property
    def projects(self):
        return self.items('google.projects')

    @property
    def issuer_ids(self):
        return self.items('appstore.issuer_ids')

    @property
    def team_ids(self):
        return self.items('appstore.team_ids')

    @property
    def telegram_chat_ids(self):
        return self.items('telegram.chat_ids')

    def summary(self):
        return {'id': self.id, 'name': self.name}


def load_profile(company_id):
    if not isinstance(company_id, str) or not ID.fullmatch(company_id):
        raise UsageError(f'"{company_id}" is not a company id', code='UNKNOWN_COMPANY',
                         hint='A company id is lower case letters, digits, - and _, such as "acme".')
    known = list_ids()      # a folder with any bad profile file is an error, whoever is asked for
    path = companies_dir() / f'{company_id}.toml'
    if not path.is_file():
        raise UsageError(f'no company "{company_id}" on this machine',
                         hint=('Known companies: ' + ', '.join(known) + '. ' if known else '')
                              + f'`mkit company new {company_id}` creates it.',
                         code='UNKNOWN_COMPANY')
    data = config._read_toml(path)
    if 'id' in data and data['id'] != company_id:
        raise UsageError(f'{path} says id = "{data["id"]}" but the file is named {company_id}',
                         code='BAD_CONFIG')
    return Profile(company_id, path, data)


# ---------------------------------------------------------------- refusal

def no_company(project, what=None):
    ids = list_ids()
    state = getattr(project, 'company_state', 'unbound') if project is not None else None
    if project is None:
        message = 'this machine has company profiles, so this command needs an app folder bound to a company'
        hint = 'Run it inside an app folder (or pass --project) that names its company: `mkit company bind <id>`.'
    elif state == 'unknown':
        named = project.data.get('company')
        message = f'mkit.toml names company "{named}", which has no profile on this machine'
        hint = ('Known companies: ' + (', '.join(ids) or 'none') + f'. `mkit company bind <id>` fixes mkit.toml, '
                f'`mkit company new {named}` creates the profile.')
    else:
        message = ('this app is not bound to a company' if what is None
                   else f'{what} is company identity, and this app is not bound to a company')
        hint = ('Run `mkit company bind <id>`. ' + ('Companies: ' + ', '.join(ids) + '.' if ids else ''))
    return UsageError(message, hint=hint.strip(), code='NO_COMPANY')


_EMAIL_KEYS = frozenset({'console.account', 'studio.email'})
_URL_KEYS = frozenset({'studio.website', 'studio.privacy_url', 'studio.terms_url', 'studio.portfolio',
                       'studio.photo'})


def _same_url(a, b):
    """Scheme and host ignore case; the path, query and fragment do not."""
    x, y = urlsplit(a), urlsplit(b)
    if not (x.scheme and x.netloc and y.scheme and y.netloc):
        return a == b
    return (x.scheme.casefold(), x.netloc.casefold(), x.path, x.query, x.fragment) == (
        y.scheme.casefold(), y.netloc.casefold(), y.path, y.query, y.fragment)


def same_value(dotted, a, b):
    """Whether two values of one identity key are the same. Case is ignored for
    emails, hostnames and package ids only; a path, a name or an id is exact
    (surrounding spaces never count)."""
    a, b = str(a).strip(), str(b).strip()
    if dotted == 'guide.house_dir':
        return same_dir(a, None, b, None)
    if dotted in _EMAIL_KEYS:
        return a.casefold() == b.casefold()
    if dotted in _URL_KEYS:
        return _same_url(a, b)
    if dotted in _PACKAGE_KEYS:
        return a.casefold() == b.casefold()
    return a == b


def guard_override(project, dotted, layers):
    """An environment value for an identity key must equal what the project or
    its company says: it can pick nothing the company does not."""
    if not layers or layers[0].kind != 'env':
        return
    rest = [layer for layer in layers[1:] if layer.kind in ('project', 'company')]
    expected = rest[0] if rest else None
    if expected is None or not same_value(dotted, layers[0].value, expected.value):
        raise UsageError(
            f'{layers[0].source} sets {dotted}, but company {project.company.id} '
            + ('says something else' if expected else 'does not set it'),
            hint=f'Unset the variable, or put the value in the company profile ({project.company.path}).',
            code='ENV_FOREIGN')


def check_flag(project, dotted, value):
    """A command flag for an identity key must match the company too."""
    if project is None or not value:
        return
    if project.company_state in ('unbound', 'unknown'):
        raise no_company(project, dotted)
    if project.company is None:
        return
    expected = project.company.value(dotted)
    if expected is None or not same_value(dotted, value, expected):
        raise UsageError(f'--{dotted.split(".")[-1].replace("_", "-")} {value} is not company '
                         f'{project.company.id}\'s {dotted}', code='FLAG_FOREIGN',
                         hint=f'Use the account in the company profile ({project.company.path}).')


def is_open(name, args=None):
    if name in OPEN_COMMANDS or name.split(' ')[0] in OPEN_GROUPS:
        return True
    if name == 'gradle':
        return args is not None and safe_gradle(getattr(args, 'tasks', None))
    if name == 'guide':
        # The list, the setup guide and the branch rule carry no identity.
        return not getattr(args, 'name', None) or args.name in ('setup', 'branches')
    return False


def state_of(project):
    if project is not None:
        return project.company_state
    try:
        return 'unbound' if profiles_exist() else 'legacy'
    except UsageError:
        return 'unbound'      # a bad companies folder: locked, and the company commands say why


def gate(project, name, args=None):
    """Raise unless this command may run for this project (or no project)."""
    if is_open(name, args) or state_of(project) in ('legacy', 'bound'):
        return
    raise no_company(project)


def info(project):
    """The `company` object every report of a bound project carries."""
    if project is None or project.company is None:
        return None
    result = {'id': project.company.id, 'name': project.company.name}
    allowed = exceptions(project)
    if allowed:
        result['allow_foreign'] = [f'{f}={v}' for f, v in sorted(allowed)]
    return result


def header(project):
    me = info(project)
    if me is None:
        return None
    text = f'company: {me["name"]} ({me["id"]})  app: {project.package or project.name}'
    if me.get('allow_foreign'):
        text += '  allow_foreign: ' + ', '.join(me['allow_foreign'])
    return text


def exceptions(project):
    """{(field, value)} the app names as foreign on purpose (`allow_foreign`)."""
    raw = project.data.get('allow_foreign', [])
    bad = not isinstance(raw, list) or any(
        not isinstance(x, str) or '=' not in x or not x.split('=', 1)[0].strip()
        or not x.split('=', 1)[1].strip() for x in raw)
    if bad:
        raise UsageError('allow_foreign needs a list of "field=value" entries', code='BAD_CONFIG',
                         hint='Each names one exact field and value, for example '
                              'allow_foreign = ["package=com.other.app"]. `mkit company check` lists the fields.')
    return {tuple(part.strip() for part in x.split('=', 1)) for x in raw}


# ---------------------------------------------------------------- checks

@dataclass
class Finding:
    check: str
    field: str
    value: str
    source: str
    problem: str | None = None
    waived: bool = False
    code: str | None = None      # a more specific error code than COMPANY_MISMATCH
    hint: str | None = None

    def text(self):
        if self.problem is None:
            return f'{self.field} {self.value} (from {self.source}) is the company\'s'
        return f'{self.field} {self.value} (from {self.source}) {self.problem}'

    def as_dict(self):
        return {'check': self.check, 'field': self.field, 'value': self.value, 'source': self.source,
                'ok': self.problem is None, 'allowed_foreign': self.waived,
                **({'problem': self.problem} if self.problem else {})}


@dataclass
class Report:
    company: Profile
    findings: list = field(default_factory=list)
    allow_foreign: list = field(default_factory=list)
    unused: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    @property
    def problems(self):
        return [f for f in self.findings if f.problem and not f.waived]

    @property
    def waived(self):
        return [f for f in self.findings if f.problem and f.waived]

    @property
    def ok(self):
        return not self.problems

    def as_dict(self):
        return {'company': self.company.summary(), 'ok': self.ok,
                'checks': [f.as_dict() for f in self.findings],
                'problems': [f.text() + self._fix(f) for f in self.problems],
                'allow_foreign': list(self.allow_foreign),
                'allowed_foreign': [f.text() for f in self.waived],
                'unused_allow_foreign': list(self.unused), 'notes': list(self.notes)}

    def _fix(self, finding):
        return f'. To allow it on purpose, name it in allow_foreign: "{finding.field}={finding.value}"'


def _dir_key(value, base):
    path = Path(os.path.expanduser(str(value).strip()))
    if base is not None and not path.is_absolute():
        path = Path(base) / path
    return os.path.normcase(os.path.abspath(path))


def canonical_dir(value, base):
    """An absolute, symlink-free path for a folder setting, or None when it is relative
    and has no declaring folder. The one resolver the house-rules renderer uses
    (guides), so a check and the renderer can never disagree about the same folder."""
    try:
        from . import guides
        resolver = next((getattr(guides, n) for n in ('canonical_house', 'canonical_dir', '_canonical')
                         if hasattr(guides, n)), None)
    except ImportError:
        resolver = None
    if resolver is not None:
        return resolver(value, base)
    path = Path(os.path.expanduser(str(value).strip()))
    if not path.is_absolute():
        if base is None:
            return None
        path = Path(base) / path
    return Path(os.path.realpath(path))


def same_dir(a, a_base, b, b_base):
    one, two = canonical_dir(a, a_base), canonical_dir(b, b_base)
    if one is None or two is None:
        return False
    return os.path.normcase(str(one)) == os.path.normcase(str(two))


def under_prefix(package, prefixes):
    """Whole segments, case ignored (a package id): com.acme holds com.acme.app, not com.acmeevil."""
    package = str(package).strip().casefold()
    for prefix in prefixes:
        prefix = prefix.strip().rstrip('.').casefold()
        if prefix and (package == prefix or package.startswith(prefix + '.')):
            return True
    return False


def _prefix_problem(profile, value):
    if not profile.prefixes:
        return f'cannot be checked: company {profile.id} declares no package prefixes ([packages] prefixes)'
    if not under_prefix(value, profile.prefixes):
        return f'is not under a package prefix of company {profile.id} ({", ".join(profile.prefixes)})'
    return None


def _key_project(email):
    """The Cloud project a service-account email belongs to, or None."""
    if not isinstance(email, str) or '@' not in email:
        return None
    domain = email.rsplit('@', 1)[1].lower()
    if domain.endswith('.iam.gserviceaccount.com'):
        return domain[:-len('.iam.gserviceaccount.com')]
    if domain == 'appspot.gserviceaccount.com':
        return email.split('@', 1)[0].lower()
    return None


def _own(project, dotted):
    """The layers of an identity setting that could name another company's value:
    the environment and the project. The profile's own is the definition."""
    return [layer for layer in project.layers(dotted) if layer.kind != 'company']


def _targets(project, dotted):
    """Every non-empty layer of an operational target (package, project, bucket,
    bundle id, team...), the profile's own included: a target the profile names
    is checked exactly like one the app names, whatever its source."""
    return [layer for layer in project.layers(dotted) if str(layer.value).strip()]


def _check_package(project, profile, out):
    for dotted in ('app.package', 'play.package'):
        for layer in _targets(project, dotted):
            value = str(layer.value)
            out.append(Finding('package', 'package', value, layer.source, _prefix_problem(profile, value)))


def _resolved_ios(project):
    """(bundle id, team) the iOS commands would use, from mkit.toml, the
    environment, the Xcode project or the Android package; (None, None) when
    the app has no iOS project."""
    try:
        from . import kinds
        kind = kinds.for_project(project)
        if kind.ios_dir is None:
            return None, None
        return kind.ios_bundle_id(), kind.ios_team()
    except (MkitError, OSError):
        return None, None


def _check_ios(project, profile, out):
    bundles, teams = _targets(project, 'appstore.bundle_id'), _targets(project, 'appstore.team_id')
    uses = project.has('appstore')
    if not (bundles or teams or uses):
        return
    resolved_bundle, resolved_team = _resolved_ios(project) if uses else (None, None)
    seen = set()
    for value, source in [(str(l.value), l.source) for l in bundles] + (
            [(str(resolved_bundle), 'the Xcode project or app.package')] if resolved_bundle else []):
        if value not in seen:
            seen.add(value)
            out.append(Finding('ios', 'bundle_id', value, source, _prefix_problem(profile, value)))
    listed = profile.team_ids
    if not listed:
        return
    seen = set()
    for value, source in [(str(l.value), l.source) for l in teams] + (
            [(str(resolved_team), 'the Xcode project')] if resolved_team else []):
        if value not in seen:
            seen.add(value)
            out.append(Finding('ios', 'team_id', value, source,
                               None if value in listed else
                               f'is not one of company {profile.id}\'s Apple teams ({", ".join(listed)})'))


def _check_google_key(secrets, profile, name, label, out):
    if secrets is None or not secrets.has(name):
        return
    source = secrets.source(name) or 'environment'
    try:
        data = secrets.json(name)
    except MkitError as error:
        out.append(Finding(label, f'{label}.key', name, source, f'cannot be read ({error.message})'))
        return
    allowed = profile.projects
    for field_name, value, derived in (('project_id', data.get('project_id'), data.get('project_id')),
                                       ('client_email', data.get('client_email'),
                                        _key_project(data.get('client_email')))):
        value = str(value) if value else '(none)'
        if not allowed:
            problem = f'cannot be checked: company {profile.id} declares no Google projects ([google] projects)'
        elif derived is None:
            problem = 'does not say which Google project it belongs to'
        elif derived not in allowed:
            problem = f'belongs to project {derived}, which is not one of company {profile.id}\'s ({", ".join(allowed)})'
        else:
            problem = None
        out.append(Finding(label, f'{label}.{field_name}', value, source, problem))


def _check_app_store_key(project, secrets, profile, out):
    """An App Store Connect key in use by this app must name an issuer the
    profile lists. A profile with no list refuses every App Store Connect
    command: another company's exported key would pass unseen."""
    if secrets is None or not project.has('appstore') or not secrets.has('APP_STORE_CONNECT'):
        return
    source = secrets.source('APP_STORE_CONNECT') or 'environment'
    try:
        issuer = str(secrets.json('APP_STORE_CONNECT').get('issuer_id') or '').strip()
    except MkitError as error:
        out.append(Finding('app_store_key', 'app_store_key.key', 'APP_STORE_CONNECT', source,
                           f'cannot be read ({error.message})'))
        return
    declared = profile.issuer_ids
    code = hint = None
    if not declared:
        problem = (f'cannot be checked: company {profile.id} lists no App Store Connect issuers '
                   '([appstore] issuer_ids), so its keys are refused')
        code = 'NO_APPSTORE_ISSUERS'
        hint = (f'Add the issuer id (App Store Connect > Users and Access > Integrations) to {profile.path}: '
                'a line `issuer_ids = ["<issuer id>"]` under [appstore].')
    elif not issuer:
        problem = 'names no issuer_id'
    elif issuer not in declared:
        problem = f'is not one of company {profile.id}\'s App Store Connect issuers'
    else:
        problem = None
    out.append(Finding('app_store_key', 'app_store_key.issuer_id', issuer or '(none)', source, problem,
                       code=code, hint=hint))


def _check_telegram(project, secrets, profile, out):
    """When the profile lists its Telegram chats, every chat this app would write
    to must be one of them."""
    present = secrets is not None and secrets.has('TELEGRAM')   # also records a shell credential it refused
    listed = profile.telegram_chat_ids
    if not listed:
        return
    if present:
        source = secrets.source('TELEGRAM') or 'environment'
        try:
            chat = str(secrets.json('TELEGRAM').get('chat_id') or '').strip()
        except MkitError as error:
            out.append(Finding('telegram', 'telegram.key', 'TELEGRAM', source, f'cannot be read ({error.message})'))
        else:
            out.append(Finding('telegram', 'telegram.chat_id', chat or '(none)', source,
                               None if chat in listed else
                               f'is not one of company {profile.id}\'s Telegram chats ([telegram] chat_ids)'))
    for dotted in _LOCAL.CHAT_KEYS if _LOCAL else ():
        for layer in _targets(project, dotted):
            value = str(layer.value).strip()
            out.append(Finding('telegram', dotted, value, layer.source,
                               None if value in listed else
                               f'is not one of company {profile.id}\'s Telegram chats ([telegram] chat_ids)'))


# The Play bulk-report bucket: pubsite_prod_<developer id> or pubsite_prod_rev_<developer id>.
_BUCKET = re.compile(r'pubsite_prod_(?:rev_)?(\d+)')
_BUCKET_FIELD = 'play.reports_bucket'


def _bucket_candidate(project, secrets):
    """(raw value, source) of the reports bucket the consumer would use: the
    app's setting (environment, mkit.toml, profile), else the secrets files."""
    layers = project.layers(_BUCKET_FIELD)
    if layers and layers[0].value:
        return str(layers[0].value), layers[0].source
    if secrets is not None:
        found, where = secrets.setting('MKIT_PLAY_REPORTS_BUCKET')
        if found:
            return str(found), where or 'environment'
    return None, None


def normalize_bucket(raw):
    return str(raw).strip().removeprefix('gs://').strip('/')


def _bucket_problem(profile, raw):
    match = _BUCKET.fullmatch(normalize_bucket(raw))
    if not match:
        return (f'is not a Play reports bucket (pubsite_prod_<developer id>), so it cannot be tied to '
                f'company {profile.id}')
    expected = profile.value('studio.play_developer_id')
    if expected is None:
        return f'cannot be checked: company {profile.id} declares no studio.play_developer_id'
    if str(expected).strip() != match.group(1):
        return f'is the reports bucket of Play developer {match.group(1)}, not company {profile.id}\'s'
    return None


def reports_bucket(project, secrets):
    """The one resolver for the Play reports bucket: (name without gs://, source),
    or (None, None) when none is set. `stats` and the company check both call it.
    For a bound project a bucket that is not recognisably the company's Play
    developer raises COMPANY_MISMATCH (unless `allow_foreign` names it)."""
    raw, source = _bucket_candidate(project, secrets)
    if raw is None:
        return None, None
    profile = getattr(project, 'company', None)
    if profile is not None:
        problem = _bucket_problem(profile, raw)
        if problem and (_BUCKET_FIELD, raw) not in exceptions(project):
            raise UsageError(f'company {profile.id}: {_BUCKET_FIELD} {raw} (from {source}) {problem}. '
                             'Nothing was changed.', code='COMPANY_MISMATCH',
                             hint='Use the reports bucket of the company\'s Play developer, or name the '
                                  'exception in allow_foreign in mkit.toml.')
    return normalize_bucket(raw), source


def _check_reports_bucket(project, secrets, profile, out):
    raw, source = _bucket_candidate(project, secrets)
    if raw is not None:
        out.append(Finding('play_reports', _BUCKET_FIELD, raw, source, _bucket_problem(profile, raw)))


def _read_json(path):
    """('missing' | 'bad' | 'ok', data)."""
    if not path.exists():
        return 'missing', None
    try:
        return 'ok', json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return 'bad', None


def _walk_projects(node):
    """Strings under keys that name a Firebase project in firebase.json."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ('projectId', 'project_id', 'project') and isinstance(value, str):
                yield value
            else:
                yield from _walk_projects(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_projects(item)


_SKIP_DIRS = frozenset({'build', '.gradle', 'node_modules', '.git', '.idea', '.dart_tool', 'Pods'})
_SAMPLE_DIRS = frozenset({'fixtures', 'fixture', 'sample', 'samples', 'example', 'examples'})
_TEST_SOURCES = re.compile(r'^(?:test|androidtest)', re.IGNORECASE)


def _skip_dir(parent, name):
    """Only build inputs count: the module root, src/main and the src/<variant|flavor>
    folders. Generated output, unit and instrumentation test sources, fixtures and
    samples are left out."""
    if name in _SKIP_DIRS or name.lower() in _SAMPLE_DIRS:
        return True
    return parent == 'src' and bool(_TEST_SOURCES.match(name))


def google_services_files(project):
    """Every google-services.json under the app's module(s), variant and flavor
    folders included (`<module>/src/<variant>/`, `<module>/<flavor>/`...), for
    both a native app and a Flutter app (`android/<module>`)."""
    modules = []
    wanted = [project.get('app.module', 'app'), project.get('app.wear_module', 'wear')]
    if project.kind == 'flutter':
        wanted.append('app')       # a Flutter app's Android module is android/app whatever app.module says
    for raw in wanted:
        value = str(raw or '').strip().strip('/\\')
        if value and not Path(value).is_absolute() and '..' not in Path(value).parts and value not in modules:
            modules.append(value)
    found, seen = [], set()
    for base in (project.root, project.root / 'android'):
        for module in modules:
            folder = base / module
            if not folder.is_dir():
                continue
            for here, dirs, files in os.walk(folder):
                here_name = Path(here).name
                dirs[:] = sorted(d for d in dirs if not _skip_dir(here_name, d))
                if 'google-services.json' in files:
                    path = Path(here) / 'google-services.json'
                    key = os.path.normcase(os.path.abspath(path))
                    if key not in seen:
                        seen.add(key)
                        found.append(path)
    return found


def _check_firebase(project, profile, out):
    allowed = profile.projects
    seen = []     # (field, value, source, problem or None)
    for layer in _targets(project, 'firebase.project'):
        seen.append(('firebase.project', str(layer.value), layer.source, None))
    root = project.root
    state, rc = _read_json(root / '.firebaserc')
    if state == 'bad' or (state == 'ok' and not isinstance(rc, dict)):
        seen.append(('firebaserc', '(unreadable)', '.firebaserc', 'cannot be read as a JSON object'))
    elif state == 'ok':
        projects = rc.get('projects')
        for alias, value in (projects.items() if isinstance(projects, dict) else ()):
            if isinstance(value, str):
                seen.append(('firebaserc', value, f'.firebaserc projects.{alias}', None))
        targets = rc.get('targets')
        for value in (targets if isinstance(targets, dict) else ()):
            seen.append(('firebaserc', str(value), f'.firebaserc targets.{value}', None))
    state, fj = _read_json(root / 'firebase.json')
    if state == 'bad':
        seen.append(('firebase.json', '(unreadable)', 'firebase.json', 'cannot be read as JSON'))
    else:
        for value in _walk_projects(fj):
            seen.append(('firebase.json', value, 'firebase.json', None))
    for path in google_services_files(project):
        rel = path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path)
        state, gs = _read_json(path)
        value = config._dig(gs, 'project_info.project_id') if isinstance(gs, dict) else None
        if state == 'bad' or not isinstance(gs, dict):
            seen.append(('google-services.json', '(unreadable)', rel, 'cannot be read as a JSON object'))
        elif not isinstance(value, str) or not value.strip():
            seen.append(('google-services.json', '(none)', rel, 'does not say which Firebase project it belongs to'))
        else:
            seen.append(('google-services.json', value, rel, None))
    for field_name, value, source, broken in seen:
        if broken:
            problem = broken
        elif not allowed:
            problem = f'cannot be checked: company {profile.id} declares no Google projects ([google] projects)'
        elif value not in allowed:
            problem = f'is not one of company {profile.id}\'s Firebase projects ({", ".join(allowed)})'
        else:
            problem = None
        out.append(Finding('firebase', field_name, value, source, problem))


def developer_conflict(profile):
    """A message when the profile gives two different numeric Play developer ids
    (play.console_developer and studio.play_developer_id), else None."""
    ids = {str(v).strip() for v in (profile.value('console.developer'), profile.value('studio.play_developer_id'))
           if v is not None and str(v).strip().isdigit()}
    if len(ids) > 1:
        return (f'company {profile.id} names two different Play developer ids ({", ".join(sorted(ids))}) in '
                f'play.console_developer and studio.play_developer_id')
    return None


def conflict_error(profile):
    """The COMPANY_CONFLICT error for developer_conflict, or None."""
    message = developer_conflict(profile)
    if message is None:
        return None
    return UsageError(message, code='COMPANY_CONFLICT',
                      hint=f'Keep one of them in {profile.path}: both must be the same Play developer id.')


def _check_console(project, profile, out):
    conflict = developer_conflict(profile)
    if conflict:
        out.append(Finding('console', 'console.developer', str(profile.value('console.developer')), 'company profile',
                           'conflicts with studio.play_developer_id ' + str(profile.value('studio.play_developer_id')),
                           code='COMPANY_CONFLICT', hint=conflict_error(profile).hint))
    account = profile.value('console.account')
    for layer in _own(project, 'console.account'):
        value = str(layer.value)
        if account is None:
            problem = f'cannot be checked: company {profile.id} declares no console account ([play] console_account)'
        elif not same_value('console.account', value, account):
            problem = f'is not company {profile.id}\'s Play Console account'
        else:
            problem = None
        out.append(Finding('console', 'console.account', value, layer.source, problem))
    names = {str(v).strip() for v in (profile.value('console.developer'),
                                      profile.value('studio.play_developer_id')) if v}
    for dotted in ('console.developer', 'studio.play_developer_id'):
        for layer in _own(project, dotted):
            value = str(layer.value)
            if not names:
                problem = f'cannot be checked: company {profile.id} declares no Play developer'
            elif value.strip() not in names:
                problem = f'is not company {profile.id}\'s Play developer account'
            else:
                problem = None
            out.append(Finding('console', dotted, value, layer.source, problem))


def _check_house(project, profile, out):
    expected = profile.value('guide.house_dir')
    for layer in _own(project, 'guide.house_dir'):
        value = str(layer.value)
        if expected is None:
            problem = f'cannot be checked: company {profile.id} declares no house rules folder ([guide] house_dir)'
        elif not same_dir(value, None if layer.kind == 'env' else project.root, expected, profile.path.parent):
            problem = f'is not company {profile.id}\'s house rules folder ({expected})'
        else:
            problem = None
        out.append(Finding('house rules', 'guide.house_dir', value, layer.source, problem))


def _leftovers(project):
    found = []
    for key in KNOWN_IDENTITY:
        if config._dig(project.user, key) is not None:
            found.append(key)
    return found


def check(project, secrets=None):
    """Run every cross-check for this project. Reads files and the keys the
    project would use; changes nothing and talks to no network."""
    profile = project.company
    if profile is None:
        raise no_company(project)
    findings = []
    _check_package(project, profile, findings)
    _check_ios(project, profile, findings)
    _check_google_key(secrets, profile, 'PLAY_SERVICE_ACCOUNT', 'play_key', findings)
    _check_google_key(secrets, profile, 'FIREBASE_SERVICE_ACCOUNT', 'firebase_key', findings)
    _check_app_store_key(project, secrets, profile, findings)
    _check_telegram(project, secrets, profile, findings)
    _check_reports_bucket(project, secrets, profile, findings)
    _check_firebase(project, profile, findings)
    _check_console(project, profile, findings)
    _check_house(project, profile, findings)
    allowed = exceptions(project)
    used = set()
    for finding in findings:
        if finding.problem and finding.code != 'COMPANY_CONFLICT' and (finding.field, finding.value) in allowed:
            finding.waived = True
            used.add((finding.field, finding.value))
    report = Report(profile, findings, [f'{f}={v}' for f, v in sorted(allowed)],
                    [f'{f}={v}' for f, v in sorted(allowed - used)])
    left = _leftovers(project)
    if left:
        report.notes.append('machine config still holds identity (' + ', '.join(left)
                            + '); it is ignored. `mkit company migrate` moves it into a profile.')
    for reason in (getattr(secrets, 'rejected', None) or {}).values():
        report.notes.append(reason)
    return report


def enforce(report):
    """Raise when a check failed. A named exception is let through and shown."""
    problems = report.problems
    if not problems:
        return report
    first = problems[0]
    more = f' (and {len(problems) - 1} more)' if len(problems) > 1 else ''
    raise UsageError(f'company {report.company.id}: {first.text()}{more}. Nothing was changed.',
                     hint=first.hint or 'Fix the app or the company profile, or name the exception in '
                          'allow_foreign in mkit.toml. `mkit company check` lists every check.',
                     code=first.code or 'COMPANY_MISMATCH',
                     lines=[f.text() + report._fix(f) for f in problems])


def preflight(ctx):
    """The cross-checks, once per command run, before it does any work. A
    project with no company (legacy machine) is not checked."""
    project = ctx.project
    if project is None or project.company is None:
        return None
    cached = ctx.extra.get('company_report')
    if cached is not None:
        return cached
    report = check(project, ctx.secrets)
    for finding in report.waived:
        ctx.out.warn(f'company {report.company.id}: allowed foreign value: {finding.text()}')
    ctx.extra['company_report'] = report
    return enforce(report)


def _identity_keys(project):
    keys = set(KNOWN_IDENTITY)
    for data in (project.data, project.company.data if project.company is not None else {}):
        for table in ('studio', 'about', 'support'):
            section = data.get(table)
            if isinstance(section, dict):
                keys.update(f'{table}.{k}' for k in section)
    return sorted(keys)


def identity(project):
    """({key: {value, source}}, [rejected override, ...]) for every identity key
    that is set anywhere. The value is what the guarded accessor returns: an
    environment value the company refuses is not shown as effective but listed
    under the rejected ones (key, source and problem only: never the refused value). The machine file never appears."""
    found, rejected = {}, []
    for key in _identity_keys(project):
        layers = project.layers(key)
        if layers and layers[0].kind == 'env':
            try:
                guard_override(project, key, layers)
            except UsageError as error:
                rejected.append({'key': key, 'source': layers[0].source, 'problem': error.message})
                layers = layers[1:]
        if layers:
            found[key] = {'value': layers[0].value, 'source': layers[0].source}
    return found, rejected


def sources(project):
    """Where each effective identity value comes from: {key: {value, source}}."""
    return identity(project)[0]


def report(project):
    """The `company` part of `mkit features --json`: state, who, and sources."""
    me = info(project) or {}
    bound = project.company is not None
    effective, rejected = identity(project) if bound else ({}, [])
    return {'state': project.company_state, 'id': me.get('id'), 'name': me.get('name'),
            'profiles': list_ids(), **({'allow_foreign': me['allow_foreign']} if me.get('allow_foreign') else {}),
            'identity': effective, **({'rejected_overrides': rejected} if rejected else {})}
