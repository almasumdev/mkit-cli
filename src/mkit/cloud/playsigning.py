"""The key Google Play signs an app's installs with (Play App Signing).

Firebase only trusts Google sign-in on a Play-installed build once it knows
that key's SHA-1 and SHA-256, and Play Console is the only place that lists
them. The API gives the SHA-256 of every signing key in `generatedapks.list`;
it gives no SHA-1, so one generated APK per key is downloaded to a temporary
folder and its certificate read with apksigner (keytool when the SDK has no
apksigner). The APK is deleted straight after.
"""
import os
import re
import subprocess
import tempfile
from pathlib import Path

from .. import safe_env, toolchain
from ..errors import MkitError, NotFound
from . import auth


def plain(sha):
    """A fingerprint as lowercase hex without colons, the form Firebase stores."""
    return re.sub(r'[^0-9a-fA-F]', '', sha or '').lower()


def pretty(sha):
    """A fingerprint as upper case pairs with colons, the form Play Console shows."""
    clean = plain(sha).upper()
    return ':'.join(clean[i:i + 2] for i in range(0, len(clean), 2))


def newest_version_code(ctx, svc=None):
    """The highest versionCode of any bundle uploaded to this app."""
    from googleapiclient.errors import HttpError

    from .play import Edit
    try:
        with Edit(ctx, svc) as edit:
            resp = edit.call(lambda e, p, i: e.bundles().list(packageName=p, editId=i), 'list bundles')
    except HttpError as e:
        raise auth.translate(e, 'Play') from None
    codes = [int(b['versionCode']) for b in resp.get('bundles', []) or []]
    if not codes:
        raise NotFound('no bundle has been uploaded to this app yet',
                       hint='Upload one first, or name a version with --version-code.')
    return max(codes)


def _download_id(entry):
    """(kind, downloadId) of the APK to read: the universal one, else a standalone, else a split."""
    universal = (entry.get('generatedUniversalApk') or {}).get('downloadId')
    if universal:
        return 'universal', universal
    for kind, field in (('standalone', 'generatedStandaloneApks'), ('split', 'generatedSplitApks')):
        for apk in entry.get(field) or []:
            if apk.get('downloadId'):
                return kind, apk['downloadId']
    return None, None


def parse_apksigner(text):
    """{sha1, sha256} (lowercase hex) of the first signer in `apksigner verify --print-certs` output."""
    found = {}
    for label, key in (('SHA-1', 'sha1'), ('SHA-256', 'sha256')):
        m = re.search(rf'certificate {label} digest:\s*([0-9A-Fa-f:]+)', text)
        if m:
            found[key] = plain(m.group(1))
    return found


def _run(cmd, env):
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=env,
                              encoding='utf-8', errors='replace')
    except OSError as e:
        raise MkitError(f'could not run {Path(cmd[0]).name}: {e.strerror}', code='TOOL_MISSING') from e
    return done


def apk_certificate(project, apk):
    """{sha1, sha256} (lowercase hex) of the certificate an APK is signed with."""
    from . import fbproject
    env = safe_env.build_env(None, JAVA_HOME=str(toolchain.find_jdk(project)))
    try:
        signer = toolchain.sdk_tools(project.root)['apksigner']
    except MkitError:
        signer = None
    if signer:
        # Play adds a post-quantum (v3.2) signature block that a JDK without ML-DSA cannot check, and
        # apksigner then prints no certificate at all. The certificate is the same in every block, so
        # the second try verifies only for platforms before it.
        for extra in ([], ['--max-sdk-version', '34']):
            done = _run([signer, 'verify', *extra, '--print-certs', str(apk)], env)
            found = parse_apksigner(done.stdout or '')
            if found.get('sha1') and found.get('sha256'):
                return found
    jdk = Path(toolchain.find_jdk(project))
    keytool = jdk / 'bin' / ('keytool.exe' if os.name == 'nt' else 'keytool')
    done = _run([str(keytool), '-printcert', '-jarfile', str(apk)], env)
    found = {k.lower().replace('_', ''): plain(v)
             for k, v in fbproject.parse_fingerprints(done.stdout or '').items()}
    if found.get('sha1') and found.get('sha256'):
        return found
    raise MkitError('could not read the signing certificate from the downloaded APK',
                    code='CERT_UNREADABLE', hint='Install Android SDK build-tools (apksigner) or set '
                    'ANDROID_HOME, then run it again.',
                    lines=((done.stderr or done.stdout or '').strip().splitlines()[:4]))


def play_keys(ctx, version_code=None, svc=None, certificate=None):
    """Play's app signing keys for one bundle: {versionCode, keys: [{sha1, sha256, apk}]}, fingerprints
    in Play Console's own form (upper case pairs with colons). The newest uploaded bundle unless
    `version_code` is given. Read-only."""
    from googleapiclient.errors import HttpError
    certificate = certificate or apk_certificate
    package = ctx.project.get('play.package') or ctx.project.package
    svc = svc or auth.play(ctx)
    code = version_code or newest_version_code(ctx, svc)
    try:
        resp = auth.retry(lambda: svc.generatedapks().list(packageName=package, versionCode=code),
                          'list generated APKs')
    except HttpError as e:
        raise auth.translate(e, 'Play') from None
    entries = resp.get('generatedApks') or []
    if not entries:
        raise NotFound(f'Play made no APKs for versionCode {code}',
                       hint='That bundle is not signed by Play App Signing, or is too old. '
                            'Try --version-code with a recent one (`mkit status` lists them).')
    keys, seen = [], set()
    for entry in entries:
        api_sha256 = plain(entry.get('certificateSha256Hash'))
        if api_sha256 in seen:
            continue
        kind, download_id = _download_id(entry)
        if not download_id:
            continue
        seen.add(api_sha256)
        with tempfile.TemporaryDirectory(prefix='mkit-playsha-') as tmp:
            apk = Path(tmp) / 'play.apk'
            try:
                data = auth.retry(lambda: svc.generatedapks().download_media(
                    packageName=package, versionCode=code, downloadId=download_id), 'download APK')
            except HttpError as e:
                raise auth.translate(e, 'Play') from None
            apk.write_bytes(data)
            found = certificate(ctx.project, apk)
        if api_sha256 and found['sha256'] != api_sha256:
            raise MkitError('the downloaded APK is signed with a different key than Play reports',
                            code='CERT_MISMATCH',
                            hint='Run it again; if it repeats, copy the fingerprints from '
                                 'Play Console > Test and release > App signing.')
        keys.append({'sha1': pretty(found['sha1']), 'sha256': pretty(found['sha256']), 'apk': kind})
    if not keys:
        raise NotFound(f'Play listed no downloadable APK for versionCode {code}')
    return {'versionCode': code, 'keys': keys}
