import base64
import json
import os
import plistlib
import subprocess
import zipfile

import pytest

from mkit import cli, config, idevice, kinds, platforms, proc
from mkit.cloud import appstore, play
from mkit.errors import Conflict, CredentialMissing, MkitError, NotFound, UsageError
from mkit.output import Output

from fakeasc import FakeASC, Response


# ------------------------------------------------------------------ key + projects

@pytest.fixture(scope='module')
def p8():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    private = ec.generate_private_key(ec.SECP256R1())
    pem = private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()).decode()
    return pem, private.public_key()


def _key(pem):
    return {'key_id': 'KEY123', 'issuer_id': 'issuer-uuid', 'private_key': pem}


def _encoded(data):
    return base64.b64encode(json.dumps(data).encode()).decode()


PBXPROJ = ('PRODUCT_BUNDLE_IDENTIFIER = com.example.demoApp.RunnerTests;\n'
           'DEVELOPMENT_TEAM = TEAM123;\nPRODUCT_BUNDLE_IDENTIFIER = com.example.demoApp;\n')


def _ios_files(root, encryption=True):
    (root / 'ios' / 'Runner.xcodeproj').mkdir(parents=True)
    (root / 'ios' / 'Runner.xcodeproj' / 'project.pbxproj').write_text(PBXPROJ)
    info = {'CFBundleShortVersionString': '$(FLUTTER_BUILD_NAME)', 'CFBundleVersion': '$(FLUTTER_BUILD_NUMBER)'}
    if encryption:
        info['ITSAppUsesNonExemptEncryption'] = False
    (root / 'ios' / 'Runner').mkdir()
    with open(root / 'ios' / 'Runner' / 'Info.plist', 'wb') as f:
        plistlib.dump(info, f)


def _git(cwd, *args):
    subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def ios_app(tmp_path, isolated, p8, monkeypatch, play_signer):
    """A Flutter app with [appstore] (and, by marker, [play]) in a git repo."""
    root = tmp_path / 'app'
    root.mkdir()
    (root / 'pubspec.yaml').write_text('name: demo\nversion: 1.0.0+1\n')
    (root / 'android').mkdir()
    (root / 'android' / 'key.properties').write_text('storeFile=x\n')
    (root / 'store' / 'whatsnew').mkdir(parents=True)
    (root / 'store' / 'whatsnew' / 'whatsnew-en-US').write_text('Faster scanning')
    _ios_files(root)
    (root / 'mkit.toml').write_text('[app]\nname = "Demo"\nkind = "flutter"\npackage = "com.example.demo"\n'
                                    'push_after_deploy = false\n'
                                    '[store]\nwhatsnew_dir = "store/whatsnew"\n'
                                    '[appstore]\nwait_minutes = 0\n')
    _git(root, 'init', '-q')
    for k, v in (('GIT_AUTHOR_NAME', 't'), ('GIT_AUTHOR_EMAIL', 't@t'),
                 ('GIT_COMMITTER_NAME', 't'), ('GIT_COMMITTER_EMAIL', 't@t')):
        monkeypatch.setenv(k, v)
    _git(root, 'add', '-A')
    _git(root, 'commit', '-q', '-m', 'init')
    play_key = _encoded({'client_email': 'a@b', 'private_key': 'k' * 20})
    (isolated / '.env').write_text(f'MKIT_APP_STORE_CONNECT_JSON_BASE64={_encoded(_key(p8[0]))}\n'
                                   f'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64={play_key}\n')
    return root


def _with_play(root):
    toml = root / 'mkit.toml'
    toml.write_text(toml.read_text() + '[play]\n')
    _git(root, 'commit', '-qam', 'play on')


@pytest.fixture
def asc(monkeypatch):
    fake = FakeASC(bundle='com.example.demoApp')
    import requests
    monkeypatch.setattr(requests, 'Session', lambda: fake)
    monkeypatch.setattr(appstore.time, 'sleep', lambda s: None)
    return fake


@pytest.fixture
def mac(monkeypatch, tmp_path):
    """A Mac with Xcode, as far as mkit can tell, and every tool "on PATH"."""
    from mkit import toolchain
    monkeypatch.setattr(platforms, 'can_build_ios', lambda: True)
    monkeypatch.setattr(toolchain, 'tool', lambda name: name)
    monkeypatch.setattr(toolchain, 'find_jdk', lambda project=None: 'JDK')
    monkeypatch.setattr(toolchain, 'java_major', lambda home: 17)
    monkeypatch.setattr(kinds.Flutter, 'bundle', lambda self, env: [])

    def build_ipa(self, env):
        self.ipa_dir.mkdir(parents=True, exist_ok=True)
        ipa = self.ipa_dir / 'Demo.ipa'
        ipa.write_bytes(b'ipa')
        return ipa
    monkeypatch.setattr(kinds.Flutter, 'build_ipa', build_ipa)


def _ctx(root, out=None):
    from mkit.cli import Context
    from mkit.secrets import Secrets
    project = config.load(project=root)
    return Context(out=out or Output('json'), project=project, secrets=Secrets(root))


