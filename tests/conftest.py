import pytest


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    """No test reads the real ~/.mkit or a shell-level MKIT_* setting."""
    import os
    for key in list(os.environ):
        if key.startswith('MKIT_') or key.endswith('_JSON_BASE64'):
            monkeypatch.delenv(key, raising=False)
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('MKIT_HOME', str(home))
    monkeypatch.setenv('MKIT_OUTPUT', 'json')
    return home


@pytest.fixture
def project(tmp_path):
    root = tmp_path / 'app'
    root.mkdir()
    (root / 'mkit.toml').write_text(
        'requires = ">=0.1"\n[app]\nname = "Demo"\nkind = "flutter"\n'
        'package = "com.example.demo"\n[play]\n[firebase]\nrules = true\n',
        encoding='utf-8')
    return root


@pytest.fixture(scope='session')
def test_account():
    """An ephemeral signer for offline Google credential construction."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return {'client_email': 'test@example.invalid', 'project_id': 'demo',
            'token_uri': 'https://example.invalid/token',
            'private_key': key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                             serialization.NoEncryption()).decode()}


@pytest.fixture
def play_signer(monkeypatch, test_account):
    from mkit import cli
    from mkit.cloud import auth
    original = cli.Secrets.json
    monkeypatch.setattr(cli.Secrets, 'json', lambda self, key:
                        test_account if key == auth.PLAY else original(self, key))
