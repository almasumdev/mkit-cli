"""Company profile fixes in the guides, company commands and doctor.

Every test works in the temporary MKIT_HOME the conftest sets. Keys are
synthetic: only their non-secret fields exist.
"""
import base64
import json
import os
import tomllib

import pytest

from mkit import cli, config, guides
from mkit.commands import company_cmds

SECRET = 'synthetic-private-material-0123456789'


def b64(data):
    return base64.b64encode(json.dumps(data).encode()).decode()


def key(project):
    return {'type': 'service_account', 'project_id': project, 'private_key': SECRET,
            'client_email': f'mkit@{project}.iam.gserviceaccount.com'}


def call(capsys, *args, root=None):
    argv = ['--json', *args] if root is None else ['--project', str(root), '--json', *args]
    code = cli.main(argv)
    envelope = json.loads(capsys.readouterr().out)
    assert code == envelope['exit']
    return envelope


def profile_file(home, name='acme', body=''):
    folder = home / 'companies'
    folder.mkdir(exist_ok=True)
    (folder / f'{name}.toml').write_text(f'name = "{name.title()}"\n' + body, encoding='utf-8')
    (folder / f'{name}.env').write_text('', encoding='utf-8')
    return folder / f'{name}.toml'


def app(tmp_path, bound='acme', extra='', name='app', top=''):
    root = tmp_path / name
    root.mkdir(exist_ok=True)
    head = 'requires = ">=0.11.0"\n' + (f'company = "{bound}"\n' if bound else '') + top
    (root / 'mkit.toml').write_text(
        f'{head}\n[app]\nname = "Demo"\nkind = "android"\npackage = "com.acme.app"\n{extra}', encoding='utf-8')
    return root


def folder_with(path, filename, text):
    path.mkdir(parents=True, exist_ok=True)
    (path / filename).write_text(text, encoding='utf-8')
    return path


def posix_only():
    if os.name == 'nt':
        pytest.skip('POSIX permissions')


# ------------------------------------------------------------ 1. placeholders

def test_a_placeholder_never_resolves_a_secret(isolated, tmp_path, capsys, monkeypatch):
    monkeypatch.setenv('MKIT_TELEGRAM_JSON_BASE64', SECRET)
    monkeypatch.setenv('MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64', SECRET)
    root = app(tmp_path, bound=None)
    folder_with(root / 'docs' / 'guides', 'setup.md',
                'Token {{telegram.json_base64}} and {{play_service_account.json_base64}} '
                'and {{studio.name|Fine}} and {{studio.token|x}}.\n')
    envelope = call(capsys, 'guide', 'setup', root=root)
    text = envelope['result']['text']
    assert SECRET not in json.dumps(envelope)
    assert '{{telegram.json_base64}}' in text and 'Fine' in text
    assert {'telegram.json_base64', 'play_service_account.json_base64', 'studio.token'} <= set(
        envelope['result']['blocked'])


def test_only_display_placeholders_are_public():
    for ok in ('studio.name', 'studio.email', 'about.ask', 'support.signoff', 'app.name', 'studio.privacy_url',
               'app.kind', 'play.package', 'app.package'):
        assert guides.public_placeholder(ok), ok
    for bad in ('telegram.json_base64', 'play.service_account', 'studio.api_key', 'about.token',
                'studio.credentials_file', 'app.secret', 'firebase.project', 'server.host',
                'support.apikey', 'studio.apikey', 'about.anything_new', 'play.console_account'):
        assert not guides.public_placeholder(bad), bad


def test_an_alias_of_a_secret_is_not_resolved_and_app_fields_still_are(isolated, tmp_path, monkeypatch):
    monkeypatch.setenv('MKIT_SUPPORT_APIKEY', SECRET)
    root = app(tmp_path, bound=None, extra='[play]\npackage = "com.x.play"\n')
    folder_with(root / 'docs' / 'guides', 'setup.md',
                '{{support.apikey}} / {{app.kind}} / {{play.package}} / {{app.package}}\n')
    text, info = guides.render('setup', config.load(project=root))
    assert SECRET not in text and '{{support.apikey}}' in text
    assert 'android / com.x.play / com.acme.app' in text and 'support.apikey' in info['blocked']