def _run(capsys, *argv):
    code = cli.main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def _log(root):
    return subprocess.run(['git', 'log', '--format=%s'], cwd=root, capture_output=True, text=True).stdout.split('\n')


# ------------------------------------------------------------------ token

def test_token_is_an_es256_jwt_apple_accepts(p8):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    pem, public = p8
    jwt = appstore.token(_key(pem), now=1_000_000)
    head, claims, sig = jwt.split('.')
    pad = lambda s: base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))
    assert json.loads(pad(head)) == {'alg': 'ES256', 'kid': 'KEY123', 'typ': 'JWT'}
    assert json.loads(pad(claims)) == {'iss': 'issuer-uuid', 'iat': 1_000_000, 'exp': 1_001_200,
                                       'aud': 'appstoreconnect-v1'}
    raw = pad(sig)
    assert len(raw) == 64  # r||s, not DER: what JWS ES256 means
    der = encode_dss_signature(int.from_bytes(raw[:32], 'big'), int.from_bytes(raw[32:], 'big'))
    public.verify(der, f'{head}.{claims}'.encode(), ec.ECDSA(hashes.SHA256()))


def test_token_takes_a_key_stored_without_its_armour(p8):
    body = ''.join(p8[0].strip().splitlines()[1:-1])
    assert appstore.token(_key(body)).count('.') == 2


def test_a_key_missing_a_field_is_exit_3(p8):
    with pytest.raises(CredentialMissing) as e:
        appstore.token({'key_id': 'K', 'private_key': p8[0]})
    assert e.value.exit_code == 3 and 'issuer_id' in e.value.message
    with pytest.raises(CredentialMissing):
        appstore.token(_key('not a key'))


# ------------------------------------------------------------------ client

def test_app_is_found_by_the_xcode_bundle_id(ios_app, asc):
    client = appstore.Client(_ctx(ios_app))
    assert client.app()['id'] == 'app1'
    assert asc.headers[0]['Authorization'].startswith('Bearer ey')
    client.app()
    assert len(asc.calls) == 1  # looked up once per session


def test_an_app_missing_on_app_store_connect_says_how_to_make_it(ios_app, asc):
    asc.app['attributes']['bundleId'] = 'com.other'
    with pytest.raises(NotFound) as e:
        appstore.Client(_ctx(ios_app)).app()
    assert e.value.code == 'NO_APP' and 'com.example.demoApp' in e.value.message


def test_errors_are_translated_and_5xx_retried(ios_app, asc):
    client = appstore.Client(_ctx(ios_app))
    asc.fail[('GET', '/apps')] = [Response(503, {}), Response(500, {})]
    assert client.app()['id'] == 'app1'
    assert appstore.translate(401, {}, '', 'x').code == 'PERMISSION_DENIED'
    assert isinstance(appstore.translate(409, {'errors': [{'detail': 'a'}, {'detail': 'b'}]}, '', 'x'), Conflict)
    assert appstore.translate(409, {'errors': [{'detail': 'a'}, {'detail': 'b'}]}, '', 'x').lines == ['b']


def test_pages_follow_next_links(ios_app, asc):
    asc.page_size = 2
    for n in range(5):
        asc.add_build('1.0.0', n + 1)
    rows = appstore.builds(appstore.Client(_ctx(ios_app)), 10)
    assert [r['build'] for r in rows] == ['5', '4', '3', '2', '1']
    assert rows[0]['version'] == '1.0.0' and rows[0]['state'] == 'VALID'


def test_find_build_takes_the_newest_processed_one(ios_app, asc):
    asc.add_build('1.0.0', 1)
    asc.add_build('1.0.1', 2, expired=True)
    asc.add_build('1.0.2', 3, state='PROCESSING')
    client = appstore.Client(_ctx(ios_app))
    assert appstore.find_build(client)['build'] == '1'
    assert appstore.find_build(client, 3)['state'] == 'PROCESSING'
    with pytest.raises(NotFound):
        appstore.find_build(client, 9)


# ------------------------------------------------------------------ notes

def test_match_notes_by_code_alias_and_language():
    notes = [{'language': 'en-US', 'text': 'en'}, {'language': 'zh-CN', 'text': 'zh'},
             {'language': 'zh-TW', 'text': 'tw'}, {'language': 'de-DE', 'text': 'de'}]
    got = appstore.match_notes(notes, ['en-US', 'en-GB', 'zh-Hans', 'zh-Hant', 'de-DE', 'fr-FR', 'ja'])
    assert got == {'en-US': 'en', 'en-GB': 'en', 'zh-Hans': 'zh', 'zh-Hant': 'tw', 'de-DE': 'de'}


def test_build_notes_are_created_updated_and_left_alone(ios_app, asc):
    build = asc.add_build('1.0.0', 1)
    asc.beta_locales = ['en-US', 'de-DE']
    client = appstore.Client(_ctx(ios_app))
    assert appstore.set_build_notes(client, build['id'], {'en-US': 'a'}, dry_run=True) == ['en-US']
    assert build['id'] not in asc.build_notes
    assert appstore.set_build_notes(client, build['id'], {'en-US': 'a', 'de-DE': 'b'}) == ['en-US', 'de-DE']
    assert appstore.set_build_notes(client, build['id'], {'en-US': 'a', 'de-DE': 'c'}) == ['de-DE']
    assert appstore.build_notes(client, build['id']) == {'en-US': 'a', 'de-DE': 'c'}


