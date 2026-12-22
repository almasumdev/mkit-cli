"""`mkit company`: profiles that keep each developer account's identity and keys apart.

    mkit company list                        the profiles on this machine
    mkit company show <id>                   one profile, secrets masked
    mkit company new <id> [--set K=V ...]    the questions, then --write
    mkit company bind <id>                   name the company in mkit.toml
    mkit company migrate --from-machine <id> move today's identity and secrets into a profile
    mkit company check                       every cross-check for this app, read only
"""
import base64
import binascii
import copy
import json
import os
import re
import shutil
import tempfile
import tomllib
from dataclasses import replace
from datetime import date, datetime, time
from pathlib import Path

from .. import company, config, guides, optional, secrets as secret_store, setup
from ..errors import FAILED, MkitError, UsageError
from ..registry import Arg, command, group
from ..secrets import Secrets, parse_env_file

group('company', 'Company profiles: keep each developer account\'s identity and keys apart')

# (key, label, help, required, list). The questions of `company new`, in order.
FIELDS = (
    ('name', 'Company name', 'Shown as "company: <name>" before every write and release.', True, False),
    ('packages.prefixes', 'Package prefixes',
     'Every app of this company starts with one of these, for example com.example. Comma separated.', True, True),
    ('google.projects', 'Google project ids',
     'The Firebase and Cloud project ids this company owns. Its service-account keys must belong to one. '
     'Comma separated.', False, True),
    ('studio.email', 'Support email', 'Where users and clients write, for example hello@example.com.', False, False),
    ('studio.website', 'Website', 'For example https://example.com.', False, False),
    ('studio.tagline', 'Tagline', 'One line about the company.', False, False),
    ('studio.privacy_url', 'Privacy policy address', 'For example https://example.com/privacy.', False, False),
    ('studio.terms_url', 'Terms address', 'For example https://example.com/terms.', False, False),
    ('studio.play_developer_id', 'Play developer id', 'The number in the Play Console address.', False, False),
    ('studio.developer', 'Developer name', 'Who signs the About screen.', False, False),
    ('play.console_account', 'Play Console account',
     'The Google account that signs in to the Play Console, for example dev@example.com.', False, False),
    ('play.console_developer', 'Play Console developer',
     'The developer account name or id, when the Google account has several.', False, False),
    ('guide.house_dir', 'House rules folder',
     'This company\'s own guide rules, one file per guide. Leave it out for none.', False, False),
)
KEYS = {key: (label, help_text, required, is_list) for key, label, help_text, required, is_list in FIELDS}

# What migrate moves out of the machine file.
MOVED_TABLES = ('studio', 'about', 'support')
_LOCAL = optional.load('local_extras')
MOVED_KEYS = (('guide', 'house_dir'), *(_LOCAL.MOVED_KEYS if _LOCAL else ()))
HEADER = re.compile(r'^\s*\[\[?\s*([^\]\[]+?)\s*\]\]?\s*(?:#.*)?$')


# ---------------------------------------------------------------- toml

_BARE = re.compile(r'^[A-Za-z0-9_-]+$')


def _key(name):
    name = str(name)
    return name if _BARE.fullmatch(name) else json.dumps(name, ensure_ascii=False)


def _value(value):
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, list):
        return '[' + ', '.join(_value(v) for v in value) + ']'
    if isinstance(value, dict):
        return '{' + ', '.join(f'{_key(k)} = {_value(v)}' for k, v in value.items()) + '}'
    return json.dumps(str(value), ensure_ascii=False).replace('\x7f', '\\u007f')


