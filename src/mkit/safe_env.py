"""What a build, a hook or another tool mkit starts may inherit once the machine has company profiles.

A shell on a machine that works for several companies often holds one company's keys
(GOOGLE_APPLICATION_CREDENTIALS, FIREBASE_TOKEN, a MKIT_* secret). A build, a project hook
or a local dev command started from it would inherit them and act as that company for
another company's app. So with profiles on the machine every child process gets the
shell environment minus every known credential, plus only what mkit itself resolved for
the bound company. A machine with no profiles (legacy) passes the environment through
exactly as before.

Also the small checks the company gate shares: whether a package or bundle id is the
company's, what Play developer id a company declared, what bundle id an IPA carries.
"""
import os
import plistlib
import re
import zipfile

from . import company
from .errors import MkitError, NotFound, UsageError

# Names (upper case) that carry a credential or pick a cloud account.
CREDENTIAL_NAMES = frozenset({
    'GOOGLE_APPLICATION_CREDENTIALS', 'GOOGLE_CREDENTIALS', 'GOOGLE_CLOUD_KEYFILE_JSON',
    'GOOGLE_OAUTH_ACCESS_TOKEN', 'GOOGLE_CLOUD_PROJECT', 'GCLOUD_PROJECT', 'GCP_PROJECT',
    'GCLOUD_SERVICE_KEY', 'CLOUDSDK_CORE_PROJECT', 'CLOUDSDK_AUTH_ACCESS_TOKEN',
    'CLOUDSDK_AUTH_CREDENTIAL_FILE_OVERRIDE', 'SUPPLY_JSON_KEY', 'SUPPLY_JSON_KEY_DATA',
    'PLAY_SERVICE_ACCOUNT_JSON', 'PLAY_SERVICE_ACCOUNT_JSON_BASE64',
})
# Whole families of them.
CREDENTIAL_PREFIXES = ('FIREBASE_', 'APP_STORE_', 'APPSTORE_', 'ASC_', 'FASTLANE_', 'TELEGRAM_',
                       'PLAY_SERVICE_ACCOUNT', 'GOOGLE_PLAY_')
# Gradle project properties passed as ORG_GRADLE_PROJECT_<name>: the ones that carry a secret.
_GRADLE_SECRETISH = re.compile(r'PASSWORD|PASS|KEY|STORE|SECRET|TOKEN', re.IGNORECASE)
# The exact names signing setups commonly read. App-prefixed names (MYAPP_WEB_CLIENT_ID,
# SHOP_MAPS_KEY, SHOP_KEYSTORE...) are the apps' own build inputs and stay.
SIGNING_NAMES = frozenset({
    'KEYSTORE_PASSWORD', 'KEY_PASSWORD', 'KEYSTORE_PASS', 'KEY_PASS', 'STORE_PASSWORD', 'STORE_PASS',
    'KEYSTORE_PATH', 'KEYSTORE_FILE', 'KEYSTORE_ALIAS', 'KEY_ALIAS', 'KEY_STORE_PASSWORD',
    'SIGNING_KEY_PASSWORD', 'SIGNING_STORE_PASSWORD', 'SIGNING_KEY_ALIAS', 'SIGNING_KEYSTORE',
    'SIGNING_PASSWORD', 'ANDROID_KEYSTORE_PASSWORD', 'ANDROID_KEY_PASSWORD', 'ANDROID_KEYSTORE_PATH',
    'ANDROID_KEYSTORE_ALIAS', 'ANDROID_KEY_ALIAS', 'ANDROID_SIGNING_KEY_PASSWORD',
    'ANDROID_SIGNING_STORE_PASSWORD', 'RELEASE_KEYSTORE_PASSWORD', 'RELEASE_KEY_PASSWORD',
    'RELEASE_STORE_PASSWORD', 'RELEASE_KEY_ALIAS', 'UPLOAD_KEYSTORE_PASSWORD', 'UPLOAD_KEY_PASSWORD',
    'STORE_FILE', 'MATCH_PASSWORD', 'MATCH_KEYCHAIN_PASSWORD', 'KEYCHAIN_PASSWORD',
})
# A MKIT_* variable that looks like a secret, besides the ones company.company_secret knows.
_MKIT_SECRETISH = re.compile(r'SECRET|TOKEN|PASS|PRIVATE|CREDENTIAL|_KEY|_JSON_BASE64|_FILE$|BUCKET')