# ------------------------------------------------------------------ submission

def test_plan_refuses_a_second_review_and_missing_compliance(ios_app, asc):
    client = appstore.Client(_ctx(ios_app))
    unanswered = asc.add_build('1.0.0', 1, encryption=None)
    with pytest.raises(MkitError) as e:
        appstore.plan_submission(client, appstore.find_build(client, 1))
    assert e.value.code == 'EXPORT_COMPLIANCE'
    unanswered['encryption'] = False
    asc.versions.append({'id': 'v0', 'version': '0.9.0', 'state': 'WAITING_FOR_REVIEW'})
    with pytest.raises(Conflict) as e:
        appstore.plan_submission(client, appstore.find_build(client, 1))
    assert e.value.code == 'ALREADY_IN_REVIEW'


def test_submit_first_release_makes_a_version_and_sends_it(ios_app, asc):
    client = appstore.Client(_ctx(ios_app))
    build = asc.add_build('1.0.0', 7)
    plan = appstore.plan_submission(client, appstore.find_build(client))
    assert plan['first_release'] and plan['reuse'] is None
    result = appstore.submit(client, plan, [{'language': 'en-US', 'text': 'New'}], 'AFTER_APPROVAL')
    version = asc.versions[0]
    assert version['version'] == '1.0.0' and version['build_id'] == build['id']
    assert version['state'] == 'WAITING_FOR_REVIEW' and result['whatsNew'] == []  # none on a first release
    assert asc.submissions[0]['submitted'] and asc.submissions[0]['items'] == [version['id']]


def test_submit_reuses_a_rejected_version_and_writes_whats_new(ios_app, asc):
    asc.versions += [{'id': 'live', 'version': '1.0.0', 'state': 'READY_FOR_DISTRIBUTION', 'created': '2026-01-01'},
                     {'id': 'rej', 'version': '1.0.1', 'state': 'REJECTED', 'created': '2026-02-01',
                      'locales': {'en-US': 'old', 'de-DE': ''}}]
    asc.add_build('1.0.2', 9)
    client = appstore.Client(_ctx(ios_app))
    plan = appstore.plan_submission(client, appstore.find_build(client))
    assert plan['reuse']['id'] == 'rej' and not plan['first_release'] and plan['live'] == '1.0.0'
    before = len(asc.writes())
    appstore.submit(client, plan, [{'language': 'en-US', 'text': 'Fixed'}], 'MANUAL', dry_run=True)
    assert len(asc.writes()) == before
    result = appstore.submit(client, plan, [{'language': 'en-US', 'text': 'Fixed'}], 'MANUAL')
    rejected = next(v for v in asc.versions if v['id'] == 'rej')
    assert rejected['version'] == '1.0.2' and rejected['releaseType'] == 'MANUAL'
    assert rejected['locales'] == {'en-US': 'Fixed', 'de-DE': ''} and result['whatsNew'] == ['en-US']
    assert len(asc.versions) == 2


# ------------------------------------------------------------------ reviews

REVIEW = {'id': '6c7a1d3e-1111-2222-3333-444455556666', 'rating': 4, 'title': 'Good', 'body': 'Works ',
          'nick': 'sam', 'date': '2026-10-01T10:00:00-07:00', 'territory': 'USA'}


def test_reviews_have_the_play_shape(ios_app, asc):
    asc.reviews = [dict(REVIEW), dict(REVIEW, id='r2', reply='Thanks')]
    rows = appstore.reviews(appstore.Client(_ctx(ios_app)))
    assert rows[0]['store'] == 'appstore' and rows[0]['text'] == 'Works' and rows[0]['stars'] == 4
    assert rows[0]['date'] == '1790874000' and not rows[0]['replied']
    assert rows[1]['replied'] and rows[1]['reply'] == 'Thanks'


def test_reply_routes_by_store_and_checks_length(ios_app, asc, capsys, monkeypatch):
    asc.reviews = [dict(REVIEW)]
    _with_play(ios_app)
    played = []
    from mkit.cloud import insight
    monkeypatch.setattr(insight, 'reply', lambda ctx, rid, text: played.append(rid))
    code, data = _run(capsys, '--project', str(ios_app), 'reviews', 'reply', REVIEW['id'], 'Thanks!',
                      '--yes', '--confirm', 'com.example.demo')
    assert code == 0 and data['result']['store'] == 'ios' and asc.reviews[0]['reply'] == 'Thanks!'
    code, data = _run(capsys, '--project', str(ios_app), 'reviews', 'reply', 'gp:AOqpTOabc', 'Hi',
                      '--yes', '--confirm', 'com.example.demo')
    assert data['result']['store'] == 'android' and played == ['gp:AOqpTOabc']
    with pytest.raises(UsageError):
        appstore.reply(appstore.Client(_ctx(ios_app)), 'x', 'a' * 6000)