# ------------------------------------------------------------ 2. relative house_dir

def test_without_profiles_a_relative_house_dir_stays_relative_to_the_working_folder(isolated, tmp_path, monkeypatch):
    root = app(tmp_path, bound=None, extra='[guide]\nhouse_dir = "rules"\n')
    folder_with(root / 'rules', 'about-screen.md', 'Project rule.\n')
    elsewhere = tmp_path / 'elsewhere'
    here = folder_with(elsewhere / 'rules', 'about-screen.md', 'Cwd rule.\n')
    monkeypatch.chdir(elsewhere)                      # exactly as before the profiles work
    text, info = guides.render('about', config.load(project=root), anyway=True)
    assert 'Cwd rule.' in text and os.path.samefile(info['house'], here / 'about-screen.md')


def test_one_public_resolver_for_house_paths(isolated, tmp_path):
    base = tmp_path / 'declaring'
    base.mkdir()
    assert guides.canonical_house('rules', base) == guides.canonical_house(str(base / 'rules'), None)
    assert guides.canonical_house('rules', None) is None
    assert guides.canonical_house('~/x', None) == guides.canonical_house(os.path.expanduser('~/x'), base)


def test_a_company_house_dir_is_relative_to_its_profile_and_canonical(isolated, tmp_path, monkeypatch):
    profile_file(isolated, body='[guide]\nhouse_dir = "acme-house"\n')
    house = folder_with(isolated / 'companies' / 'acme-house', 'about-screen.md', 'Acme rule.\n')
    root = app(tmp_path)
    monkeypatch.chdir(tmp_path)
    p = config.load(project=root)
    text, info = guides.render('about', p, anyway=True)
    assert 'Acme rule.' in text and info['house'] == os.path.realpath(house / 'about-screen.md')
    assert not info['warnings']
    # the same folder, spelled differently, is the same folder
    other = app(tmp_path, name='two', extra='[guide]\nhouse_dir = "../home/companies/../companies/acme-house"\n')
    assert guides.render('about', config.load(project=other), anyway=True)[1]['house'] == info['house']


def test_a_house_file_that_is_a_link_out_of_the_folder_is_left_out(isolated, tmp_path):
    profile_file(isolated, body=f'[guide]\nhouse_dir = {json.dumps(str(isolated / "acme-house"))}\n')
    house = (isolated / 'acme-house')
    house.mkdir()
    outside = folder_with(tmp_path / 'outside', 'about-screen.md', 'Not ours.\n')
    try:
        (house / 'about-screen.md').symlink_to(outside / 'about-screen.md')
    except OSError:
        pytest.skip('cannot make symbolic links here')
    text, info = guides.render('about', config.load(project=app(tmp_path)), anyway=True)
    assert 'Not ours.' not in text and info['house'] is None and info['warnings']


# ------------------------------------------------------------ 3. setup overlay

def test_setup_leaves_out_another_companys_house_rules_with_a_warning(isolated, tmp_path, capsys):
    foreign = folder_with(tmp_path / 'beta-house', 'setup.md', 'Beta rule.\n')
    profile_file(isolated, body=f'[guide]\nhouse_dir = {json.dumps(str(isolated / "acme-house"))}\n')
    root = app(tmp_path, extra=f'[guide]\nhouse_dir = {json.dumps(str(foreign))}\n')
    envelope = call(capsys, 'guide', 'setup', root=root)
    assert envelope['ok'], envelope
    result = envelope['result']
    assert result['house'] is None and 'Beta rule.' not in result['text']
    assert result['warnings'] and 'left out' in result['warnings'][0].lower()
    assert 'Left out:' in result['text']                      # the human reader sees it too


