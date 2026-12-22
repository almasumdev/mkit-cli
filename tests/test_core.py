import base64
import json
from pathlib import Path

import pytest

from mkit import cli, config, secrets
from mkit.errors import AUTH, NEEDS_CONFIRM, CredentialMissing, NeedsConfirm, NotFound


def b64(obj):
    return base64.b64encode(json.dumps(obj).encode()).decode()


def run(capsys, *argv):
    code = cli.main(list(argv))
    out = capsys.readouterr().out
    return code, json.loads(out)


# ------------------------------------------------------------------ config

def test_finds_project_from_subfolder(project):
    sub = project / 'lib' / 'deep'
    sub.mkdir(parents=True)
    assert config.find_root(sub) == project


def test_missing_project_is_not_found(tmp_path):
    with pytest.raises(NotFound):
        config.load(project=tmp_path)


def test_feature_switch_and_env_override(project, monkeypatch):
    p = config.load(project=project)
    assert p.has('play') and p.has('firebase') and not p.has('aso')
    assert p.package == 'com.example.demo'
    monkeypatch.setenv('MKIT_APP_PACKAGE', 'com.override')
    assert p.package == 'com.override'


def test_requires_newer_engine_refuses(project):
    (project / 'mkit.toml').write_text('requires = ">=99.0"\n', encoding='utf-8')
    with pytest.raises(Exception) as e:
        config.load(project=project)
    assert e.value.code == 'ENGINE_TOO_OLD'


def _launcher(sdk, usable=True):
    """The folder's flutter launcher for this platform: flutter.bat on Windows,
    an executable flutter elsewhere. usable=False leaves the wrong one."""
    (sdk / 'bin').mkdir(parents=True)
    if config.os.name == 'nt':
        name, mode = ('flutter.bat' if usable else 'flutter'), None
    else:
        name, mode = 'flutter', (0o755 if usable else 0o644)
    path = sdk / 'bin' / name
    path.write_text('#!/bin/sh\n', encoding='utf-8')
    if mode is not None:
        path.chmod(mode)


def test_flutter_sdk_pin_without_this_platforms_launcher_refuses(tmp_path):
    sdk = tmp_path / 'flutter-x'
    _launcher(sdk, usable=False)      # bin/flutter on Windows, a non-executable one elsewhere
    root = tmp_path / 'app'
    root.mkdir()
    (root / 'mkit.toml').write_text(
        f'[app]\nkind = "flutter"\nflutter_sdk = "{sdk.as_posix()}"\n', encoding='utf-8')
    with pytest.raises(Exception) as e:
        config.load(project=root)
    assert e.value.code == 'BAD_CONFIG'


def test_flutter_sdk_pin_goes_first_on_path(tmp_path, monkeypatch):
    sdk = tmp_path / 'flutter-x'
    _launcher(sdk)
    root = tmp_path / 'app'
    root.mkdir()
    (root / 'mkit.toml').write_text(
        f'[app]\nname = "Demo"\nkind = "flutter"\npackage = "com.example.demo"\n'
        f'flutter_sdk = "{sdk.as_posix()}"\n', encoding='utf-8')
    monkeypatch.setenv('PATH', '/usr/bin')
    config.load(project=root)
    assert config.os.environ['PATH'].split(config.os.pathsep)[0] == str(sdk / 'bin')


def test_flutter_sdk_pin_without_flutter_refuses(tmp_path):
    root = tmp_path / 'app'
    root.mkdir()
    (root / 'mkit.toml').write_text(
        f'[app]\nkind = "flutter"\nflutter_sdk = "{(tmp_path / "nope").as_posix()}"\n', encoding='utf-8')
    with pytest.raises(Exception) as e:
        config.load(project=root)
    assert e.value.code == 'BAD_CONFIG'


def _flutter_app(tmp_path, extra):
    root = tmp_path / 'app'
    root.mkdir()
    (root / 'mkit.toml').write_text(
        '[app]\nname = "Demo"\nkind = "flutter"\npackage = "com.example.demo"\n' + extra, encoding='utf-8')
    from mkit import kinds
    return kinds.Flutter(config.load(project=root))


