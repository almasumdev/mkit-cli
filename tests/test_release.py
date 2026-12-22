import base64
import json
import subprocess
from types import SimpleNamespace

import pytest

from mkit import cli, config, kinds, secrets
from mkit.cloud import auth, play
from mkit.errors import Conflict, MkitError, NotFound
from mkit.output import Output

from fakeplay import FakePlay


# ------------------------------------------------------------------ kinds

def _project(tmp_path, kind, files, extra=''):
    root = tmp_path / 'p'
    root.mkdir()
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode())
    (root / 'mkit.toml').write_text(f'[app]\nname = "X"\nkind = "{kind}"\npackage = "com.x"\n{extra}')
    return config.load(project=root)


def test_pubspec_bump_keeps_crlf(tmp_path):
    p = _project(tmp_path, 'flutter', {'pubspec.yaml': 'name: x\r\nversion: 1.2.3+9  \r\nfoo: 1\r\n'})
    k = kinds.for_project(p)
    assert k.bump('minor') == ('1.2.3', 9, '1.3.0', 10)
    assert (p.root / 'pubspec.yaml').read_bytes() == b'name: x\r\nversion: 1.3.0+10  \r\nfoo: 1\r\n'


def test_gradle_kts_bump_keeps_crlf_and_ignores_suffix(tmp_path):
    gradle = ('android {\r\n    defaultConfig {\r\n        versionCode = 20\r\n'
              '        versionName = "1.0.19"\r\n    }\r\n    debug { versionNameSuffix = "-debug" }\r\n}\r\n')
    p = _project(tmp_path, 'android', {'app/build.gradle.kts': gradle})
    k = kinds.for_project(p)
    assert k.bump('patch')[2:] == ('1.0.20', 21)
    text = (p.root / 'app/build.gradle.kts').read_bytes()
    assert b'versionCode = 21\r\n' in text and b'versionName = "1.0.20"\r\n' in text
    assert text.count(b'\r\n') == gradle.count('\r\n') and b'"-debug"' in text


def test_groovy_gradle_and_major(tmp_path):
    p = _project(tmp_path, 'android', {'app/build.gradle': 'versionCode 19\nversionName "1.0.18"\n'})
    assert kinds.for_project(p).bump('major')[2:] == ('2.0.0', 20)


def test_debug_package_read_from_the_debug_build_type(tmp_path):
    groovy = ("android {\n  buildTypes {\n    release { applicationIdSuffix '.rel' }\n"
              "    debug {\n      signingConfig signingConfigs.debug\n"
              "      applicationIdSuffix '.debug'\n    }\n  }\n}\n")
    p = _project(tmp_path, 'flutter', {'pubspec.yaml': 'version: 1.0.0+1\n',
                                       'android/app/build.gradle': groovy})
    k = kinds.for_project(p)
    assert k.debug_package() == 'com.x.debug'
    assert k.installed_package(release=True) == 'com.x'


def test_debug_package_kotlin_dsl(tmp_path):
    kts = 'android { buildTypes { getByName("debug") { applicationIdSuffix = ".dev" } } }\n'
    p = _project(tmp_path, 'android', {'app/build.gradle.kts': kts})
    assert kinds.for_project(p).debug_package() == 'com.x.dev'


def test_no_debug_suffix_means_the_store_package(tmp_path):
    # Used to be assumed ".debug": run -c then cleaned a package that did not
    # exist, and the debug build went on to replace the store install.
    kts = 'android { buildTypes { release { applicationIdSuffix = ".r" } } }\n'
    p = _project(tmp_path, 'android', {'app/build.gradle.kts': kts})
    assert kinds.for_project(p).debug_package() == 'com.x'


def test_promote_names_the_version_as_deploy_does(tmp_path):
    from mkit.commands.release import version_label
    p = _project(tmp_path, 'flutter', {'pubspec.yaml': 'version: 1.3.0+9\n'})
    k = kinds.for_project(p)
    # The release name deploy sets is the version name.
    assert version_label(k, [{'versionCodes': ['8'], 'name': '1.2.2'}]) == '1.2.2 (8)'
    # Play's own default for a release uploaded some other way.
    assert version_label(k, [{'versionCodes': ['8'], 'name': '8 (1.2.2)'}]) == '1.2.2 (8)'
    # No name on Play: this checkout's, but only when its code is what moved.
    assert version_label(k, [{'versionCodes': ['9'], 'name': None}]) == '1.3.0 (9)'
    assert version_label(k, [{'versionCodes': ['7'], 'name': None}]) == 'versionCode 7'
    # Phone and watch: one name, both codes.
    assert version_label(k, [{'versionCodes': ['8'], 'name': '1.2.2'},
                             {'versionCodes': ['1008'], 'name': '1.2.2'}]) == '1.2.2 (8, 1008)'


def test_debug_suffix_setting_wins_over_gradle(tmp_path):
    p = _project(tmp_path, 'flutter',
                 {'pubspec.yaml': 'version: 1.0.0+1\n',
                  'android/app/build.gradle': 'debug { applicationIdSuffix ".debug" }'},
                 extra='debug_suffix = ".qa"\n')
    assert kinds.for_project(p).debug_package() == 'com.x.qa'


def test_version_properties_preferred_for_wear(tmp_path):
    p = _project(tmp_path, 'android-wear', {'version.properties': '# x\nversionName=1.0.7\nversionCode=8\n',
                                            'app/build.gradle.kts': 'versionCode = appVersionCode\n'})
    k = kinds.for_project(p)
    assert k.current_version() == ('1.0.7', 8)
    assert [m.factor for m in k.modules()] == ['phone', 'wear']
    k.bump('patch')
    assert 'versionName=1.0.8\nversionCode=9' in (p.root / 'version.properties').read_text()


# ------------------------------------------------------------------ tracks + notes

def test_resolve_wear_tracks():
    available = ['internal', 'alpha', 'production', 'wear:internal', 'wear:production']
    assert play.resolve_track(available, 'phone', 'closed') == 'alpha'
    assert play.resolve_track(available, 'wear', 'internal') == 'wear:internal'
    assert play.resolve_track(available, 'wear', 'prod') == 'wear:production'
    assert play.resolve_track(available, 'wear', 'open') is None
    assert play.resolve_track(['internal'], 'wear', 'internal') is None


def test_release_notes_limit(tmp_path):
    p = _project(tmp_path, 'flutter', {'pubspec.yaml': 'version: 1.0.0+1\n',
                                       'wn/whatsnew-en-US': 'Hello', 'wn/whatsnew-de-DE': ' ',
                                       'wn/README.md': 'ignored'},
                 extra='[store]\nwhatsnew_dir = "wn"\n')
    assert play.release_notes(p) == [{'language': 'en-US', 'text': 'Hello'}]
    (p.root / 'wn/whatsnew-fr-FR').write_text('x' * 501)
    with pytest.raises(Exception) as e:
        play.release_notes(p)
    assert e.value.code == 'WHATSNEW_TOO_LONG'