def test_reviews_list_covers_both_stores(ios_app, asc, capsys, monkeypatch):
    asc.reviews = [dict(REVIEW)]
    _with_play(ios_app)
    from mkit.cloud import insight
    monkeypatch.setattr(insight, 'reviews', lambda ctx, limit, translate: [
        {'id': 'gp:1', 'author': 'a', 'stars': 5, 'text': 't', 'version': '1.0', 'date': '1', 'replied': True}])
    code, data = _run(capsys, '--project', str(ios_app), 'reviews', 'list')
    assert [r['store'] for r in data['result']['reviews']] == ['play', 'appstore']
    code, data = _run(capsys, '--project', str(ios_app), 'reviews', 'list', '--platform', 'ios', '--unanswered')
    assert [r['id'] for r in data['result']['reviews']] == [REVIEW['id']]


# ------------------------------------------------------------------ altool

def test_altool_hands_over_the_key_as_a_private_file_and_removes_it(ios_app, monkeypatch, tmp_path):
    seen = {}

    def fake_stream(argv, command, interesting=None, **kw):
        path = argv[argv.index('--p8-file-path') + 1]
        seen.update(argv=argv, mode=os.stat(path).st_mode & 0o777, text=open(path).read(), path=path)
        return ['{"success-message": "No errors uploading", "delivery-uuid": "d-1"}']
    from mkit import toolchain
    monkeypatch.setattr(toolchain, 'tool', lambda name: name)
    monkeypatch.setattr(proc, 'stream', fake_stream)
    ipa = tmp_path / 'a.ipa'
    ipa.write_bytes(b'x')
    result = appstore.altool(_ctx(ios_app), 'upload', ipa, 2)
    assert result['delivery'] == 'd-1'
    assert seen['argv'][:4] == ['xcrun', 'altool', '--upload-package', str(ipa)]
    assert seen['argv'][seen['argv'].index('--api-key') + 1] == 'KEY123'
    assert 'BEGIN PRIVATE KEY' in seen['text']
    if os.name != 'nt':     # Windows has no such mode; altool only runs on a Mac
        assert seen['mode'] == 0o600
    assert os.path.basename(seen['path']) == 'AuthKey_KEY123.p8' and not os.path.exists(seen['path'])


def test_altool_refusals_become_errors_an_agent_can_branch_on(ios_app, monkeypatch, tmp_path):
    from mkit import toolchain
    monkeypatch.setattr(toolchain, 'tool', lambda name: name)
    answer = {'product-errors': [{'message': 'Validation failed', 'userInfo': {
        'NSLocalizedFailureReason': 'The bundle version must be higher than the previously uploaded version.'}}]}

    def duplicate(*a, **k):
        raise proc.ToolFailed('altool upload', 1, json.dumps(answer).splitlines())
    monkeypatch.setattr(proc, 'stream', duplicate)
    with pytest.raises(Conflict) as e:
        appstore.altool(_ctx(ios_app), 'upload', tmp_path / 'a.ipa', 5)
    assert e.value.code == 'VERSION_CODE_USED'
    answer['product-errors'][0]['userInfo']['NSLocalizedFailureReason'] = 'Missing icon.'
    with pytest.raises(MkitError) as e:
        appstore.altool(_ctx(ios_app), 'validate', tmp_path / 'a.ipa', 5)
    assert e.value.code == 'UPLOAD_REFUSED' and 'Missing icon.' in e.value.message


def test_export_signs_with_the_key_and_names_the_real_cause(ios_app, monkeypatch):
    from mkit import toolchain
    monkeypatch.setattr(toolchain, 'tool', lambda name: name)
    kind = kinds.for_project(config.load(project=ios_app))
    kind.archive_path.mkdir(parents=True)
    seen = {}

    def exported(argv, command, interesting=None, **kw):
        seen['argv'] = argv
        kind.ipa_dir.mkdir(parents=True, exist_ok=True)
        (kind.ipa_dir / 'Runner.ipa').write_bytes(b'ipa')
        return []
    monkeypatch.setattr(proc, 'stream', exported)
    assert appstore.export_ipa(_ctx(ios_app), kind).name == 'Runner.ipa'
    argv = seen['argv']
    assert argv[:2] == ['xcodebuild', '-exportArchive'] and '-allowProvisioningUpdates' in argv
    assert argv[argv.index('-authenticationKeyID') + 1] == 'KEY123'

    def refused(*a, **k):
        raise proc.ToolFailed('xcodebuild -exportArchive', 70, [
            'error: exportArchive No signing certificate "iOS Distribution" found',
            'error: exportArchive No signing certificate "iOS Distribution" found',
            "error: exportArchive No Account for Team \"TEAM123\".", '** EXPORT FAILED **'])
    monkeypatch.setattr(proc, 'stream', refused)
    with pytest.raises(MkitError) as e:
        appstore.export_ipa(_ctx(ios_app), kind)
    assert e.value.code == 'SIGNING'
    assert e.value.message.endswith('No signing certificate "iOS Distribution" found')
    assert e.value.lines == ['No Account for Team "TEAM123".']  # each cause once
    assert 'TEAM123' in e.value.hint and 'Admin' in e.value.hint


