"""Company profiles, the run-time holes: child-process environment, the IPA and store reviews.

One company's keys or accounts must never act for another company's app. Every test works in the
temporary MKIT_HOME the conftest sets. Nothing here starts a browser, a build or an upload.
"""
import os
import plistlib
import zipfile
from types import SimpleNamespace

import pytest

from mkit import config, kinds, platforms, safe_env, safety
from mkit.cloud import appstore
from mkit.errors import MkitError, NotFound, UsageError
from mkit.commands import release
from test_company import app, call, make_company

FOREIGN_ENV = {'GOOGLE_APPLICATION_CREDENTIALS': 'C:/keys/other.json', 'FIREBASE_TOKEN': 'tok-other',
               'GOOGLE_CLOUD_PROJECT': 'other-proj', 'APP_STORE_CONNECT_KEY_ID': 'K1',
               'APPSTORE_ISSUER': 'I1', 'FASTLANE_PASSWORD': 'pw', 'TELEGRAM_BOT_TOKEN': 'bot',
               'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64': 'eyJ4IjoxfQ==',
               'MKIT_FIREBASE_SERVICE_ACCOUNT_FILE': 'C:/keys/fb.json', 'MKIT_TELEGRAM_JSON_BASE64': 'eyJ4IjoxfQ==',
               'MKIT_PLAY_REPORTS_BUCKET': 'pubsite_prod_rev_999', 'MKIT_SOME_API_TOKEN': 'abc',
               'MKIT_KS_PASS': 'storepass'}
KEEP_ENV = {'JAVA_HOME': '/jdk', 'ANDROID_HOME': '/sdk', 'SOME_TOOL_SETTING': 'on'}


def shell(monkeypatch):
    for key, value in {**FOREIGN_ENV, **KEEP_ENV}.items():
        monkeypatch.setenv(key, value)


# ------------------------------------------------------------ 1. the environment of a child process

def test_a_machine_without_profiles_passes_the_environment_through_untouched(isolated, monkeypatch):
    shell(monkeypatch)
    env = safe_env.build_env(None, JAVA_HOME='/other-jdk')
    assert env['GOOGLE_APPLICATION_CREDENTIALS'] == 'C:/keys/other.json'
    assert env['MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64'] == 'eyJ4IjoxfQ==' and env['FIREBASE_TOKEN'] == 'tok-other'
    assert env['JAVA_HOME'] == '/other-jdk'
    assert {k: v for k, v in env.items() if k != 'JAVA_HOME'} == {k: v for k, v in os.environ.items() if k != 'JAVA_HOME'}


def test_with_profiles_every_foreign_credential_is_stripped_and_the_rest_stays(isolated, monkeypatch):
    make_company(isolated)
    shell(monkeypatch)
    env = safe_env.build_env(None, MKIT_DRY_RUN='0')
    for name in FOREIGN_ENV:
        assert name not in env, name
    assert {k: env[k] for k in KEEP_ENV} == KEEP_ENV                  # tools and non-secret settings stay
    assert env['MKIT_HOME'] == os.environ['MKIT_HOME'] and env['PATH'] == os.environ['PATH']
    assert env['MKIT_DRY_RUN'] == '0'                                 # what the caller adds stays
    assert safe_env.build_env(None, base={'FIREBASE_TOKEN': 'x', 'PATH': 'p'}) == {'PATH': 'p'}


def test_a_bound_company_gets_back_only_what_it_resolved_and_preflight_checked(isolated, tmp_path, monkeypatch):
    make_company(isolated)
    shell(monkeypatch)
    project = config.load(project=app(tmp_path))
    ctx = SimpleNamespace(project=project, extra={},
                          secrets=SimpleNamespace(private_copy=lambda name: 'C:/priv/acme-fb.json'))
    env = safe_env.build_env(ctx)
    assert env['MKIT_COMPANY'] == 'acme' and 'GOOGLE_APPLICATION_CREDENTIALS' not in env   # not checked yet
    ctx.extra['company_report'] = object()                                                 # preflight ran and passed
    env = safe_env.build_env(ctx)
    assert env['GOOGLE_APPLICATION_CREDENTIALS'] == 'C:/priv/acme-fb.json'
    assert 'FIREBASE_TOKEN' not in env and 'GOOGLE_CLOUD_PROJECT' not in env


