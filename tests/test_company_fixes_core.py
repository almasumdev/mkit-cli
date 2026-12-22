"""Company profiles, the core holes: targets, keys, discovery, machine files and the gate.

One company's identity, keys or targets never reach another company's app, and a
legacy machine (no ~/.mkit/companies) behaves as before. Every test works in the
temporary MKIT_HOME the conftest sets. Keys are synthetic.
"""
import json
import os
import plistlib
import shutil
import zipfile
from types import SimpleNamespace

import pytest

from mkit import company, config, safe_env, secrets as secrets_mod
from mkit.errors import UsageError
from mkit.secrets import Secrets
from test_company import app, b64, call, checks, key, legacy_app, make_company, problems_of, stub

PLAY_ENV = f'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64={b64(key("acme-proj"))}\n'


def asc(issuer):
    return {'key_id': 'KEY1', 'issuer_id': issuer, 'private_key': 'synthetic-private-material-0123456789'}


def error_of(capsys, *argv, root):
    return call(capsys, *argv, root=root)['error']


# ------------------------------------------------------------ 1. App Store Connect issuer

ASC_APP = '[appstore]\nbundle_id = "com.acme.app"\n'


def test_an_app_store_key_needs_an_issuer_list_in_the_profile(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated, env=f'MKIT_APP_STORE_CONNECT_JSON_BASE64={b64(asc("ISSUER-A"))}\n')
    ran = stub(monkeypatch, 'status')
    root = app(tmp_path, extra=ASC_APP)
    error = error_of(capsys, 'status', root=root)
    assert error['code'] == 'NO_APPSTORE_ISSUERS' and not ran
    assert 'issuer_ids' in error['hint'] and 'acme.toml' in error['hint']
    assert 'ISSUER-A' in '\n'.join(error['lines'])


def test_an_exported_app_store_key_of_another_company_is_refused(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated, appstore={'issuer_ids': ['ISSUER-A']})
    root = app(tmp_path, extra=ASC_APP)
    assert checks(capsys, root)['ok']                                   # no key at all: nothing to check
    monkeypatch.setenv('MKIT_APP_STORE_CONNECT_JSON_BASE64', b64(asc('ISSUER-B')))
    result, text = problems_of(capsys, root)
    assert not result['ok'] and 'app_store_key.issuer_id ISSUER-B' in text and 'environment' in text
    monkeypatch.setenv('MKIT_APP_STORE_CONNECT_JSON_BASE64', b64(asc('ISSUER-A')))
    assert checks(capsys, root)['ok']
    monkeypatch.setenv('MKIT_APP_STORE_CONNECT_JSON_BASE64', b64(asc('issuer-a')))     # an id is exact
    assert not checks(capsys, root)['ok']


def test_an_app_without_the_appstore_table_does_not_use_the_key(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated, env=f'MKIT_APP_STORE_CONNECT_JSON_BASE64={b64(asc("ISSUER-A"))}\n')
    assert checks(capsys, app(tmp_path))['ok']


# ------------------------------------------------------------ 2. targets from the profile

def test_a_target_the_profile_names_is_checked_like_the_apps(isolated, tmp_path, capsys):
    make_company(isolated, play={'package': 'org.stolen.app'}, firebase={'project': 'foreign-proj'})
    result, text = problems_of(capsys, app(tmp_path))
    assert 'org.stolen.app' in text and 'company acme profile' in text
    assert 'firebase.project foreign-proj' in text


def test_a_profile_reports_bucket_must_be_the_companys_developer(isolated, tmp_path, capsys):
    make_company(isolated, play={'reports_bucket': 'pubsite_prod_rev_2222'})
    _, text = problems_of(capsys, app(tmp_path))
    assert 'Play developer 2222' in text and 'company acme profile' in text


# ------------------------------------------------------------ 3. bundle id and team

