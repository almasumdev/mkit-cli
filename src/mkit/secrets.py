"""Credentials, from two .env files, never from the repo tree.

    ~/.mkit/.env        shared by every app: the Play service account and the
                        App Store Connect key (one developer account each),
                        Telegram, the reports bucket
    <project>/.env      this app only: its Firebase service account, overrides
    ~/.mkit/companies/<id>.env
                        once the machine has company profiles, a company's
                        secrets live here and the machine .env no longer
                        supplies them (see company.py)

The shell environment wins over both, then the project file, then the user
file. A credential is JSON, stored one of two ways:

    MKIT_<NAME>_JSON_BASE64=eyJ0eXBlIjoi...    base64, survives .env quoting
    MKIT_<NAME>_FILE=C:/keys/play.json          a path outside the repo

The unprefixed spelling (<NAME>_JSON_BASE64) is accepted too, because the
older per-project kits and CI used it.

Every secret value that is read is registered with the output layer, so it is
masked if it ever reaches a log line, an error, or a JSON result.
"""
import base64
import binascii
import copy
import atexit
import json
import os
import tempfile
from pathlib import Path

from . import company as company_mod, config
from .errors import CredentialMissing, MkitError, UsageError

# name -> what it is for; doctor and error hints use the description.
KNOWN = {
    'PLAY_SERVICE_ACCOUNT': 'Google Play Android Publisher service account (JSON)',
    'APP_STORE_CONNECT': 'App Store Connect API key, JSON {"key_id", "issuer_id", "private_key"}',
    'FIREBASE_SERVICE_ACCOUNT': "Firebase/Google Cloud service account for this app's project (JSON)",
    'TELEGRAM': 'Telegram bot, JSON {"bot_token": "...", "chat_id": "..."}',
}

_registered = set()
_temp_files = []


@atexit.register
def _remove_temp_files():
    for path in _temp_files:
        try:
            os.remove(path)
        except OSError:
            pass


def register(value):
    """Mark a string as secret so the output layer masks it."""
    if isinstance(value, str) and len(value) >= 8:
        _registered.add(value)


def redact(text):
    if not isinstance(text, str) or not _registered:
        return text
    for secret in sorted(_registered, key=len, reverse=True):
        if secret in text:
            text = text.replace(secret, '***')
    return text


def parse_env_file(path):
    """KEY=VALUE lines; # comments; optional quotes. No interpolation."""
    values = {}
    try:
        with open(path, encoding='utf-8-sig') as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return values
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        if key.startswith('export '):
            key = key[7:].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
            value = value[1:-1]
        values[key] = value
    return values


