"""firebase play-sha and sha-add --play against the fake Play and a fake Firebase (never live)."""
import json
from pathlib import Path

import pytest

from mkit import cli
from mkit.cloud import auth, fbproject, playsigning
from mkit.commands import firebase_cmds

from fakeplay import FakePlay

SHA1 = 'AA' * 20
SHA256 = '0123456789ABCDEF' * 4
PRETTY1 = ':'.join(['AA'] * 20)
PRETTY256 = ':'.join(['01', '23', '45', '67', '89', 'AB', 'CD', 'EF'] * 4)

APKSIGNER = """Signer #1 certificate DN: CN=Android, O=Google Inc., C=US
Signer #1 certificate SHA-256 digest: {sha256}
Signer #1 certificate SHA-1 digest: {sha1}
Signer #1 certificate MD5 digest: 00112233445566778899aabbccddeeff
"""


def play(codes=(7, 9)):
    return FakePlay(bundle_codes=codes, generated={
        9: [{'certificateSha256Hash': SHA256.lower(),
             'generatedSplitApks': [{'downloadId': 'split-1', 'moduleName': 'base'}],
             'generatedUniversalApk': {'downloadId': 'uni-1'}}],
        7: [{'certificateSha256Hash': SHA256.lower(),
             'generatedStandaloneApks': [{'downloadId': 'stand-7'}]}]},
        apks={'uni-1': b'apk-uni', 'split-1': b'apk-split', 'stand-7': b'apk-stand'})


class Certs:
    """Stands in for apksigner: records the downloaded file and answers with fixed fingerprints."""

    def __init__(self, sha1=SHA1.lower(), sha256=SHA256.lower()):
        self.found = {'sha1': sha1, 'sha256': sha256}
        self.paths, self.bytes = [], []

    def __call__(self, project, apk):
        self.paths.append(Path(apk))
        self.bytes.append(Path(apk).read_bytes())
        return dict(self.found)


class FakeFirebase:
    def __init__(self, certs=()):
        self.certs = list(certs)
        self.added = []

    def sha_list(self, ctx):
        return {'appId': '1:2:android:3', 'packageName': 'com.example.demo'}, list(self.certs)

    def sha_add(self, ctx, sha, package=None):
        clean = sha.replace(':', '').lower()
        cert_type = {40: 'SHA_1', 64: 'SHA_256'}[len(clean)]
        have = any(c['shaHash'] == clean for c in self.certs)
        if not have:
            self.certs.append({'shaHash': clean, 'certType': cert_type})
            self.added.append(clean)
        return {'shaHash': clean, 'certType': cert_type, 'changed': not have}


@pytest.fixture
def env(monkeypatch, project, tmp_path):
    fake = play()
    certs = Certs()
    firebase = FakeFirebase()
    monkeypatch.setattr(auth, 'play', lambda ctx, timeout=None: fake)
    monkeypatch.setattr(playsigning, 'apk_certificate', certs)
    monkeypatch.setattr(fbproject, 'sha_list', firebase.sha_list)
    monkeypatch.setattr(fbproject, 'sha_add', firebase.sha_add)
    monkeypatch.setattr(firebase_cmds, '_write_config',
                        lambda ctx, out=None: (tmp_path / 'google-services.json', True))

    class Env:
        pass
    e = Env()
    e.play, e.certs, e.firebase, e.project = fake, certs, firebase, project
    return e


def run(capsys, env, *args):
    code = cli.main(['--project', str(env.project), *args])
    return code, json.loads(capsys.readouterr().out)


def test_parses_apksigner_output():
    found = playsigning.parse_apksigner(APKSIGNER.format(sha1='ab' * 20, sha256='cd' * 32))
    assert found == {'sha1': 'ab' * 20, 'sha256': 'cd' * 32}
    assert playsigning.parse_apksigner('nothing here') == {}


def test_play_sha_reads_the_newest_bundle_and_cleans_up(capsys, env):
    code, data = run(capsys, env, 'firebase', 'play-sha')
    assert code == 0
    result = data['result']
    assert result['versionCode'] == 9 and result['appId'] == '1:2:android:3'
    assert result['keys'] == [{'sha1': PRETTY1, 'sha256': PRETTY256, 'apk': 'universal',
                               'sha1_registered': False, 'sha256_registered': False}]
    assert env.play.downloads == ['uni-1'] and env.certs.bytes == [b'apk-uni']
    assert not env.certs.paths[0].exists() and not env.certs.paths[0].parent.exists()
    assert env.firebase.added == []