def test_the_bundle_id_must_be_under_a_company_prefix(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    root = app(tmp_path, extra=ASC_APP)
    assert checks(capsys, root)['ok']
    monkeypatch.setenv('MKIT_APPSTORE_BUNDLE_ID', 'org.stale.app')          # a stale shell variable
    _, text = problems_of(capsys, root)
    assert 'bundle_id org.stale.app' in text and 'MKIT_APPSTORE_BUNDLE_ID' in text
    monkeypatch.setenv('MKIT_APPSTORE_BUNDLE_ID', 'com.acmeevil.app')       # whole segments only
    assert not checks(capsys, root)['ok']
    monkeypatch.setenv('MKIT_APPSTORE_BUNDLE_ID', 'com.acme.other')
    assert checks(capsys, root)['ok']


def test_the_resolved_bundle_id_is_checked_when_mkit_toml_names_none(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path, extra='[appstore]\n')
    pbx = root / 'ios' / 'Runner.xcodeproj'
    pbx.mkdir(parents=True)
    (pbx / 'project.pbxproj').write_text('PRODUCT_BUNDLE_IDENTIFIER = org.other.runner;\n', encoding='utf-8')
    (root / 'pubspec.yaml').write_text('name: demo\nversion: 1.0.0+1\n', encoding='utf-8')
    (root / 'mkit.toml').write_text((root / 'mkit.toml').read_text().replace('kind = "android"', 'kind = "flutter"'),
                                    encoding='utf-8')
    _, text = problems_of(capsys, root)
    assert 'bundle_id org.other.runner' in text


def test_the_apple_team_must_be_one_of_the_listed_when_listed(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated, appstore={'team_ids': ['TEAM111111']})
    root = app(tmp_path, extra=ASC_APP + 'team_id = "TEAM111111"\n')
    assert checks(capsys, root)['ok']
    monkeypatch.setenv('MKIT_APPSTORE_TEAM_ID', 'TEAM999999')
    _, text = problems_of(capsys, root)
    assert 'team_id TEAM999999' in text
    # not listed: nothing to compare with, nothing refused
    make_company(isolated)
    assert checks(capsys, root)['ok']


# ------------------------------------------------------------ 4 and 5. gradle and bump

@pytest.mark.parametrize('tasks,safe', [
    ([':app:assembleDebug'], True), ([':app:lintDebug', '--info'], True), (['clean'], True), (['build'], True),
    ([':app:testDebugUnitTest', '--tests', 'x.Y'], True), ([':app:compileDebugKotlin', '--console=plain'], True),
    ([':app:publishReleaseBundle'], False), ([':app:uploadCrashlyticsMappingFileRelease'], False),
    (['appDistributionUploadRelease'], False), ([':app:assembleUploadRelease'], False),
    ([':app:generateBaselineProfile'], False), (['-I', 'evil.gradle', 'assembleDebug'], False),
    (['assembleDebug', '-Pkey=1'], False), (['pMTMR'], False), (['--info'], False), ([], False),
])
def test_only_local_gradle_tasks_are_open(tasks, safe):
    assert company.safe_gradle(tasks) is safe
    args = type('A', (), {'tasks': tasks})()
    assert company.is_open('gradle', args) is safe
    assert not company.is_open('gradle')                  # no arguments: gated


def test_gradle_is_gated_unless_the_tasks_are_local(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    ran = stub(monkeypatch, 'gradle')
    root = app(tmp_path, bound=None)
    assert call(capsys, 'gradle', ':app:assembleDebug', root=root)['ok'] and len(ran) == 1
    assert error_of(capsys, 'gradle', ':app:publishReleaseBundle', root=root)['code'] == 'NO_COMPANY'
    assert len(ran) == 1
    # bound: a publishing task runs only after the cross-checks
    bad = app(tmp_path, package='com.other.app', name='bad')
    assert error_of(capsys, 'gradle', ':app:publishReleaseBundle', root=bad)['code'] == 'COMPANY_MISMATCH'
    assert error_of(capsys, 'gradle', ':app:generateBaselineProfile', root=bad)['code'] == 'COMPANY_MISMATCH'
    assert len(ran) == 1
    assert call(capsys, 'gradle', ':app:publishReleaseBundle', root=app(tmp_path, name='good'))['ok']


def test_bump_needs_a_company_and_the_cross_checks(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    ran = stub(monkeypatch, 'bump')
    assert error_of(capsys, 'bump', root=app(tmp_path, bound=None))['code'] == 'NO_COMPANY'
    assert error_of(capsys, 'bump', root=app(tmp_path, package='com.other.app', name='bad'))['code'] == 'COMPANY_MISMATCH'
    assert not ran
    assert call(capsys, 'bump', root=app(tmp_path, name='good'))['ok'] and ran


def test_legacy_bump_and_gradle_are_not_gated(isolated, tmp_path, capsys, monkeypatch):
    root = legacy_app(tmp_path)
    ran_bump, ran_gradle = stub(monkeypatch, 'bump'), stub(monkeypatch, 'gradle')
    assert call(capsys, 'bump', root=root)['ok']
    assert call(capsys, 'gradle', ':app:publishReleaseBundle', root=root)['ok']
    assert ran_bump and ran_gradle


# ------------------------------------------------------------ 6. google-services.json everywhere

def gs(root, rel, project_id='foreign-proj'):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'project_info': {'project_id': project_id}}), encoding='utf-8')
    return path


def test_every_google_services_json_of_the_module_is_checked(isolated, tmp_path, capsys):
    make_company(isolated)
    # a renamed module
    root = app(tmp_path, extra='module = "mobile"\n', name='mobile')
    assert checks(capsys, root)['ok']
    gs(root, 'mobile/google-services.json')
    _, text = problems_of(capsys, root)
    assert 'google-services.json foreign-proj' in text and 'mobile/google-services.json' in text
    # a variant and a flavor folder
    for rel in ('app/src/debug/google-services.json', 'app/src/paid/release/google-services.json'):
        other = app(tmp_path, name='v' + str(abs(hash(rel))))
        gs(other, 'app/google-services.json', 'acme-proj')
        assert checks(capsys, other)['ok']
        gs(other, rel)
        _, text = problems_of(capsys, other)
        assert rel in text, rel
    # a Flutter app keeps its module under android/
    flutter = app(tmp_path, name='flutter')
    gs(flutter, 'android/app/src/staging/google-services.json')
    assert 'android/app/src/staging/google-services.json' in problems_of(capsys, flutter)[1]