def test_setup_works_for_an_unbound_app_and_skips_its_overlay(isolated, tmp_path, capsys):
    foreign = folder_with(tmp_path / 'beta-house', 'setup.md', 'Beta rule.\n')
    profile_file(isolated)
    root = app(tmp_path, bound=None, extra=f'[guide]\nhouse_dir = {json.dumps(str(foreign))}\n')
    envelope = call(capsys, 'guide', 'setup', root=root)
    assert envelope['ok'] and 'Beta rule.' not in envelope['result']['text']
    assert 'Which company?' in envelope['result']['text']
    assert envelope['result']['warnings']


def test_the_environment_cannot_choose_house_rules_either(isolated, tmp_path, monkeypatch):
    foreign = folder_with(tmp_path / 'beta-house', 'about-screen.md', 'Beta rule.\n')
    profile_file(isolated, body=f'[guide]\nhouse_dir = {json.dumps(str(isolated / "acme-house"))}\n')
    monkeypatch.setenv('MKIT_GUIDE_HOUSE_DIR', str(foreign))
    text, info = guides.render('about', config.load(project=app(tmp_path)), anyway=True)
    assert 'Beta rule.' not in text and info['house'] is None and info['warnings']
    monkeypatch.setenv('MKIT_GUIDE_HOUSE_DIR', 'relative/house')       # an environment value has no folder
    assert guides.render('about', config.load(project=app(tmp_path, name='b')), anyway=True)[1]['house'] is None


def test_allow_foreign_may_name_a_house_folder_on_purpose(isolated, tmp_path):
    foreign = folder_with(tmp_path / 'beta-house', 'about-screen.md', 'Beta rule.\n')
    profile_file(isolated)
    value = str(foreign)
    root = app(tmp_path, extra=f'[guide]\nhouse_dir = {json.dumps(value)}\n',
               top=f'allow_foreign = [{json.dumps("guide.house_dir=" + value)}]\n')
    text, info = guides.render('about', config.load(project=root), anyway=True)
    assert 'Beta rule.' in text and not info['warnings']


# ------------------------------------------------------------ 4. app overlay

def test_the_app_overlay_must_be_inside_the_app_and_ignores_the_machine(isolated, tmp_path, monkeypatch):
    profile_file(isolated)
    foreign = folder_with(tmp_path / 'beta-app-rules', 'about-screen.md', 'Beta app rule.\n')
    (isolated / 'config.toml').write_text(f'[guide]\napp_dir = {json.dumps(str(foreign))}\n', encoding='utf-8')
    monkeypatch.setenv('MKIT_GUIDE_APP_DIR', str(foreign))
    root = app(tmp_path)
    folder_with(root / 'docs' / 'guides', 'about-screen.md', 'Own rule.\n')
    text, info = guides.render('about', config.load(project=root), anyway=True)
    assert 'Own rule.' in text and 'Beta app rule.' not in text          # machine and env are ignored
    # a path in mkit.toml that leaves the app is refused
    outside = app(tmp_path, name='out', extra=f'[guide]\napp_dir = {json.dumps(str(foreign))}\n')
    text, info = guides.render('about', config.load(project=outside), anyway=True)
    assert 'Beta app rule.' not in text and info['app'] is None and info['warnings']
    climbing = app(tmp_path, name='up', extra='[guide]\napp_dir = "../beta-app-rules"\n')
    text, info = guides.render('about', config.load(project=climbing), anyway=True)
    assert 'Beta app rule.' not in text and info['app'] is None
    inside = app(tmp_path, name='in', extra='[guide]\napp_dir = "design"\n')
    folder_with(inside / 'design', 'about-screen.md', 'Design rule.\n')
    assert 'Design rule.' in guides.render('about', config.load(project=inside), anyway=True)[0]