def test_dart_defines_reach_gradle_and_xcode(tmp_path, monkeypatch):
    from mkit import kinds
    monkeypatch.setattr(kinds, 'defines_in_file', lambda: False)
    import base64
    kind = _flutter_app(tmp_path, 'dart_defines = { API_URL = "https://api.example.com/v1?a=1,b", FAKE = false }\n')
    assert kind.dart_defines() == ['API_URL=https://api.example.com/v1?a=1,b', 'FAKE=false']
    (arg,) = kind.gradle_args()
    assert arg.startswith('-Pdart-defines=')
    decoded = [base64.b64decode(p).decode() for p in arg.split('=', 1)[1].split(',')]
    assert decoded == kind.dart_defines()
    with kind.define_flags() as flags:
        assert flags == ['--dart-define=API_URL=https://api.example.com/v1?a=1,b', '--dart-define=FAKE=false']


def test_no_dart_defines_adds_nothing(tmp_path):
    kind = _flutter_app(tmp_path, '')
    with kind.define_flags() as flags:
        assert kind.gradle_args() == [] and flags == []


def test_bad_dart_defines_refuse(tmp_path):
    for n, bad in enumerate(('dart_defines = "API=x"\n', 'dart_defines = { "bad key" = "x" }\n',
                             'dart_defines = { API = ["x"] }\n')):
        sub = tmp_path / f'case{n}'; sub.mkdir()
        kind = _flutter_app(sub, bad)
        with pytest.raises(Exception) as e:
            kind.dart_defines()
        assert e.value.code == 'BAD_CONFIG'


def test_dart_defines_go_through_a_json_file_where_a_shell_would_split_them(tmp_path, monkeypatch):
    from mkit import kinds
    kind = _flutter_app(tmp_path, 'dart_defines = { API_URL = "https://x/?a=1&b=2", N = 3 }\n')
    monkeypatch.setattr(kinds, 'defines_in_file', lambda: True)
    with kind.define_flags() as flags:
        (flag,) = flags
        assert flag.startswith('--dart-define-from-file=')
        path = Path(flag.split('=', 1)[1])
        assert json.loads(path.read_text(encoding='utf-8')) == {'API_URL': 'https://x/?a=1&b=2', 'N': '3'}
    assert not path.exists()


def test_the_defines_file_is_removed_when_the_build_fails(tmp_path, monkeypatch):
    from mkit import kinds
    kind = _flutter_app(tmp_path, 'dart_defines = { A = "1" }\n')
    monkeypatch.setattr(kinds, 'defines_in_file', lambda: True)
    with pytest.raises(RuntimeError):
        with kind.define_flags() as flags:
            path = Path(flags[0].split('=', 1)[1])
            raise RuntimeError('build failed')
    assert not path.exists()


def test_gradle_gets_defines_as_one_shell_safe_property(tmp_path):
    import re
    kind = _flutter_app(tmp_path, 'dart_defines = { API_URL = "https://x/?a=1&b=2;c=%d|e" }\n')
    (arg,) = kind.gradle_args()
    assert re.fullmatch(r'-Pdart-defines=[A-Za-z0-9+/=,]+', arg)


@pytest.mark.parametrize('tasks, gets', [
    ([':app:assembleRelease'], True), (['clean'], True), ([':app:bundleRelease', '--info'], True),
    ([':app:connectedDebugAndroidTest'], False), ([':app:testDebugUnitTest'], False), (['test'], False),
    ([':app:assembleDebug', ':app:testDebugUnitTest'], False), (['connectedCheck'], True)])
def test_gradle_test_tasks_get_no_defines(tmp_path, tasks, gets):
    kind = _flutter_app(tmp_path, 'dart_defines = { A = "1" }\n')
    assert bool(kind.gradle_args_for(tasks)) is gets


def test_the_pinned_flutter_sdk_reaches_gradle_through_local_properties(tmp_path, monkeypatch):
    sdk = tmp_path / 'flutter-x'
    _launcher(sdk)
    monkeypatch.setenv('PATH', '/usr/bin')
    kind = _flutter_app(tmp_path, f'flutter_sdk = "{sdk.as_posix()}"\n')
    props = kind.root / 'android' / 'local.properties'
    props.parent.mkdir()
    props.write_text('sdk.dir=C\\:\\Android\\Sdk\nflutter.sdk=/old/flutter\nflutter.versionCode=3\n', encoding='utf-8')
    kind.pin_flutter_sdk_for_gradle()
    lines = props.read_text(encoding='utf-8').splitlines()
    assert lines[0] == 'sdk.dir=C\\:\\Android\\Sdk' and lines[2] == 'flutter.versionCode=3'
    assert lines[1] == 'flutter.sdk=' + str(sdk).replace('\\', '\\\\')
    kind.pin_flutter_sdk_for_gradle()
    assert props.read_text(encoding='utf-8').splitlines() == lines