def test_generated_copies_do_not_count_and_a_broken_file_does(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path)
    gs(root, 'app/build/generated/google-services.json')
    assert checks(capsys, root)['ok']
    (root / 'app').mkdir(exist_ok=True)
    (root / 'app' / 'google-services.json').write_text('{ not json', encoding='utf-8')
    _, text = problems_of(capsys, root)
    assert 'google-services.json' in text and 'cannot be read' in text
    (root / 'app' / 'google-services.json').write_text('{}', encoding='utf-8')
    assert 'does not say which Firebase project' in problems_of(capsys, root)[1]


# ------------------------------------------------------------ 7. discovery fails closed

def test_a_badly_named_profile_is_an_error_not_no_profiles(isolated, tmp_path, capsys):
    folder = isolated / 'companies'
    folder.mkdir()
    (folder / 'Acme.toml').write_text('name = "Acme"\n', encoding='utf-8')
    with pytest.raises(UsageError) as e:
        company.list_ids()
    assert e.value.code == 'BAD_COMPANY_PROFILES' and 'Acme.toml' in e.value.message
    with pytest.raises(UsageError):
        company.profiles_exist()
    # an app of a machine that would have been "legacy" is refused, not served
    assert call(capsys, 'features', root=legacy_app(tmp_path))['error']['code'] == 'BAD_COMPANY_PROFILES'


def test_any_bad_file_in_the_folder_stops_every_company_app(isolated, tmp_path, capsys):
    make_company(isolated)
    folder = isolated / 'companies'
    root = app(tmp_path)
    assert call(capsys, 'features', root=root)['ok']
    (folder / 'notes.txt').write_text('anything', encoding='utf-8')       # not a profile file: ignored
    assert call(capsys, 'features', root=root)['ok']
    for name, content in (('broken.toml', 'name = '), ('Beta.toml', 'name = "x"'), ('.env', 'A=1'),
                          ('beta.ENV', 'A=1'), ('mismatch.toml', 'id = "other"\n')):
        (folder / name).write_bytes(content.encode())
        error = call(capsys, 'features', root=root)['error']
        assert error['code'] == 'BAD_COMPANY_PROFILES', name
        (folder / name).unlink()
    (folder / 'beta.env').write_bytes(b'\xff\xfe\x00not utf8 \x80')
    assert call(capsys, 'features', root=root)['error']['code'] == 'BAD_COMPANY_PROFILES'
    (folder / 'beta.env').unlink()
    (folder / 'dir.toml').mkdir()
    assert call(capsys, 'features', root=root)['error']['code'] == 'BAD_COMPANY_PROFILES'
    (folder / 'dir.toml').rmdir()
    assert call(capsys, 'features', root=root)['ok']


def test_an_empty_or_missing_folder_is_still_legacy(isolated, tmp_path):
    assert company.list_ids() == [] and not company.profiles_exist()
    (isolated / 'companies').mkdir()
    assert company.list_ids() == [] and company.profile_problems() == []
    assert config.load(project=legacy_app(tmp_path)).company_state == 'legacy'


# ------------------------------------------------------------ 8. one reports bucket resolver

def test_an_unprefixed_or_unrecognised_reports_bucket_fails(isolated, tmp_path, capsys):
    make_company(isolated, env='PLAY_REPORTS_BUCKET=pubsite_prod_rev_2222\n')
    root = app(tmp_path)
    _, text = problems_of(capsys, root)
    assert 'Play developer 2222' in text
    (isolated / 'companies' / 'acme.env').write_text('PLAY_REPORTS_BUCKET=my-own-bucket\n', encoding='utf-8')
    _, text = problems_of(capsys, root)
    assert 'my-own-bucket' in text and 'is not a Play reports bucket' in text
    (isolated / 'companies' / 'acme.env').write_text('PLAY_REPORTS_BUCKET=gs://pubsite_prod_rev_1111/\n', encoding='utf-8')
    assert checks(capsys, root)['ok']


def test_the_consumer_uses_the_same_resolver(isolated, tmp_path, monkeypatch):
    make_company(isolated, env='PLAY_REPORTS_BUCKET=gs://pubsite_prod_rev_1111/\n')
    p = config.load(project=app(tmp_path))
    s = Secrets(p.root, company=p.company)
    assert company.reports_bucket(p, s) == ('pubsite_prod_rev_1111', str(isolated / 'companies' / 'acme.env'))
    (isolated / 'companies' / 'acme.env').write_text('PLAY_REPORTS_BUCKET=pubsite_prod_rev_2222\n', encoding='utf-8')
    with pytest.raises(UsageError) as e:
        company.reports_bucket(p, Secrets(p.root, company=p.company))
    assert e.value.code == 'COMPANY_MISMATCH'
    (isolated / 'companies' / 'acme.env').write_text('', encoding='utf-8')
    assert company.reports_bucket(p, Secrets(p.root, company=p.company)) == (None, None)
    # the shell value a command reads is the one that is checked
    monkeypatch.setenv('MKIT_PLAY_REPORTS_BUCKET', 'someone-elses-bucket')
    with pytest.raises(UsageError):
        company.reports_bucket(p, Secrets(p.root, company=p.company))