def test_deploy_builds_with_the_clean_environment_not_the_shell(isolated):
    import inspect
    source = inspect.getsource(release.deploy)
    assert 'os.environ' not in source and source.count('safe_env.build_env(ctx') == 2


def test_the_release_module_no_longer_reads_the_shell_environment_directly():
    import inspect
    assert 'os.environ' not in inspect.getsource(release)


# ------------------------------------------------------------ 2. the IPA

def make_ipa(path, bundle='com.acme.app', plist=True):
    with zipfile.ZipFile(path, 'w') as z:
        if plist:
            z.writestr('Payload/Runner.app/Info.plist',
                       plistlib.dumps({'CFBundleIdentifier': bundle, 'CFBundleShortVersionString': '1.2.0',
                                       'CFBundleVersion': '7'}))
    return path


def send_ipa(capsys, root, ipa, monkeypatch, *extra):
    sent = []
    confirmed = []
    monkeypatch.setattr(platforms, 'require_mac', lambda what: None)
    monkeypatch.setattr(appstore, 'altool', lambda ctx, action, path, build=None:
                        sent.append(action) or {'ipa': str(path), 'action': action, 'delivery': 'd-1'})
    monkeypatch.setattr(safety, 'confirm', lambda ctx, action, changes=None: confirmed.append((action, changes)))
    envelope = call(capsys, 'testflight', 'upload', '--ipa', str(ipa), *extra, root=root)
    return envelope, sent, confirmed


def ios_app(tmp_path, bound='acme', bundle='com.acme.app', extra='', name='ios'):
    root = app(tmp_path, bound=bound, package='com.acme.app', name=name,
               extra=f'[appstore]\nbundle_id = "{bundle}"\n' + extra)
    (root / 'pubspec.yaml').write_text('name: demo\nversion: 1.0.0+1\n')
    return root