# ------------------------------------------------------------------ fake Play

def _ctx(tmp_path, fake, monkeypatch, kind='flutter', files=None):
    p = _project(tmp_path, kind, files or {'pubspec.yaml': 'version: 1.0.0+1\n'})
    monkeypatch.setattr(auth, 'play', lambda ctx, timeout=None: fake)
    out = Output(mode='json')
    from mkit import output
    monkeypatch.setattr(output, 'out', out)
    return SimpleNamespace(project=p, out=out, dry_run=False, secrets=None), p


def test_promote_keeps_notes_and_name(tmp_path, monkeypatch):
    notes = [{'language': 'en-US', 'text': 'New'}]
    fake = FakePlay({'internal': [{'versionCodes': ['7'], 'status': 'completed', 'name': '1.0.6',
                                   'releaseNotes': notes}], 'production': []})
    ctx, p = _ctx(tmp_path, fake, monkeypatch)
    moved = play.promote(ctx, kinds.for_project(p), 'internal', 'prod')
    assert moved[0]['versionCodes'] == ['7']
    prod = fake.tracks_state['production'][0]
    assert prod['releaseNotes'] == notes and prod['name'] == '1.0.6' and prod['status'] == 'completed'


def test_promote_with_rollout_and_dry_run(tmp_path, monkeypatch):
    fake = FakePlay({'internal': [{'versionCodes': ['7'], 'status': 'completed'}], 'production': []})
    ctx, p = _ctx(tmp_path, fake, monkeypatch)
    play.promote(ctx, kinds.for_project(p), 'internal', 'prod', rollout=0.2, dry_run=True)
    assert fake.committed == [] and fake.deleted == 1
    play.promote(ctx, kinds.for_project(p), 'internal', 'prod', rollout=0.2)
    assert fake.tracks_state['production'][0] == {'versionCodes': ['7'], 'status': 'inProgress',
                                                  'userFraction': 0.2}


def test_a_staged_promote_keeps_the_release_everyone_else_gets(tmp_path, monkeypatch):
    # Alone on the track, Play gives a staged release to everyone (2026-11-03,
    # BLE Monitor 2.2.0 went to 100% when 20% was asked for).
    fake = FakePlay({'internal': [{'versionCodes': ['7'], 'status': 'completed'}],
                     'production': [{'versionCodes': ['6'], 'status': 'completed', 'name': '1.0.5'}]})
    ctx, p = _ctx(tmp_path, fake, monkeypatch)
    play.promote(ctx, kinds.for_project(p), 'internal', 'prod', rollout=0.2)
    assert fake.tracks_state['production'] == [
        {'versionCodes': ['6'], 'status': 'completed', 'name': '1.0.5'},
        {'versionCodes': ['7'], 'status': 'inProgress', 'userFraction': 0.2}]
    # A full promote still replaces the track.
    play.promote(ctx, kinds.for_project(p), 'internal', 'prod')
    assert [r['status'] for r in fake.tracks_state['production']] == ['completed']

def test_edit_play_will_not_send_for_review_is_saved_for_console(tmp_path, monkeypatch):
    fake = FakePlay({'internal': [{'versionCodes': ['7'], 'status': 'completed'}], 'production': []},
                    manual_review=True)
    ctx, p = _ctx(tmp_path, fake, monkeypatch)
    play.promote(ctx, kinds.for_project(p), 'internal', 'prod')
    assert fake.commit_kwargs == {'changesInReviewBehavior': 'ERROR_IF_IN_REVIEW',
                                  'changesNotSentForReview': True}
    assert fake.tracks_state['production'][0]['versionCodes'] == ['7']
    assert any('Send changes for review' in w for w in ctx.out.warnings)


def test_edit_keeps_in_review_guard_when_saved_for_console(tmp_path, monkeypatch):
    fake = FakePlay(manual_review=True)
    ctx, _ = _ctx(tmp_path, fake, monkeypatch)
    with play.Edit(ctx) as edit:
        edit.finish(False, in_review='error')
    assert fake.commit_kwargs == {'changesInReviewBehavior': 'ERROR_IF_IN_REVIEW',
                                  'changesNotSentForReview': True}


def test_hold_review_commits_without_sending_for_review(tmp_path, monkeypatch):
    fake = FakePlay({'internal': [{'versionCodes': ['7'], 'status': 'completed'}], 'production': []})
    ctx, p = _ctx(tmp_path, fake, monkeypatch)
    ctx.hold_review = True
    play.promote(ctx, kinds.for_project(p), 'internal', 'prod')
    assert fake.commit_kwargs == {'changesInReviewBehavior': 'ERROR_IF_IN_REVIEW',
                                  'changesNotSentForReview': True}
    assert fake.tracks_state['production'][0]['versionCodes'] == ['7']
    assert any(w.startswith('held: not sent for review') for w in ctx.out.warnings)


def test_hold_review_reaches_finish_and_keeps_the_in_review_guard(tmp_path, monkeypatch):
    fake = FakePlay()
    ctx, _ = _ctx(tmp_path, fake, monkeypatch)
    ctx.hold_review = True
    with play.Edit(ctx) as edit:
        edit.finish(False, in_review='error')
    assert fake.commit_kwargs == {'changesInReviewBehavior': 'ERROR_IF_IN_REVIEW',
                                  'changesNotSentForReview': True}


def test_hold_review_can_come_from_mkit_toml(tmp_path, monkeypatch):
    fake = FakePlay({'internal': [{'versionCodes': ['7'], 'status': 'completed'}], 'production': []})
    ctx, p = _ctx(tmp_path, fake, monkeypatch)
    ctx.project.data['play'] = {'hold_review': True}
    play.promote(ctx, kinds.for_project(p), 'internal', 'prod')
    assert fake.commit_kwargs == {'changesInReviewBehavior': 'ERROR_IF_IN_REVIEW',
                                  'changesNotSentForReview': True}


def test_without_hold_review_the_commit_is_plain(tmp_path, monkeypatch):
    fake = FakePlay({'internal': [{'versionCodes': ['7'], 'status': 'completed'}], 'production': []})
    ctx, p = _ctx(tmp_path, fake, monkeypatch)
    play.promote(ctx, kinds.for_project(p), 'internal', 'prod')
    assert fake.commit_kwargs == {'changesInReviewBehavior': 'ERROR_IF_IN_REVIEW'}
    assert not any('held' in w for w in ctx.out.warnings)


def test_hold_review_flag_is_global():
    parser = cli.build_parser()
    for argv in (['--hold-review', 'promote'], ['promote', '--hold-review'],
                 ['listing', 'apply', '--hold-review']):
        assert parser.parse_args(argv).hold_review is True
    assert parser.parse_args(['promote']).hold_review is False


def test_promote_nothing_is_not_found(tmp_path, monkeypatch):
    ctx, p = _ctx(tmp_path, FakePlay(), monkeypatch)
    with pytest.raises(NotFound):
        play.promote(ctx, kinds.for_project(p), 'internal', 'prod')