def test_without_profiles_the_app_overlay_is_as_before(isolated, tmp_path):
    other = folder_with(tmp_path / 'shared-rules', 'about-screen.md', 'Shared rule.\n')
    root = app(tmp_path, bound=None, extra=f'[guide]\napp_dir = {json.dumps(str(other))}\n')
    assert 'Shared rule.' in guides.render('about', config.load(project=root), anyway=True)[0]


# ------------------------------------------------------------ migrate

def machine(isolated, firebase='acme-firebase', extra_config=''):
    (isolated / 'config.toml').write_text(
        '[studio]\nname = "Acme Apps"\nemail = "hello@acme.example"\n'
        '[about]\nparts = ["mark"]\n[about.en]\nask = "Say hello"\nmore = "line two"\n'
        '[support]\nsignoff = "The team"\n[safety]\nno_prompt = ["bump"]\n' + extra_config, encoding='utf-8')
    (isolated / '.env').write_text(
        f'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64={b64(key("acme-proj"))}\n'
        f'FIREBASE_SERVICE_ACCOUNT_JSON_BASE64={b64(key(firebase))}\n'
        'MY_TOOL_SETTING=keep\n', encoding='utf-8')


def migrate(capsys, *extra):
    return call(capsys, 'company', 'migrate', '--from-machine', 'acme', *extra)


def test_migrate_lists_discovered_projects_and_trusts_only_the_named(isolated, capsys):
    machine(isolated, firebase='other-corp-firebase')
    result = migrate(capsys, '--prefix', 'com.acme')['result']
    assert result['google_projects'] == {'found': ['acme-proj', 'other-corp-firebase'], 'trusted': [],
                                         'untrusted': ['acme-proj', 'other-corp-firebase']}
    named = migrate(capsys, '--prefix', 'com.acme', '--trust-project', 'acme-proj')['result']
    assert named['google_projects']['trusted'] == ['acme-proj']
    assert named['google_projects']['untrusted'] == ['other-corp-firebase']
    assert any('other-corp-firebase' in step for step in named['next'])
    assert not (isolated / 'companies').exists()                               # a preview changes nothing


def test_migrate_write_adds_only_trusted_projects(isolated, capsys):
    machine(isolated, firebase='other-corp-firebase')
    assert migrate(capsys, '--prefix', 'com.acme', '--write')['result']['written']
    profile = tomllib.loads((isolated / 'companies' / 'acme.toml').read_text(encoding='utf-8'))
    assert 'google' not in profile                                              # the prefix word trusts nothing
    shutil_home_reset(isolated)
    machine(isolated, firebase='other-corp-firebase')
    migrate(capsys, '--prefix', 'com.acme', '--trust-project', 'acme-proj', '--write')
    profile = tomllib.loads((isolated / 'companies' / 'acme.toml').read_text(encoding='utf-8'))
    assert profile['google']['projects'] == ['acme-proj']


def shutil_home_reset(home):
    import shutil
    shutil.rmtree(home / 'companies')
    shutil.rmtree(home / 'backups')


def test_migrate_without_a_prefix_trusts_nothing_unless_named(isolated, capsys):
    machine(isolated)
    assert migrate(capsys)['result']['google_projects']['trusted'] == []
    assert migrate(capsys, '--trust-project', 'acme-proj', 'acme-firebase')['result']['google_projects'][
        'trusted'] == ['acme-proj', 'acme-firebase']
    assert migrate(capsys, '--trust-project', 'Bad Id!')['error']['code'] == 'BAD_ARGS'
    migrate(capsys, '--trust-project', 'acme-firebase', '--write')
    profile = tomllib.loads((isolated / 'companies' / 'acme.toml').read_text(encoding='utf-8'))
    assert profile['google']['projects'] == ['acme-firebase']


def test_migrate_keeps_nested_tables_as_tables(isolated, capsys):
    machine(isolated)
    migrate(capsys, '--prefix', 'com.acme', '--write')
    text = (isolated / 'companies' / 'acme.toml').read_text(encoding='utf-8')
    assert '[about.en]' in text and '{' not in text and "{'" not in text
    profile = tomllib.loads(text)
    assert profile['about']['en'] == {'ask': 'Say hello', 'more': 'line two'}
    assert profile['about']['parts'] == ['mark']