def test_deploy_exports_with_the_key_when_flutter_could_not(ios_app, asc, mac, capsys, monkeypatch):
    monkeypatch.setattr(kinds.Flutter, 'build_ipa', lambda self, env: None)
    exported = []

    def export(ctx, kind):
        kind.ipa_dir.mkdir(parents=True, exist_ok=True)
        ipa = kind.ipa_dir / 'Runner.ipa'
        ipa.write_bytes(b'ipa')
        exported.append(ipa)
        return ipa
    monkeypatch.setattr(appstore, 'export_ipa', export)
    calls = []
    monkeypatch.setattr(appstore, 'altool', _uploader(asc, calls))
    code, data = _run(capsys, '--project', str(ios_app), 'deploy', '--dry-run')
    assert code == 0 and exported and calls == ['validate']


def test_ipa_version_is_read_from_inside_the_ipa(tmp_path):
    ipa = tmp_path / 'x.ipa'
    with zipfile.ZipFile(ipa, 'w') as z:
        z.writestr('Payload/Runner.app/Info.plist',
                   plistlib.dumps({'CFBundleShortVersionString': '2.1.4', 'CFBundleVersion': '103'},
                                  fmt=plistlib.FMT_BINARY))
    assert appstore.ipa_version(ipa) == ('2.1.4', '103')
    (tmp_path / 'bad.ipa').write_bytes(b'nope')
    with pytest.raises(MkitError):
        appstore.ipa_version(tmp_path / 'bad.ipa')


# ------------------------------------------------------------------ project

def test_kind_reads_bundle_team_and_compliance_from_xcode(ios_app):
    kind = kinds.for_project(config.load(project=ios_app))
    assert kind.ios_bundle_id() == 'com.example.demoApp' and kind.ios_team() == 'TEAM123'
    assert kind.declares_encryption()
    with open(kind.export_options(), 'rb') as f:
        assert plistlib.load(f) == {'method': 'app-store-connect', 'signingStyle': 'automatic',
                                    'uploadSymbols': True, 'destination': 'export', 'teamID': 'TEAM123'}


def test_appstore_on_a_native_android_app_is_refused(tmp_path):
    (tmp_path / 'mkit.toml').write_text('[app]\nkind = "android"\npackage = "com.x"\n[appstore]\n')
    with pytest.raises(UsageError) as e:
        kinds.for_project(config.load(project=tmp_path)).require_ios()
    assert e.value.code == 'NO_IOS'


def test_platforms_follow_the_tables():
    def project(text):
        return config.Project(root=None, data=__import__('tomllib').loads(text))
    both = project('[play]\n[appstore]\n')
    assert platforms.chosen(both) == ['android', 'ios']
    assert platforms.chosen(both, 'ios') == ['ios']
    assert platforms.chosen(project('[appstore]\n')) == ['ios']
    with pytest.raises(UsageError):
        platforms.chosen(project('[play]\n'), 'ios')
    with pytest.raises(UsageError):
        platforms.chosen(project('[play]\n'), 'both')
    with pytest.raises(UsageError):
        platforms.chosen(project('[store]\n'))


def test_doctor_reports_the_key_without_the_secret(ios_app, capsys, monkeypatch):
    monkeypatch.setattr(platforms, 'can_build_ios', lambda: False)
    (ios_app / 'ios' / 'Runner' / 'Info.plist').write_bytes(plistlib.dumps({}))
    code, data = _run(capsys, '--project', str(ios_app), 'doctor')
    feature = next(f for f in data['result']['features'] if f['feature'] == 'appstore')
    cred = feature['credentials'][0]
    assert feature['status'] == 'on' and cred['key_id'] == 'KEY123' and 'private_key' not in cred
    assert feature['bundle_id'] == 'com.example.demoApp'
    notes = ' '.join(data['result']['unavailable'])
    assert 'ITSAppUsesNonExemptEncryption' in notes and 'cannot build iOS' in notes
    assert 'BEGIN' not in json.dumps(data)


# ------------------------------------------------------------------ deploy

def _uploader(asc, calls):
    def fake(ctx, action, ipa, build=None):
        calls.append(action)
        if action == 'upload':
            asc.add_build('1.0.1', build, state='PROCESSING')
        return {'ipa': str(ipa), 'action': action, 'delivery': 'd-1'}
    return fake


def test_deploy_ios_only_bumps_uploads_and_sets_what_to_test(ios_app, asc, mac, capsys, monkeypatch):
    calls = []
    monkeypatch.setattr(appstore, 'altool', _uploader(asc, calls))
    code, data = _run(capsys, '--project', str(ios_app), 'deploy', '--yes', '--confirm', 'com.example.demo')
    assert code == 0, data
    r = data['result']
    assert r['platforms'] == ['ios'] and r['track'] == 'testflight' and 'uploads' not in r
    assert r['testflight'] == {'versionName': '1.0.1', 'build': '2', 'delivery': 'd-1', 'whatToTest': ['en-US']}
    assert calls == ['upload']
    assert _log(ios_app)[0] == 'chore: bump version to 1.0.1 (versionCode 2)'
    assert list(asc.build_notes.values())[0]['en-US']['whatsNew'] == 'Faster scanning'