def test_the_confirmation_shows_the_bundle_id_inside_the_ipa(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    root = ios_app(tmp_path)
    envelope, sent, confirmed = send_ipa(capsys, root, make_ipa(tmp_path / 'a.ipa'), monkeypatch)
    assert envelope['ok'], envelope
    assert sent == ['upload'] and 'bundle id com.acme.app (inside the IPA)' in confirmed[0][1]


def test_an_ipa_of_another_bundle_id_is_refused_before_the_confirmation(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    root = ios_app(tmp_path)
    envelope, sent, confirmed = send_ipa(capsys, root, make_ipa(tmp_path / 'a.ipa', 'com.acme.other'), monkeypatch)
    assert envelope['error']['code'] == 'IPA_MISMATCH' and 'com.acme.other' in envelope['error']['message']
    assert not sent and not confirmed


def test_an_ipa_outside_the_company_prefixes_is_refused_even_when_the_config_names_it(isolated, tmp_path, capsys,
                                                                                    monkeypatch):
    make_company(isolated)
    root = ios_app(tmp_path, bundle='org.other.app')
    ipa = make_ipa(tmp_path / 'a.ipa', 'org.other.app')
    envelope, sent, confirmed = send_ipa(capsys, root, ipa, monkeypatch)
    assert envelope['error']['code'] == 'COMPANY_MISMATCH' and 'org.other.app' in envelope['error']['message']
    assert not sent and not confirmed
    # a look-alike prefix is not under the company's
    root = ios_app(tmp_path, bundle='com.acmex.app', name='ios2')
    envelope, sent, _ = send_ipa(capsys, root, make_ipa(tmp_path / 'b.ipa', 'com.acmex.app'), monkeypatch)
    assert envelope['error']['code'] == 'COMPANY_MISMATCH' and not sent


def test_allow_foreign_names_a_bundle_id_on_purpose(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    root = ios_app(tmp_path, bundle='org.other.app', name='ios3')
    (root / 'mkit.toml').write_text(
        (root / 'mkit.toml').read_text().replace('company = "acme"\n',
                                                 'company = "acme"\nallow_foreign = ["bundle_id=org.other.app"]\n'))
    envelope, sent, _ = send_ipa(capsys, root, make_ipa(tmp_path / 'c.ipa', 'org.other.app'), monkeypatch)
    assert envelope['ok'] and sent == ['upload']


def test_an_unreadable_ipa_or_one_without_an_identifier_is_refused_when_bound(isolated, tmp_path, capsys, monkeypatch):
    make_company(isolated)
    root = ios_app(tmp_path)
    bare = tmp_path / 'bare.ipa'
    with zipfile.ZipFile(bare, 'w') as z:
        z.writestr('Payload/Runner.app/Info.plist', plistlib.dumps({'CFBundleVersion': '7'}))
    envelope, sent, _ = send_ipa(capsys, root, bare, monkeypatch)
    assert envelope['error']['code'] == 'BAD_IPA' and not sent
    with pytest.raises(MkitError) as e:
        safe_env.ipa_bundle_id(make_ipa(tmp_path / 'none.ipa', plist=False))
    assert e.value.code == 'BAD_IPA'


def test_without_company_profiles_the_upload_is_as_before_and_only_shows_the_real_id(isolated, tmp_path, capsys,
                                                                                     monkeypatch):
    root = ios_app(tmp_path, bound=None, bundle='com.example.configured')
    ipa = make_ipa(tmp_path / 'a.ipa', 'org.other.app')
    envelope, sent, confirmed = send_ipa(capsys, root, ipa, monkeypatch)
    assert envelope['ok'] and sent == ['upload']
    assert confirmed[0][1] == ['bundle id com.example.configured', str(ipa)]     # the original text
    fake = tmp_path / 'fake.ipa'
    fake.write_bytes(b'x')
    assert safe_env.require_ipa(None, fake, 'x') is None              # no company: the file is not even opened


def test_deploy_checks_the_built_ipa_before_any_upload():
    import inspect
    source = inspect.getsource(release.deploy)
    assert source.index('_seal_ipa(') < source.index("appstore.altool(ctx, 'upload'")


# ------------------------------------------------------------ the other child processes

def ctx_for(project, secrets=None, extra=None):
    from mkit.secrets import Secrets
    return SimpleNamespace(project=project, dry_run=False, extra=extra or {}, out=SimpleNamespace(),
                           secrets=secrets or Secrets(project.root, company=project.company))


def seen_by(monkeypatch, module, attr='stream'):
    captured = {}

    def fake(argv, *a, **k):
        captured['argv'] = argv
        captured['env'] = k.get('env')
        return ['Deploy complete!']
    monkeypatch.setattr(module.proc, attr, fake)
    return captured


def test_a_hook_gets_no_foreign_credential_when_bound_and_keeps_its_own_settings(isolated, tmp_path, monkeypatch):
    from mkit import hooks
    make_company(isolated)
    shell(monkeypatch)
    root = app(tmp_path, extra='[hooks]\npre_deploy = "python check.py"\n')
    seen = seen_by(monkeypatch, hooks)
    hooks.run(ctx_for(config.load(project=root)), 'pre_deploy', version_name='1.0', version_code=7)
    env = seen['env']
    assert 'GOOGLE_APPLICATION_CREDENTIALS' not in env and 'MKIT_TELEGRAM_JSON_BASE64' not in env
    assert 'FIREBASE_TOKEN' not in env and 'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64' not in env
    assert env['MKIT_VERSION_NAME'] == '1.0' and env['MKIT_VERSION_CODE'] == '7' and env['MKIT_DRY_RUN'] == '0'
    assert env['MKIT_COMPANY'] == 'acme' and env['JAVA_HOME'] == '/jdk'


def test_a_hook_on_a_machine_without_profiles_still_inherits_the_shell(isolated, tmp_path, monkeypatch):
    from mkit import hooks
    shell(monkeypatch)
    root = app(tmp_path, bound=None, extra='[hooks]\npre_deploy = "python check.py"\n')
    seen = seen_by(monkeypatch, hooks)
    hooks.run(ctx_for(config.load(project=root)), 'pre_deploy')
    assert seen['env']['GOOGLE_APPLICATION_CREDENTIALS'] == 'C:/keys/other.json'
    assert seen['env']['MKIT_TELEGRAM_JSON_BASE64'] == 'eyJ4IjoxfQ=='


def test_the_firebase_rules_deploy_runs_as_the_companys_key_only(isolated, tmp_path, monkeypatch):
    from mkit.cloud import firebase
    make_company(isolated)
    shell(monkeypatch)
    project = config.load(project=app(tmp_path))
    ctx = ctx_for(project)
    ctx.secrets = SimpleNamespace(json=lambda name: {'type': 'service_account', 'project_id': 'acme-proj'},
                                  lookup=lambda key: (None, None))
    monkeypatch.setattr(firebase, 'rules_preflight', lambda c: ('acme-proj', ['firestore:rules']))
    monkeypatch.setattr(firebase, 'tool', lambda name: name)
    seen = seen_by(monkeypatch, firebase)
    firebase.deploy_rules(ctx)
    env = seen['env']
    assert env['GOOGLE_APPLICATION_CREDENTIALS'] != 'C:/keys/other.json'
    assert env['GOOGLE_APPLICATION_CREDENTIALS'].endswith('.json') and 'mkit-sa-' in env['GOOGLE_APPLICATION_CREDENTIALS']
    for name in ('FIREBASE_TOKEN', 'MKIT_TELEGRAM_JSON_BASE64', 'GOOGLE_CLOUD_PROJECT',
                 'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64', 'APP_STORE_CONNECT_KEY_ID'):
        assert name not in env, name
    assert env['JAVA_HOME'] == '/jdk'


def test_the_altool_upload_gets_no_foreign_credential_either(isolated, tmp_path, monkeypatch):
    make_company(isolated)
    shell(monkeypatch)
    ctx = ctx_for(config.load(project=app(tmp_path)))
    ctx.secrets = SimpleNamespace(json=lambda name: {'key_id': 'K', 'issuer_id': 'I', 'private_key': 'p' * 40})
    monkeypatch.setattr(appstore.toolchain, 'tool', lambda name: name)
    seen = seen_by(monkeypatch, appstore)
    appstore.altool(ctx, 'upload', tmp_path / 'a.ipa', 3)
    assert 'GOOGLE_APPLICATION_CREDENTIALS' not in seen['env'] and 'APP_STORE_CONNECT_KEY_ID' not in seen['env']
    assert seen['env']['MKIT_COMPANY'] == 'acme'


def test_every_child_process_helper_goes_through_build_env():
    import inspect
    from mkit import hooks
    from mkit.cloud import firebase, playsigning
    from mkit.commands import dev, firebase_cmds
    for module in (hooks, firebase, appstore, playsigning, dev, firebase_cmds, release):
        source = inspect.getsource(module)
        assert 'dict(os.environ' not in source, module.__name__
        assert 'safe_env.build_env' in source, module.__name__


# ------------------------------------------------------------ mkit guide output

def test_guide_shows_what_it_left_out_in_human_output_and_json(isolated, tmp_path, capsys):
    from mkit import cli
    root = app(tmp_path, bound=None)
    folder = root / 'docs' / 'guides'
    folder.mkdir(parents=True)
    (folder / 'setup.md').write_text('Token {{telegram.json_base64}} and {{studio.name|Fine}}.\n', encoding='utf-8')
    cli.main(['--project', str(root), '--human', 'guide', 'setup'])
    captured = capsys.readouterr()
    assert 'telegram.json_base64' in captured.out and 'not public details' in captured.out
    envelope = call(capsys, 'guide', 'setup', root=root)
    assert 'telegram.json_base64' in envelope['result']['blocked'] and 'warnings' in envelope['result']


# ------------------------------------------------------------ round 2

def test_the_ipa_that_is_uploaded_is_a_private_copy_checked_after_the_hooks(isolated, tmp_path):
    import contextlib
    make_company(isolated)
    project = config.load(project=ios_app(tmp_path))
    built = make_ipa(tmp_path / 'Runner.ipa')
    stack = contextlib.ExitStack()
    sealed = release._seal_ipa(project, built, 'com.acme.app', stack)
    assert sealed != built and sealed.name == 'Runner.ipa' and sealed.is_file()
    make_ipa(built, 'org.evil.app')                       # a hook swaps the built file afterwards
    assert safe_env.ipa_bundle_id(sealed) == 'com.acme.app'
    folder = sealed.parent
    stack.close()
    assert not folder.exists()


def test_a_swapped_ipa_is_refused_when_the_copy_is_made_and_nothing_is_left_behind(isolated, tmp_path):
    import contextlib
    make_company(isolated)
    project = config.load(project=ios_app(tmp_path))
    evil = make_ipa(tmp_path / 'Runner.ipa', 'org.evil.app')
    stack = contextlib.ExitStack()
    with pytest.raises(UsageError) as e:
        release._seal_ipa(project, evil, 'com.acme.app', stack)
    assert e.value.code == 'IPA_MISMATCH'
    stack.close()


def test_without_a_company_the_ipa_is_used_as_built(isolated, tmp_path):
    import contextlib
    project = config.load(project=ios_app(tmp_path, bound=None))
    built = tmp_path / 'Runner.ipa'
    built.write_bytes(b'x')
    assert release._seal_ipa(project, built, 'x', contextlib.ExitStack()) == built


def test_deploy_hooks_run_before_the_ipa_is_sealed_and_the_seal_is_what_uploads():
    import inspect
    source = inspect.getsource(release.deploy)
    block = source[source.index("stage = 'the iOS build'"):source.index("stage = 'the Play upload'")]
    assert block.index("hooks.run(ctx, 'post_build'") < block.index('_seal_ipa(')
    assert 'ipa = _seal_ipa(' in block


# dev:app/<id> pages


# the nested CLI child


# the legacy TestFlight text

def test_with_no_company_the_confirmation_is_the_original_text(isolated, tmp_path, capsys, monkeypatch):
    root = ios_app(tmp_path, bound=None, bundle='com.example.configured')
    ipa = make_ipa(tmp_path / 'a.ipa', 'org.other.app')
    envelope, sent, confirmed = send_ipa(capsys, root, ipa, monkeypatch)
    assert confirmed[0][1] == ['bundle id com.example.configured', str(ipa)]


# a review that is not this app's

class ReviewClient:
    def __init__(self, project, ids):
        self.ctx = SimpleNamespace(project=project)
        self.ids = ids
        self.created = []

    def app(self):
        return {'id': 'A1', 'name': 'Acme App'}

    def pages(self, path, params=None, limit=200, what=None):
        assert path == '/apps/A1/customerReviews'
        return [{'id': i} for i in self.ids], []

    def create(self, kind, attributes=None, relationships=None, what=None):
        self.created.append(relationships)
        return {}


def test_a_bound_reply_must_be_to_a_review_of_this_app(isolated, tmp_path):
    make_company(isolated)
    project = config.load(project=app(tmp_path))
    client = ReviewClient(project, ['r1', 'r2'])
    appstore.reply(client, 'r2', 'Thanks')
    assert client.created == [{'review': ('customerReviews', 'r2')}]
    with pytest.raises(NotFound) as e:
        appstore.reply(client, 'someone-elses', 'Thanks')
    assert e.value.code == 'REVIEW_NOT_THIS_APP' and len(client.created) == 1


def test_without_a_company_a_reply_is_sent_without_the_extra_lookup(isolated, tmp_path):
    project = config.load(project=app(tmp_path, bound=None))
    client = ReviewClient(project, [])
    appstore.reply(client, 'anything', 'Thanks')
    assert len(client.created) == 1