def test_play_sha_marks_what_firebase_already_has(capsys, env):
    env.firebase.certs.append({'shaHash': SHA256.lower(), 'certType': 'SHA_256'})
    _, data = run(capsys, env, 'firebase', 'play-sha')
    key = data['result']['keys'][0]
    assert key['sha256_registered'] is True and key['sha1_registered'] is False


def test_play_sha_takes_a_version_code_and_falls_back_to_a_standalone_apk(capsys, env):
    code, data = run(capsys, env, 'firebase', 'play-sha', '--version-code', '7')
    assert code == 0
    assert data['result']['versionCode'] == 7 and data['result']['keys'][0]['apk'] == 'standalone'
    assert env.play.downloads == ['stand-7']


def test_play_sha_without_generated_apks_is_not_found(capsys, env):
    code, data = run(capsys, env, 'firebase', 'play-sha', '--version-code', '3')
    assert code == 4 and 'no APKs for versionCode 3' in data['error']['message']


def test_play_sha_with_no_bundle_is_not_found(capsys, env):
    env.play.bundle_codes.clear()
    code, data = run(capsys, env, 'firebase', 'play-sha')
    assert code == 4 and 'no bundle' in data['error']['message']


def test_a_certificate_that_is_not_the_one_play_reports_is_refused(capsys, env):
    env.certs.found['sha256'] = 'ff' * 32
    code, data = run(capsys, env, 'firebase', 'play-sha')
    assert code == 1 and data['error']['code'] == 'CERT_MISMATCH'


def test_sha_add_play_registers_only_what_is_missing(capsys, env):
    env.firebase.certs.append({'shaHash': SHA1.lower(), 'certType': 'SHA_1'})
    code, data = run(capsys, env, 'firebase', 'sha-add', '--play')
    assert code == 0
    result = data['result']
    assert env.firebase.added == [SHA256.lower()]
    assert [(c['certType'], c['changed']) for c in result['certificates']] == [('SHA_1', False), ('SHA_256', True)]
    assert result['changed'] is True and result['config_changed'] is True and result['versionCode'] == 9
    code, data = run(capsys, env, 'firebase', 'sha-add', '--play')
    assert code == 0 and data['result']['changed'] is False and env.firebase.added == [SHA256.lower()]


def test_plain_sha_add_still_works_and_needs_one_of_the_two(capsys, env):
    code, data = run(capsys, env, 'firebase', 'sha-add', SHA1)
    assert code == 0 and data['result']['certType'] == 'SHA_1' and env.play.downloads == []
    code, data = run(capsys, env, 'firebase', 'sha-add')
    assert code == 2
    code, data = run(capsys, env, 'firebase', 'sha-add', SHA1, '--play')
    assert code == 2


def test_the_new_commands_are_classified():
    from mkit.registry import REGISTRY
    assert REGISTRY['firebase play-sha'].risk == 'read'
    assert REGISTRY['firebase sha-add'].risk == 'write'


def test_apksigner_is_tried_again_for_older_platforms_when_a_newer_signature_block_cannot_be_read(
        monkeypatch, project, tmp_path):
    """Play's APKs carry a v3.2 post-quantum block; a JDK without ML-DSA makes apksigner print no certificate."""
    from mkit import toolchain
    calls = []

    def fake_run(cmd, env):
        calls.append(cmd)

        class Done:
            stderr = ''
            stdout = ('' if '--max-sdk-version' not in cmd
                      else APKSIGNER.format(sha1='ab' * 20, sha256='cd' * 32))
        return Done()
    monkeypatch.setattr(playsigning, '_run', fake_run)
    monkeypatch.setattr(toolchain, 'find_jdk', lambda project=None: str(tmp_path))
    monkeypatch.setattr(toolchain, 'sdk_tools', lambda root: {'apksigner': 'apksigner'})
    cfg = type('P', (), {'root': tmp_path})()
    assert playsigning.apk_certificate(cfg, tmp_path / 'x.apk') == {'sha1': 'ab' * 20, 'sha256': 'cd' * 32}
    assert len(calls) == 2 and '--max-sdk-version' in calls[1]