def test_rollout_steps_keep_completed_release(tmp_path, monkeypatch):
    fake = FakePlay({'production': [{'versionCodes': ['6'], 'status': 'completed'},
                                    {'versionCodes': ['7'], 'status': 'inProgress', 'userFraction': 0.1}]})
    ctx, _ = _ctx(tmp_path, fake, monkeypatch)
    play.rollout(ctx, 'prod', 'set', 0.5)
    assert fake.tracks_state['production'][1]['userFraction'] == 0.5
    assert fake.tracks_state['production'][0]['versionCodes'] == ['6']
    play.rollout(ctx, 'prod', 'halt')
    assert fake.tracks_state['production'][1]['status'] == 'halted'
    play.rollout(ctx, 'prod', 'complete')
    assert fake.tracks_state['production'] == [{'versionCodes': ['7'], 'status': 'completed'}]


def test_upload_wear_without_wear_track_skips_watch(tmp_path, monkeypatch):
    files = {'version.properties': 'versionName=1.0.0\nversionCode=1\n',
             'app/build/outputs/bundle/release/app-release.aab': 'x',
             'wear/build/outputs/bundle/release/wear-release.aab': 'y'}
    fake = FakePlay({'internal': []})
    ctx, p = _ctx(tmp_path, fake, monkeypatch, kind='android-wear', files=files)
    results = play.upload_release(ctx, kinds.for_project(p), 'internal', notes=[])
    assert [r['module'] for r in results] == ['phone']
    assert fake.tracks_state['internal'][0]['versionCodes'] == ['101']
    assert any('Wear OS track' in w for w in ctx.out.warnings)


# ------------------------------------------------------------------ deploy pipeline

def _git(root, *args):
    subprocess.run(['git', *args], cwd=root, check=True, capture_output=True)


def _deploy_project(tmp_path, isolated):
    root = tmp_path / 'app'
    (root / 'android').mkdir(parents=True)
    (root / 'android' / 'key.properties').write_text('storeFile=x\n')
    (root / 'pubspec.yaml').write_bytes(b'name: app\r\nversion: 1.0.0+1\r\n')
    (root / 'mkit.toml').write_text('[app]\nname = "App"\nkind = "flutter"\npackage = "com.app"\n'
                                    '[play]\n[notify.telegram]\n')
    _git(root, 'init', '-q')
    _git(root, '-c', 'user.email=t@t', '-c', 'user.name=t', 'add', '-A')
    _git(root, '-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-q', '-m', 'init')
    key = base64.b64encode(json.dumps({'client_email': 'a@b', 'private_key': 'k' * 20}).encode()).decode()
    (isolated / '.env').write_text(f'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64={key}\n')
    return root


@pytest.fixture
def deploy_env(tmp_path, isolated, monkeypatch, play_signer):
    root = _deploy_project(tmp_path, isolated)
    monkeypatch.setenv('GIT_AUTHOR_NAME', 't')
    monkeypatch.setenv('GIT_AUTHOR_EMAIL', 't@t')
    monkeypatch.setenv('GIT_COMMITTER_NAME', 't')
    monkeypatch.setenv('GIT_COMMITTER_EMAIL', 't@t')
    from mkit import toolchain
    monkeypatch.setattr(toolchain, 'find_jdk', lambda project=None: 'JDK')
    monkeypatch.setattr(toolchain, 'java_major', lambda home: 17)
    monkeypatch.setattr(toolchain, 'tool', lambda name: name)
    monkeypatch.setattr(kinds.Flutter, 'bundle', lambda self, env: [])
    return root


def _log(root):
    return subprocess.run(['git', 'log', '--format=%s'], cwd=root, capture_output=True, text=True).stdout.split('\n')


def test_deploy_success_commits_bump_and_skips_missing_telegram(capsys, deploy_env, monkeypatch):
    monkeypatch.setattr(play, 'upload_release', lambda ctx, kind, track, **kw:
                        [{'module': 'phone', 'track': 'internal', 'versionCode': '2', 'status': 'completed'}])
    code = cli.main(['--project', str(deploy_env), 'deploy', '--yes', '--confirm', 'com.app'])
    data = json.loads(capsys.readouterr().out)
    assert data['ok'] and data['result']['versionCode'] == 2
    assert code == 7  # telegram on but no credential: skipped, so partial
    assert data['skipped'][0]['step'] == 'Notify'
    assert _log(deploy_env)[0] == 'chore: bump version to 1.0.1 (versionCode 2)'
    assert b'version: 1.0.1+2\r\n' in (deploy_env / 'pubspec.yaml').read_bytes()


def _remote_head(remote):
    return subprocess.run(['git', 'log', '--format=%s', '-1'], cwd=remote,
                          capture_output=True, text=True).stdout.strip()


def test_deploy_pushes_the_release_commits(capsys, deploy_env, monkeypatch, tmp_path):
    """The commits that made the release end up on the remote by themselves.

    A bump commit that exists on one machine is a version on Play that nothing
    else can reproduce, which is the whole reason deploy stopped telling people
    to remember `git push`.
    """
    remote = tmp_path / 'remote.git'
    _git(tmp_path, 'init', '--bare', '-q', str(remote))
    _git(deploy_env, 'remote', 'add', 'origin', str(remote))
    _git(deploy_env, 'push', '-q', '-u', 'origin', 'HEAD')
    monkeypatch.setattr(play, 'upload_release', lambda ctx, kind, track, **kw:
                        [{'module': 'phone', 'track': 'internal', 'versionCode': '2', 'status': 'completed'}])
    cli.main(['--project', str(deploy_env), 'deploy', '--yes', '--confirm', 'com.app'])
    data = json.loads(capsys.readouterr().out)
    assert data['result']['pushed']
    assert _remote_head(remote) == 'chore: bump version to 1.0.1 (versionCode 2)'


def test_deploy_without_an_upstream_still_succeeds(capsys, deploy_env, monkeypatch):
    """No remote is a warning, never a failure: the build is already on Play."""
    monkeypatch.setattr(play, 'upload_release', lambda ctx, kind, track, **kw:
                        [{'module': 'phone', 'track': 'internal', 'versionCode': '2', 'status': 'completed'}])
    code = cli.main(['--project', str(deploy_env), 'deploy', '--yes', '--confirm', 'com.app'])
    data = json.loads(capsys.readouterr().out)
    assert data['ok'] and data['result']['versionCode'] == 2
    assert code == 7  # partial: released, not pushed
    assert not data['result'].get('pushed')
    assert _log(deploy_env)[0] == 'chore: bump version to 1.0.1 (versionCode 2)'


