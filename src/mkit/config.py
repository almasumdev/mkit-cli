"""Project settings: find mkit.toml, read it, and answer "is this feature on?".

A project is the folder holding mkit.toml. mkit walks up from where it was
started, so it works from any subfolder of the app, the same way git does.

Settings are layered, first match wins:

    command flags  >  MKIT_* environment  >  <project>/mkit.toml
                   >  company profile  >  ~/.mkit/config.toml  >  built-in defaults

The company profile layer exists only once the project names a company
(`company = "<id>"`, see company.py). Once the machine has any profile, the
machine file supplies a short allowlist of tool preferences only
(company.MACHINE_PREFS: safety, tool paths, upload tuning...): identity (studio, about,
support, house rules, the Console account), signing, package, Firebase and Play
ids come from the project or its own company profile and from nowhere else. A
machine with no company profiles has no such layer and behaves as before.

A table in mkit.toml switches a feature on. `[firebase]` present means this app
uses Firebase; absent means every Firebase step is skipped without a word, since
the app simply does not use it. That is how one pipeline serves apps that need
different parts of it.
"""
import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from functools import cached_property

from . import __version__, optional
from .errors import MkitError, NotFound, UsageError

PROJECT_FILE = 'mkit.toml'
KINDS = ('flutter', 'android', 'android-wear')

# Tables that switch a feature on by being present. Order is how doctor lists them.
_LOCAL = optional.load('local_extras')
FEATURES = ('play', 'appstore', 'store', 'firebase', 'notify.telegram', 'aso', 'art', 'datasafety', 'hooks',
            *(_LOCAL.FEATURES if _LOCAL else ()), 'ui')


def home():
    """User-level folder shared by every project: config.toml and .env."""
    override = os.environ.get('MKIT_HOME')
    return Path(override) if override else Path.home() / '.mkit'


def find_root(start=None):
    """The nearest folder at or above `start` that holds mkit.toml, or None."""
    here = Path(start or os.getcwd()).resolve()
    for folder in (here, *here.parents):
        if (folder / PROJECT_FILE).is_file():
            return folder
    return None


def _read_toml(path):
    try:
        with open(path, 'rb') as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise UsageError(f'{path} is not valid TOML: {e}',
                         hint='Fix the file; `mkit doctor` re-checks it.',
                         code='BAD_CONFIG') from e


def _version_tuple(text):
    return tuple(int(p) for p in re.findall(r'\d+', text)[:3])


def check_requires(spec, have=__version__):
    """True when the running engine satisfies `requires = ">=x.y"`."""
    m = re.fullmatch(r'\s*>=\s*([\d.]+)\s*', spec or '')
    if not m:
        raise UsageError(f'requires = "{spec}" is not understood',
                         hint='Use the form requires = ">=0.1".', code='BAD_CONFIG')
    return _version_tuple(have) >= _version_tuple(m.group(1))


def _dig(data, dotted):
    node = data
    for part in dotted.split('.'):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


@dataclass
class Layer:
    """One place a setting was found: its value, a label for messages, and the
    kind (env, project, company, machine) so a check can tell them apart."""
    value: object
    source: str
    kind: str


@dataclass
class Project:
    root: Path
    data: dict = field(default_factory=dict)
    user: dict = field(default_factory=dict)
    # 'legacy': no company profile on this machine. 'bound': the project names a
    # company whose profile is loaded. 'unbound': profiles exist but the project
    # names none. 'unknown': it names one that has no profile.
    company: object = None
    company_state: str = 'legacy'

    @cached_property
    def selection(self):
        from .features import Selection
        return Selection(self)

    def allows(self, key):
        return 'use' not in self.data or self.selection.on(key)

    def runs(self, key):
        """allows(), except that a deploy or promote step with no table of its own is skipped
        when it only came with a preset or wildcard."""
        return 'use' not in self.data or self.selection.runs(key)

    @property
    def name(self):
        return self.get('app.name') or self.root.name

    @property
    def kind(self):
        return self.get('app.kind')

    @property
    def package(self):
        return self.get('app.package')

    def has(self, feature):
        """Whether the feature's table is in mkit.toml (the app opted in)."""
        return isinstance(_dig(self.data, feature), dict)

    def section(self, feature):
        found = _dig(self.data, feature)
        return found if isinstance(found, dict) else {}

    def layers(self, dotted):
        """Every place `dotted` is set, highest first, without refusing anything.

        Once profiles exist the machine file supplies only the tool preferences
        company.MACHINE_PREFS lists (safety, tool paths, upload tuning...). Everything else
        in it (signing, the app's identity, package, Firebase, studio, Play ids)
        is dropped: it belongs to a project or to its company."""
        from . import company
        env_name = 'MKIT_' + dotted.replace('.', '_').replace('-', '_').upper()
        found = []
        env = os.environ.get(env_name)
        if env is not None:
            found.append(Layer(env, f'environment {env_name}', 'env'))
        value = _dig(self.data, dotted)
        if value is not None:
            found.append(Layer(value, f'{PROJECT_FILE} of this app', 'project'))
        if self.company is not None:
            value = self.company.value(dotted)
            if value is not None:
                found.append(Layer(value, f'company {self.company.id} profile', 'company'))
        if self.company_state == 'legacy' or company.machine_allowed(dotted):
            value = _dig(self.user, dotted)
            if value is not None:
                found.append(Layer(value, 'machine config', 'machine'))
        return found

    def resolve(self, dotted, default=None):
        """(value, source) of the winning layer. An identity key needs a company
        (fail closed), and an environment value for one must match it."""
        from . import company
        if company.is_identity(dotted):
            if self.company_state in ('unbound', 'unknown'):
                raise company.no_company(self, dotted)
            if self.company is not None:
                company.guard_override(self, dotted, self.layers(dotted))
        layers = self.layers(dotted)
        return (layers[0].value, layers[0].source) if layers else (default, 'default')

    def get(self, dotted, default=None):
        """The winning value: environment first (MKIT_APP_PACKAGE for app.package),
        then the project file, then the company profile, then the machine file."""
        return self.resolve(dotted, default)[0]

    def get_safe(self, dotted, default=None):
        """Like get, but an identity key with no company is just unset. For
        reading that must work before a project is bound (the setup guide)."""
        from . import company
        if company.is_identity(dotted) and self.company_state in ('unbound', 'unknown'):
            return default
        return self.get(dotted, default)

    def path(self, dotted, default=None):
        """A project-relative path setting, resolved against the project root."""
        value = self.get(dotted, default)
        return (self.root / value) if value else None