def test_nothing_is_written_to_local_properties_without_a_pin(tmp_path, monkeypatch):
    monkeypatch.setenv('PATH', '/usr/bin')
    kind = _flutter_app(tmp_path, '')
    (kind.root / 'android').mkdir()
    kind.pin_flutter_sdk_for_gradle()
    assert not (kind.root / 'android' / 'local.properties').exists()


# ------------------------------------------------------------------ secrets

def test_project_env_beats_user_env(project, isolated):
    (isolated / '.env').write_text(f'MKIT_TELEGRAM_JSON_BASE64={b64({"bot_token": "user-token-123", "chat_id": 1})}\n')
    (project / '.env').write_text(f'MKIT_TELEGRAM_JSON_BASE64={b64({"bot_token": "project-token-123", "chat_id": 2})}\n')
    s = secrets.Secrets(project)
    assert s.json('TELEGRAM')['chat_id'] == 2


def test_unprefixed_alias_and_file_form(project, tmp_path):
    key = tmp_path / 'sa.json'
    key.write_text(json.dumps({'client_email': 'a@b', 'private_key': 'PRIVATE-KEY-VALUE'}))
    (project / '.env').write_text(f'FIREBASE_SERVICE_ACCOUNT_FILE={key}\n')
    s = secrets.Secrets(project)
    assert s.json('FIREBASE_SERVICE_ACCOUNT')['client_email'] == 'a@b'


def test_missing_credential_names_the_key(project):
    with pytest.raises(CredentialMissing) as e:
        secrets.Secrets(project).json('PLAY_SERVICE_ACCOUNT')
    assert 'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64' in e.value.hint
    assert e.value.exit_code == AUTH


def test_secret_values_are_redacted(project):
    (project / '.env').write_text(
        f'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64={b64({"private_key": "SUPER-SECRET-KEY", "client_email": "x@y"})}\n')
    secrets.Secrets(project).json('PLAY_SERVICE_ACCOUNT')
    assert 'SUPER-SECRET-KEY' not in secrets.redact('leaked SUPER-SECRET-KEY here')


# ------------------------------------------------------------------ cli contract

def test_commands_json_lists_risk_and_schema(capsys):
    code, data = run(capsys, 'commands', '--json')
    assert code == 0 and data['ok']
    names = {c['name']: c for c in data['result']['commands']}
    assert names['init']['risk'] == 'write'
    assert 'properties' in names['init']['input']


def test_doctor_separates_unconfigured_from_broken(capsys, project):
    """A store command with nowhere to read from is a note, not a problem.

    An app with no in-app purchases has no products file on purpose, and an
    earlier version of this check called that broken - along with telling two
    apps their art was unconfigured when `art_dir` had simply defaulted.
    """
    (project / 'mkit.toml').write_text(
        'requires = ">=0.1"\n[app]\nname = "Demo"\nkind = "flutter"\n'
        'package = "com.example.demo"\n[store]\nwhatsnew_dir = "distribution/whatsnew"\n'
        'datasafety = "store/ds.csv"\n', encoding='utf-8')
    _, data = run(capsys, '--project', str(project), 'doctor')
    notes = data['result']['unavailable']
    assert any('products' in n for n in notes)
    assert not any('products' in p for p in data['result']['problems'])
    # The keys that fall back to a default are never reported at all.
    assert not any('art_dir' in n or 'listing_dir' in n or 'icon' in n for n in notes)


def test_doctor_reports_missing_credentials(capsys, project):
    code, data = run(capsys, '--project', str(project), 'doctor')
    features = {f['feature']: f['status'] for f in data['result']['features']}
    assert features['play'] == 'broken' and features['aso'] == 'off'
    assert code == 1


def test_unknown_schema_is_exit_4(capsys):
    code, data = run(capsys, 'schema', 'no-such-thing')
    assert code == 4 and data['error']['code'] == 'NOT_FOUND'


def test_init_detects_flutter(capsys, tmp_path):
    root = tmp_path / 'my_app'
    (root / 'android' / 'app').mkdir(parents=True)
    (root / 'pubspec.yaml').write_text('name: my_app\nversion: 1.0.0+1\n')
    (root / 'android' / 'app' / 'build.gradle.kts').write_text('applicationId = "com.x.my_app"\n')
    code, data = run(capsys, 'init', str(root))
    assert code == 0
    assert data['result']['kind'] == 'flutter' and data['result']['package'] == 'com.x.my_app'
    assert (root / 'mkit.toml').is_file() and '.env' in (root / '.gitignore').read_text()
    assert b'\r\n' in (root / 'mkit.bat').read_bytes()