def test_push_after_deploy_can_be_turned_off(capsys, deploy_env, monkeypatch, tmp_path):
    remote = tmp_path / 'off.git'
    _git(tmp_path, 'init', '--bare', '-q', str(remote))
    _git(deploy_env, 'remote', 'add', 'origin', str(remote))
    _git(deploy_env, 'push', '-q', '-u', 'origin', 'HEAD')
    toml = deploy_env / 'mkit.toml'
    toml.write_text(toml.read_text().replace('[app]' + chr(10), '[app]' + chr(10) + 'push_after_deploy = false' + chr(10)))
    _git(deploy_env, '-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-qam', 'off')
    monkeypatch.setattr(play, 'upload_release', lambda ctx, kind, track, **kw:
                        [{'module': 'phone', 'track': 'internal', 'versionCode': '2', 'status': 'completed'}])
    cli.main(['--project', str(deploy_env), 'deploy', '--yes', '--confirm', 'com.app'])
    data = json.loads(capsys.readouterr().out)
    assert not data['result'].get('pushed')
    # The bump never left the machine: the remote is still on the commit that
    # was there before the release.
    assert _remote_head(remote) == 'init'


def test_deploy_failure_undoes_bump(capsys, deploy_env, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError('network down')
    monkeypatch.setattr(play, 'upload_release', boom)
    code = cli.main(['--project', str(deploy_env), 'deploy', '--yes', '--confirm', 'com.app'])
    data = json.loads(capsys.readouterr().out)
    assert code != 0 and not data['ok']
    assert _log(deploy_env)[0] == 'init'
    assert b'version: 1.0.0+1\r\n' in (deploy_env / 'pubspec.yaml').read_bytes()


def test_deploy_dry_run_leaves_repo_untouched(capsys, deploy_env, monkeypatch):
    seen = {}

    def fake_upload(ctx, kind, track, **kw):
        seen.update(kw)
        return [{'module': 'phone', 'track': 'internal', 'versionCode': '2', 'status': 'completed'}]
    monkeypatch.setattr(play, 'upload_release', fake_upload)
    (deploy_env / 'notes.txt').write_text('uncommitted work')
    code = cli.main(['--project', str(deploy_env), 'deploy', '--dry-run'])
    assert code == 0 and seen['dry_run'] is True
    assert _log(deploy_env)[0] == 'init'
    assert (deploy_env / 'notes.txt').read_text() == 'uncommitted work'
    assert b'version: 1.0.0+1\r\n' in (deploy_env / 'pubspec.yaml').read_bytes()


def test_deploy_needs_confirmation_off_terminal(capsys, deploy_env):
    code = cli.main(['--project', str(deploy_env), 'deploy'])
    data = json.loads(capsys.readouterr().out)
    assert code == 6 and data['error']['code'] == 'NEEDS_CONFIRM'
    assert _log(deploy_env)[0] == 'init'


# ------------------------------------------------------------------ deploy and the UI kit

KIT_FOLDER = 'app/src/main/java/mkit/ui'


@pytest.fixture
def kit_env(deploy_env, tmp_path, monkeypatch):
    """The deploy project with a [ui] table and a synced two-file kit, all committed."""
    from mkit import uikit
    data = tmp_path / 'kitdata'
    folder = data / 'compose'
    folder.mkdir(parents=True)
    (folder / 'kit.toml').write_text('version = "1.0.0"\n', encoding='utf-8')
    (folder / 'A.kt').write_text('package mkit.ui\n\nclass A\n', encoding='utf-8')
    (folder / 'B.kt').write_text('package mkit.ui\n\nclass B\n', encoding='utf-8')
    monkeypatch.setattr(uikit, 'DATA', data)
    toml = deploy_env / 'mkit.toml'
    toml.write_text(toml.read_text() + '[ui]\nkit = "compose"\n')
    assert cli.main(['--project', str(deploy_env), 'ui', 'sync']) == 0
    _git(deploy_env, '-c', 'user.email=t@t', '-c', 'user.name=t', 'add', '-A')
    _git(deploy_env, '-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-q', '-m', 'kit')
    return deploy_env


def _spy_deploy(monkeypatch):
    calls = []
    monkeypatch.setattr(kinds.Flutter, 'bundle', lambda self, env: calls.append('build') or [])
    monkeypatch.setattr(play, 'upload_release', lambda ctx, kind, track, **kw: calls.append('upload') or
                        [{'module': 'phone', 'track': 'internal', 'versionCode': '2', 'status': 'completed'}])
    return calls


def _deploy_json(capsys, root, *extra):
    capsys.readouterr()
    code = cli.main(['--project', str(root), 'deploy', '--yes', '--confirm', 'com.app', *extra])
    return code, json.loads(capsys.readouterr().out)


def test_deploy_with_a_clean_kit_goes_ahead(capsys, kit_env, monkeypatch):
    calls = _spy_deploy(monkeypatch)
    code, data = _deploy_json(capsys, kit_env)
    assert data['ok'] and data['result']['versionCode'] == 2
    assert calls == ['build', 'upload']


def test_deploy_stops_on_an_edited_kit_file_before_any_build_or_upload(capsys, kit_env, monkeypatch):
    calls = _spy_deploy(monkeypatch)
    kit_file = kit_env / KIT_FOLDER / 'A.kt'
    kit_file.write_text(kit_file.read_text() + '// hand edit\n')
    _git(kit_env, '-c', 'user.email=t@t', '-c', 'user.name=t', 'commit', '-q', '-am', 'hand edit')
    code, data = _deploy_json(capsys, kit_env)
    assert code == 1 and not data['ok']
    assert data['error']['code'] == 'KIT_EDITED'
    assert 'mkit ui sync' in data['error']['hint']
    assert 'A.kt' in data['error']['message']
    assert calls == []
    assert _log(kit_env)[0] == 'hand edit'  # no bump commit
    assert b'version: 1.0.0+1\r\n' in (kit_env / 'pubspec.yaml').read_bytes()


@pytest.mark.parametrize('damage', ['missing', 'extra', 'no_lock'])
def test_deploy_stops_on_a_missing_extra_or_unsynced_kit(capsys, kit_env, monkeypatch, damage):
    calls = _spy_deploy(monkeypatch)
    folder = kit_env / KIT_FOLDER
    if damage == 'missing':
        (folder / 'B.kt').unlink()
    elif damage == 'extra':
        (folder / 'Stray.kt').write_text('package mkit.ui\n')
    else:
        (kit_env / 'mkit-ui.lock').unlink()
    code, data = _deploy_json(capsys, kit_env)
    assert code == 1 and data['error']['code'] == 'KIT_EDITED'
    assert calls == []


def test_deploy_dry_run_also_stops_on_an_edited_kit(capsys, kit_env, monkeypatch):
    calls = _spy_deploy(monkeypatch)
    (kit_env / KIT_FOLDER / 'B.kt').write_text('class B2\n')
    capsys.readouterr()
    code = cli.main(['--project', str(kit_env), 'deploy', '--dry-run'])
    data = json.loads(capsys.readouterr().out)
    assert code == 1 and data['error']['code'] == 'KIT_EDITED'
    assert calls == []


def test_deploy_without_a_ui_table_does_not_look_at_the_kit(capsys, deploy_env, monkeypatch):
    calls = _spy_deploy(monkeypatch)
    folder = deploy_env / KIT_FOLDER
    folder.mkdir(parents=True)
    (folder / 'Stray.kt').write_text('package mkit.ui\n')  # would be KIT_EXTRA with a [ui] table
    code, data = _deploy_json(capsys, deploy_env)
    assert data['ok'] and calls == ['build', 'upload']


# ------------------------------------------------------------------ in review, notes, hold refusal

def _internal(notes=None):
    release = {'versionCodes': ['43'], 'status': 'completed', 'name': '1.4.1'}
    if notes:
        release['releaseNotes'] = notes
    return {'internal': [release], 'production': []}


def test_commits_ask_not_to_cancel_changes_in_review_by_default(tmp_path, monkeypatch):
    guard = {'changesInReviewBehavior': 'ERROR_IF_IN_REVIEW'}
    fake = FakePlay(_internal())
    ctx, p = _ctx(tmp_path, fake, monkeypatch)
    play.promote(ctx, kinds.for_project(p), 'internal', 'prod')
    assert fake.commit_kwargs == guard
    fake2 = FakePlay({'production': [{'versionCodes': ['7'], 'status': 'inProgress', 'userFraction': 0.1}]})
    (tmp_path / 'b').mkdir()
    ctx2, _ = _ctx(tmp_path / 'b', fake2, monkeypatch)
    play.rollout(ctx2, 'prod', 'halt')
    assert fake2.commit_kwargs == guard
    files = {'version.properties': 'versionName=1.0.0\nversionCode=1\n',
             'app/build/outputs/bundle/release/app-release.aab': 'x'}
    fake3 = FakePlay({'internal': []})
    (tmp_path / 'c').mkdir()
    ctx3, p3 = _ctx(tmp_path / 'c', fake3, monkeypatch, kind='android', files=files)
    play.upload_release(ctx3, kinds.for_project(p3), 'internal', notes=[])
    assert fake3.commit_kwargs == guard


def test_promote_stops_when_changes_are_in_review(tmp_path, monkeypatch):
    fake = FakePlay(_internal(), in_review=True)
    ctx, p = _ctx(tmp_path, fake, monkeypatch)
    with pytest.raises(Conflict) as e:
        play.promote(ctx, kinds.for_project(p), 'internal', 'prod')
    assert e.value.code == 'CHANGES_IN_REVIEW'
    assert e.value.message == ('Play has changes in review (for example a declaration); wait for '
                               'review to finish, or pass --in-review cancel to cancel them and resubmit')
    assert 'changes in review' in e.value.hint
    assert fake.committed == [] and fake.cancelled_reviews == 0 and fake.deleted == 1


def test_in_review_cancel_must_be_asked_for_by_name(tmp_path, monkeypatch):
    fake = FakePlay(_internal(), in_review=True)
    ctx, p = _ctx(tmp_path, fake, monkeypatch)
    play.promote(ctx, kinds.for_project(p), 'internal', 'prod', in_review='resubmit')
    assert fake.commit_kwargs == {} and fake.cancelled_reviews == 1
    assert fake.tracks_state['production'][0]['versionCodes'] == ['43']


def test_rollout_stops_when_changes_are_in_review(tmp_path, monkeypatch):
    fake = FakePlay({'production': [{'versionCodes': ['7'], 'status': 'inProgress', 'userFraction': 0.1}]},
                    in_review=True)
    ctx, _ = _ctx(tmp_path, fake, monkeypatch)
    with pytest.raises(Conflict) as e:
        play.rollout(ctx, 'prod', 'halt')
    assert e.value.code == 'CHANGES_IN_REVIEW' and '--in-review cancel' in e.value.message
    play.rollout(ctx, 'prod', 'halt', in_review='resubmit')
    assert fake.cancelled_reviews == 1


def test_listing_refusal_names_its_own_option(tmp_path, monkeypatch):
    fake = FakePlay(in_review=True)
    ctx, _ = _ctx(tmp_path, fake, monkeypatch)
    with pytest.raises(Conflict) as e:
        with play.Edit(ctx) as edit:
            edit.finish(False, in_review='error', cancel_flag='--resubmit')
    assert 'or pass --resubmit to cancel them' in e.value.message
    with pytest.raises(Conflict) as e:
        with play.Edit(ctx) as edit:
            edit.finish(False, in_review='error')
    assert e.value.message.endswith('wait for review to finish')


def test_in_review_option_on_deploy_promote_and_rollout():
    parser = cli.build_parser()
    for argv in (['deploy'], ['promote'], ['rollout', 'halt']):
        assert parser.parse_args(argv).in_review == 'error'
        assert parser.parse_args(argv + ['--in-review', 'cancel']).in_review == 'cancel'
    with pytest.raises(SystemExit):
        parser.parse_args(['promote', '--in-review', 'resubmit'])


def _promote_env(tmp_path, isolated, monkeypatch, fake, whatsnew=None):
    root = _deploy_project(tmp_path, isolated)
    monkeypatch.setattr(auth, 'play', lambda ctx, timeout=None: fake)
    if whatsnew is not None:
        toml = root / 'mkit.toml'
        toml.write_text(toml.read_text() + '[store]\nwhatsnew_dir = "store/whatsnew"\n')
        for name, text in whatsnew.items():
            (root / 'store' / 'whatsnew' / name).parent.mkdir(parents=True, exist_ok=True)
            (root / 'store' / 'whatsnew' / name).write_text(text, encoding='utf-8')
    return root


def _promote(capsys, root, *extra):
    code = cli.main(['--project', str(root), 'promote', 'prod', '--yes', '--confirm', 'com.app', *extra])
    return code, json.loads(capsys.readouterr().out)


def test_promote_notes_whatsnew_replaces_the_source_notes(tmp_path, isolated, monkeypatch, capsys):
    source = [{'language': 'en-US', 'text': 'Old words'}]
    fake = FakePlay(_internal(source))
    root = _promote_env(tmp_path, isolated, monkeypatch, fake,
                        {'whatsnew-en-US': 'A new look.\nSmall fixes.', 'whatsnew-de-DE': 'Kleine Fehler.'})
    code, data = _promote(capsys, root, '--notes', 'whatsnew')
    assert data['ok'], data
    prod = fake.tracks_state['production'][0]
    assert prod['releaseNotes'] == [{'language': 'de-DE', 'text': 'Kleine Fehler.'},
                                    {'language': 'en-US', 'text': 'A new look.\nSmall fixes.'}]
    assert prod['name'] == '1.4.1' and prod['versionCodes'] == ['43']
    assert data['result']['promoted'][0]['notes'] == 2


def test_promote_without_notes_flag_still_copies_the_source_notes(tmp_path, isolated, monkeypatch, capsys):
    source = [{'language': 'en-US', 'text': 'Old words'}]
    fake = FakePlay(_internal(source))
    root = _promote_env(tmp_path, isolated, monkeypatch, fake, {'whatsnew-en-US': 'Other words'})
    code, data = _promote(capsys, root)
    assert data['ok'], data
    assert fake.tracks_state['production'][0]['releaseNotes'] == source
    assert not any('no release notes' in w for w in data['warnings'])


def test_promote_warns_when_the_source_has_no_notes(tmp_path, isolated, monkeypatch, capsys):
    fake = FakePlay(_internal())
    root = _promote_env(tmp_path, isolated, monkeypatch, fake)
    code, data = _promote(capsys, root)
    assert data['ok'], data
    assert 'releaseNotes' not in fake.tracks_state['production'][0]
    assert any('the promoted release has no release notes; pass --notes whatsnew' in w
               for w in data['warnings'])


def test_promote_notes_whatsnew_checks_the_house_style(tmp_path, isolated, monkeypatch, capsys):
    fake = FakePlay(_internal())
    root = _promote_env(tmp_path, isolated, monkeypatch, fake,
                        {'whatsnew-en-US': '- A new look \u2014 finally'})
    code, data = _promote(capsys, root, '--notes', 'whatsnew')
    assert code != 0 and data['error']['code'] == 'WHATSNEW_STYLE'
    assert fake.committed == [] and fake.staged is None


def test_promote_notes_whatsnew_needs_files(tmp_path, isolated, monkeypatch, capsys):
    fake = FakePlay(_internal())
    root = _promote_env(tmp_path, isolated, monkeypatch, fake, {})
    code, data = _promote(capsys, root, '--notes', 'whatsnew')
    assert code == 2 and data['error']['code'] == 'NO_WHATSNEW'
    assert fake.committed == []


def test_promote_cli_stops_on_changes_in_review_and_cancels_when_told(tmp_path, isolated, monkeypatch, capsys):
    fake = FakePlay(_internal(), in_review=True)
    root = _promote_env(tmp_path, isolated, monkeypatch, fake)
    code, data = _promote(capsys, root)
    assert code == 5 and data['error']['code'] == 'CHANGES_IN_REVIEW'
    assert fake.committed == []
    code, data = _promote(capsys, root, '--in-review', 'cancel')
    assert data['ok'], data
    assert fake.cancelled_reviews == 1


def test_hold_review_refused_by_play_is_never_retried_without_it(tmp_path, monkeypatch):
    fake = FakePlay(_internal(), refuse_hold=True)
    ctx, p = _ctx(tmp_path, fake, monkeypatch)
    ctx.hold_review = True
    with pytest.raises(MkitError) as e:
        play.promote(ctx, kinds.for_project(p), 'internal', 'prod')
    assert e.value.code == 'HOLD_REVIEW_REFUSED'
    assert e.value.message == ("Play won't hold changes for this app right now; they would be sent "
                               'for review straight away. Run without --hold-review when you are '
                               'ready to send, or make the changes in Play Console.')
    assert fake.commit_calls == 1 and fake.committed == [] and fake.tracks_state['production'] == []
    assert not any(w.startswith('held') for w in ctx.out.warnings)


def test_hold_review_refusal_from_the_cli(tmp_path, isolated, monkeypatch, capsys):
    fake = FakePlay(_internal(), refuse_hold=True)
    root = _promote_env(tmp_path, isolated, monkeypatch, fake)
    code, data = _promote(capsys, root, '--hold-review')
    assert code == 1 and data['error']['code'] == 'HOLD_REVIEW_REFUSED'
    assert fake.commit_calls == 1 and fake.committed == []


def test_hold_review_refusal_is_only_for_the_hold_mark(tmp_path, monkeypatch):
    # Without --hold-review the same commit goes through.
    fake = FakePlay(_internal(), refuse_hold=True)
    ctx, p = _ctx(tmp_path, fake, monkeypatch)
    play.promote(ctx, kinds.for_project(p), 'internal', 'prod')
    assert fake.tracks_state['production'][0]['versionCodes'] == ['43']


# ------------------------------------------------------------------ release note style

def test_note_problems_flag_what_play_shows_badly():
    assert play.note_problems('A new look for Circle.\nRe-sign in works again.\nSmall fixes.') == []
    assert play.note_problems("What's new\nA new look.") == ['heading line (Play shows its own)']
    assert play.note_problems('• A new look\n• Faster') == ['bullet']
    assert play.note_problems('- A new look\n- Faster') == ['list marker']
    assert play.note_problems('Faster — much faster') == ['em dash']
    assert play.note_problems('Faster - much faster') == ['hyphen used as a dash']
    assert play.note_problems('Dark mode \U0001F319') == ['emoji']


def test_check_note_style_names_every_locale():
    with pytest.raises(Exception) as e:
        play.check_note_style([{'language': 'en-US', 'text': '• One'},
                               {'language': 'de-DE', 'text': 'Eins'},
                               {'language': 'fr-FR', 'text': 'Un – deux'}])
    assert e.value.code == 'WHATSNEW_STYLE'
    assert 'en-US: bullet' in e.value.message and 'fr-FR: en dash' in e.value.message
    assert 'de-DE' not in e.value.message


def _released_with_notes(root):
    """The app as it stands after a release: notes committed, then deploy's bump."""
    with open(root / 'mkit.toml', 'a') as f:
        f.write('[store]\nwhatsnew_dir = "wn"\n')
    (root / 'wn').mkdir()
    (root / 'wn' / 'whatsnew-en-US').write_text('A new look.\n')
    _git(root, 'add', '-A')
    _git(root, 'commit', '-q', '-m', 'chore: bump version to 1.0.0 (versionCode 1)')


def _upload_ok(monkeypatch):
    monkeypatch.setattr(play, 'upload_release', lambda ctx, kind, track, **kw:
                        [{'module': 'phone', 'track': 'internal', 'versionCode': '2', 'status': 'completed'}])


def test_deploy_refuses_the_last_releases_notes(capsys, deploy_env, monkeypatch):
    _released_with_notes(deploy_env)
    _upload_ok(monkeypatch)
    cli.main(['--project', str(deploy_env), 'deploy', '--yes', '--confirm', 'com.app'])
    data = json.loads(capsys.readouterr().out)
    assert not data['ok'] and data['error']['code'] == 'WHATSNEW_UNCHANGED'
    assert _log(deploy_env)[0] == 'chore: bump version to 1.0.0 (versionCode 1)'


def test_deploy_ships_the_same_notes_on_purpose(capsys, deploy_env, monkeypatch):
    _released_with_notes(deploy_env)
    _upload_ok(monkeypatch)
    cli.main(['--project', str(deploy_env), 'deploy', '--same-notes', '--yes', '--confirm', 'com.app'])
    assert json.loads(capsys.readouterr().out)['ok']


def test_deploy_takes_notes_written_since_the_last_release(capsys, deploy_env, monkeypatch):
    _released_with_notes(deploy_env)
    _upload_ok(monkeypatch)
    (deploy_env / 'wn' / 'whatsnew-en-US').write_text('Pick a theme on the You page.\n')
    cli.main(['--project', str(deploy_env), 'deploy', '--yes', '--confirm', 'com.app'])
    assert json.loads(capsys.readouterr().out)['ok']


def test_selected_deploy_omits_disabled_steps(capsys, deploy_env, monkeypatch):
    from mkit import git
    root = deploy_env
    _released_with_notes(root)
    path = root / 'mkit.toml'
    path.write_text('requires=">=0.9.0"\n' + path.read_text() +
                    '[firebase]\nrules=true\nupdate_doc="config/app"\n'
                    '[hooks]\npre_deploy="unused"\n[use]\ninclude=["release.deploy.play"]\n')
    _upload_ok(monkeypatch)
    def forbidden(*args, **kwargs):
        pytest.fail('disabled step')
    monkeypatch.setattr(play, 'check_note_style', forbidden)
    monkeypatch.setattr(git.Repo, 'push', forbidden)
    monkeypatch.setattr(git.Repo, 'snapshot', forbidden)
    from mkit.commands import release
    monkeypatch.setattr(release, 'feature_ready', forbidden)
    args = ['--project', str(root), 'deploy', '--yes', '--confirm', 'com.app', '--strict']
    assert cli.main(args) == 2
    assert json.loads(capsys.readouterr().out)['error']['code'] == 'DIRTY_TREE'
    _git(root, 'add', 'mkit.toml')
    _git(root, 'commit', '-q', '-m', 'select play')
    assert cli.main(args) == 0
    output = capsys.readouterr()
    assert not json.loads(output.out)['skipped']
    assert 'Firestore' not in output.err and 'Snapshot' not in output.err and 'Push' not in output.err


@pytest.mark.parametrize('rule,expected', [('notes-changed', 'WHATSNEW_UNCHANGED'), ('note-style', 'BAD_STYLE')])
def test_independent_release_checks(capsys, deploy_env, monkeypatch, rule, expected):
    from mkit.errors import UsageError
    root = deploy_env
    _released_with_notes(root)
    path = root / 'mkit.toml'
    path.write_text('requires=">=0.9.0"\n' + path.read_text() +
                    '[use]\ninclude=["release.deploy.play","release.git.snapshot","release.checks.' + rule + '"]')
    def bad_style(notes):
        raise UsageError('style', code='BAD_STYLE')
    _upload_ok(monkeypatch)
    monkeypatch.setattr(play, 'check_note_style', bad_style)
    assert cli.main(['--project', str(root), 'deploy']) == 2
    assert json.loads(capsys.readouterr().out)['error']['code'] == expected

def _selected_failure(root, capsys, monkeypatch, feature, extra='', strict=True):
    path = root / 'mkit.toml'
    path.write_text('requires=">=0.9.0"\n' + path.read_text() + extra +
                    '\n[use]\ninclude=["release.deploy.play","release.git.snapshot","' + feature + '"]')
    from mkit.git import Repo
    before = _log(root)
    calls = _spy_deploy(monkeypatch)
    monkeypatch.setattr(Repo, 'snapshot', lambda *_: pytest.fail('premature snapshot'))
    monkeypatch.setattr(kinds.Flutter, 'bump', lambda *_: pytest.fail('premature bump'))
    code, data = _deploy_json(capsys, root, *(['--strict'] if strict else []))
    assert _log(root) == before and not calls
    assert b'1.0.0+1' in (root / 'pubspec.yaml').read_bytes()
    assert code in (1, 2, 3)
    return data['error']


def test_strict_rules_preflight(deploy_env, capsys, monkeypatch):
    from mkit import toolchain
    from mkit.errors import MkitError
    from mkit.cloud import auth

    def tool(name):
        if name == 'firebase':
            raise MkitError('no CLI')
        return name

    monkeypatch.setattr(toolchain, 'tool', tool)
    monkeypatch.setattr(cli.Secrets, 'has', lambda self, key: key == auth.FIREBASE)
    error = _selected_failure(deploy_env, capsys, monkeypatch, 'firebase.rules.deploy', '[firebase]\nrules=true')
    assert 'CLI' in error['message']


@pytest.mark.parametrize('strict', [True, False])
def test_notify_preflight(deploy_env, capsys, monkeypatch, strict):
    error = _selected_failure(deploy_env, capsys, monkeypatch, 'release.notify', strict=strict)
    assert 'TELEGRAM' in str(error)


@pytest.mark.parametrize('op', ['rules', 'update-doc'])
@pytest.mark.parametrize('extra', ['', '[firebase]'])
def test_selected_firebase_preflight(deploy_env, capsys, monkeypatch, op, extra):
    error = _selected_failure(deploy_env, capsys, monkeypatch, f'firebase.{op}.deploy', extra)
    assert 'firebase' in error['message']


def test_missing_lock_preflight(kit_env, capsys, monkeypatch):
    (kit_env / 'mkit-ui.lock').unlink()
    (kit_env / 'app/src/main/java/mkit/ui/A.kt').write_text('edited')
    error = _selected_failure(kit_env, capsys, monkeypatch, 'release.checks')
    assert error['code'] == 'KIT_EDITED'


def test_malformed_telegram_preflight(deploy_env, capsys, monkeypatch):
    original = cli.Secrets.json
    monkeypatch.setattr(cli.Secrets, 'json', lambda self, key: {} if key == 'TELEGRAM' else original(self, key))
    assert _selected_failure(deploy_env, capsys, monkeypatch, 'release.notify')['code'] == 'BAD_TELEGRAM'


def test_missing_firebase_inputs_preflight(deploy_env, capsys, monkeypatch):
    monkeypatch.setattr(cli.Secrets, 'has', lambda *_: True)
    error = _selected_failure(deploy_env, capsys, monkeypatch, 'firebase.rules.deploy', '[firebase]\nrules=true')
    assert error['code'] == 'NO_RULES'


@pytest.mark.parametrize('secret', [auth.PLAY, auth.FIREBASE])
def test_unusable_account_stops_before_snapshot(deploy_env, capsys, monkeypatch, secret, test_account):
    bad = {} if secret == auth.PLAY else {'project_id': 'demo'}
    monkeypatch.setattr(cli.Secrets, 'json', lambda self, key: bad if key == secret else test_account)
    monkeypatch.setattr(cli.Secrets, 'has', lambda *_: True)
    error = _selected_failure(deploy_env, capsys, monkeypatch, 'firebase.update-doc.deploy',
                              '[firebase]\nupdate_doc="config/app"\nproject="demo"', strict=False)
    assert error['code'] == 'BAD_CREDENTIAL' and secret in str(error)


def test_legacy_strict_checks_before_snapshot(deploy_env, capsys, monkeypatch):
    from mkit.git import Repo
    monkeypatch.setattr(Repo, 'snapshot', lambda *_: pytest.fail('premature snapshot'))
    calls = _spy_deploy(monkeypatch)
    code, data = _deploy_json(capsys, deploy_env, '--strict')
    assert code and 'TELEGRAM' in str(data['error']) and not calls


def test_pre_deploy_hook_cannot_change_kit(kit_env, capsys, monkeypatch):
    from mkit import hooks
    def change(ctx, step, **kw):
        if step == 'pre_deploy':
            (kit_env / KIT_FOLDER / 'A.kt').write_text('changed')
    monkeypatch.setattr(hooks, 'run', change)
    assert _selected_failure(kit_env, capsys, monkeypatch, 'release.hooks', '[hooks]')['code'] == 'KIT_EDITED'


def test_explicit_rules_preflight_checks_configured_file(deploy_env, capsys, monkeypatch, test_account):
    monkeypatch.setattr(cli.Secrets, 'has', lambda *_: True)
    monkeypatch.setattr(cli.Secrets, 'json', lambda *_: test_account)
    (deploy_env / 'firebase.json').write_text('{"firestore":{"rules":"config/missing.rules"}}')
    (deploy_env / 'firestore.rules').write_text('unused')
    error = _selected_failure(deploy_env, capsys, monkeypatch, 'firebase.rules.deploy',
                              '[firebase]\nrules=true\ndeploy=["firestore:rules"]')
    assert 'config/missing.rules' in error['message']


def test_a_preset_selected_step_without_its_table_does_not_stop_deploy(capsys, deploy_env, monkeypatch):
    root = deploy_env
    (root / 'mkit.toml').write_text(
        'requires=">=0.9.0"\n[app]\nname = "App"\nkind = "flutter"\npackage = "com.app"\n[play]\n'
        '[use]\npreset="full-v1"\nexclude=["release.git","release.checks"]\n')
    _git(root, 'add', 'mkit.toml')
    _git(root, 'commit', '-q', '-m', 'select everything')
    from mkit.commands import release
    monkeypatch.setattr(release, 'feature_ready', lambda *a, **k: pytest.fail('step without a table'))
    monkeypatch.setattr(release, '_check_notification', lambda ctx: pytest.fail('notify without a table'))
    calls = _spy_deploy(monkeypatch)
    code, data = _deploy_json(capsys, root)
    assert data['ok'] and code == 0 and calls == ['build', 'upload']
    assert not data['skipped']


def test_a_misspelled_firebase_setting_stops_deploy_before_anything_happens(capsys, deploy_env, monkeypatch):
    root = deploy_env
    (root / 'mkit.toml').write_text(
        'requires=">=0.9.0"\n[app]\nname = "App"\nkind = "flutter"\npackage = "com.app"\n[play]\n'
        '[firebase]\nrule = true\n[use]\npreset="full-v1"\nexclude=["release.git","release.checks"]\n')
    _git(root, 'add', 'mkit.toml')
    _git(root, 'commit', '-q', '-m', 'select everything')
    before = _log(root)
    calls = _spy_deploy(monkeypatch)
    code, data = _deploy_json(capsys, root)
    assert not data['ok'] and code == 2 and 'firebase.rules' in data['error']['message']
    assert not calls and _log(root) == before


# ------------------------------------------------------------------ production countries

NO_COUNTRIES = {'countries': [], 'restOfWorld': False}


def _promote_events(capsys, root, *extra):
    code = cli.main(['--project', str(root), 'promote', 'prod', '--yes', '--confirm', 'com.app', *extra])
    captured = capsys.readouterr()
    finish = next((json.loads(line) for line in captured.err.splitlines() if '"finish"' in line), {})
    return code, json.loads(captured.out), finish.get('message')


def test_promote_stops_with_exit_6_when_production_has_no_countries(tmp_path, isolated, monkeypatch, capsys):
    fake = FakePlay(_internal(), countries=NO_COUNTRIES)
    root = _promote_env(tmp_path, isolated, monkeypatch, fake)
    code, data, _ = _promote_events(capsys, root)
    assert code == 6 and data['error']['code'] == 'PRODUCTION_NO_COUNTRIES', data
    assert 'Countries / regions' in data['error']['hint'] and 'permission' in data['error']['hint']
    assert fake.committed == [] and fake.commit_calls == 0


def test_promote_goes_live_when_production_has_countries(tmp_path, isolated, monkeypatch, capsys):
    fake = FakePlay(_internal())                     # some countries
    root = _promote_env(tmp_path, isolated, monkeypatch, fake)
    code, data, message = _promote_events(capsys, root)
    assert code == 0 and fake.countries_reads == 1 and data['result']['sent_for_review'] is False, data
    assert message == '1.4.1 (43) live on production'


def test_a_closed_track_promote_does_not_read_the_production_countries(tmp_path, isolated, monkeypatch, capsys):
    fake = FakePlay({**_internal(), 'alpha': []}, countries=NO_COUNTRIES)
    root = _promote_env(tmp_path, isolated, monkeypatch, fake)
    assert cli.main(['--project', str(root), 'promote', 'closed', '--yes', '--confirm', 'com.app']) == 0
    assert fake.countries_reads == 0


def test_a_no_countries_403_at_commit_is_exit_6(tmp_path, isolated, monkeypatch, capsys):
    """The answer Play gives when the check above could not read the countries."""
    fake = FakePlay(_internal(), no_countries_commit=True)
    root = _promote_env(tmp_path, isolated, monkeypatch, fake)
    code, data, _ = _promote_events(capsys, root)
    assert code == 6 and data['error']['code'] == 'PRODUCTION_NO_COUNTRIES', data
    assert 'Release in track targeting no countries' in data['error']['message']
    assert data['error']['code'] != 'PERMISSION_DENIED' and fake.committed == []


def test_a_dry_run_promote_warns_about_missing_countries(tmp_path, isolated, monkeypatch, capsys):
    fake = FakePlay(_internal(), countries=NO_COUNTRIES)
    root = _promote_env(tmp_path, isolated, monkeypatch, fake)
    code, data, message = _promote_events(capsys, root, '--dry-run')
    assert code == 0 and fake.committed == [], data
    assert any('targets no countries' in w for w in data['warnings'])
    assert message.endswith('validated for production')


def test_other_403s_stay_permission_errors(tmp_path, isolated, monkeypatch, capsys):
    from fakeplay import http_error
    fake = FakePlay(_internal())
    root = _promote_env(tmp_path, isolated, monkeypatch, fake)
    monkeypatch.setattr(fake, 'validate', lambda packageName, editId: (_ for _ in ()).throw(http_error(403, 'The caller does not have permission')))
    code, data, _ = _promote_events(capsys, root)
    assert code == 3 and data['error']['code'] == 'PERMISSION_DENIED'


def test_a_promote_after_changes_in_review_were_cancelled_says_sent_for_review(tmp_path, isolated, monkeypatch, capsys):
    fake = FakePlay(_internal(), in_review=True)
    root = _promote_env(tmp_path, isolated, monkeypatch, fake)
    code, data, message = _promote_events(capsys, root, '--in-review', 'cancel')
    assert code == 0 and message == '1.4.1 (43) sent for review'