def test_deploy_both_builds_everything_before_any_upload(ios_app, asc, mac, capsys, monkeypatch):
    _with_play(ios_app)
    order = []
    monkeypatch.setattr(kinds.Flutter, 'bundle', lambda self, env: order.append('bundle') or [])
    real_ipa = kinds.Flutter.build_ipa
    monkeypatch.setattr(kinds.Flutter, 'build_ipa', lambda self, env: order.append('ipa') or real_ipa(self, env))
    monkeypatch.setattr(play, 'upload_release', lambda ctx, kind, track, **kw: order.append('play') or
                        [{'module': 'phone', 'track': 'internal', 'versionCode': '2', 'status': 'completed'}])
    monkeypatch.setattr(appstore, 'altool', lambda *a, **k: order.append('testflight') or {'delivery': None})
    code, data = _run(capsys, '--project', str(ios_app), 'deploy', '--yes', '--confirm', 'com.example.demo')
    assert order == ['bundle', 'ipa', 'play', 'testflight']
    assert data['result']['platforms'] == ['android', 'ios']
    assert '--platform' not in json.dumps(data['warnings'])


def test_deploy_ipa_failure_ships_android_unless_strict(ios_app, asc, mac, capsys, monkeypatch):
    _with_play(ios_app)
    uploaded = []
    monkeypatch.setattr(play, 'upload_release', lambda ctx, kind, track, **kw: uploaded.append(track) or
                        [{'module': 'phone', 'track': 'internal', 'versionCode': '2', 'status': 'completed'}])

    def broken(self, env):
        raise MkitError('flutter build ipa failed', code='TOOL_FAILED')
    monkeypatch.setattr(kinds.Flutter, 'build_ipa', broken)
    code, data = _run(capsys, '--project', str(ios_app), 'deploy', '--platform', 'both',
                      '--yes', '--confirm', 'com.example.demo')
    assert code == 7 and uploaded == ['internal'] and data['skipped'][0]['step'] == 'iOS release'
    subprocess.run(['git', 'reset', '-q', '--hard', 'HEAD~1'], cwd=ios_app, check=True)
    # --strict: the failed iOS build undoes the bump and ships nothing.
    code, data = _run(capsys, '--project', str(ios_app), 'deploy', '--strict', '--yes', '--confirm', 'com.example.demo')
    assert code == 1 and uploaded == ['internal']
    assert _log(ios_app)[0] == 'play on'
    assert 'version: 1.0.0+1' in (ios_app / 'pubspec.yaml').read_text()



def test_deploy_ships_android_when_this_mac_cannot_sign_ios(ios_app, asc, mac, capsys, monkeypatch):
    _with_play(ios_app)
    uploaded = []
    monkeypatch.setattr(play, 'upload_release', lambda ctx, kind, track, **kw: uploaded.append(track) or
                        [{'module': 'phone', 'track': 'internal', 'versionCode': '2', 'status': 'completed'}])
    monkeypatch.setattr(kinds.Flutter, 'build_ipa', lambda self, env: None)

    def unsigned(ctx, kind):
        raise MkitError('the IPA could not be signed: No Account for Team', code='SIGNING', hint='Sign in.')
    monkeypatch.setattr(appstore, 'export_ipa', unsigned)
    code, data = _run(capsys, '--project', str(ios_app), 'deploy', '--yes', '--confirm', 'com.example.demo')
    assert uploaded == ['internal'] and data['result']['platforms'] == ['android']
    assert data['skipped'][0]['step'] == 'iOS release'
    assert 'mkit deploy none --platform ios' in data['skipped'][0]['reason']
    assert _log(ios_app)[0] == 'chore: bump version to 1.0.1 (versionCode 2)'
    # Only --strict makes it a failure.
    code, data = _run(capsys, '--project', str(ios_app), 'deploy', '--strict', '--same-notes',
                      '--yes', '--confirm', 'com.example.demo')
    assert code == 1 and data['error']['code'] == 'SIGNING' and uploaded == ['internal']

def test_testflight_failure_after_play_keeps_the_bump(ios_app, asc, mac, capsys, monkeypatch):
    _with_play(ios_app)
    monkeypatch.setattr(play, 'upload_release', lambda ctx, kind, track, **kw:
                        [{'module': 'phone', 'track': 'internal', 'versionCode': '2', 'status': 'completed'}])

    def refused(*a, **k):
        raise MkitError('App Store Connect refused the upload: Missing icon.', code='UPLOAD_REFUSED')
    monkeypatch.setattr(appstore, 'altool', refused)
    code, data = _run(capsys, '--project', str(ios_app), 'deploy', '--yes', '--confirm', 'com.example.demo')
    assert code == 7 and data['ok']
    assert data['result']['testflight']['error'].endswith('Missing icon.')
    assert any('mkit testflight upload' in w for w in data['warnings'])
    assert _log(ios_app)[0] == 'chore: bump version to 1.0.1 (versionCode 2)'