def load(start=None, project=None, lenient_company=False):
    """Load the project containing `start` (or the explicit `project` folder).

    `lenient_company` lets the company commands open a project whose company
    has no profile, so they can still say so and fix it."""
    root = Path(project).resolve() if project else find_root(start)
    if root is None or not (root / PROJECT_FILE).is_file():
        where = project or os.getcwd()
        raise NotFound(f'no {PROJECT_FILE} in {where} or any folder above it',
                       hint='Run `mkit init` in the app folder to create one.',
                       code='NO_PROJECT')
    data = _read_toml(root / PROJECT_FILE)
    user_file = home() / 'config.toml'
    user = _read_toml(user_file) if user_file.is_file() else {}

    spec = data.get('requires')
    if spec is not None and not isinstance(spec, str):
        raise UsageError('requires must be a version string', code='BAD_CONFIG')
    if spec and not check_requires(spec):
        raise MkitError(f'this project needs mkit {spec}, but {__version__} is installed',
                        hint='Run `mkit self update`: it upgrades a git checkout, or names '
                             'the command for the package manager that installed mkit.',
                        code='ENGINE_TOO_OLD')

    kind = _dig(data, 'app.kind')
    if kind is not None and kind not in KINDS:
        raise UsageError(f'app.kind = "{kind}" is not one of {", ".join(KINDS)}',
                         code='BAD_CONFIG')
    found = Project(root=root, data=data, user=user)
    _bind_company(found, spec, lenient_company)
    if 'use' in data:
        if not spec or _version_tuple(spec) < (0, 9):
            raise UsageError('[use] needs requires = ">=0.9.0" at the top of mkit.toml', code='BAD_CONFIG')
        _ = found.selection
    _pin_flutter(found)
    return found


def _bind_company(found, spec, lenient):
    """Read the project's `company`, and set the project's company state."""
    from . import company
    named = found.data.get('company')
    if named is None:
        if 'allow_foreign' in found.data:
            raise UsageError('allow_foreign needs company = "<id>" in mkit.toml', code='BAD_CONFIG')
        try:
            found.company_state = 'unbound' if company.profiles_exist() else 'legacy'
        except UsageError as error:
            if not (lenient and error.code == 'BAD_COMPANY_PROFILES'):
                raise
            found.company_state = 'unbound'   # the company commands report the bad files
        return
    if not isinstance(named, str) or not company.ID.fullmatch(named):
        raise UsageError('company must be a company id such as "acme"', code='BAD_CONFIG')
    if not spec or _version_tuple(spec) < _version_tuple(company.MIN_ENGINE):
        raise UsageError(f'company needs requires = ">={company.MIN_ENGINE}" at the top of mkit.toml',
                         hint='`mkit company bind <id>` writes both.', code='BAD_CONFIG')
    try:
        found.company = company.load_profile(named)
    except UsageError as error:
        if not (lenient and error.code in ('UNKNOWN_COMPANY', 'BAD_COMPANY_PROFILES')):
            raise
        found.company_state = 'unknown'
        return
    found.company_state = 'bound'
    company.exceptions(found)  # a malformed allow_foreign stops here


def flutter_sdk_bin(project):
    """The bin folder of the Flutter SDK app.flutter_sdk pins, or None. It must
    hold this platform's launcher (flutter.bat on Windows, an executable flutter
    elsewhere): a folder with only the other one would quietly fall back to
    whatever Flutter is next on PATH."""
    sdk = project.get('app.flutter_sdk')
    if not sdk:
        return None
    bin_dir = Path(os.path.expanduser(str(sdk)))
    if not bin_dir.is_absolute():
        bin_dir = project.root / bin_dir
    if bin_dir.name != 'bin':
        bin_dir = bin_dir / 'bin'
    if os.name == 'nt':
        launcher, usable = bin_dir / 'flutter.bat', (bin_dir / 'flutter.bat').is_file()
    else:
        launcher = bin_dir / 'flutter'
        usable = launcher.is_file() and os.access(launcher, os.X_OK)
    if not usable:
        raise UsageError(f'app.flutter_sdk = "{sdk}" has no usable {launcher.name} in {bin_dir}',
                         hint='Point it at a Flutter SDK folder (the one holding bin/'
                              + ('flutter.bat).' if os.name == 'nt' else 'flutter, executable).'),
                         code='BAD_CONFIG')
    return bin_dir


def _pin_flutter(project):
    """app.flutter_sdk pins this app's Flutter SDK: its bin goes first on PATH,
    so every `flutter` mkit runs (and the processes it starts) is that one."""
    bin_dir = flutter_sdk_bin(project)
    if bin_dir is None:
        return
    parts = os.environ.get('PATH', '').split(os.pathsep)
    if not parts or parts[0] != str(bin_dir):
        os.environ['PATH'] = os.pathsep.join([str(bin_dir)] + [p for p in parts if p != str(bin_dir)])
