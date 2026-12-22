"""Company profiles: the identity and keys of one developer account never reach an app of another.

Every test works in the temporary MKIT_HOME the conftest sets, never in the real ~/.mkit.
Keys are synthetic: only their non-secret fields exist.
"""
import base64
import inspect
import json
import tomllib
from dataclasses import replace

import pytest

from mkit import cli, company, config, guides, setup
from mkit.commands import company_cmds, release
from mkit.errors import UsageError
from mkit.registry import REGISTRY
from mkit.secrets import Secrets

SECRET = 'synthetic-private-material-0123456789'


def b64(data):
    return base64.b64encode(json.dumps(data).encode()).decode()


def key(project, email=None, **more):
    return {'type': 'service_account', 'project_id': project, 'private_key': SECRET,
            'client_email': email or f'mkit@{project}.iam.gserviceaccount.com', **more}


def make_company(home, name='acme', display='Acme Apps', env='', **data):
    base = {'name': display,
            'studio': {'name': display, 'email': f'hello@{name}.example', 'play_developer_id': '1111'},
            'packages': {'prefixes': ['com.acme']},
            'google': {'projects': [f'{name}-proj']},
            'play': {'console_account': f'dev@{name}.example', 'console_developer': 'Acme Apps'},
            'guide': {'house_dir': str(home / f'{name}-house')}}
    for table, values in data.items():
        base[table] = {**base.get(table, {}), **values} if isinstance(values, dict) else values
    folder = home / 'companies'
    folder.mkdir(exist_ok=True)
    (folder / f'{name}.toml').write_text(company_cmds.dump_toml(base), encoding='utf-8')
    (folder / f'{name}.env').write_text(env, encoding='utf-8')
    return base


def app(tmp_path, bound='acme', package='com.acme.app', extra='', top='', name='app'):
    root = tmp_path / name
    root.mkdir(exist_ok=True)
    head = 'requires = ">=0.11.0"\n' + (f'company = "{bound}"\n' if bound else '') + top
    (root / 'mkit.toml').write_text(
        f'{head}\n[app]\nname = "Demo"\nkind = "android"\npackage = "{package}"\n{extra}', encoding='utf-8')
    return root


def call(capsys, *args, root=None):
    argv = ['--json', *args] if root is None else ['--project', str(root), '--json', *args]
    code = cli.main(argv)
    envelope = json.loads(capsys.readouterr().out)
    assert code == envelope['exit']
    return envelope


def stub(monkeypatch, name, result=None):
    cli.build_parser()
    ran = []
    monkeypatch.setitem(REGISTRY, name, replace(REGISTRY[name], handler=lambda ctx, args: ran.append(1) or (result or {'ran': True})))
    return ran


# ------------------------------------------------------------ layering

def test_profile_sits_between_the_project_and_the_machine_file(isolated, tmp_path, monkeypatch):
    make_company(isolated, studio={'tagline': 'from the company'}, extra={'colour': 'profile'})
    (isolated / 'config.toml').write_text('[studio]\ntagline = "from the machine"\n[extra]\ncolour = "machine"\n'
                                          '[safety]\nno_prompt = ["bump"]\n', encoding='utf-8')
    root = app(tmp_path, extra='[studio]\nname = "Project name"\n')
    p = config.load(project=root)
    assert p.get('studio.name') == 'Project name'                 # the project wins
    assert p.get('studio.tagline') == 'from the company'          # the profile beats the machine
    assert p.get('extra.colour') == 'profile'                     # for any key, not only identity
    assert p.get('safety.no_prompt') == ['bump']                  # tool preferences stay on the machine
    assert p.resolve('studio.tagline')[1] == 'company acme profile'
    monkeypatch.setenv('MKIT_EXTRA_COLOUR', 'env')
    assert p.get('extra.colour') == 'env'                         # the environment is above all of them


def test_machine_identity_is_not_used_once_profiles_exist(isolated, tmp_path):
    make_company(isolated)
    (isolated / 'config.toml').write_text(
        '[studio]\nname = "Other Studio"\ntagline = "foreign"\n[guide]\nhouse_dir = "/foreign"\n'
        '[support]\nsignoff = "foreign"\n', encoding='utf-8')
    p = config.load(project=app(tmp_path))
    assert p.get('studio.name') == 'Acme Apps'
    assert p.get('studio.tagline') is None and p.get('support.signoff') is None
    assert p.get('console.account') == 'dev@acme.example'
    assert p.get('guide.house_dir') == str(isolated / 'acme-house')
    assert 'studio.tagline' in company.check(p).notes[0]


def test_environment_may_only_repeat_what_the_company_says(isolated, tmp_path, monkeypatch):
    make_company(isolated)
    p = config.load(project=app(tmp_path))
    monkeypatch.setenv('MKIT_CONSOLE_ACCOUNT', 'DEV@acme.example')
    assert p.get('console.account') == 'DEV@acme.example'
    monkeypatch.setenv('MKIT_CONSOLE_ACCOUNT', 'dev@other.example')
    with pytest.raises(UsageError) as e:
        p.get('console.account')
    assert e.value.code == 'ENV_FOREIGN'
    monkeypatch.setenv('MKIT_STUDIO_TAGLINE', 'invented')        # the company does not set it at all
    with pytest.raises(UsageError):
        p.get('studio.tagline')