def test_dump_toml_round_trips_nested_quoted_and_odd_values():
    data = {'name': 'Acme "Q" \\ \u00e9', 'n': 3, 'f': 1.5, 'ok': True,
            'a': {'list': ['x', 'y'], 'sub': {'deep': 'v', 'with space': 1}, 'empty': {}},
            'about': {'en': {'ask': 'line\nbreak\ttab'}, 'inline': [{'k': 1}, {'k': 2}]}}
    assert tomllib.loads(company_cmds.dump_toml(data)) == data


def test_migrate_backup_is_private(isolated, capsys):
    posix_only()
    machine(isolated)
    migrate(capsys, '--prefix', 'com.acme', '--write')
    backup = next((isolated / 'backups').iterdir())
    assert oct(backup.stat().st_mode & 0o777) == '0o700'
    assert all(oct(f.stat().st_mode & 0o777) == '0o600' for f in backup.iterdir())
    assert oct((isolated / 'companies' / 'acme.env').stat().st_mode & 0o777) == '0o600'


def test_a_failed_migration_is_undone_and_can_be_retried(isolated, capsys, monkeypatch):
    machine(isolated)
    before = ((isolated / 'config.toml').read_bytes(), (isolated / '.env').read_bytes())
    real = company_cmds._replace
    calls = []

    def flaky(source, target):
        calls.append(target.name)
        if len(calls) == 4:                          # the last move: the machine .env
            raise OSError('disk went away')
        real(source, target)

    monkeypatch.setattr(company_cmds, '_replace', flaky)
    envelope = migrate(capsys, '--prefix', 'com.acme', '--write')
    assert envelope['error']['code'] == 'MIGRATE_FAILED'
    assert (isolated / 'config.toml').read_bytes() == before[0] and (isolated / '.env').read_bytes() == before[1]
    assert not (isolated / 'companies' / 'acme.toml').exists() and not (isolated / 'companies' / 'acme.env').exists()
    assert not [p for p in isolated.iterdir() if p.name.startswith('.company-stage')]
    assert list((isolated / 'backups').iterdir())                              # the copy stays
    monkeypatch.setattr(company_cmds, '_replace', real)
    assert migrate(capsys, '--prefix', 'com.acme', '--write')['result']['written']


def test_a_migration_that_does_not_read_back_changes_nothing(isolated, capsys, monkeypatch):
    machine(isolated)
    before = (isolated / 'config.toml').read_bytes()
    monkeypatch.setattr(company_cmds, 'dump_toml', lambda data: 'name = "wrong"\n')
    envelope = migrate(capsys, '--prefix', 'com.acme', '--write')
    assert envelope['error']['code'] == 'BAD_CONFIG'
    assert (isolated / 'config.toml').read_bytes() == before
    assert not (isolated / 'companies').exists() or not list((isolated / 'companies').iterdir())


def test_migrate_refuses_an_orphan_env_of_the_same_id(isolated, capsys):
    machine(isolated)
    (isolated / 'companies').mkdir()
    (isolated / 'companies' / 'acme.env').write_text('MKIT_TELEGRAM_JSON_BASE64=old\n', encoding='utf-8')
    assert migrate(capsys, '--write')['error']['code'] == 'COMPANY_EXISTS'


def test_migrate_writes_an_absolute_house_folder(isolated, capsys, tmp_path):
    machine(isolated, extra_config='[guide]\nhouse_dir = "rules/acme"\n')
    migrate(capsys, '--prefix', 'com.acme', '--write')
    profile = tomllib.loads((isolated / 'companies' / 'acme.toml').read_text(encoding='utf-8'))
    expected = guides.canonical_house('rules/acme', isolated)
    assert profile['guide']['house_dir'] == str(expected) and os.path.isabs(profile['guide']['house_dir'])