def test_init_leaves_an_env_skeleton(capsys, tmp_path):
    """The .env is where everybody gets stuck: which keys, what format, from where."""
    root = tmp_path / 'app'
    (root / 'android' / 'app').mkdir(parents=True)
    (root / 'pubspec.yaml').write_text('name: app\nversion: 1.0.0+1\n')
    run(capsys, 'init', str(root))
    env = (root / '.env').read_text()
    assert 'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64' in env
    # Commented out, so a half-filled .env never looks like a configured one.
    assert env.count('\n# MKIT_') == 4


def test_init_never_overwrites_a_real_env(capsys, tmp_path):
    """Not even with --force: that file holds the only copy of someone's keys."""
    root = tmp_path / 'app'
    (root / 'android' / 'app').mkdir(parents=True)
    (root / 'pubspec.yaml').write_text('name: app\nversion: 1.0.0+1\n')
    (root / '.env').write_text('MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64=real-key\n')
    run(capsys, 'init', str(root), '--force')
    assert (root / '.env').read_text() == 'MKIT_PLAY_SERVICE_ACCOUNT_JSON_BASE64=real-key\n'


def test_self_update_on_a_package_install_names_the_command(capsys, monkeypatch):
    """A PyPI install cannot replace its own running mkit.exe, so it says what to run.

    It used to tell everyone to reinstall from "<path to the mkit repo>", which
    is a repo a package user has never had.
    """
    from mkit.commands import selfcmd
    monkeypatch.setattr(selfcmd, 'engine_repo', lambda: None)
    code, data = run(capsys, 'self', 'update')
    assert code == 0
    assert data['result']['changed'] is False
    assert data['result']['upgrade_command'].endswith('mkit-cli')


def test_upgrade_command_follows_the_manager_that_installed_it():
    from mkit.commands.selfcmd import upgrade_command
    assert upgrade_command(r'C:\Users\a\AppData\Roaming\uv\tools\mkit-cli\Scripts\python.exe') \
        == 'uv tool upgrade mkit-cli'
    assert upgrade_command('/home/a/.local/share/pipx/venvs/mkit-cli/bin/python') == 'pipx upgrade mkit-cli'
    assert upgrade_command('/usr/bin/python3') == 'pip install --upgrade mkit-cli'


def test_self_status_on_a_package_install_reports_a_newer_release(capsys, monkeypatch):
    from mkit.commands import selfcmd
    monkeypatch.setattr(selfcmd, 'engine_repo', lambda: None)
    monkeypatch.setattr(selfcmd, 'latest_on_pypi', lambda timeout=4: '99.0.0')
    _, data = run(capsys, 'self', 'status')
    assert data['result']['install'] == 'package'
    assert data['result']['outdated'] is True


def test_self_status_offline_is_not_an_error(capsys, monkeypatch):
    from mkit.commands import selfcmd
    monkeypatch.setattr(selfcmd, 'engine_repo', lambda: None)
    monkeypatch.setattr(selfcmd, 'latest_on_pypi', lambda timeout=4: None)
    code, data = run(capsys, 'self', 'status')
    assert code == 0 and data['result']['outdated'] is False


def test_self_status_on_a_branch_never_pushed(capsys, monkeypatch, tmp_path):
    """git answers "no upstream configured" in the output it was asked to count,
    and that used to crash self status on every new branch."""
    import subprocess
    from mkit.commands import selfcmd
    repo = tmp_path / 'engine'
    repo.mkdir()
    for args in (('init', '-q', '-b', 'feature'), ('-c', 'user.email=t@t', '-c', 'user.name=t',
                                                    'commit', '-q', '--allow-empty', '-m', 'x')):
        subprocess.run(['git', *args], cwd=repo, check=True, capture_output=True)
    monkeypatch.setattr(selfcmd, 'engine_repo', lambda: repo)
    code, data = run(capsys, 'self', 'status')
    assert code == 0, data
    assert data['result']['upstream'] is None
    assert data['result']['behind'] == 0 and data['result']['ahead'] == 0


def test_init_dry_run_writes_nothing(capsys, tmp_path):
    """Reported by a user: --dry-run created every file it was meant to preview."""
    root = tmp_path / 'app'
    (root / 'android' / 'app').mkdir(parents=True)
    (root / 'pubspec.yaml').write_text('name: app\nversion: 1.0.0+1\n')
    code, data = run(capsys, 'init', str(root), '--dry-run')
    assert code == 0
    assert sorted(p.name for p in root.iterdir()) == ['android', 'pubspec.yaml']
    assert 'mkit.toml' in data['result']['written']