def test_identity_sources_are_reported(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path, extra='[studio]\nwebsite = "https://project.example"\n')
    report = call(capsys, 'features', root=root)['result']['company']
    assert report['state'] == 'bound' and report['id'] == 'acme' and report['name'] == 'Acme Apps'
    identity = report['identity']
    assert identity['studio.website'] == {'value': 'https://project.example', 'source': 'mkit.toml of this app'}
    assert identity['studio.email']['source'] == 'company acme profile'
    assert identity['console.account']['source'] == 'company acme profile'


# ------------------------------------------------------------ fail closed

def test_an_unbound_app_is_refused_where_identity_is_touched(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    ran = stub(monkeypatch, 'status')
    root = app(tmp_path, bound=None)
    for argv in (['status'], ['listing', 'plan'], ['guide', 'about'], ['stats'], ['deploy']):
        error = call(capsys, *argv, root=root)['error']
        assert error['code'] == 'NO_COMPANY', argv
        assert 'mkit company bind' in error['hint']
    assert not ran


def test_discovery_and_setup_work_without_a_company(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path, bound=None)
    for argv in (['doctor'], ['features'], ['commands'], ['company', 'list'], ['company', 'show', 'acme'],
                 ['use', 'questions'], ['use', 'validate'], ['guide'], ['guide', 'setup'],
                 ['guide', 'branches']):
        envelope = call(capsys, *argv, root=root)
        assert envelope['error']['code'] != 'NO_COMPANY' if not envelope['ok'] else True, argv
    assert call(capsys, 'features', root=root)['result']['company']['state'] == 'unbound'
    doctor = call(capsys, 'doctor', root=root)['result']
    assert any('not bound to a company' in problem for problem in doctor['problems'])
    assert call(capsys, 'company', 'check', root=root)['error']['code'] == 'NO_COMPANY'


def test_an_unknown_company_is_an_error(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path, bound='nobody')
    error = call(capsys, 'features', root=root)['error']
    assert error['code'] == 'UNKNOWN_COMPANY' and 'acme' in error['hint']
    # with no profile at all, naming one is still an error
    (isolated / 'companies' / 'acme.toml').unlink()
    assert call(capsys, 'features', root=root)['error']['code'] == 'UNKNOWN_COMPANY'
    # the company commands still open it, to fix it
    assert call(capsys, 'company', 'list', root=root)['result']['project']['state'] == 'unknown'


def test_company_needs_a_new_enough_engine(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path)
    (root / 'mkit.toml').write_text('requires = ">=0.10.0"\ncompany = "acme"\n', encoding='utf-8')
    assert call(capsys, 'features', root=root)['error']['code'] == 'BAD_CONFIG'
    (root / 'mkit.toml').write_text('company = "acme"\n', encoding='utf-8')
    assert call(capsys, 'features', root=root)['error']['code'] == 'BAD_CONFIG'


def test_a_bound_app_with_good_values_runs(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    ran = stub(monkeypatch, 'status')
    envelope = call(capsys, 'status', root=app(tmp_path))
    assert envelope['ok'] and ran
    assert envelope['company'] == {'id': 'acme', 'name': 'Acme Apps'}


def test_the_machine_env_no_longer_supplies_company_secrets(isolated, tmp_path):
    make_company(isolated, env=f'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64={b64(key("acme-proj"))}\n')
    (isolated / '.env').write_text(f'MKIT_FIREBASE_SERVICE_ACCOUNT_JSON_BASE64={b64(key("foreign-proj"))}\n'
                                   'OTHER_PREFERENCE=1\n', encoding='utf-8')
    p = config.load(project=app(tmp_path))
    secrets = Secrets(p.root, company=p.company)
    assert secrets.json('PLAY_SERVICE_ACCOUNT')['project_id'] == 'acme-proj'
    assert secrets.source('PLAY_SERVICE_ACCOUNT') == str(isolated / 'companies' / 'acme.env')
    assert not secrets.has('FIREBASE_SERVICE_ACCOUNT')            # the machine file is not asked
    assert secrets.lookup('OTHER_PREFERENCE')[0] == '1'           # other things still are
    locked = Secrets(p.root, locked=True)                          # an app with no company
    assert not locked.has('PLAY_SERVICE_ACCOUNT')
    with pytest.raises(UsageError):
        locked.json('PLAY_SERVICE_ACCOUNT')


# ------------------------------------------------------------ cross-checks

def checks(capsys, root):
    envelope = call(capsys, 'company', 'check', root=root)
    return envelope['result']


def problems_of(capsys, root):
    result = checks(capsys, root)
    return result, '\n'.join(result['problems'])


def test_package_must_start_with_a_company_prefix(isolated, tmp_path, capsys):
    make_company(isolated)
    assert checks(capsys, app(tmp_path))['ok']
    result, text = problems_of(capsys, app(tmp_path, package='com.other.app', name='other'))
    assert not result['ok'] and 'com.other.app' in text and 'mkit.toml of this app' in text and 'com.acme' in text
    # a prefix is whole segments: com.acme must not accept com.acmeevil
    assert not checks(capsys, app(tmp_path, package='com.acmeevil.app', name='evil'))['ok']
    assert checks(capsys, app(tmp_path, package='com.acme', name='bare'))['ok']
    # play.package and an environment override are checked too
    result, text = problems_of(capsys, app(tmp_path, extra='[play]\npackage = "org.x.y"\n', name='play'))
    assert 'org.x.y' in text


def test_package_from_the_environment_is_checked(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    monkeypatch.setenv('MKIT_APP_PACKAGE', 'org.env.app')
    _, text = problems_of(capsys, app(tmp_path))
    assert 'org.env.app' in text and 'MKIT_APP_PACKAGE' in text


def test_a_company_with_no_prefixes_checks_nothing_through(isolated, tmp_path, capsys):
    make_company(isolated, packages={'prefixes': []})
    _, text = problems_of(capsys, app(tmp_path))
    assert 'declares no package prefixes' in text


@pytest.mark.parametrize('name,label', [('PLAY_SERVICE_ACCOUNT', 'play_key'), ('FIREBASE_SERVICE_ACCOUNT', 'firebase_key')])
def test_service_account_keys_must_belong_to_the_company_projects(isolated, tmp_path, capsys, name, label):
    good = b64(key('acme-proj'))
    make_company(isolated, env=f'MKIT_{name}_JSON_BASE64={good}\n')
    root = app(tmp_path)
    assert checks(capsys, root)['ok']
    # a foreign project id in the key
    (isolated / 'companies' / 'acme.env').write_text(
        f'MKIT_{name}_JSON_BASE64={b64(key("foreign-proj"))}\n', encoding='utf-8')
    result, text = problems_of(capsys, root)
    assert not result['ok'] and f'{label}.project_id' in text and 'foreign-proj' in text
    assert str(isolated / 'companies' / 'acme.env') in text
    # the project is right but the account email belongs to another project
    (isolated / 'companies' / 'acme.env').write_text(
        f'MKIT_{name}_JSON_BASE64={b64(key("acme-proj", email="x@foreign-proj.iam.gserviceaccount.com"))}\n',
        encoding='utf-8')
    _, text = problems_of(capsys, root)
    assert f'{label}.client_email' in text and 'foreign-proj' in text and f'{label}.project_id' not in text
    # an email that names no project cannot be trusted
    (isolated / 'companies' / 'acme.env').write_text(
        f'MKIT_{name}_JSON_BASE64={b64(key("acme-proj", email="someone@example.com"))}\n', encoding='utf-8')
    _, text = problems_of(capsys, root)
    assert 'does not say which Google project' in text


def test_a_foreign_key_from_the_shell_is_refused_too(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    monkeypatch.setenv('MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64', b64(key('foreign-proj')))
    result, text = problems_of(capsys, app(tmp_path))
    assert 'foreign-proj' in text and 'environment' in text


def test_the_play_reports_bucket_must_be_the_companys_developer(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path, extra='[play]\nreports_bucket = "pubsite_prod_rev_2222"\n')
    _, text = problems_of(capsys, root)
    assert 'Play developer 2222' in text
    assert checks(capsys, app(tmp_path, extra='[play]\nreports_bucket = "pubsite_prod_rev_1111"\n', name='ok'))['ok']


def test_the_firebase_project_is_checked_wherever_it_is_named(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path, extra='[firebase]\nproject = "foreign-proj"\n')
    _, text = problems_of(capsys, root)
    assert 'firebase.project foreign-proj' in text and 'mkit.toml of this app' in text
    root = app(tmp_path, extra='[firebase]\nproject = "acme-proj"\n', name='files')
    assert checks(capsys, root)['ok']
    (root / '.firebaserc').write_text(json.dumps({'projects': {'default': 'foreign-proj'}}), encoding='utf-8')
    _, text = problems_of(capsys, root)
    assert 'firebaserc foreign-proj' in text and '.firebaserc projects.default' in text
    (root / '.firebaserc').write_text(json.dumps({'projects': {'default': 'acme-proj'}}), encoding='utf-8')
    (root / 'firebase.json').write_text(json.dumps({'firestore': {'rules': 'x'}, 'projectId': 'foreign-proj'}),
                                        encoding='utf-8')
    _, text = problems_of(capsys, root)
    assert 'firebase.json foreign-proj' in text
    (root / 'firebase.json').write_text('{}', encoding='utf-8')
    (root / 'app').mkdir()
    (root / 'app' / 'google-services.json').write_text(
        json.dumps({'project_info': {'project_id': 'foreign-proj'}}), encoding='utf-8')
    _, text = problems_of(capsys, root)
    assert 'google-services.json foreign-proj' in text


def test_the_firebase_project_from_the_environment_is_checked(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    root = app(tmp_path, extra='[firebase]\nproject = "acme-proj"\n')
    monkeypatch.setenv('MKIT_FIREBASE_PROJECT', 'foreign-proj')
    _, text = problems_of(capsys, root)
    assert 'foreign-proj' in text and 'MKIT_FIREBASE_PROJECT' in text


def test_the_house_rules_folder_must_be_the_companys(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    root = app(tmp_path, extra='[guide]\nhouse_dir = "/somewhere/else"\n')
    _, text = problems_of(capsys, root)
    assert 'guide.house_dir /somewhere/else' in text
    own = app(tmp_path, extra=f'[guide]\nhouse_dir = {json.dumps(str(isolated / "acme-house"))}\n', name='own')
    assert checks(capsys, own)['ok']
    monkeypatch.setenv('MKIT_GUIDE_HOUSE_DIR', '/env/house')
    _, text = problems_of(capsys, own)
    assert '/env/house' in text


def test_house_rules_of_the_engine_checkout_are_off_with_profiles(isolated, tmp_path):
    make_company(isolated)
    p = config.load(project=app(tmp_path))
    house = isolated / 'acme-house'
    house.mkdir()
    (house / 'about-screen.md').write_text('Acme rule.', encoding='utf-8')
    text, info = guides.render('about', p, anyway=True)
    assert 'Acme rule.' in text and info['house'] == str(house / 'about-screen.md')
    (isolated / 'companies' / 'beta.toml').write_text('name = "Beta"\n', encoding='utf-8')
    beta = config.load(project=app(tmp_path, bound='beta', package='com.beta.app', name='beta'))
    assert guides.render('about', beta, anyway=True)[1]['house'] is None


def test_every_mismatch_stops_a_command_before_it_runs(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    ran = stub(monkeypatch, 'status')
    root = app(tmp_path, package='com.other.app')
    error = call(capsys, 'status', root=root)['error']
    assert error['code'] == 'COMPANY_MISMATCH' and not ran
    assert 'com.other.app' in error['message'] and 'mkit.toml of this app' in error['message']
    assert any('allow_foreign' in line for line in error['lines'])
    assert call(capsys, 'doctor', root=root)['result']['company']['checks']['ok'] is False  # read-only discovery shows it


def test_deploy_checks_before_it_bumps_snapshots_or_uploads(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    calls = []

    class Spy:
        def __init__(self, *a, **k):
            calls.append('repo')

    monkeypatch.setattr(release, 'Repo', Spy)
    error = call(capsys, 'deploy', '--dry-run', root=app(tmp_path, package='com.other.app'))['error']
    assert error['code'] == 'COMPANY_MISMATCH' and not calls
    source = inspect.getsource(release.deploy)
    assert source.index('company.preflight') < min(source.index(s) for s in ('repo.snapshot', 'kind.bump', 'upload_release'))


# ------------------------------------------------------------ allow_foreign

def test_allow_foreign_names_one_exact_field_and_value(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    ran = stub(monkeypatch, 'status')
    root = app(tmp_path, package='com.other.app', top='allow_foreign = ["package=com.other.app"]\n')
    envelope = call(capsys, 'status', root=root)
    assert envelope['ok'] and ran
    assert envelope['company']['allow_foreign'] == ['package=com.other.app']
    assert any('allowed foreign value' in w and 'com.other.app' in w for w in envelope['warnings'])
    result = checks(capsys, root)
    assert result['ok'] and result['allow_foreign'] == ['package=com.other.app']
    assert result['allowed_foreign'] and not result['unused_allow_foreign']
    # another value of the same field, or another field, is still refused
    other = app(tmp_path, package='com.third.app', top='allow_foreign = ["package=com.other.app"]\n', name='third')
    result = checks(capsys, other)
    assert not result['ok'] and result['unused_allow_foreign'] == ['package=com.other.app']
    keys = app(tmp_path, package='com.other.app', name='keys', top='allow_foreign = ["package=com.other.app"]\n',
               extra='[firebase]\nproject = "foreign-proj"\n')
    assert not checks(capsys, keys)['ok']


def test_allow_foreign_must_be_well_formed(isolated, tmp_path, capsys):
    make_company(isolated)
    for bad in ('allow_foreign = "package=x"\n', 'allow_foreign = ["package"]\n', 'allow_foreign = ["=x"]\n'):
        assert call(capsys, 'features', root=app(tmp_path, top=bad))['error']['code'] == 'BAD_CONFIG'


def test_allow_foreign_is_shown_in_the_header_of_a_write(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    stub(monkeypatch, 'bump')
    root = app(tmp_path, package='com.other.app', top='allow_foreign = ["package=com.other.app"]\n')
    assert cli.main(['--project', str(root), '--human', 'bump']) == 0
    first = [line for line in capsys.readouterr().out.splitlines() if line.strip()][0]
    assert first == 'company: Acme Apps (acme)  app: com.other.app  allow_foreign: package=com.other.app'


# ------------------------------------------------------------ visibility

def test_a_write_command_says_the_company_and_app_first(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    stub(monkeypatch, 'bump')
    assert cli.main(['--project', str(app(tmp_path)), '--human', 'bump']) == 0
    first = [line for line in capsys.readouterr().out.splitlines() if line.strip()][0]
    assert first == 'company: Acme Apps (acme)  app: com.acme.app'


def test_json_results_and_failures_carry_the_company(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path)
    assert call(capsys, 'version', root=root)['company']['id'] == 'acme'
    (root / 'mkit.toml').write_text((root / 'mkit.toml').read_text().replace('com.acme.app', 'com.other.app'))
    envelope = call(capsys, 'status', root=root)
    assert not envelope['ok'] and envelope['company']['name'] == 'Acme Apps'


# ------------------------------------------------------------ the commands

def test_company_list_and_show_mask_secrets(isolated, tmp_path, capsys):
    make_company(isolated, env=f'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64={b64(key("acme-proj"))}\n'
                               f'MKIT_TELEGRAM_JSON_BASE64={b64({"bot_token": SECRET})}\n')
    make_company(isolated, name='beta', display='Beta Studio')
    listed = call(capsys, 'company', 'list')['result']['companies']
    assert [c['id'] for c in listed] == ['acme', 'beta'] and listed[0]['secrets']
    shown = call(capsys, 'company', 'show', 'acme')
    text = json.dumps(shown)
    assert SECRET not in text and b64(key('acme-proj')) not in text
    play = shown['result']['secrets']['MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64']
    assert play['value'] == '***' and play['belongs_to']['project_id'] == 'acme-proj'
    assert shown['result']['identity']['studio.email'] == 'hello@acme.example'
    assert call(capsys, 'company', 'show', 'nobody')['error']['code'] == 'UNKNOWN_COMPANY'


def test_company_show_prints_no_secret_for_a_human(isolated, capsys):
    make_company(isolated, env=f'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64={b64(key("acme-proj"))}\n')
    assert cli.main(['--human', 'company', 'show', 'acme']) == 0
    out = capsys.readouterr().out
    assert '***' in out and 'acme-proj' in out and SECRET not in out and b64(key('acme-proj')) not in out


def test_company_new_asks_then_writes(isolated, capsys):
    result = call(capsys, 'company', 'new', 'acme')['result']
    assert not result['written'] and result['missing'] == ['name', 'packages.prefixes']
    page = result['questions']['pages'][0]
    assert page['multiSelect'] is False and {'id', 'label', 'help', 'required'} <= set(page['options'][0])
    assert not (isolated / 'companies').exists()
    done = call(capsys, 'company', 'new', 'acme', '--set', 'name=Acme Apps', 'packages.prefixes=com.acme, com.acme2',
                'google.projects=acme-proj', 'studio.email=hello@example.com')['result']
    assert not done['written'] and 'profile' in done
    assert not (isolated / 'companies' / 'acme.toml').exists()
    written = call(capsys, 'company', 'new', 'acme', '--write', '--set', 'name=Acme Apps',
                   'packages.prefixes=com.acme, com.acme2', 'google.projects=acme-proj',
                   'studio.email=hello@example.com')['result']
    assert written['written']
    data = tomllib.loads((isolated / 'companies' / 'acme.toml').read_text(encoding='utf-8'))
    assert data['packages']['prefixes'] == ['com.acme', 'com.acme2'] and data['studio']['name'] == 'Acme Apps'
    assert (isolated / 'companies' / 'acme.env').is_file()
    assert call(capsys, 'company', 'new', 'acme', '--write', '--set', 'name=X', 'packages.prefixes=a.b'
                )['error']['code'] == 'COMPANY_EXISTS'
    assert call(capsys, 'company', 'new', 'Bad Id')['error']['code'] == 'BAD_ARGS'
    assert call(capsys, 'company', 'new', 'x', '--set', 'colour=red')['error']['code'] == 'BAD_ARGS'
    assert call(capsys, 'company', 'new', 'y', '--write')['error']['code'] == 'BAD_ARGS'


def test_company_bind_shows_the_diff_and_raises_requires(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path, bound=None)
    (root / 'mkit.toml').write_text('# my app\nrequires = ">=0.9.0"\n\n[app]\nname = "Demo"\nkind = "android"\n'
                                    'package = "com.acme.app"\n', encoding='utf-8')
    preview = call(capsys, 'company', 'bind', 'acme', '--dry-run', root=root)['result']
    assert '+company = "acme"' in preview['diff'] and '+requires = ">=0.11.0"' in preview['diff']
    assert '-requires = ">=0.9.0"' in preview['diff'] and not preview['written']
    assert 'company' not in (root / 'mkit.toml').read_text()
    done = call(capsys, 'company', 'bind', 'acme', root=root)['result']
    assert done['written'] and done['check']['ok']
    data = tomllib.loads((root / 'mkit.toml').read_text(encoding='utf-8'))
    assert data['company'] == 'acme' and data['requires'] == '>=0.11.0' and data['app']['package'] == 'com.acme.app'
    again = call(capsys, 'company', 'bind', 'acme', root=root)['result']
    assert again['diff'] == '' and not again['written']
    assert call(capsys, 'features', root=root)['result']['company']['state'] == 'bound'


def test_company_bind_keeps_a_stricter_requires_and_refuses_a_move(isolated, tmp_path, capsys):
    make_company(isolated)
    make_company(isolated, name='beta', display='Beta')
    root = app(tmp_path, bound=None)
    text = (root / 'mkit.toml').read_text().replace('>=0.11.0', '>=99.0.0')
    (root / 'mkit.toml').write_text(text, encoding='utf-8')
    # 99.0.0 is above this engine, so the project cannot even load: bind has to say so
    assert call(capsys, 'company', 'bind', 'acme', root=root)['error']['code'] == 'ENGINE_TOO_OLD'
    (root / 'mkit.toml').write_text(text.replace('>=99.0.0', '>=0.11.0'), encoding='utf-8')
    assert call(capsys, 'company', 'bind', 'acme', root=root)['ok']
    moved = call(capsys, 'company', 'bind', 'beta', root=root)
    assert moved['error']['code'] == 'CONFLICT'
    forced = call(capsys, 'company', 'bind', 'beta', '--force', root=root)['result']
    assert '-company = "acme"' in forced['diff'] and '+company = "beta"' in forced['diff']
    assert call(capsys, 'company', 'bind', 'nobody', root=root)['error']['code'] == 'UNKNOWN_COMPANY'


def test_bind_reports_a_failing_check_but_still_binds(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path, bound=None, package='com.other.app')
    result = call(capsys, 'company', 'bind', 'acme', root=root)['result']
    assert result['written'] and not result['check']['ok']
    assert call(capsys, 'status', root=root)['error']['code'] == 'COMPANY_MISMATCH'


def test_check_exits_nonzero_on_a_failure(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path, package='com.other.app')
    code = cli.main(['--project', str(root), '--json', 'company', 'check'])
    assert code == 1
    assert json.loads(capsys.readouterr().out)['result']['ok'] is False


# ------------------------------------------------------------ setup

def test_use_questions_start_with_which_company(isolated, tmp_path, capsys):
    make_company(isolated)
    make_company(isolated, name='beta', display='Beta Studio')
    step = call(capsys, 'use', 'questions', root=app(tmp_path, bound=None))['result']['company']
    assert step['question'] == 'Which company?' and step['required'] and step['bound'] is None
    assert [o['id'] for o in step['options']] == ['acme', 'beta', 'new']
    assert step['options'][-1]['label'] == 'New company'
    assert not any(o['default'] or o['selected'] for o in step['options'])   # never a guess
    bound = call(capsys, 'use', 'questions', root=app(tmp_path, name='bound'))['result']['company']
    assert not bound['required'] and bound['bound'] == 'acme'
    # a level asks about features only
    assert 'company' not in call(capsys, 'use', 'questions', '--level', 'release', root=app(tmp_path))['result']


def test_use_apply_writes_the_company_with_the_selection(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path, bound=None)
    refused = call(capsys, 'use', 'apply', '--preset', 'minimal-v1', '--write', root=root)
    assert refused['error']['code'] == 'NO_COMPANY'
    preview = call(capsys, 'use', 'apply', '--preset', 'minimal-v1', '--company', 'acme', '--dry-run',
                   root=root)['result']
    assert '+company = "acme"' in preview['diff'] and '[use]' in preview['diff']
    assert call(capsys, 'use', 'apply', '--preset', 'minimal-v1', '--company', 'acme', '--write', root=root)['ok']
    data = tomllib.loads((root / 'mkit.toml').read_text(encoding='utf-8'))
    assert data['company'] == 'acme' and data['use']['preset'] == 'minimal-v1'
    assert call(capsys, 'use', 'apply', '--preset', 'minimal-v1', '--company', 'nobody', '--dry-run',
                root=root)['error']['code'] == 'UNKNOWN_COMPANY'
    make_company(isolated, name='beta')
    assert call(capsys, 'use', 'apply', '--preset', 'minimal-v1', '--company', 'beta', '--dry-run',
                root=root)['error']['code'] == 'CONFLICT'


def test_the_setup_guide_and_agent_files_ask_for_the_company_first():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    for path in (root / 'docs' / 'setup.md', root / 'AGENTS.md', root / 'skill' / 'SKILL.md'):
        if not path.is_file():      # the skill is not part of the public copy
            continue
        text = path.read_text(encoding='utf-8')
        assert 'Which company?' in text and 'never guess' in text.lower(), path
    text, _ = guides.render('setup', None)
    assert 'Which company?' in text


# ------------------------------------------------------------ migration

def machine(isolated, extra_config='', extra_env=''):
    (isolated / 'config.toml').write_text(
        '# my tools\n[studio]\nname = "Acme Apps"\nemail = "hello@acme.example"\nplay_developer_id = "1111"\n'
        '[about]\nparts = ["mark",\n  "name"]\n[support]\nsignoff = "The team"\n[guide]\nhouse_dir = "~/acme/house"\n'
        '[safety]\nno_prompt = ["bump"]\n' + extra_config, encoding='utf-8')
    (isolated / '.env').write_text(
        '# keys\n'
        f'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64={b64(key("acme-proj"))}\n'
        f'FIREBASE_SERVICE_ACCOUNT_JSON_BASE64={b64(key("acme-firebase"))}\n'
        'MKIT_PLAY_REPORTS_BUCKET=pubsite_prod_rev_1111\n'
        'MY_TOOL_SETTING=keep\n' + extra_env, encoding='utf-8')


def test_migrate_lists_field_names_and_changes_nothing_without_write(isolated, capsys):
    machine(isolated)
    before = ((isolated / 'config.toml').read_bytes(), (isolated / '.env').read_bytes())
    envelope = call(capsys, 'company', 'migrate', '--from-machine', 'acme', '--prefix', 'com.acme')
    result = envelope['result']
    assert result['dry_run'] and not result['written']
    assert {'studio.name', 'studio.email', 'about.parts', 'support.signoff', 'guide.house_dir'} <= set(
        result['moves']['config'])
    assert 'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64' in result['moves']['secrets']
    assert 'MY_TOOL_SETTING' in result['stays']['env'] and 'safety' in result['stays']['config']
    text = json.dumps(envelope)
    assert 'hello@acme.example' not in text and SECRET not in text
    assert before == ((isolated / 'config.toml').read_bytes(), (isolated / '.env').read_bytes())
    assert not (isolated / 'companies').exists() and not (isolated / 'backups').exists()


def test_migrate_write_moves_identity_and_secrets_and_backs_up(isolated, capsys):
    machine(isolated)
    old_config, old_env = (isolated / 'config.toml').read_bytes(), (isolated / '.env').read_bytes()
    result = call(capsys, 'company', 'migrate', '--from-machine', 'acme', '--prefix', 'com.acme',
                  '--trust-project', 'acme-proj', 'acme-firebase', '--write')['result']
    assert result['written']
    backup = isolated / 'backups'
    folders = list(backup.iterdir())
    assert len(folders) == 1 and folders[0].name.startswith('company-acme-')
    assert (folders[0] / 'config.toml').read_bytes() == old_config and (folders[0] / '.env').read_bytes() == old_env
    profile = tomllib.loads((isolated / 'companies' / 'acme.toml').read_text(encoding='utf-8'))
    assert profile['name'] == 'Acme Apps' and profile['studio']['email'] == 'hello@acme.example'
    assert profile['about']['parts'] == ['mark', 'name'] and profile['guide']['house_dir'] == str(guides.canonical_house('~/acme/house', isolated))
    assert profile['google']['projects'] == ['acme-proj', 'acme-firebase']
    assert profile['packages']['prefixes'] == ['com.acme']
    moved = (isolated / 'companies' / 'acme.env').read_text(encoding='utf-8')
    assert 'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64' in moved and 'pubsite_prod_rev_1111' in moved
    assert 'MY_TOOL_SETTING' not in moved
    machine_config = tomllib.loads((isolated / 'config.toml').read_text(encoding='utf-8'))
    assert machine_config == {'safety': {'no_prompt': ['bump']}}
    left = (isolated / '.env').read_text(encoding='utf-8')
    assert 'MY_TOOL_SETTING=keep' in left and 'PLAY_SERVICE_ACCOUNT' not in left and '# keys' in left
    # and the migrated company works end to end for an app that names it
    assert config.load(project=app(isolated.parent, name='migrated')).get('studio.email') == 'hello@acme.example'
    again = call(capsys, 'company', 'migrate', '--from-machine', 'acme', '--write')
    assert again['error']['code'] == 'COMPANY_EXISTS'


def test_migrate_needs_something_to_move_and_a_name(isolated, capsys):
    assert call(capsys, 'company', 'migrate', '--from-machine', 'acme')['error']['code'] == 'NOTHING_TO_MIGRATE'
    (isolated / 'config.toml').write_text('[about]\nask = "x"\n', encoding='utf-8')
    assert call(capsys, 'company', 'migrate', '--from-machine', 'acme')['error']['code'] == 'BAD_ARGS'
    assert call(capsys, 'company', 'migrate', '--from-machine', 'acme', '--name', 'Acme')['ok']
    assert call(capsys, 'company', 'migrate', '--from-machine', 'Bad Id')['error']['code'] == 'BAD_ARGS'
    assert call(capsys, 'company', 'migrate')['error']['code'] == 'BAD_ARGS'


def test_after_a_migration_an_unbound_app_is_refused(isolated, tmp_path, capsys):
    machine(isolated)
    root = app(tmp_path, bound=None)
    assert config.load(project=root).get('studio.name') == 'Acme Apps'       # legacy until migrated
    call(capsys, 'company', 'migrate', '--from-machine', 'acme', '--prefix', 'com.acme',
         '--trust-project', 'acme-proj', 'acme-firebase', '--write')
    assert call(capsys, 'stats', root=root)['error']['code'] == 'NO_COMPANY'
    assert call(capsys, 'company', 'bind', 'acme', root=root)['result']['check']['ok']


# ------------------------------------------------------------ legacy machines

def legacy_app(tmp_path):
    root = tmp_path / 'legacy'
    root.mkdir()
    (root / 'mkit.toml').write_text('requires = ">=0.1"\n[app]\nname = "Demo"\nkind = "android"\n'
                                    'package = "com.example.demo"\n[studio]\ntagline = "project"\n', encoding='utf-8')
    return root


def test_a_machine_with_no_profile_behaves_as_before(isolated, tmp_path, capsys, monkeypatch):
    (isolated / 'config.toml').write_text('[studio]\nname = "Legacy Studio"\ntagline = "machine"\n'
                                          '[guide]\nhouse_dir = "/legacy/house"\n', encoding='utf-8')
    (isolated / '.env').write_text(f'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64={b64(key("anything"))}\n', encoding='utf-8')
    root = legacy_app(tmp_path)
    p = config.load(project=root)
    assert p.company is None and p.company_state == 'legacy'
    assert p.get('studio.name') == 'Legacy Studio' and p.get('studio.tagline') == 'project'
    assert p.get('guide.house_dir') == '/legacy/house'
    assert p.resolve('studio.name') == ('Legacy Studio', 'machine config')
    monkeypatch.setenv('MKIT_GUIDE_HOUSE_DIR', '/anywhere')                 # no company: nothing to match
    assert p.get('guide.house_dir') == '/anywhere'
    secrets = Secrets(root)
    assert secrets.json('PLAY_SERVICE_ACCOUNT')['project_id'] == 'anything'
    assert secrets.source('PLAY_SERVICE_ACCOUNT') == str(isolated / '.env')


def test_legacy_reports_have_no_company(isolated, tmp_path, capsys, monkeypatch):
    root = legacy_app(tmp_path)
    ran = stub(monkeypatch, 'status')
    envelope = call(capsys, 'status', root=root)
    assert envelope['ok'] and ran and 'company' not in envelope
    assert 'company' not in call(capsys, 'features', root=root)['result']
    assert 'company' not in call(capsys, 'doctor', root=root)['result']
    assert 'company' not in call(capsys, 'use', 'questions', root=root)['result']
    assert call(capsys, 'company', 'list', root=root)['result']['companies'] == []
    assert cli.main(['--project', str(root), '--human', 'bump']) in (0, 1, 2, 3, 4)   # no header on legacy
    assert 'company:' not in capsys.readouterr().out


def test_legacy_guides_still_use_the_machine_studio(isolated, tmp_path):
    (isolated / 'config.toml').write_text('[studio]\nname = "Legacy Studio"\nemail = "hi@legacy.example"\n',
                                          encoding='utf-8')
    text, info = guides.render('about', config.load(project=legacy_app(tmp_path)))
    assert 'hi@legacy.example' in text and 'studio.name' not in info['unset']
    outside = guides.settings(None)
    assert outside('studio.email') == 'hi@legacy.example'


def test_legacy_apply_writes_no_company(isolated, tmp_path, capsys):
    root = legacy_app(tmp_path)
    assert call(capsys, 'use', 'apply', '--preset', 'minimal-v1', '--write', root=root)['ok']
    assert 'company' not in tomllib.loads((root / 'mkit.toml').read_text(encoding='utf-8'))


def test_init_points_at_the_company_step_only_when_profiles_exist(isolated, tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    plain = tmp_path / 'plain'
    plain.mkdir()
    result = call(capsys, 'init', str(plain), '--kind', 'android', '--package', 'com.acme.x')['result']
    assert 'company' not in result
    make_company(isolated)
    other = tmp_path / 'other'
    other.mkdir()
    result = call(capsys, 'init', str(other), '--kind', 'android', '--package', 'com.acme.x')['result']
    assert result['company']['needed'] and result['company']['companies'] == ['acme']
    assert 'company' not in tomllib.loads((other / 'mkit.toml').read_text(encoding='utf-8'))   # never a guess


def test_an_app_naming_a_company_with_no_profile_reads_no_company_secret(isolated, tmp_path, capsys):
    (isolated / '.env').write_text(f'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64={b64(key("somebody"))}\n', encoding='utf-8')
    make_company(isolated, name='beta')
    root = app(tmp_path, bound='nobody')
    assert call(capsys, 'doctor', root=root)['error']['code'] == 'UNKNOWN_COMPANY'
    p = config.load(project=root, lenient_company=True)
    assert p.company_state == 'unknown' and company.state_of(p) == 'unknown'
    with pytest.raises(UsageError) as e:
        p.get('studio.name')
    assert e.value.code == 'NO_COMPANY' and 'nobody' in e.value.message
    assert Secrets(root, locked=True).lookup('MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64') == (None, None)


def test_every_command_is_gated_unless_listed_as_open():
    cli.build_parser()
    for name in REGISTRY:
        if company.is_open(name):
            continue
        with pytest.raises(UsageError) as e:
            company.gate(type('P', (), {'company_state': 'unbound', 'company': None, 'data': {}})(), name)
        assert e.value.code == 'NO_COMPANY', name
    assert company.is_open('guide', type('A', (), {'name': 'setup'})())
    assert company.is_open('guide', type('A', (), {'name': 'branches'})())
    assert not company.is_open('guide', type('A', (), {'name': 'about'})())
    # nothing identity-bearing slipped into the open list
    for name in company.OPEN_COMMANDS:
        assert name in REGISTRY, name
    assert not {n for n in company.OPEN_COMMANDS if REGISTRY[n].risk == 'publish'}


def test_binding_works_when_requires_is_the_first_line_and_when_it_is_missing():
    for text in ('requires = ">=0.9.0"\n[app]\nkind = "android"\n', '[app]\nkind = "android"\n', ''):
        old = tomllib.loads(text)
        data = tomllib.loads(setup.bind_text(text, old, 'acme'))
        assert data['company'] == 'acme' and data['requires'] == '>=0.11.0' and data.get('app') == old.get('app')
    text = 'requires = ">=0.9.0"\n[app]\nkind = "android"\n'
    use = {'catalog': 1, 'preset': 'minimal-v1'}
    data = tomllib.loads(setup.render(text, tomllib.loads(text), use, 'acme'))
    assert data['company'] == 'acme' and data['use'] == use and data['requires'] == '>=' + setup.__version__


def test_setup_binding_helper_keeps_the_toml_otherwise_intact():
    text = 'requires = ">=0.9.0"  # floor\n\n[app]\nkind = "android"\n'
    updated = setup.bind_text(text, tomllib.loads(text), 'acme')
    assert updated.count('company = "acme"') == 1 and '# floor' in updated and 'kind = "android"' in updated
    assert tomllib.loads(updated)['requires'] == '>=0.11.0'