def test_a_rollback_that_cannot_restore_says_which_files_and_how_to_recover(isolated, capsys, monkeypatch):
    machine(isolated)
    real_replace, real_atomic = company_cmds._replace, company_cmds._atomic
    calls = []

    def flaky(source, target):
        calls.append(target.name)
        if len(calls) == 4:
            raise OSError('disk went away')
        real_replace(source, target)

    def broken_restore(path, text):
        if path.name == 'config.toml':
            raise OSError('cannot write')
        real_atomic(path, text)

    monkeypatch.setattr(company_cmds, '_replace', flaky)
    monkeypatch.setattr(company_cmds, '_atomic', broken_restore)
    error = migrate(capsys, '--prefix', 'com.acme', '--write')['error']
    assert error['code'] == 'MIGRATE_PARTIAL'
    assert any(line.endswith('config.toml') for line in error['lines'])
    assert str(isolated / 'backups') in error['hint'] and 'config.toml' in error['hint']


# ------------------------------------------------------------ 7. company new

NEW = ('company', 'new', 'acme', '--set', 'name=Acme', 'packages.prefixes=com.acme', '--write')


def test_company_new_never_adopts_an_orphan_env_or_toml(isolated, capsys):
    folder = isolated / 'companies'
    folder.mkdir()
    (folder / 'acme.env').write_text('MKIT_TELEGRAM_JSON_BASE64=someone-elses\n', encoding='utf-8')
    envelope = call(capsys, *NEW)
    assert envelope['error']['code'] == 'COMPANY_EXISTS' and 'acme.env' in envelope['error']['message']
    assert not (folder / 'acme.toml').exists()
    assert (folder / 'acme.env').read_text(encoding='utf-8') == 'MKIT_TELEGRAM_JSON_BASE64=someone-elses\n'
    (folder / 'acme.env').unlink()
    (folder / 'acme.toml').write_text('name = "Old"\n', encoding='utf-8')
    assert call(capsys, *NEW)['error']['code'] == 'COMPANY_EXISTS'
    (folder / 'acme.toml').unlink()
    assert call(capsys, *NEW)['result']['written']


def test_company_new_refuses_a_linked_secret_file(isolated, tmp_path, capsys):
    folder = isolated / 'companies'
    folder.mkdir()
    target = tmp_path / 'elsewhere.env'
    target.write_text('x=1\n', encoding='utf-8')
    try:
        (folder / 'acme.env').symlink_to(target)
    except OSError:
        pytest.skip('cannot make symbolic links here')
    assert call(capsys, *NEW)['error']['code'] == 'UNSAFE_PATH'
    assert target.read_text(encoding='utf-8') == 'x=1\n'
    (folder / 'acme.env').unlink()
    (folder / 'acme.env').symlink_to(tmp_path / 'missing.env')               # a dangling link too
    assert call(capsys, *NEW)['error']['code'] in ('UNSAFE_PATH', 'BAD_COMPANY_PROFILES')


# ------------------------------------------------------------ 11. bad --set

def test_a_bad_set_never_echoes_the_value(isolated, capsys):
    envelope = call(capsys, 'company', 'new', 'acme', '--set', 'bogus=SUPER-SECRET-VALUE-123')
    assert envelope['error']['code'] == 'BAD_ARGS'
    assert 'SUPER-SECRET-VALUE-123' not in json.dumps(envelope) and 'bogus' in envelope['error']['message']
    envelope = call(capsys, 'company', 'new', 'acme', '--set', 'SUPER-SECRET-VALUE-123')
    assert envelope['error']['code'] == 'BAD_ARGS' and 'SUPER-SECRET-VALUE-123' not in json.dumps(envelope)
    envelope = call(capsys, 'company', 'new', 'acme', '--set', 'SUPER SECRET VALUE=123')
    assert 'SUPER' not in json.dumps(envelope['error']['message'])


# ------------------------------------------------------------ 12. doctor