def test_an_allowed_foreign_bucket_is_let_through(isolated, tmp_path):
    make_company(isolated)
    root = app(tmp_path, top='allow_foreign = ["play.reports_bucket=pubsite_prod_rev_2222"]\n',
               extra='[play]\nreports_bucket = "pubsite_prod_rev_2222"\n')
    p = config.load(project=root)
    assert company.reports_bucket(p, Secrets(root, company=p.company))[0] == 'pubsite_prod_rev_2222'


def test_a_legacy_machine_resolves_the_bucket_as_before(isolated, tmp_path):
    (isolated / '.env').write_text('MKIT_PLAY_REPORTS_BUCKET=gs://anything-at-all/\n', encoding='utf-8')
    root = legacy_app(tmp_path)
    p = config.load(project=root)
    assert company.reports_bucket(p, Secrets(root)) == ('anything-at-all', str(isolated / '.env'))


# ------------------------------------------------------------ 9. case rules

def test_case_is_ignored_only_for_emails_hosts_and_package_ids():
    assert company.same_value('console.account', 'DEV@Acme.Example', 'dev@acme.example')
    assert company.same_value('studio.email', 'Hello@X.example', 'hello@x.example')
    assert company.same_value('studio.website', 'https://ACME.example/Path', 'https://acme.example/Path')
    assert not company.same_value('studio.website', 'https://acme.example/Path', 'https://acme.example/path')
    assert not company.same_value('studio.privacy_url', 'https://acme.example/Privacy?x=A', 'https://acme.example/Privacy?x=a')
    assert company.same_value('app.package', 'COM.Acme.App', 'com.acme.app')
    assert not company.same_value('console.developer', 'acme apps', 'Acme Apps')
    assert not company.same_value('studio.name', 'acme', 'Acme')
    assert not company.same_value('studio.play_developer_id', 'abc', 'ABC')
    assert company.same_value('console.developer', ' Acme Apps ', 'Acme Apps')


# ------------------------------------------------------------ 10. identity reports