def profiles():
    """Whether this machine has company profiles (otherwise: legacy, nothing changes).
    Once this process has seen profiles it stays true: deleting the folder in the middle
    of a command, or a folder that cannot be read, never restores the full environment."""
    if company.profiles_seen():
        return True
    try:
        return company.profiles_exist()
    except UsageError:
        return True       # a bad companies folder is still "profiles": fail closed


def is_credential(name):
    """Whether an environment variable name is one a company's child process must not inherit."""
    upper = str(name).upper()
    if upper in CREDENTIAL_NAMES or upper in SIGNING_NAMES or upper.startswith(CREDENTIAL_PREFIXES):
        return True
    if upper.startswith('ORG_GRADLE_PROJECT_'):
        return bool(_GRADLE_SECRETISH.search(upper[len('ORG_GRADLE_PROJECT_'):]))
    if upper.startswith('MKIT_'):
        return company.company_secret(upper) or bool(_MKIT_SECRETISH.search(upper[5:]))
    return False


def _company_vars(ctx):
    """What mkit resolved for the bound company, and checked at preflight, that a child may use."""
    project = getattr(ctx, 'project', None)
    if project is None or project.company is None:
        return {}
    found = {'MKIT_COMPANY': project.company.id}
    secrets = getattr(ctx, 'secrets', None)
    checked = getattr(ctx, 'extra', {}).get('company_report') is not None
    if secrets is not None and checked:
        try:
            # The key the preflight checked, as a private copy: never a fresh look at the original file.
            path = secrets.private_copy('FIREBASE_SERVICE_ACCOUNT')
        except (MkitError, OSError):
            path = None
        if path:
            found['GOOGLE_APPLICATION_CREDENTIALS'] = path
    return found


def build_env(ctx=None, base=None, **extra):
    """The environment for a child process (a build, a hook, a dev command).

    Legacy machine: `base` (default os.environ) plus `extra`, exactly as before. A machine with
    profiles: the same, minus every credential variable, plus what this bound company resolved."""
    env = dict(os.environ if base is None else base)
    if profiles():
        env = {k: v for k, v in env.items() if not is_credential(k)}
        env.update(_company_vars(ctx))
    env.update(extra)
    return env


# ---------------------------------------------------------------- packages

def bound(project):
    return project is not None and getattr(project, 'company', None) is not None


under_prefix = company.under_prefix


def allowed_value(project, field, value):
    """Whether a package or bundle id may be acted on for this project. Legacy: always. Bound: under
    one of the company's package prefixes, or named in allow_foreign as "<field>=<value>". With no
    prefixes declared nothing can be checked, so only an exception lets it through."""
    if not bound(project):
        return True
    if (field, str(value)) in company.exceptions(project):
        return True
    return under_prefix(value, project.company.prefixes)


def require_allowed(project, field, value, what):
    if allowed_value(project, field, value):
        return
    profile = project.company
    prefixes = profile.prefixes
    raise UsageError(
        f'{what} {value} is not under a package prefix of company {profile.id}'
        + (f' ({", ".join(prefixes)})' if prefixes else ' (it declares no package prefixes)')
        + '. Nothing was done.',
        hint=f'Use the right app, or name it on purpose in allow_foreign: "{field}={value}".',
        code='COMPANY_MISMATCH')


# ---------------------------------------------------------------- IPA