def _same(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and isinstance(b, float) and a != a and b != b:
        return True
    return type(a) is type(b) and a == b


def _emit(table, path, lines):
    scalars = [(k, v) for k, v in table.items() if not isinstance(v, dict)]
    if path:
        lines += ['', '[' + '.'.join(_key(part) for part in path) + ']']
    lines += [f'{_key(k)} = {_value(v)}' for k, v in scalars]
    for k, v in table.items():
        if isinstance(v, dict):
            _emit(v, path + (k,), lines)


def dump_toml(data):
    """A profile as TOML text: top-level values, then one table per section,
    nested tables as `[a.b]`. The text is parsed back and must equal `data`, so
    a value that cannot be written faithfully stops here, before any file."""
    lines = []
    _emit(data, (), lines)
    text = '\n'.join(lines).lstrip('\n') + '\n'
    try:
        back = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise UsageError(f'the profile cannot be written as TOML ({error})', code='BAD_CONFIG') from None
    if not _same(back, data):
        raise UsageError('the profile does not read back the same as it was written', code='BAD_CONFIG',
                         hint='Nothing was written. Move the odd value in by hand.')
    return text


def _set(data, dotted, value):
    node = data
    *parents, last = dotted.split('.')
    for part in parents:
        node = node.setdefault(part, {})
    node[last] = value


def _atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text if isinstance(text, bytes) else text.encode('utf-8')
    with tempfile.NamedTemporaryFile('wb', dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        tmp.write(data)
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def _chmod(path, mode):
    """POSIX permissions; on Windows there is nothing to set, so it is skipped."""
    if os.name == 'nt':
        return
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def _private(path):
    _chmod(path, 0o600)


def _replace(source, target):
    os.replace(source, target)


# ---------------------------------------------------------------- list, show

def _flatten(data, prefix=''):
    for key, value in data.items():
        if isinstance(value, dict):
            yield from _flatten(value, f'{prefix}{key}.')
        else:
            yield f'{prefix}{key}', value


def _credential_identity(key, raw):
    """The non-secret identity of a credential held in an env file: which
    project and service account it is. Never the key itself."""
    match = re.match(r'^(?:MKIT_)?(?:PLAY_SERVICE_ACCOUNT|FIREBASE_SERVICE_ACCOUNT|APP_STORE_CONNECT)'
                     r'_JSON_BASE64$', key)
    if not match:
        return None
    try:
        data = json.loads(base64.b64decode(''.join(raw.split()), validate=True).decode('utf-8'))
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return {k: data[k] for k in ('project_id', 'client_email', 'issuer_id', 'key_id') if data.get(k)}


def _bad_folder(ctx):
    """The result of a read command when the companies folder has bad files: each
    problem is shown, nothing is guessed, exit 1. None when the folder is fine."""
    problems = company.profile_problems()
    if not problems:
        return None
    if not ctx.out.json:
        ctx.out.line(f'The company profiles in {company.companies_dir()} are not usable:', 'red')
        for problem in problems:
            ctx.out.line(f'  {problem}', 'red')
        ctx.out.line('Rename, fix or remove the file. Until then mkit refuses to guess which companies '
                     'exist, and every company app is stopped.', 'yellow')
    ctx.exit_code = FAILED
    return {'ok': False, 'code': 'BAD_COMPANY_PROFILES', 'problems': problems,
            'home': str(company.companies_dir())}


@command('company list', 'List the company profiles on this machine', risk='read', needs_project=False,
         examples=('mkit company list', 'mkit company list --json'),
         description='Each profile lives in ~/.mkit/companies/<id>.toml with its secrets in <id>.env. '
                     'Inside an app folder it also says which company the app names. Works with no '
                     'binding: it is discovery.')
def company_list(ctx, args):
    broken = _bad_folder(ctx)
    if broken:
        return broken
    rows = []
    for found in company.list_ids():
        try:
            profile = company.load_profile(found)
            name, problem = profile.name, None
        except MkitError as error:
            name, problem = found, error.message
        row = {'id': found, 'name': name, 'secrets': (company.companies_dir() / f'{found}.env').is_file()}
        if problem:
            row['problem'] = problem
        rows.append(row)
    project = ctx.project
    bound = project.data.get('company') if project is not None else None
    if not ctx.out.json:
        if rows:
            ctx.out.table([(r['id'], r['name'], 'yes' if r['secrets'] else 'no',
                            'this app' if r['id'] == bound else '') for r in rows],
                          ('id', 'name', 'secrets', 'bound'))
        else:
            ctx.out.line('No company profiles on this machine. `mkit company new <id>` creates one.')
        if project is not None and rows and not bound:
            ctx.out.line('This app names no company. Run `mkit company bind <id>`.', 'yellow')
    result = {'companies': rows, 'home': str(company.companies_dir())}
    if project is not None:
        result['project'] = {'root': str(project.root), 'company': bound, 'state': project.company_state}
    return result


@command('company show', 'Show one company profile, with its secrets masked', risk='read', needs_project=False,
         args=(Arg('id', 'company id', kind='positional'),),
         examples=('mkit company show acme',),
         description='Prints the identity of the profile and the NAMES of its secrets. A secret is shown as '
                     '*** with, for a service account, only the project and the account email it belongs '
                     'to. Nothing that signs a request is ever printed.')
def company_show(ctx, args):
    broken = _bad_folder(ctx)
    if broken:
        return broken
    profile = company.load_profile(args.id)
    env = parse_env_file(profile.env_path)
    for value in env.values():
        secret_store.register(value)
    masked = {}
    for key, raw in sorted(env.items()):
        entry = {'value': '***'}
        who = _credential_identity(key, raw)
        if who:
            entry['belongs_to'] = who
        masked[key] = entry
    identity = dict(_flatten(profile.data))
    if not ctx.out.json:
        ctx.out.heading(f'{profile.name} ({profile.id})')
        ctx.out.line(str(profile.path), 'dim')
        for key, value in identity.items():
            ctx.out.line(f'  {key} = {_value(value)}')
        ctx.out.heading('secrets')
        ctx.out.line(str(profile.env_path), 'dim')
        for key, entry in masked.items():
            who = entry.get('belongs_to')
            ctx.out.line(f'  {key} = ***' + (f'  ({", ".join(f"{k} {v}" for k, v in who.items())})' if who else ''))
        if not masked:
            ctx.out.line('  none yet', 'dim')
    return {'id': profile.id, 'name': profile.name, 'path': str(profile.path), 'identity': identity,
            'env_path': str(profile.env_path), 'secrets': masked}


# ---------------------------------------------------------------- new

def questions():
    pages = []
    for i in range(0, len(FIELDS), 3):
        pages.append({'page': len(pages) + 1, 'multiSelect': False,
                      'options': [{'id': key, 'label': label, 'help': help_text, 'required': required,
                                   'list': is_list, 'default': None}
                                  for key, label, help_text, required, is_list in FIELDS[i:i + 3]],
                      'more': {'label': 'More', 'page': len(pages) + 2} if i + 3 < len(FIELDS) else None})
    return {'for': 'company', 'pages': pages,
            'answer_with': 'mkit company new <id> --set KEY=VALUE [KEY=VALUE ...] --write'}


def parse_answers(pairs):
    answers = {}
    for pair in pairs or []:
        key, sep, value = pair.partition('=')
        key, value = key.strip(), value.strip()
        if not sep:
            # Never echo the argument: without an = it may be the value itself.
            raise UsageError('a --set answer has no = (it must be KEY=VALUE)',
                             hint='The keys: ' + ', '.join(KEYS), code='BAD_ARGS')
        if key not in KEYS:
            shown = key if re.fullmatch(r'[A-Za-z][A-Za-z0-9_.]{0,59}', key) else '(not a key)'
            raise UsageError(f'--set {shown} is not a question of `mkit company new`',
                             hint='The keys: ' + ', '.join(KEYS), code='BAD_ARGS')
        if not value:
            continue
        answers[key] = [v.strip() for v in value.split(',') if v.strip()] if KEYS[key][3] else value
    return answers


def build_profile(answers):
    data = {'name': answers['name']}
    for key, _label, _help, _required, _is_list in FIELDS[1:]:
        if key in answers:
            _set(data, key, answers[key])
    data.setdefault('studio', {}).setdefault('name', answers['name'])
    return data


def _refuse_taken(company_id, *paths):
    """A new profile never adopts a file that is already there: not an orphan
    .env of an earlier try, not a link that points somewhere else."""
    for found in paths:
        if found.is_symlink():
            raise UsageError(f'{found} is a symbolic link', code='UNSAFE_PATH',
                             hint='A company file must be a plain file. Remove the link, or pick another id.')
    for found in paths:
        if os.path.lexists(found):
            raise UsageError(f'company {company_id} already exists: {found}', code='COMPANY_EXISTS',
                             hint='Edit that file, remove it if it is a leftover, or pick another id.')


@command('company new', 'Create a company profile: ask the questions, then write it', risk='write',
         dry_run=True, needs_project=False,
         args=(Arg('id', 'company id: lower case letters, digits, - and _', kind='positional'),
               Arg('set', 'answers as KEY=VALUE; a list takes comma separated values', nargs='+'),
               Arg('write', 'write the profile (without it the questions and a preview are shown)', kind='flag')),
         examples=('mkit company new acme --json',
                   'mkit company new acme --set name="Acme Apps" packages.prefixes=com.example --write'),
         description='Without --write it changes nothing: with --json it returns the questions in the style '
                     'of `use questions` (pages of options, each with id, label, help, required), plus the '
                     'profile the answers so far would make. Ask the owner each question, then run it again '
                     'with --set for every answer and --write. Add the secrets to the .env beside the '
                     'profile yourself, or move them from the machine with `company migrate`.')
def company_new(ctx, args):
    if not company.ID.fullmatch(args.id):
        raise UsageError(f'"{args.id}" is not a company id', code='BAD_ARGS',
                         hint='Use lower case letters, digits, - and _, starting with a letter or digit.')
    path = company.companies_dir() / f'{args.id}.toml'
    answers = parse_answers(args.set)
    missing = [k for k, (_l, _h, required, _li) in KEYS.items() if required and k not in answers]
    result = {'id': args.id, 'path': str(path), 'written': False, 'missing': missing,
              'answers': sorted(answers), 'questions': questions()}
    if not missing:
        result['profile'] = dump_toml(build_profile(answers))
    if not args.write:
        if not ctx.out.json:
            for page in result['questions']['pages']:
                for item in page['options']:
                    ctx.out.line(f'{item["id"]}  {item["label"]}{"  (required)" if item["required"] else ""}  '
                                 f'{item["help"]}' + ('' if item['id'] not in answers else '  [answered]'))
            if missing:
                ctx.out.line('Still needed: ' + ', '.join(missing), 'yellow')
            else:
                ctx.out.line()
                ctx.out.line(result['profile'])
        return result
    if ctx.dry_run:
        raise UsageError('Choose --write or --dry-run, not both.')
    if missing:
        raise UsageError('company new needs: ' + ', '.join(missing), code='BAD_ARGS',
                         hint='Pass them as --set KEY=VALUE. Run without --write for the questions.')
    env_path = path.with_suffix('.env')
    _refuse_taken(args.id, path, env_path)
    _atomic(path, result['profile'])
    try:
        _atomic(env_path, '# Secrets of this company. Never commit this file.\n'
                          '# MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64=...\n'
                          '# MKIT_FIREBASE_SERVICE_ACCOUNT_JSON_BASE64=...\n')
        _private(env_path)
    except BaseException:
        path.unlink(missing_ok=True)   # no half-made profile
        raise
    result['written'] = True
    result['env_path'] = str(env_path)
    if not ctx.out.json:
        ctx.out.line(f'Wrote {path} and {env_path}.', 'green')
        ctx.out.line(f'Next: put the keys in {env_path}, then run `mkit company bind {args.id}` in each app.')
    return result


# ---------------------------------------------------------------- bind

@command('company bind', 'Name the company of this app in mkit.toml', risk='write', dry_run=True,
         args=(Arg('id', 'company id', kind='positional'),
               Arg('force', 'move an app that is bound to another company', kind='flag')),
         examples=('mkit company bind acme', 'mkit company bind acme --dry-run'),
         description='Writes company = "<id>" at the top of mkit.toml, shows the diff, and raises requires '
                     'to 0.11.0 so an older engine, which would ignore the binding, refuses the app. Then '
                     'runs every cross-check and reports the ones that fail; a failing check blocks the '
                     'app\'s other commands until the profile or the app is fixed. --dry-run only shows the diff.')
def company_bind(ctx, args):
    project = ctx.project
    profile = company.load_profile(args.id)
    current = project.data.get('company')
    if current and current != args.id and not args.force:
        raise UsageError(f'this app is bound to {current}, not {args.id}', code='CONFLICT',
                         hint=f'Run `mkit company bind {args.id} --force` if you mean to move it, and read the diff.')
    result = setup.bind(ctx, args.id, write=not ctx.dry_run)
    bound = replace(project, company=profile, company_state='bound',
                    data=dict(project.data, company=args.id))
    report = company.check(bound, Secrets(project.root, company=profile))
    result['check'] = report.as_dict()
    if not ctx.out.json:
        if not result['diff']:
            ctx.out.line(f'Already bound to {profile.name} ({args.id}).')
        for line in report.as_dict()['problems']:
            ctx.out.warn(line)
        ctx.out.line('The checks pass.' if report.ok else 'These checks fail, so this app\'s commands will '
                     'refuse until they are fixed.', 'green' if report.ok else 'yellow')
    return result


# ---------------------------------------------------------------- check

@command('company check', 'Run every company cross-check for this app (changes nothing)', risk='read',
         examples=('mkit company check', 'mkit company check --json'),
         description='Checks, from files and the keys this app would use, that nothing of another company is '
                     'in play: the package starts with a prefix of the company, the Play and Firebase '
                     'service-account keys belong to its projects, the Firebase project in mkit.toml, '
                     'firebase.json and .firebaserc is one of its, the Play Console account and developer '
                     'and the house rules folder are its own. Each mismatch says what and where the value '
                     'came from. allow_foreign in mkit.toml names exceptions; they are listed here and in '
                     'every report. Exit 1 when a check fails. These checks also run before any command '
                     'that writes or releases.')
def company_check(ctx, args):
    broken = _bad_folder(ctx)
    if broken:
        return broken
    project = ctx.project
    if project.company is None:
        raise company.no_company(project)
    report = company.check(project, ctx.secrets)
    data = report.as_dict()
    if not ctx.out.json:
        ctx.out.line(company.header(project), 'bold')
        for finding in report.findings:
            if finding.problem is None:
                ctx.out.line(f'  ok    {finding.text()}', 'green')
            elif finding.waived:
                ctx.out.line(f'  FOREIGN (allowed)  {finding.text()}', 'yellow')
            else:
                ctx.out.line(f'  FAIL  {finding.text()}', 'red')
        for entry in report.unused:
            ctx.out.line(f'  allow_foreign {entry} matched nothing', 'yellow')
        for note in report.notes:
            ctx.out.line(f'  note  {note}', 'dim')
        if not report.findings:
            ctx.out.line('  nothing to check yet (no package, key, project or account is set)', 'dim')
        ctx.out.line('All checks pass.' if report.ok else f'{len(report.problems)} check(s) failed.',
                     'green' if report.ok else 'red')
    if not report.ok:
        ctx.exit_code = FAILED
    return data


# ---------------------------------------------------------------- migrate

def _table_path(line):
    found = HEADER.match(line)
    return re.sub(r'["\'\s]', '', found.group(1)) if found else None


def _remove_tables(text, names):
    kept, skipping = [], False
    for line in text.splitlines():
        path = _table_path(line)
        if path is not None:
            skipping = any(path == n or path.startswith(n + '.') for n in names)
        if not skipping:
            kept.append(line)
    return kept


def _remove_key(lines, table, key):
    """Drop `key = ...` (it may span lines) from the plain table `table`."""
    start = next((i for i, line in enumerate(lines) if _table_path(line) == table), None)
    if start is None:
        return lines
    end = next((i for i in range(start + 1, len(lines)) if _table_path(lines[i]) is not None), len(lines))
    pattern = re.compile(rf'^\s*{re.escape(key)}\s*=')
    for i in range(start + 1, end):
        if not pattern.match(lines[i]):
            continue
        for j in range(i, end):
            try:
                tomllib.loads('\n'.join(lines[i:j + 1]))
            except tomllib.TOMLDecodeError:
                continue
            rest = lines[:i] + lines[j + 1:]
            end -= j + 1 - i
            if not any(line.strip() and not line.lstrip().startswith('#') for line in rest[start + 1:end]):
                rest = rest[:start] + rest[end:]   # the table is empty now: drop its header
            return rest
        raise UsageError(f'Cannot safely edit {key} in config.toml', code='BAD_CONFIG',
                         hint='Move it by hand, then run the migration again.')
    return lines


def _without(data, tables, keys):
    out = copy.deepcopy(data)
    for name in tables:
        out.pop(name, None)
    for table, key in keys:
        if isinstance(out.get(table), dict):
            out[table].pop(key, None)
            if not out[table]:
                del out[table]
    return out


def _split_env(text):
    """(kept lines, moved lines, moved {key: value}): the company secrets leave."""
    kept, moved, values = [], [], {}
    for line in text.splitlines():
        stripped = line.strip()
        key = None
        if stripped and not stripped.startswith('#') and '=' in stripped:
            key = stripped.split('=', 1)[0].strip()
            key = key[7:].strip() if key.startswith('export ') else key
        if key and company.company_secret(key):
            moved.append(line)
            value = stripped.split('=', 1)[1].strip()
            values[key] = value[1:-1] if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'' else value
        else:
            kept.append(line)
    return kept, moved, values


def _projects_in(values):
    """The Google project ids named by the service-account keys being moved."""
    found = []
    for key, raw in values.items():
        data = None
        try:
            if key.endswith('_JSON_BASE64'):
                data = json.loads(base64.b64decode(''.join(raw.split()), validate=True).decode('utf-8'))
            elif key.endswith('_FILE'):
                data = json.loads(Path(raw).expanduser().read_text(encoding='utf-8-sig'))
        except (binascii.Error, UnicodeDecodeError, ValueError, OSError):
            continue
        if isinstance(data, dict) and re.search(r'PLAY_SERVICE_ACCOUNT|FIREBASE_SERVICE_ACCOUNT', key):
            for value in (data.get('project_id'), company._key_project(data.get('client_email'))):
                if value and value not in found:
                    found.append(value)
    return found


def _explicit_projects(raw):
    found = []
    for item in raw or []:
        for part in str(item).split(','):
            part = part.strip()
            if not part:
                continue
            if not re.fullmatch(r'[a-z0-9][a-z0-9.:_-]{0,99}', part):
                raise UsageError('--trust-project needs Google project ids (lower case letters, digits, - and _)',
                                 code='BAD_ARGS')
            if part not in found:
                found.append(part)
    return found


def _verify_staged(staged, profile, moved_values, machine, moves, kept_env):
    """Read every staged file back from disk: nothing moves in unless each one
    is exactly what was meant."""
    try:
        back = tomllib.loads(staged['toml'].read_text(encoding='utf-8'))
        config_back = tomllib.loads(staged['config'].read_text(encoding='utf-8'))
    except (tomllib.TOMLDecodeError, OSError, UnicodeDecodeError) as error:
        raise UsageError(f'a staged file does not read back ({error}); nothing was changed',
                         code='BAD_CONFIG') from None
    if not _same(back, profile):
        raise UsageError('the new profile does not read back the same; nothing was changed', code='BAD_CONFIG')
    if config_back != _without(machine, MOVED_TABLES, moves):
        raise UsageError('the new machine config does not read back the same; nothing was changed',
                         code='BAD_CONFIG')
    if parse_env_file(staged['env']) != moved_values:
        raise UsageError('the new secrets file does not read back the same; nothing was changed',
                         code='BAD_CONFIG')
    if sorted(parse_env_file(staged['machine_env'])) != sorted(set(parse_env_file_text(kept_env))):
        raise UsageError('the new machine .env does not read back the same; nothing was changed',
                         code='BAD_CONFIG')


def _not_restored(done, original, created):
    """The files a rollback should have put back but did not: an original that
    differs from what it was, or a new profile file that is still there."""
    stuck = []
    for path in dict.fromkeys(list(done) + list(created)):
        try:
            if path in original:
                ok = path.is_file() and path.read_bytes() == original[path]
            else:
                ok = not os.path.lexists(path)
        except OSError:
            ok = False
        if not ok:
            stuck.append(path)
    return stuck


def _backup(folder, *sources):
    """Copies of the machine files, in a folder only this user can open, and
    each copy private too."""
    folder.parent.mkdir(parents=True, exist_ok=True)
    _chmod(folder.parent, 0o700)
    folder.mkdir(mode=0o700)
    _chmod(folder, 0o700)
    for source in sources:
        if source.is_file():
            copy = folder / source.name
            shutil.copy2(source, copy)
            _private(copy)


@command('company migrate', 'Move this machine\'s identity and company secrets into a company profile',
         risk='write', dry_run=True, needs_project=False,
         args=(Arg('from_machine', 'the id of the company to create from what the machine holds today'),
               Arg('name', 'company name, when the machine config has no studio.name'),
               Arg('prefix', 'package prefixes of the company, for example com.example', nargs='+'),
               Arg('trust_project', 'Google project id this company owns, taken into [google] projects '
                                    '(several ids after one flag, or comma separated)', nargs='+'),
               Arg('write', 'do it (without it only the field names are listed)', kind='flag')),
         examples=('mkit company migrate --from-machine acme',
                   'mkit company migrate --from-machine acme --prefix com.example --write',
                   'mkit company migrate --from-machine acme --prefix com.example --trust-project acme-prod --write'),
         description='For a machine that holds one company today. Moves the [studio], [about] and [support] '
                     + (_LOCAL.MIGRATE_WHAT if _LOCAL else 'tables and guide house_dir') +
                     ' from ~/.mkit/config.toml into '
                     '~/.mkit/companies/<id>.toml, and the Play, App Store Connect, Firebase and Telegram '
                     'secrets from ~/.mkit/.env into <id>.env. The machine files keep tool preferences. Without '
                     '--write it lists field names only (no values) and changes nothing. The Google project '
                     'ids found in the moved keys are listed too. Only the ones named with --trust-project '
                     'go into [google] projects; the rest stay out and are listed as untrusted, so a key of '
                     'another company is flagged by `company check` instead of being accepted. '
                     + (_LOCAL.MIGRATE_SERVERS if _LOCAL else 'A ') +
                     'relative house folder becomes an absolute path. With --write it '
                     'first copies both machine files to ~/.mkit/backups/ (private), builds every new '
                     'file aside and checks it, and only then moves them in; if that fails the machine '
                     'files are put back. Afterwards every app needs `mkit company bind <id>`.')
def company_migrate(ctx, args):
    company_id = args.from_machine
    if not company_id:
        raise UsageError('company migrate needs --from-machine <id>', code='BAD_ARGS')
    if not company.ID.fullmatch(company_id):
        raise UsageError(f'"{company_id}" is not a company id', code='BAD_ARGS',
                         hint='Use lower case letters, digits, - and _, starting with a letter or digit.')
    if args.write and ctx.dry_run:
        raise UsageError('Choose --write or --dry-run, not both.')
    home = config.home()
    config_path, env_path = home / 'config.toml', home / '.env'
    target = company.companies_dir() / f'{company_id}.toml'
    _refuse_taken(company_id, target, target.with_suffix('.env'))
    text = config_path.read_bytes().decode('utf-8-sig') if config_path.is_file() else ''
    machine = tomllib.loads(text) if text else {}
    env_text = env_path.read_bytes().decode('utf-8-sig') if env_path.is_file() else ''
    kept_env, moved_env, moved_values = _split_env(env_text)

    profile = {}
    studio = machine.get('studio') if isinstance(machine.get('studio'), dict) else {}
    name = args.name or studio.get('name')
    moved_config = []
    for table in MOVED_TABLES:
        if isinstance(machine.get(table), dict):
            profile[table] = copy.deepcopy(machine[table])
            moved_config += [f'{table}.{k}' for k in machine[table]]
    moves = []
    for table, key in MOVED_KEYS:
        value = (machine.get(table) or {}).get(key) if isinstance(machine.get(table), dict) else None
        if value is None:
            continue
        moves.append((table, key))
        moved_config.append(f'{table}.{key}')
        if (table, key) == ('guide', 'house_dir'):
            # The profile lives in companies/: a relative path would resolve there afterwards.
            fixed = guides.canonical_house(value, home)
            if fixed is None:
                raise UsageError('guide.house_dir in ~/.mkit/config.toml is not a path', code='BAD_CONFIG')
            value = str(fixed)
        _set(profile, company.ALIASES.get(f'{table}.{key}', f'{table}.{key}'), value)
    if _LOCAL:
        moved_config += _LOCAL.after_move(profile)
    prefixes = [p.strip() for p in (args.prefix or []) if p.strip()]
    if prefixes:
        _set(profile, 'packages.prefixes', prefixes)
    found = _projects_in(moved_values)
    explicit = _explicit_projects(args.trust_project)
    projects = list(explicit)
    untrusted = [p for p in found if p not in projects]
    if projects:
        _set(profile, 'google.projects', projects)
    if not moved_config and not moved_env:
        raise UsageError('nothing to move: the machine config has no studio, about, support, house rules or '
                         'Play account settings, and ~/.mkit/.env holds no company secret', code='NOTHING_TO_MIGRATE')
    if not name:
        raise UsageError('the company needs a name: set studio.name in ~/.mkit/config.toml or pass --name',
                         code='BAD_ARGS')
    profile = {'name': name, **profile}
    profile.setdefault('studio', {}).setdefault('name', name)

    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    backup = home / 'backups' / f'company-{company_id}-{stamp}'
    for n in range(2, 100):
        if not os.path.lexists(backup):
            break
        backup = home / 'backups' / f'company-{company_id}-{stamp}-{n}'
    new_lines = _remove_tables(text, MOVED_TABLES)
    for table, key in moves:
        new_lines = _remove_key(new_lines, table, key)
    new_text = '\n'.join(new_lines).rstrip('\n') + '\n' if any(l.strip() for l in new_lines) else ''
    if tomllib.loads(new_text) != _without(machine, MOVED_TABLES, moves):
        raise UsageError('Cannot safely edit ~/.mkit/config.toml; nothing was changed', code='BAD_CONFIG',
                         hint='Move [studio], [about], [support] and the account settings by hand with '
                              '`mkit company new`.')

    stays_config = sorted(_without(machine, MOVED_TABLES, moves))
    result = {'company': company_id, 'dry_run': not args.write, 'written': False,
              'profile': str(target), 'secrets_file': str(target.with_suffix('.env')), 'backup': str(backup),
              'moves': {'config': sorted(moved_config),
                        'secrets': sorted(moved_values)},
              'stays': {'config': stays_config,
                        'env': sorted(k for k in parse_env_file_text(kept_env))},
              'google_projects_found': len(found),
              'google_projects': {'found': found, 'trusted': projects, 'untrusted': untrusted},
              'missing': [] if prefixes else ['packages.prefixes'],
              'next': [f'In each app of this company: mkit company bind {company_id}',
                       'Then: mkit company check'
                       + ('' if prefixes else ' (first add package prefixes: --prefix, or edit the profile)')]
                    + ([f'Not trusted, so not in [google] projects: {", ".join(untrusted)}. If this company owns '
                        'them, add them with --trust-project <id> or edit the profile.'] if untrusted else [])}
    if not args.write:
        if not ctx.out.json:
            ctx.out.line(f'Would create company {company_id} ({name}).', 'bold')
            ctx.out.line('Moves from ~/.mkit/config.toml: ' + (', '.join(result['moves']['config']) or 'nothing'))
            ctx.out.line('Moves from ~/.mkit/.env: ' + (', '.join(result['moves']['secrets']) or 'nothing'))
            ctx.out.line('Stays: ' + (', '.join(result['stays']['config']) or 'no config') + '; env '
                         + (', '.join(result['stays']['env']) or 'none'), 'dim')
            ctx.out.line(f'A backup of both files goes to {backup}.', 'dim')
            if found:
                ctx.out.line('Google projects found in the keys: ' + ', '.join(found))
                ctx.out.line('Trusted into [google] projects: ' + (', '.join(projects) or 'none'))
                if untrusted:
                    ctx.out.line('Not trusted (add with --trust-project <id>): ' + ', '.join(untrusted), 'yellow')
            if not prefixes:
                ctx.out.line('No package prefixes yet: pass --prefix com.example (or edit the profile).', 'yellow')
            ctx.out.line('Run it again with --write to do it.')
        return result

    original = {path: path.read_bytes() for path in (config_path, env_path) if path.is_file()}
    profile_env = target.with_suffix('.env')
    new_env_text = ''.join(line + '\n' for line in kept_env)
    stage = Path(tempfile.mkdtemp(prefix='.company-stage-', dir=home))   # private (0700) on POSIX
    done = []
    try:
        staged = {'toml': stage / 'profile.toml', 'env': stage / 'profile.env',
                  'config': stage / 'config.toml', 'machine_env': stage / 'machine.env'}
        staged['toml'].write_bytes(dump_toml(profile).encode('utf-8'))
        staged['env'].write_bytes(('# Secrets of this company, moved from ~/.mkit/.env. Never commit this file.\n'
                                   + ''.join(line + '\n' for line in moved_env)).encode('utf-8'))
        staged['config'].write_bytes(new_text.encode('utf-8'))
        staged['machine_env'].write_bytes(new_env_text.encode('utf-8'))
        _verify_staged(staged, profile, moved_values, machine, moves, kept_env)
        for path in (staged['toml'], staged['env'], staged['config'], staged['machine_env']):
            _private(path)
        for path, source in ((config_path, staged['config']), (env_path, staged['machine_env'])):
            if path.is_file():
                shutil.copymode(path, source)
        _backup(backup, config_path, env_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        _refuse_taken(company_id, target, profile_env)
        _replace(staged['env'], profile_env)
        done.append(profile_env)
        _replace(staged['toml'], target)
        done.append(target)
        if config_path.is_file():
            _replace(staged['config'], config_path)
            done.append(config_path)
        if env_path.is_file():
            _replace(staged['machine_env'], env_path)
            done.append(env_path)
    except BaseException as error:
        for path in reversed(done):
            try:
                if path in original:
                    _atomic(path, original[path])
                else:
                    path.unlink(missing_ok=True)
            except OSError:
                pass
        stuck = _not_restored(done, original, (profile_env, target))
        if stuck:
            raise MkitError(
                'the migration failed and could not be fully undone: ' + ', '.join(str(p) for p in stuck),
                code='MIGRATE_PARTIAL', lines=[str(p) for p in stuck],
                hint=(f'Copy config.toml and .env back from {backup} to {home}, and delete '
                      f'{profile_env} and {target} if they exist, then run the migration again. '
                      'Check each file before you continue.')) from error
        if isinstance(error, OSError):
            raise MkitError(f'the migration failed and was undone: {error}', code='MIGRATE_FAILED',
                            hint=f'The machine files are as they were. A copy is in {backup}.') from error
        raise
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    result['written'] = True
    if not ctx.out.json:
        ctx.out.line(f'Created company {company_id}: {target}', 'green')
        ctx.out.line(f'Backup of the old machine files: {backup}', 'dim')
        for step in result['next']:
            ctx.out.line(step)
    return result


def parse_env_file_text(lines):
    """Keys of the env lines that stay behind."""
    keys = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith('#') and '=' in stripped:
            key = stripped.split('=', 1)[0].strip()
            keys.append(key[7:].strip() if key.startswith('export ') else key)
    return keys