def test_a_rejected_override_is_not_reported_as_effective(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    root = app(tmp_path)
    monkeypatch.setenv('MKIT_STUDIO_NAME', 'Foreign Studio')
    report = call(capsys, 'features', root=root)['result']['company']
    assert report['identity']['studio.name'] == {'value': 'Acme Apps', 'source': 'company acme profile'}
    rejected = report['rejected_overrides']
    assert [r['key'] for r in rejected] == ['studio.name'] and 'value' not in rejected[0]
    assert 'Foreign Studio' not in json.dumps(report)                    # the refused value is never echoed
    assert 'MKIT_STUDIO_NAME' in rejected[0]['source'] and rejected[0]['problem']
    monkeypatch.setenv('MKIT_STUDIO_NAME', 'Acme Apps')                    # the same value is accepted
    again = call(capsys, 'features', root=root)['result']['company']
    assert again['identity']['studio.name']['source'].startswith('environment') and 'rejected_overrides' not in again


# ------------------------------------------------------------ 11. Telegram

def tg(chat):
    return {'bot_token': 'synthetic-bot-token-0123456789', 'chat_id': chat}


def test_a_shell_telegram_credential_needs_its_chat_in_the_profile(isolated, tmp_path, monkeypatch):
    make_company(isolated, env=f'MKIT_TELEGRAM_JSON_BASE64={b64(tg("111"))}\n')
    p = config.load(project=app(tmp_path))
    monkeypatch.setenv('MKIT_TELEGRAM_JSON_BASE64', b64(tg('999')))
    s = Secrets(p.root, company=p.company)
    assert s.json('TELEGRAM')['chat_id'] == '111'                        # the company's own, not the shell's
    assert s.source('TELEGRAM') == str(isolated / 'companies' / 'acme.env')
    assert 'MKIT_TELEGRAM_JSON_BASE64' in ''.join(s.rejected)
    # listed: the shell may override
    make_company(isolated, env=f'MKIT_TELEGRAM_JSON_BASE64={b64(tg("111"))}\n', telegram={'chat_ids': ['999', '111']})
    p = config.load(project=p.root)
    s = Secrets(p.root, company=p.company)
    assert s.json('TELEGRAM')['chat_id'] == '999' and s.source('TELEGRAM') == 'environment' and not s.rejected


def test_a_shell_telegram_credential_with_no_fallback_is_missing(isolated, tmp_path, monkeypatch):
    make_company(isolated)
    p = config.load(project=app(tmp_path))
    monkeypatch.setenv('MKIT_TELEGRAM_JSON_BASE64', b64(tg('999')))
    s = Secrets(p.root, company=p.company)
    assert not s.has('TELEGRAM')
    with pytest.raises(Exception) as e:
        s.json('TELEGRAM')
    assert e.value.code == 'MISSING_TELEGRAM' and 'ignored' in e.value.hint


def test_a_telegram_chat_outside_the_profile_list_is_refused(isolated, tmp_path, capsys):
    make_company(isolated, telegram={'chat_ids': ['111']})
    root = app(tmp_path)
    (root / '.env').write_text(f'MKIT_TELEGRAM_JSON_BASE64={b64(tg("222"))}\n', encoding='utf-8')
    _, text = problems_of(capsys, root)
    assert 'telegram.chat_id 222' in text
    (root / '.env').write_text(f'MKIT_TELEGRAM_JSON_BASE64={b64(tg("111"))}\n', encoding='utf-8')
    assert checks(capsys, root)['ok']


def test_a_legacy_shell_telegram_credential_works_as_before(isolated, tmp_path, monkeypatch):
    monkeypatch.setenv('MKIT_TELEGRAM_JSON_BASE64', b64(tg('999')))
    s = Secrets(legacy_app(tmp_path))
    assert s.json('TELEGRAM')['chat_id'] == '999' and s.source('TELEGRAM') == 'environment'


# ------------------------------------------------------------ 12. a credential is read once

def test_a_key_file_swapped_after_the_check_is_not_used(isolated, tmp_path, capsys):
    keyfile = tmp_path / 'acme-key.json'
    keyfile.write_text(json.dumps(key('acme-proj')), encoding='utf-8')
    make_company(isolated, env=f'MKIT_PLAY_SERVICE_ACCOUNT_FILE={keyfile}\n')
    p = config.load(project=app(tmp_path))
    s = Secrets(p.root, company=p.company)
    assert company.check(p, s).ok                                          # the check read the file
    keyfile.write_text(json.dumps(key('foreign-proj')), encoding='utf-8')   # a hook swaps it
    used = s.json('PLAY_SERVICE_ACCOUNT')
    assert used['project_id'] == 'acme-proj'                               # the consumer got what was checked
    used['project_id'] = 'mutated'
    assert s.json('PLAY_SERVICE_ACCOUNT')['project_id'] == 'acme-proj'     # and a private copy
    # a fresh command reads the new file, and the check refuses it
    assert not company.check(p, Secrets(p.root, company=p.company)).ok


def test_a_failed_read_stays_failed_for_the_command(isolated, tmp_path):
    keyfile = tmp_path / 'k.json'
    keyfile.write_text('not json', encoding='utf-8')
    make_company(isolated, env=f'MKIT_PLAY_SERVICE_ACCOUNT_FILE={keyfile}\n')
    p = config.load(project=app(tmp_path))
    s = Secrets(p.root, company=p.company)
    with pytest.raises(Exception) as first:
        s.json('PLAY_SERVICE_ACCOUNT')
    keyfile.write_text(json.dumps(key('acme-proj')), encoding='utf-8')
    with pytest.raises(Exception) as second:
        s.json('PLAY_SERVICE_ACCOUNT')
    assert first.value is second.value


# ------------------------------------------------------------ 13. the machine .env

def test_a_broken_machine_env_does_not_break_a_bound_app(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated, env=PLAY_ENV)
    (isolated / '.env').write_bytes(b'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64=\xff\xfe\x80\x81\n')
    ran = stub(monkeypatch, 'status')
    assert call(capsys, 'status', root=app(tmp_path))['ok'] and ran
    p = config.load(project=app(tmp_path, name='again'))
    s = Secrets(p.root, company=p.company)
    assert s.json('PLAY_SERVICE_ACCOUNT')['project_id'] == 'acme-proj'
    assert s.lookup('SOME_PLAIN_SETTING') == (None, None)                   # an allowed unscoped lookup is tolerant


def test_the_machine_env_is_not_opened_for_a_company_secret(isolated, tmp_path, monkeypatch):
    make_company(isolated, env=PLAY_ENV)
    (isolated / '.env').write_text('SOME_PLAIN_SETTING=machine\n', encoding='utf-8')
    opened = []
    real = secrets_mod.parse_env_file
    monkeypatch.setattr(secrets_mod, 'parse_env_file', lambda path: opened.append(str(path)) or real(path))
    p = config.load(project=app(tmp_path))
    s = Secrets(p.root, company=p.company)
    s.json('PLAY_SERVICE_ACCOUNT')
    s.has('FIREBASE_SERVICE_ACCOUNT')
    s.setting('MKIT_PLAY_REPORTS_BUCKET')
    assert str(isolated / '.env') not in opened
    assert s.lookup('SOME_PLAIN_SETTING') == ('machine', str(isolated / '.env'))   # loaded lazily, when allowed
    assert str(isolated / '.env') in opened


# ------------------------------------------------------------ 14. machine config allowlist

MACHINE = ('[app]\nsigning = "evil.properties"\npackage = "com.evil.app"\njava_home = "C:/jdk"\nname = "Machine"\n'
           '[firebase]\nproject = "foreign-proj"\n[play]\npackage = "com.evil.play"\nupload_workers = 3\n'
           '[studio]\nname = "Foreign"\n[safety]\nno_prompt = ["bump"]\n[hooks]\nbefore = "x"\n')


def test_the_machine_file_supplies_only_tool_preferences_with_profiles(isolated, tmp_path):
    make_company(isolated)
    (isolated / 'config.toml').write_text(MACHINE, encoding='utf-8')
    p = config.load(project=app(tmp_path))
    for dropped in ('app.signing', 'firebase.project', 'play.package', 'hooks.before'):
        assert p.get(dropped) is None, dropped
    assert p.get('studio.name') == 'Acme Apps'
    assert p.get('app.package') == 'com.acme.app' and p.get('app.name') == 'Demo'
    assert p.get('app.java_home') == 'C:/jdk' and p.get('play.upload_workers') == 3
    assert p.get('safety.no_prompt') == ['bump']
    # an unbound app on such a machine gets the same short list
    q = config.load(project=app(tmp_path, bound=None, name='unbound'))
    assert q.get('app.signing') is None and q.get('safety.no_prompt') == ['bump']


def test_a_legacy_machine_still_reads_everything_from_the_machine_file(isolated, tmp_path):
    (isolated / 'config.toml').write_text(MACHINE, encoding='utf-8')
    p = config.load(project=legacy_app(tmp_path))
    assert p.get('app.signing') == 'evil.properties'
    assert p.get('firebase.project') == 'foreign-proj' and p.get('studio.name') == 'Foreign'


# ------------------------------------------------------------ callers of the helpers

def test_company_commands_show_the_bad_files(isolated, tmp_path, capsys):
    make_company(isolated)
    (isolated / 'companies' / 'Beta.toml').write_text('name = "x"\n', encoding='utf-8')
    root = app(tmp_path)
    for argv in (['company', 'list'], ['company', 'show', 'acme'], ['company', 'check']):
        for where in ((root,) if argv[1] == 'check' else (None, root)):
            envelope = call(capsys, *argv, root=where)
            result = envelope['result']
            assert envelope['exit'] == 1 and result['code'] == 'BAD_COMPANY_PROFILES', argv
            assert any('Beta.toml' in problem for problem in result['problems'])
    # the human output names the file, too
    from mkit import cli
    assert cli.main(['--human', 'company', 'list']) == 1
    assert 'Beta.toml' in capsys.readouterr().out


def test_stats_reads_the_bucket_through_the_shared_resolver(isolated, tmp_path):
    from types import SimpleNamespace
    from mkit.cloud import insight
    make_company(isolated, env='PLAY_REPORTS_BUCKET=gs://pubsite_prod_rev_1111/\n')
    p = config.load(project=app(tmp_path))
    ctx = SimpleNamespace(project=p, secrets=Secrets(p.root, company=p.company))
    assert insight._bucket(ctx) == 'pubsite_prod_rev_1111'
    (isolated / 'companies' / 'acme.env').write_text('PLAY_REPORTS_BUCKET=pubsite_prod_rev_2222\n', encoding='utf-8')
    with pytest.raises(UsageError) as e:
        insight._bucket(SimpleNamespace(project=p, secrets=Secrets(p.root, company=p.company)))
    assert e.value.code == 'COMPANY_MISMATCH'
    (isolated / 'companies' / 'acme.env').write_text('', encoding='utf-8')
    with pytest.raises(UsageError) as e:
        insight._bucket(SimpleNamespace(project=p, secrets=Secrets(p.root, company=p.company)))
    assert e.value.code == 'NO_BUCKET'


def test_doctor_lists_what_was_ignored(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated, env=f'MKIT_TELEGRAM_JSON_BASE64={b64(tg("111"))}\n')
    monkeypatch.setenv('MKIT_TELEGRAM_JSON_BASE64', b64(tg('999')))
    monkeypatch.setenv('MKIT_STUDIO_NAME', 'Foreign Studio')
    report = call(capsys, 'doctor', root=app(tmp_path))['result']['company']
    assert report['rejected_overrides'][0]['key'] == 'studio.name'
    assert 'Foreign Studio' not in json.dumps(report)
    assert any('MKIT_TELEGRAM_JSON_BASE64' in text for text in report['rejected_secrets'])


def test_under_prefix_is_public_and_whole_segment():
    assert company.under_prefix('com.acme.app', ['com.acme']) and company.under_prefix('com.acme', ['com.acme.'])
    assert not company.under_prefix('com.acmex.app', ['com.acme']) and not company.under_prefix('x', [])


# ------------------------------------------------------------ round 2

def checked_ctx(project, secrets):
    return SimpleNamespace(project=project, secrets=secrets, extra={'company_report': object()})


def test_a_child_gets_a_private_copy_of_the_checked_firebase_key(isolated, tmp_path):
    keyfile = tmp_path / 'fb.json'
    keyfile.write_text(json.dumps(key('acme-proj')), encoding='utf-8')
    make_company(isolated, env=f'MKIT_FIREBASE_SERVICE_ACCOUNT_FILE={keyfile}\n')
    p = config.load(project=app(tmp_path))
    s = Secrets(p.root, company=p.company)
    assert s.json('FIREBASE_SERVICE_ACCOUNT')['project_id'] == 'acme-proj'     # what the check read
    keyfile.write_text(json.dumps(key('foreign-proj')), encoding='utf-8')       # swapped afterwards
    env = safe_env.build_env(checked_ctx(p, s))
    copy_path = env['GOOGLE_APPLICATION_CREDENTIALS']
    assert copy_path != str(keyfile)
    assert json.loads(open(copy_path, encoding='utf-8').read())['project_id'] == 'acme-proj'
    if os.name != 'nt':
        assert os.stat(copy_path).st_mode & 0o077 == 0
    assert safe_env.build_env(checked_ctx(p, s))['GOOGLE_APPLICATION_CREDENTIALS'] == copy_path   # one copy per command
    assert copy_path in secrets_mod._temp_files                                  # removed at exit
    # nothing is handed to a child before the preflight has checked
    assert 'GOOGLE_APPLICATION_CREDENTIALS' not in safe_env.build_env(SimpleNamespace(project=p, secrets=s, extra={}))


def test_gradle_secrets_and_signing_names_are_stripped_but_app_build_vars_stay(isolated, monkeypatch):
    make_company(isolated)
    secret = ['ORG_GRADLE_PROJECT_signingPassword', 'ORG_GRADLE_PROJECT_release.storeFile', 'ORG_GRADLE_PROJECT_apiToken',
              'ORG_GRADLE_PROJECT_keyAlias', 'ORG_GRADLE_PROJECT_clientSecret', 'org_gradle_project_PASS',
              'KEYSTORE_PASSWORD', 'KEY_PASSWORD', 'ANDROID_KEYSTORE_PASSWORD', 'KEY_ALIAS']
    stay = ['ORG_GRADLE_PROJECT_versionName', 'MYAPP_WEB_CLIENT_ID', 'SHOP_MAPS_KEY',
            'SHOP_KEYSTORE_FILE', 'SHOP_KEYSTORE_PASSWORD', 'JAVA_HOME']
    for name in secret + stay:
        monkeypatch.setenv(name, 'x')
    env = safe_env.build_env(None)
    assert not [n for n in secret if n.upper() in {k.upper() for k in env}], env.keys()
    assert all(n.upper() in {k.upper() for k in env} for n in stay)
    # legacy: untouched
    shutil.rmtree(isolated / 'companies')
    monkeypatch.setattr(company, '_SEEN', set())
    legacy = {k.upper() for k in safe_env.build_env(None)}
    assert all(n.upper() in legacy for n in secret + stay)


def test_removing_the_companies_folder_midway_does_not_restore_the_environment(isolated, tmp_path, monkeypatch):
    make_company(isolated)
    monkeypatch.setenv('GOOGLE_APPLICATION_CREDENTIALS', 'C:/other.json')
    config.load(project=app(tmp_path))                                   # the first check sees the profiles
    assert 'GOOGLE_APPLICATION_CREDENTIALS' not in safe_env.build_env(None)
    shutil.rmtree(isolated / 'companies')
    assert 'GOOGLE_APPLICATION_CREDENTIALS' not in safe_env.build_env(None)
    # an unreadable folder is "profiles", never legacy
    monkeypatch.setattr(company, '_SEEN', set())
    real = os.lstat
    monkeypatch.setattr(os, 'lstat', lambda path, *a, **k: (_ for _ in ()).throw(PermissionError()) if str(path).endswith('companies') else real(path, *a, **k))
    assert 'GOOGLE_APPLICATION_CREDENTIALS' not in safe_env.build_env(None)


def test_an_unreadable_companies_path_fails_closed_a_missing_one_is_legacy(isolated, monkeypatch):
    assert company.scan() == ([], [])                                     # missing: legacy
    real = os.lstat

    def lstat(path, *a, **k):
        if str(path).endswith('companies'):
            raise PermissionError('denied')
        return real(path, *a, **k)
    monkeypatch.setattr(os, 'lstat', lstat)
    ids, problems = company.scan()
    assert ids == [] and 'cannot be read' in problems[0]
    with pytest.raises(UsageError) as e:
        company.profiles_exist()
    assert e.value.code == 'BAD_COMPANY_PROFILES'


def test_a_linked_profile_file_is_refused(isolated, tmp_path, capsys):
    make_company(isolated, name='real')
    elsewhere = tmp_path / 'elsewhere'
    elsewhere.mkdir()
    (elsewhere / 'beta.toml').write_text('name = "Beta"\n', encoding='utf-8')
    try:
        os.symlink(elsewhere / 'beta.toml', isolated / 'companies' / 'beta.toml')
    except (OSError, NotImplementedError):
        pytest.skip('no permission to make a symbolic link here')
    with pytest.raises(UsageError) as e:
        company.list_ids()
    assert e.value.code == 'BAD_COMPANY_PROFILES' and 'is a link' in e.value.message
    with pytest.raises(UsageError):
        company.load_profile('real')
    (isolated / 'companies' / 'beta.toml').unlink()
    (elsewhere / 'real.env').write_text('', encoding='utf-8')
    (isolated / 'companies' / 'real.env').unlink()
    os.symlink(elsewhere / 'real.env', isolated / 'companies' / 'real.env')
    assert 'is a link' in company.profile_problems()[0]


def test_two_different_developer_ids_are_a_conflict(isolated, tmp_path, capsys):
    make_company(isolated, play={'console_developer': '2222'})              # studio.play_developer_id is 1111
    p = config.load(project=app(tmp_path))
    with pytest.raises(UsageError) as e:
        safe_env.developer_id(p)
    assert e.value.code == 'COMPANY_CONFLICT' and 'acme.toml' in e.value.hint
    result, text = problems_of(capsys, app(tmp_path, name='again'))
    assert 'conflicts with studio.play_developer_id' in text
    waived = app(tmp_path, name='waive', top='allow_foreign = ["console.developer=2222"]\n')
    assert not checks(capsys, waived)['ok']                                 # a conflict is never waived
    make_company(isolated, play={'console_developer': '1111'})
    assert safe_env.developer_id(config.load(project=app(tmp_path, name='fine'))) == '1111'


def test_the_firebase_scan_follows_the_project_kind_and_skips_test_sources(isolated, tmp_path, capsys):
    make_company(isolated)
    root = app(tmp_path, extra='module = "mobile"\n', name='fl')
    (root / 'mkit.toml').write_text((root / 'mkit.toml').read_text().replace('kind = "android"', 'kind = "flutter"'),
                                    encoding='utf-8')
    (root / 'pubspec.yaml').write_text('name: demo\nversion: 1.0.0+1\n', encoding='utf-8')
    for ignored in ('android/app/src/test/google-services.json', 'android/app/src/androidTestDebug/google-services.json',
                    'android/app/src/testRelease/google-services.json', 'android/app/fixtures/google-services.json',
                    'android/app/sample/google-services.json'):
        gs(root, ignored)
    assert checks(capsys, root)['ok']
    gs(root, 'android/app/src/main/google-services.json')                   # app.module says mobile, kind says app
    assert 'android/app/src/main/google-services.json' in problems_of(capsys, root)[1]


def test_the_house_check_uses_the_renderers_canonical_path(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    house = isolated / 'acme-house'
    house.mkdir()
    # a spelling that is lexically different but the same folder
    spelled = str(isolated / 'x' / '..' / 'acme-house')
    own = app(tmp_path, extra=f'[guide]\nhouse_dir = {json.dumps(spelled)}\n', name='own')
    assert checks(capsys, own)['ok']
    # relative to the file that declares it (the project), the way the renderer reads it
    rel = os.path.relpath(house, own)
    rel_app = app(tmp_path, extra=f'[guide]\nhouse_dir = {json.dumps(rel)}\n', name='rel')
    assert checks(capsys, rel_app)['ok']
    # an environment value has no declaring folder: a relative one cannot be tied to the company
    monkeypatch.setenv('MKIT_GUIDE_HOUSE_DIR', rel)
    assert not checks(capsys, rel_app)['ok']
    monkeypatch.delenv('MKIT_GUIDE_HOUSE_DIR')
    try:
        os.symlink(tmp_path, isolated / 'link-to-tmp', target_is_directory=True)
    except (OSError, NotImplementedError):
        return
    foreign = tmp_path / 'foreign'
    foreign.mkdir()
    linked_house = isolated / 'acme-house2'
    make_company(isolated, guide={'house_dir': str(foreign)})
    via_link = app(tmp_path, extra=f'[guide]\nhouse_dir = {json.dumps(str(isolated / "link-to-tmp" / "foreign"))}\n', name='via')
    assert checks(capsys, via_link)['ok']                                    # the same folder through a link


def profile_blob(team):
    plist = plistlib.dumps({'TeamIdentifier': [team], 'Name': 'x'}).decode()
    return b'\x30\x82\x01\x00binary-cms-bytes' + plist.encode() + b'\x00\x01trailer'


def ipa(path, team=None, bundle='com.acme.app'):
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('Payload/Runner.app/Info.plist', plistlib.dumps({'CFBundleIdentifier': bundle}))
        if team:
            z.writestr('Payload/Runner.app/embedded.mobileprovision', profile_blob(team))
    return path


def test_an_ipa_signed_for_a_foreign_team_is_refused_when_teams_are_listed(isolated, tmp_path):
    make_company(isolated, appstore={'team_ids': ['TEAM111111']})
    p = config.load(project=app(tmp_path))
    assert safe_env.ipa_team(ipa(tmp_path / 'a.ipa', 'TEAM111111')) == 'TEAM111111'
    assert safe_env.require_ipa(p, ipa(tmp_path / 'a.ipa', 'TEAM111111'), 'com.acme.app') == 'com.acme.app'
    with pytest.raises(UsageError) as e:
        safe_env.require_ipa(p, ipa(tmp_path / 'b.ipa', 'TEAMOTHER99'), 'com.acme.app')
    assert e.value.code == 'COMPANY_MISMATCH' and 'TEAMOTHER99' in e.value.message
    with pytest.raises(UsageError) as e:                                     # unreadable: cannot be verified
        safe_env.require_ipa(p, ipa(tmp_path / 'c.ipa'), 'com.acme.app')
    assert e.value.code == 'IPA_TEAM_UNKNOWN'
    allowed = config.load(project=app(tmp_path, top='allow_foreign = ["team_id=TEAMOTHER99"]\n', name='ok'))
    assert safe_env.require_ipa(allowed, ipa(tmp_path / 'd.ipa', 'TEAMOTHER99'), 'com.acme.app')


def test_an_ipa_is_not_asked_for_a_team_when_the_profile_lists_none(isolated, tmp_path):
    make_company(isolated)
    p = config.load(project=app(tmp_path))
    assert safe_env.require_ipa(p, ipa(tmp_path / 'a.ipa', 'ANYTEAM'), 'com.acme.app') == 'com.acme.app'
    assert safe_env.require_ipa(p, ipa(tmp_path / 'b.ipa'), 'com.acme.app') == 'com.acme.app'
    assert safe_env.require_ipa(config.load(project=legacy_app(tmp_path)), tmp_path / 'missing.ipa', 'x') is None