def test_deploy_off_a_mac_ships_android_and_skips_ios(ios_app, asc, mac, capsys, monkeypatch):
    _with_play(ios_app)
    monkeypatch.setattr(platforms, 'can_build_ios', lambda: False)
    monkeypatch.setattr(play, 'upload_release', lambda ctx, kind, track, **kw:
                        [{'module': 'phone', 'track': 'internal', 'versionCode': '2', 'status': 'completed'}])
    code, data = _run(capsys, '--project', str(ios_app), 'deploy', '--yes', '--confirm', 'com.example.demo')
    assert code == 7 and data['result']['platforms'] == ['android']
    assert data['skipped'][0]['step'] == 'iOS release'
    code, data = _run(capsys, '--project', str(ios_app), 'deploy', '--platform', 'ios',
                      '--yes', '--confirm', 'com.example.demo')
    assert code == 1 and data['error']['code'] == 'NO_XCODE'


def test_deploy_none_sends_the_version_already_in_the_file(ios_app, asc, mac, capsys, monkeypatch):
    monkeypatch.setattr(appstore, 'altool', _uploader(asc, []))
    code, data = _run(capsys, '--project', str(ios_app), 'deploy', 'none', '--platform', 'ios',
                      '--yes', '--confirm', 'com.example.demo')
    assert data['ok'] and data['result']['versionCode'] == 1
    assert _log(ios_app)[0] == 'init'


def test_deploy_dry_run_only_validates_the_ipa(ios_app, asc, mac, capsys, monkeypatch):
    calls = []
    monkeypatch.setattr(appstore, 'altool', _uploader(asc, calls))
    code, data = _run(capsys, '--project', str(ios_app), 'deploy', '--dry-run')
    assert code == 0 and calls == ['validate'] and data['result']['testflight']['validated']
    assert _log(ios_app)[0] == 'init' and 'version: 1.0.0+1' in (ios_app / 'pubspec.yaml').read_text()
    assert not asc.writes()


def test_track_is_a_play_setting(ios_app, asc, mac, capsys):
    code, data = _run(capsys, '--project', str(ios_app), 'deploy', '--track', 'prod',
                      '--yes', '--confirm', 'com.example.demo')
    assert code == 2


# ------------------------------------------------------------------ status, promote, testflight

def test_status_shows_both_stores(ios_app, asc, capsys, monkeypatch):
    _with_play(ios_app)
    asc.add_build('1.0.0', 1)
    monkeypatch.setattr(play, 'status', lambda ctx: [{'track': 'internal', 'status': 'completed',
                                                      'versionCodes': ['1'], 'name': '1.0.0',
                                                      'userFraction': None, 'notes': 1}])
    code, data = _run(capsys, '--project', str(ios_app), 'status')
    assert data['result']['tracks'][0]['track'] == 'internal'
    assert data['result']['appstore']['testflight'][0]['build'] == '1'


def test_status_shows_play_when_app_store_connect_fails(ios_app, asc, capsys, monkeypatch):
    _with_play(ios_app)
    monkeypatch.setattr(play, 'status', lambda ctx: [{'track': 'internal', 'status': 'completed',
                                                      'versionCodes': ['1'], 'name': '1.0.0',
                                                      'userFraction': None, 'notes': 1}])

    def refused(client):
        raise MkitError('App Store Connect refused (401)', code='AUTH', hint='Check the key.')
    monkeypatch.setattr(appstore, 'status', refused)
    code, data = _run(capsys, '--project', str(ios_app), 'status')
    assert data['ok'] and data['result']['tracks'][0]['track'] == 'internal'
    assert data['skipped'][0] == {'step': 'App Store', 'reason': 'App Store Connect refused (401). Check the key.'}


def test_promote_ios_submits_with_what_testers_were_told(ios_app, asc, capsys):
    asc.versions.append({'id': 'live', 'version': '0.9.0', 'state': 'READY_FOR_DISTRIBUTION', 'created': '2026-01-01'})
    build = asc.add_build('1.0.0', 4)
    asc.build_notes[build['id']] = {'en-US': {'id': 'n1', 'whatsNew': 'Tested text'}}
    code, data = _run(capsys, '--project', str(ios_app), 'promote', '--dry-run')
    assert code == 0 and not asc.writes() and data['result']['appstore']['dry_run']
    code, data = _run(capsys, '--project', str(ios_app), 'promote', '--yes', '--confirm', 'com.example.demo')
    assert code == 0, data
    made = next(v for v in asc.versions if v['version'] == '1.0.0')
    assert made['locales']['en-US'] == 'Tested text' and made['state'] == 'WAITING_FOR_REVIEW'
    assert data['result']['appstore']['releaseType'] == 'AFTER_APPROVAL'


def test_promote_to_a_play_track_leaves_ios_alone(ios_app, asc, capsys, monkeypatch):
    _with_play(ios_app)
    monkeypatch.setattr(play, 'promote', lambda ctx, kind, source, dest, rollout, dry_run, **kw:
                        [{'factor': 'phone', 'from': 'internal', 'to': 'alpha', 'versionCodes': ['3'],
                          'status': 'completed', 'name': '1.0.2'}])
    code, data = _run(capsys, '--project', str(ios_app), 'promote', 'closed', '--yes', '--confirm', 'com.example.demo')
    assert code == 0 and 'appstore' not in data['result'] and not asc.calls
    code, data = _run(capsys, '--project', str(ios_app), 'promote', 'closed', '--platform', 'ios',
                      '--yes', '--confirm', 'com.example.demo')
    assert code == 2