class Secrets:
    """`company` is the bound company's profile: its .env joins the lookup and
    the machine file stops supplying company secrets. `locked` is a machine
    with profiles but a project with no company: no company secret is read at
    all, from anywhere.

    Each credential is read once per instance (one command) and validated on
    those very bytes: every consumer gets a copy of what was checked, so a file
    swapped between the check and the use changes nothing. The machine .env is
    only opened for a lookup that may use it: with profiles, never for a
    company secret."""

    def __init__(self, project_root=None, user_home=None, company=None, locked=False):
        self.user_file = Path(user_home or config.home()) / '.env'
        self.project_file = Path(project_root) / '.env' if project_root else None
        self.company = company
        self.locked = locked
        self._user = self._project = self._company = None
        self._read = {}
        self._private = {}
        # Shell credentials a company refused: {key: reason}, for reports.
        self.rejected = {}

    def _project_env(self):
        if self._project is None:
            self._project = parse_env_file(self.project_file) if self.project_file else {}
        return self._project

    def _company_env(self):
        if self._company is None:
            if self.company is not None and company_mod.linked(self.company.env_path):
                raise UsageError(f'{self.company.env_path} is a link: a company\'s secrets must be a real file '
                                 'in the companies folder', code='BAD_COMPANY_PROFILES',
                                 hint='Replace the link with the file itself.')
            try:
                self._company = parse_env_file(self.company.env_path) if self.company is not None else {}
            except (OSError, UnicodeDecodeError) as error:
                raise UsageError(f'{self.company.env_path} cannot be read ({type(error).__name__})',
                                 hint='Fix or remove the file: a company\'s secrets are never read from anywhere else.',
                                 code='BAD_CONFIG') from error
        return self._company

    def _user_env(self):
        """The machine .env, opened on first use. With profiles it can only
        supply plain settings, so a broken one is ignored instead of failing
        an app that never needed it."""
        if self._user is None:
            try:
                self._user = parse_env_file(self.user_file)
            except (OSError, UnicodeDecodeError):
                if self.company is None and not self.locked:
                    raise
                self._user = {}
        return self._user

    def lookup(self, key, env=True):
        """(value, source) for a plain key, or (None, None). `env=False` skips
        the shell environment."""
        scoped = (self.company is not None or self.locked) and company_mod.company_secret(key)
        if self.locked and scoped:
            return None, None
        if env and os.environ.get(key):
            return os.environ[key], 'environment'
        project = self._project_env()
        if project.get(key):
            return project[key], str(self.project_file)
        if self.company is not None:
            found = self._company_env()
            if found.get(key):
                return found[key], str(self.company.env_path)
        if not scoped:
            user = self._user_env()
            if user.get(key):
                return user[key], str(self.user_file)
        return None, None

    def value(self, key, default=None):
        """A plain setting such as MKIT_PLAY_REPORTS_BUCKET."""
        return self.setting(key, default)[0]

    def setting(self, key, default=None):
        """(value, source) of a plain setting, trying the MKIT_ spelling and
        the unprefixed one. The one lookup the reports bucket check and its
        consumer share."""
        for candidate in (key, key[5:] if key.startswith('MKIT_') else None):
            if candidate:
                found, source = self.lookup(candidate)
                if found:
                    return found, source
        return default, None

    def _decode(self, name, form, raw, source):
        """The credential as a dict, read once. A second ask is answered from
        the first read, error included."""
        cached = self._read.get((name, form, raw))
        if cached is None:
            register(raw)
            try:
                if form == 'base64':
                    text = base64.b64decode(''.join(raw.split()), validate=True).decode('utf-8')
                else:
                    text = Path(raw).expanduser().read_bytes().decode('utf-8-sig')
                data = json.loads(text)
                if not isinstance(data, dict):
                    raise ValueError('not an object')
                for field in ('private_key', 'private_key_id', 'bot_token'):
                    register(data.get(field))
                cached = data
            except (binascii.Error, UnicodeDecodeError, ValueError, OSError) as e:
                cached = CredentialMissing(
                    f'{name} from {source} could not be read as JSON ({type(e).__name__})',
                    hint='Re-encode it: PowerShell [Convert]::ToBase64String([IO.File]::'
                         'ReadAllBytes("key.json")), macOS/Linux base64 -w 0 key.json',
                    code=f'BAD_{name}')
            self._read[(name, form, raw)] = cached
        if isinstance(cached, Exception):
            raise cached
        return copy.deepcopy(cached)

    def _shell_telegram_listed(self, name, form, raw, source):
        """A Telegram credential from the shell may stand in for a company's
        only when the profile lists its chat id ([telegram] chat_ids)."""
        listed = self.company.telegram_chat_ids
        try:
            chat = str(self._decode(name, form, raw, source).get('chat_id') or '').strip()
        except MkitError:
            return False
        return bool(chat) and chat in listed

    def _raw(self, name):
        for prefix in ('MKIT_', ''):
            for suffix, form in (('_JSON_BASE64', 'base64'), ('_FILE', 'file')):
                key = f'{prefix}{name}{suffix}'
                found, source = self.lookup(key)
                if (found and source == 'environment' and name == 'TELEGRAM' and self.company is not None
                        and not self._shell_telegram_listed(name, form, found, source)):
                    self.rejected[key] = (f'{key} from the shell is ignored: its chat id is not in '
                                          f'[telegram] chat_ids of company {self.company.id}')
                    found, source = self.lookup(key, env=False)
                if found:
                    return form, found, source
        return None, None, None

    def private_copy(self, name):
        """The path of a private file (owner only, removed when mkit exits) holding the
        credential exactly as it was read and checked, or None when it is not set. A
        child process gets this, never a fresh read of the original file."""
        form, raw, source = self._raw(name)
        if form is None:
            return None
        cached = self._private.get((name, form, raw))
        if cached is None:
            data = self._decode(name, form, raw, source)
            fd, path = tempfile.mkstemp(prefix='mkit-key-', suffix='.json')
            _temp_files.append(path)
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(data, f)
            os.chmod(path, 0o600)
            cached = self._private[(name, form, raw)] = path
        return cached

    def source(self, name):
        """Where a credential would come from, for doctor. None if absent."""
        _, _, source = self._raw(name)
        return source

    def has(self, name):
        return self._raw(name)[0] is not None

    def json(self, name, required=True):
        """The credential as a dict. Missing and `required` raises exit 3 with
        a hint naming the exact key and file to put it in."""
        form, raw, source = self._raw(name)
        if form is None:
            if not required:
                return None
            if self.locked:
                raise UsageError(f'{KNOWN.get(name, name)} belongs to a company, and this app is not bound to one',
                                 hint='Run `mkit company bind <id>`.', code='NO_COMPANY')
            ignored = ' ' + '; '.join(self.rejected.values()) + '.' if self.rejected else ''
            raise CredentialMissing(
                f'{KNOWN.get(name, name)} is not set',
                hint=(f'Add MKIT_{name}_JSON_BASE64=<base64 of the JSON> to '
                      f'{self.project_file or "<project>/.env"} (this app) or '
                      f'{self.company.env_path if self.company is not None else self.user_file} '
                      f'({"this company" if self.company is not None else "all apps"}). '
                      '`mkit doctor` shows what is set.' + ignored),
                code=f'MISSING_{name}')
        return self._decode(name, form, raw, source)