def test_bump_dry_run_changes_nothing(capsys, project):
    pubspec = project / 'pubspec.yaml'
    pubspec.write_text('name: demo\nversion: 1.4.2+7\n', encoding='utf-8')
    code, data = run(capsys, '--project', str(project), 'bump', 'minor', '--dry-run')
    assert code == 0
    assert data['result']['to'] == {'versionName': '1.5.0', 'versionCode': 8}
    assert pubspec.read_text(encoding='utf-8') == 'name: demo\nversion: 1.4.2+7\n'


def test_dry_run_is_refused_where_it_cannot_be_honoured(capsys, project):
    """A dry run that quietly makes the change is worse than none: say so, do nothing."""
    code, data = run(capsys, '--project', str(project), '--dry-run', 'remoteconfig', 'pull')
    assert code == 2
    assert data['error']['code'] == 'NO_DRY_RUN'


# ------------------------------------------------------------------ safety

class _Ctx:
    def __init__(self, project, **kw):
        from mkit.output import Output
        self.project = project
        self.out = kw.get('out') or Output(mode='json')
        self.command = kw.get('command', '')
        self.dry_run = kw.get('dry_run', False)
        self.yes = kw.get('yes', False)
        self.confirm = kw.get('confirm')


def test_publish_without_confirm_refuses_off_terminal(project):
    from mkit import safety
    p = config.load(project=project)
    with pytest.raises(NeedsConfirm) as e:
        safety.confirm(_Ctx(p), 'deploy')
    assert e.value.exit_code == NEEDS_CONFIRM


def test_no_prompt_skips_typing_only_at_a_terminal(project, isolated, monkeypatch):
    from mkit import safety
    from mkit.output import Output
    (isolated / 'config.toml').write_text('[safety]\nno_prompt = ["deploy"]\n', encoding='utf-8')
    p = config.load(project=project)
    asked = []
    monkeypatch.setattr('builtins.input', lambda prompt: asked.append(prompt) or 'Demo')

    # Off a terminal the setting changes nothing: still refused.
    with pytest.raises(NeedsConfirm):
        safety.confirm(_Ctx(p, command='deploy'), 'deploy')

    monkeypatch.setattr('sys.stdin.isatty', lambda: True)
    monkeypatch.setattr('sys.stdout.isatty', lambda: True)
    human = Output(mode='human')
    safety.confirm(_Ctx(p, command='deploy', out=human), 'deploy')
    assert asked == []
    safety.confirm(_Ctx(p, command='promote', out=human), 'promote')
    assert len(asked) == 1


def test_confirm_must_name_this_package(project):
    from mkit import safety
    p = config.load(project=project)
    with pytest.raises(NeedsConfirm):
        safety.confirm(_Ctx(p, yes=True, confirm='com.other.app'), 'deploy')
    safety.confirm(_Ctx(p, yes=True, confirm='com.example.demo'), 'deploy')
    safety.confirm(_Ctx(p, dry_run=True), 'deploy')


# ------------------------------------------------------------------ proc.stream

def _echo_then_exit(lines, code):
    """A tool that prints [lines] and exits [code], so the exit path can be tested
    without a real firebase CLI."""
    import sys
    body = '; '.join(f'print({line!r})' for line in lines)
    return [sys.executable, '-c', f'{body}; raise SystemExit({code})']


def test_stream_raises_when_a_tool_fails(isolated):
    from mkit import proc
    from mkit.proc import ToolFailed
    with pytest.raises(ToolFailed):
        proc.stream(_echo_then_exit(['building', 'it broke'], 2), 'fake tool', quiet=True)


def test_stream_accepts_a_tool_that_finished_then_exited_nonzero(isolated):
    """firebase deploy posts an analytics event after the deploy and exits 2 when that
    call times out. The rules are live by then, so the exit code must not undo them."""
    from mkit import proc
    tail = proc.stream(
        _echo_then_exit(['Deploy complete!', 'Error: An unexpected error has occurred.'], 2),
        'firebase deploy', quiet=True, done_marker='Deploy complete!')
    assert 'Deploy complete!' in tail


def test_stream_still_fails_when_the_marker_never_appears(isolated):
    from mkit import proc
    from mkit.proc import ToolFailed
    with pytest.raises(ToolFailed):
        proc.stream(_echo_then_exit(['deploying', 'Error: permission denied'], 1),
                    'firebase deploy', quiet=True, done_marker='Deploy complete!')