def ipa_bundle_id(path):
    """CFBundleIdentifier of the app inside an IPA (Payload/<name>.app/Info.plist)."""
    try:
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', n))
            info = plistlib.loads(z.read(name))
    except (OSError, StopIteration, zipfile.BadZipFile, ValueError, plistlib.InvalidFileException) as e:
        raise MkitError(f'{path} is not a readable IPA ({type(e).__name__})', code='BAD_IPA') from None
    found = info.get('CFBundleIdentifier')
    if not isinstance(found, str) or not found.strip():
        raise MkitError(f'{path} has no CFBundleIdentifier', code='BAD_IPA')
    return found.strip()


def require_ipa(project, ipa, expected, strict_match=True):
    """The bundle id inside the IPA, after checking it. Bound project: it must equal `expected`
    (the configured bundle id) and sit under a company prefix. Returns the id, or None for a project
    with no company (legacy: nothing is checked, the IPA is not even opened)."""
    if not bound(project):
        return None
    real = ipa_bundle_id(ipa)
    require_ipa_team(project, ipa)
    if strict_match and expected and real != expected:
        raise UsageError(f'the IPA is for bundle id {real}, but this app is {expected}. Nothing was uploaded.',
                         hint='Build the IPA of this app, or pass the right --ipa.', code='IPA_MISMATCH')
    require_allowed(project, 'bundle_id', real, 'the IPA bundle id')
    return real


def ipa_team(path):
    """The Apple team id the IPA was signed for (TeamIdentifier of Payload/*.app/embedded.mobileprovision),
    or None when it cannot be read. The profile is a signed CMS blob around an XML plist."""
    try:
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if re.fullmatch(r'Payload/[^/]+\.app/embedded\.mobileprovision', n))
            blob = z.read(name)
        start, end = blob.find(b'<?xml'), blob.rfind(b'</plist>')
        if start < 0 or end < 0:
            return None
        teams = plistlib.loads(blob[start:end + len(b'</plist>')]).get('TeamIdentifier')
        return str(teams[0]).strip() if isinstance(teams, list) and teams else None
    except (OSError, StopIteration, zipfile.BadZipFile, ValueError, KeyError, plistlib.InvalidFileException):
        return None


def require_ipa_team(project, ipa):
    """When the profile declares [appstore] team_ids, the IPA must be signed for one of them.
    A profile that declares none is not asked to (nothing to compare with)."""
    if not bound(project) or not project.company.team_ids:
        return
    listed = project.company.team_ids
    team = ipa_team(ipa)
    if team is None:
        raise UsageError(f'the IPA names no Apple team (no readable embedded.mobileprovision), and company '
                         f'{project.company.id} lists its teams. Nothing was uploaded.', code='IPA_TEAM_UNKNOWN',
                         hint='Build the IPA with the company\'s team, or remove [appstore] team_ids from the profile.')
    if team not in listed and ('team_id', team) not in company.exceptions(project):
        raise UsageError(f'the IPA is signed for Apple team {team}, which is not one of company '
                         f'{project.company.id}\'s ({", ".join(listed)}). Nothing was uploaded.',
                         code='COMPANY_MISMATCH',
                         hint=f'Build with the right team, or name it on purpose in allow_foreign: "team_id={team}".')


# ---------------------------------------------------------------- Play developer

def developer_id(project):
    """The numeric Play developer id the bound company declared (a numeric play.console_developer,
    else studio.play_developer_id), or None. None also for a project with no company."""
    if not bound(project):
        return None
    profile = project.company
    conflict = company.conflict_error(profile)
    if conflict is not None:
        raise conflict
    for key in ('console.developer', 'studio.play_developer_id'):
        value = profile.value(key)
        if value is not None and str(value).strip().isdigit():
            return str(value).strip()
    return None


def no_developer(project):
    profile = project.company
    return NotFound(f'company {profile.id} declares no Play developer', code='CONSOLE_NO_DEVELOPER',
                    hint=f'Set studio.play_developer_id (the number in the Console address) or play.console_developer '
                         f'in {profile.path}.')