def test_promote_with_nothing_on_testflight_still_moves_play(ios_app, asc, capsys, monkeypatch):
    _with_play(ios_app)
    moved = []
    monkeypatch.setattr(play, 'promote', lambda ctx, kind, source, dest, rollout, dry_run, **kw: moved.append(dest) or
                        [{'factor': 'phone', 'from': 'internal', 'to': 'production', 'versionCodes': ['3'],
                          'status': 'completed', 'name': '1.0.2'}])
    code, data = _run(capsys, '--project', str(ios_app), 'promote', '--yes', '--confirm', 'com.example.demo')
    assert code == 7 and moved == ['prod'] and 'appstore' not in data['result']
    assert data['skipped'][0]['step'] == 'App Store review'
    code, data = _run(capsys, '--project', str(ios_app), 'promote', '--platform', 'both',
                      '--yes', '--confirm', 'com.example.demo')
    assert code == 7 and moved == ['prod', 'prod']
    code, data = _run(capsys, '--project', str(ios_app), 'promote', '--strict', '--yes', '--confirm', 'com.example.demo')
    assert data['error']['code'] == 'NOT_FOUND' and moved == ['prod', 'prod']
    # Only iOS asked for and nothing to submit: nothing can be done, so it fails.
    code, data = _run(capsys, '--project', str(ios_app), 'promote', '--platform', 'ios',
                      '--yes', '--confirm', 'com.example.demo')
    assert data['error']['code'] == 'NOT_FOUND'


def test_testflight_upload_sends_the_last_ipa(ios_app, asc, mac, capsys, monkeypatch):
    kind = kinds.for_project(config.load(project=ios_app))
    kind.ipa_dir.mkdir(parents=True)
    with zipfile.ZipFile(kind.ipa_dir / 'Demo.ipa', 'w') as z:
        z.writestr('Payload/Runner.app/Info.plist',
                   plistlib.dumps({'CFBundleShortVersionString': '1.0.0', 'CFBundleVersion': '1'}))
    calls = []
    monkeypatch.setattr(appstore, 'altool', _uploader(asc, calls))
    code, data = _run(capsys, '--project', str(ios_app), 'testflight', 'upload', '--dry-run')
    assert code == 0 and calls == ['validate']
    code, data = _run(capsys, '--project', str(ios_app), 'testflight', 'upload')
    assert code == 6  # a publish: needs a person
    code, data = _run(capsys, '--project', str(ios_app), 'testflight', 'upload', '--yes', '--confirm', 'com.example.demo')
    assert code == 0 and calls == ['validate', 'upload'] and data['result']['build'] == '1'


def test_testflight_notes_for_this_checkouts_build(ios_app, asc, capsys):
    asc.add_build('1.0.0', 1)
    code, data = _run(capsys, '--project', str(ios_app), 'testflight', 'notes', '--dry-run')
    assert data['result']['changed'] == ['en-US'] and not asc.writes()
    code, data = _run(capsys, '--project', str(ios_app), 'testflight', 'notes', '--yes', '--confirm', 'com.example.demo')
    assert code == 0 and list(asc.build_notes.values())[0]['en-US']['whatsNew'] == 'Faster scanning'


# ------------------------------------------------------------------ devices

def test_ios_devices_come_from_devicectl_and_simctl(monkeypatch):
    listing = {'result': {'devices': [
        {'identifier': 'core-1', 'deviceProperties': {'name': 'My iPhone'},
         'hardwareProperties': {'udid': '00008140-AAA', 'platform': 'iOS', 'reality': 'physical'},
         'connectionProperties': {'pairingState': 'paired', 'transportType': 'wired', 'tunnelState': 'disconnected'}},
        {'identifier': 'core-2', 'deviceProperties': {'name': 'Away'},
         'hardwareProperties': {'udid': '00008140-BBB', 'platform': 'iOS', 'reality': 'physical'},
         'connectionProperties': {'pairingState': 'paired', 'tunnelState': 'unavailable'}},
        {'identifier': 'core-3', 'hardwareProperties': {'platform': 'watchOS', 'reality': 'physical'},
         'connectionProperties': {}}]}}
    sims = {'devices': {'iOS-26': [{'udid': 'SIM-1', 'name': 'iPhone 17', 'state': 'Booted'}]}}

    def fake(*args, timeout=120, check=True):
        if args[0] == 'devicectl':
            with open(args[args.index('--json-output') + 1], 'w') as f:
                json.dump(listing, f)
            return ''
        return json.dumps(sims)
    monkeypatch.setattr(idevice, '_xcrun', fake)
    found = idevice.devices()
    assert [(d['id'], d['type'], d['state']) for d in found] == [
        ('00008140-AAA', 'iphone', 'device'), ('00008140-BBB', 'iphone', 'unavailable'),
        ('SIM-1', 'simulator', 'device')]
    assert idevice.pick('simulator')['id'] == 'SIM-1'
    assert idevice.pick('phone')['id'] == '00008140-AAA'
    with pytest.raises(UsageError):
        idevice.pick()  # two ready, and no terminal to ask at
