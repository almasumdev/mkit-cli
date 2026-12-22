"""App Store Connect: the app, TestFlight builds, review submission, reviews,
and the IPA upload.

One credential, from secrets.py:

    APP_STORE_CONNECT   an App Store Connect API team key, as JSON
                        {"key_id", "issuer_id", "private_key"}, private_key
                        being the text of the .p8 file. One per developer
                        account, so it normally lives in ~/.mkit/.env beside
                        the Play service account.

Everything but the upload goes through the REST API with a short-lived ES256
token. The IPA goes up through Xcode's own `xcrun altool`, which wants the key
as a .p8 file: it is written to a private temporary folder for that one call
and removed afterwards.

Two words Apple keeps apart and so does this module: a *build* is one uploaded
binary, numbered by CFBundleVersion (the +n of the pubspec version); a
*version* is what the App Store shows, CFBundleShortVersionString (the x.y.z).
TestFlight's internal testers get a build once Apple has processed it; the App
Store gets a version, with one build attached, after review.
"""
import base64
import json
import os
import re
import shutil
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .. import output, proc, safe_env, toolchain
from ..errors import Conflict, CredentialMissing, MkitError, NotFound, UsageError
from . import auth

SECRET = 'APP_STORE_CONNECT'
API = 'https://api.appstoreconnect.apple.com/v1'
# Apple refuses a token that lives longer than 20 minutes.
TOKEN_LIFETIME = 1200

WHATS_NEW_LIMIT = 4000
REPLY_LIMIT = 5970

# appVersionState values. A version in EDITABLE takes a new build and can be
# submitted; one in REVIEWING blocks a second submission until Apple is done.
EDITABLE = ('PREPARE_FOR_SUBMISSION', 'DEVELOPER_REJECTED', 'REJECTED', 'METADATA_REJECTED',
            'INVALID_BINARY')
REVIEWING = ('READY_FOR_REVIEW', 'WAITING_FOR_REVIEW', 'IN_REVIEW', 'WAITING_FOR_EXPORT_COMPLIANCE',
             'PENDING_APPLE_RELEASE', 'PROCESSING_FOR_DISTRIBUTION')
LIVE = ('READY_FOR_DISTRIBUTION', 'READY_FOR_SALE')
RELEASE_TYPES = {'after_approval': 'AFTER_APPROVAL', 'manual': 'MANUAL'}

# Play locale codes that App Store Connect spells differently.
LOCALE_ALIASES = {'zh-Hans': ('zh-CN', 'zh'), 'zh-Hant': ('zh-TW', 'zh-HK')}

# What altool says when this build number is already on App Store Connect.
_DUPLICATE = re.compile(r'previously uploaded|redundant binary|already been uploaded|'
                        r'DUPLICATE|bundle version must be higher', re.I)


def bundle_id(project):
    """The iOS bundle id. It often differs from the Android package (Apple
    allows no underscore): [appstore] bundle_id, else what the Xcode project
    signs the Runner target as."""
    from .. import kinds
    return kinds.for_project(project).ios_bundle_id()


def release_type(project):
    value = str(project.get('appstore.release', 'after_approval')).lower()
    if value not in RELEASE_TYPES:
        raise UsageError(f'[appstore] release = "{value}"; use one of {", ".join(RELEASE_TYPES)}',
                         code='BAD_CONFIG')
    return RELEASE_TYPES[value]


# ------------------------------------------------------------------ token

def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


def _pem(text):
    """The .p8 text, with its armour put back if it was stored without."""
    text = text.strip()
    if 'BEGIN' in text:
        return text
    body = '\n'.join(text[i:i + 64] for i in range(0, len(text), 64))
    return f'-----BEGIN PRIVATE KEY-----\n{body}\n-----END PRIVATE KEY-----'


def check_key(key):
    for field in ('key_id', 'issuer_id', 'private_key'):
        if not key.get(field):
            raise CredentialMissing(f'{SECRET} has no {field}',
                                    hint='The JSON needs key_id, issuer_id and private_key (the .p8 '
                                         'text), from App Store Connect > Users and Access > Integrations.',
                                    code=f'BAD_{SECRET}')


def token(key, now=None):
    """A signed JWT for the API: ES256, the key id in the header, Apple's audience."""
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
    check_key(key)
    now = int(now if now is not None else time.time())
    header = {'alg': 'ES256', 'kid': key['key_id'], 'typ': 'JWT'}
    claims = {'iss': key['issuer_id'], 'iat': now, 'exp': now + TOKEN_LIFETIME,
              'aud': 'appstoreconnect-v1'}
    signing = '.'.join(_b64(json.dumps(part, separators=(',', ':')).encode()) for part in (header, claims))
    try:
        private = serialization.load_pem_private_key(_pem(key['private_key']).encode(), password=None)
    except (ValueError, TypeError) as e:
        raise CredentialMissing(f'{SECRET} private_key is not a readable .p8 key ({type(e).__name__})',
                                hint='Paste the whole AuthKey_<id>.p8 file text into private_key.',
                                code=f'BAD_{SECRET}') from None
    if not isinstance(private, ec.EllipticCurvePrivateKey):
        raise CredentialMissing(f'{SECRET} private_key is not an App Store Connect (EC) key',
                                code=f'BAD_{SECRET}')
    r, s = decode_dss_signature(private.sign(signing.encode(), ec.ECDSA(hashes.SHA256())))
    return f'{signing}.{_b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))}'


# ------------------------------------------------------------------ client

def _transient():
    import requests
    return auth.TRANSIENT + (requests.exceptions.ConnectionError, requests.exceptions.Timeout)


def _errors(body):
    return [e for e in (body or {}).get('errors', []) if isinstance(e, dict)]


def translate(status, body, text, what):
    """An API failure as the MkitError a caller can branch on."""
    errors = _errors(body)
    details = [e.get('detail') or e.get('title') or e.get('code', '') for e in errors]
    message = '; '.join(d for d in details if d) or (text or '')[:300]
    lines = details[1:] if len(details) > 1 else None
    if status == 401:
        return CredentialMissing(f'App Store Connect refused the API key (401): {message}',
                                 hint=f'Check key_id, issuer_id and private_key in {SECRET}; a revoked '
                                      'key fails here too.', code='PERMISSION_DENIED')
    if status == 403:
        return CredentialMissing(f'App Store Connect: {what} is not allowed for this key (403): {message}',
                                 hint='Give the key the App Manager role in App Store Connect > Users '
                                      'and Access > Integrations.', code='PERMISSION_DENIED')
    if status == 404:
        return NotFound(f'App Store Connect: {what}: {message}')
    if status == 409:
        return Conflict(f'App Store Connect: {what}: {message}', code='ASC_CONFLICT', lines=lines)
    return MkitError(f'App Store Connect rejected {what} ({status}): {message}', code=f'HTTP_{status}',
                     retryable=status >= 500, lines=lines)


class Client:
    """One App Store Connect session: a token renewed before it runs out,
    retries on 5xx, 429 and dropped connections, and the app looked up once."""

    def __init__(self, ctx, session=None):
        self.ctx = ctx
        self.key = ctx.secrets.json(SECRET)
        check_key(self.key)
        if session is None:
            import requests
            session = requests.Session()
        self.session = session
        self._token, self._expires = None, 0
        self._app = None

    def _headers(self):
        if time.time() > self._expires - 60:
            self._token = token(self.key)
            self._expires = time.time() + TOKEN_LIFETIME
        return {'Authorization': f'Bearer {self._token}', 'Content-Type': 'application/json'}

    def request(self, method, path, params=None, body=None, what=None, tries=5):
        url = path if path.startswith('https://') else API + path
        what = what or f'{method} {path.split("?")[0]}'
        for attempt in range(tries):
            try:
                r = self.session.request(method, url, params=params, json=body,
                                         headers=self._headers(), timeout=60)
            except _transient() as error:
                if attempt == tries - 1:
                    raise MkitError(f'App Store Connect: {what}: {type(error).__name__}',
                                    code='NETWORK', retryable=True) from None
                reason = type(error).__name__
            else:
                if (r.status_code < 500 and r.status_code != 429) or attempt == tries - 1:
                    return self._result(r, what)
                reason = f'HTTP {r.status_code}'
            wait = 2 ** attempt
            output.out.warn(f'{what}: {reason}, retrying in {wait}s ({attempt + 1}/{tries - 1})')
            time.sleep(wait)

    @staticmethod
    def _result(r, what):
        try:
            body = r.json() if r.text else {}
        except ValueError:
            body = {}
        if r.status_code >= 400:
            raise translate(r.status_code, body, r.text, what)
        return body

    def get(self, path, params=None, what=None):
        return self.request('GET', path, params=params, what=what)

    def pages(self, path, params=None, limit=200, what=None):
        """Every item of a list, following `links.next`, up to `limit`.
        Returns (data, included)."""
        data, included = [], []
        body = self.get(path, params, what)
        while True:
            data += body.get('data', [])
            included += body.get('included', [])
            following = (body.get('links') or {}).get('next')
            if not following or len(data) >= limit:
                return data[:limit], included
            body = self.get(following, what=what)

    def create(self, kind, attributes=None, relationships=None, what=None):
        node = {'type': kind}
        if attributes:
            node['attributes'] = attributes
        if relationships:
            node['relationships'] = {name: {'data': {'type': t, 'id': i}}
                                     for name, (t, i) in relationships.items()}
        return self.request('POST', f'/{kind}', body={'data': node}, what=what)['data']

    def update(self, kind, ident, attributes, what=None):
        body = {'data': {'type': kind, 'id': ident, 'attributes': attributes}}
        return self.request('PATCH', f'/{kind}/{ident}', body=body, what=what).get('data')

    def app(self):
        """{"id", "name", "bundleId", "primaryLocale"} for this project's bundle id."""
        if self._app:
            return self._app
        wanted = bundle_id(self.ctx.project)
        found = self.get('/apps', {'filter[bundleId]': wanted, 'limit': 50}, 'find the app')['data']
        match = next((a for a in found if a['attributes'].get('bundleId') == wanted), None)
        if not match:
            raise NotFound(f'App Store Connect has no app with bundle id {wanted}',
                           hint='Create it once in App Store Connect > Apps (the API cannot create '
                                'apps), or set bundle_id under [appstore]. See `mkit manual`.',
                           code='NO_APP')
        a = match['attributes']
        self._app = {'id': match['id'], 'name': a.get('name'), 'bundleId': a.get('bundleId'),
                     'primaryLocale': a.get('primaryLocale') or 'en-US'}
        return self._app


# ------------------------------------------------------------------ builds

def _build_row(item, versions):
    a = item.get('attributes', {})
    pre = ((item.get('relationships') or {}).get('preReleaseVersion') or {}).get('data') or {}
    return {'id': item['id'], 'version': versions.get(pre.get('id')), 'build': a.get('version'),
            'state': a.get('processingState'), 'uploaded': a.get('uploadedDate'),
            'expired': bool(a.get('expired')), 'encryption': a.get('usesNonExemptEncryption')}


def builds(client, limit=10, version=None, build=None):
    """Uploaded iOS builds, newest first: [{"id", "version", "build", "state",
    "uploaded", "expired", "encryption"}]. state is Apple's processingState:
    PROCESSING, VALID (testers can have it), INVALID or FAILED."""
    params = {'filter[app]': client.app()['id'], 'filter[preReleaseVersion.platform]': 'IOS',
              'sort': '-uploadedDate', 'limit': min(limit, 200), 'include': 'preReleaseVersion'}
    if version:
        params['filter[preReleaseVersion.version]'] = version
    if build is not None:
        params['filter[version]'] = str(build)
    data, included = client.pages('/builds', params, limit, 'list builds')
    versions = {i['id']: i['attributes'].get('version') for i in included
                if i.get('type') == 'preReleaseVersions'}
    return [_build_row(b, versions) for b in data]


def find_build(client, build=None, version=None):
    """One build: the number asked for, or the newest one testers can have."""
    if build is not None:
        found = builds(client, 1, version=version, build=build)
        if not found:
            raise NotFound(f'App Store Connect has no iOS build {build}'
                           + (f' of version {version}' if version else ''),
                           hint='`mkit status --platform ios` lists the builds it has.')
        return found[0]
    usable = [b for b in builds(client, 20) if b['state'] == 'VALID' and not b['expired']]
    if not usable:
        raise NotFound('no processed, unexpired iOS build on TestFlight',
                       hint='Upload one with `mkit deploy --platform ios`; Apple takes a few minutes '
                            'to process it.')
    return usable[0]


def wait_for_build(client, version, build, minutes, sleep=time.sleep):
    """The build once App Store Connect lists it, or None after `minutes`.
    Listed, not processed: What to Test can be set while Apple still processes."""
    deadline = time.time() + minutes * 60
    while True:
        found = builds(client, 1, version=version, build=build)
        if found:
            return found[0]
        if time.time() >= deadline:
            return None
        for _ in range(15):
            output.out.tick()
            sleep(2)


# ------------------------------------------------------------------ what's new

def _language(code):
    return code.split('-')[0].lower()


def match_notes(notes, locales):
    """The what's-new files (Play's [{"language", "text"}]) keyed to the locales
    App Store Connect has: the same code, then a known alias, then the same
    language. A locale with no note gets none rather than another language's."""
    texts = {n['language']: n['text'] for n in notes}
    matched = {}
    for locale in locales:
        text = texts.get(locale)
        for alias in LOCALE_ALIASES.get(locale, ()):
            text = text or texts.get(alias)
        if text is None and locale not in LOCALE_ALIASES:
            text = next((t for code, t in texts.items() if _language(code) == _language(locale)
                         and not any(code in a for a in LOCALE_ALIASES.values())), None)
        if text:
            matched[locale] = text[:WHATS_NEW_LIMIT]
    return matched


def beta_locales(client):
    """The locales TestFlight shows text in: the app's beta localizations,
    and always its primary language."""
    app = client.app()
    data, _ = client.pages(f'/apps/{app["id"]}/betaAppLocalizations', {'limit': 50}, 200,
                           'list TestFlight languages')
    locales = [d['attributes']['locale'] for d in data if d.get('attributes', {}).get('locale')]
    return list(dict.fromkeys([app['primaryLocale'], *locales]))


def build_notes(client, build_id):
    """{locale: What to Test} on one build: what its testers were told."""
    data, _ = client.pages(f'/builds/{build_id}/betaBuildLocalizations', {'limit': 50}, 200,
                           'read What to Test')
    return {d['attributes']['locale']: d['attributes'].get('whatsNew') or '' for d in data}


def set_build_notes(client, build_id, texts, dry_run=False):
    """Write What to Test for each locale in `texts`. Returns the locales changed."""
    data, _ = client.pages(f'/builds/{build_id}/betaBuildLocalizations', {'limit': 50}, 200,
                           'read What to Test')
    existing = {d['attributes']['locale']: d for d in data}
    changed = []
    for locale, text in texts.items():
        have = existing.get(locale)
        if have and (have['attributes'].get('whatsNew') or '') == text:
            continue
        changed.append(locale)
        if dry_run:
            continue
        if have:
            client.update('betaBuildLocalizations', have['id'], {'whatsNew': text}, f'What to Test ({locale})')
        else:
            client.create('betaBuildLocalizations', {'locale': locale, 'whatsNew': text},
                          {'build': ('builds', build_id)}, f'What to Test ({locale})')
    return changed


# ------------------------------------------------------------------ App Store versions

def _state(attributes):
    return attributes.get('appVersionState') or attributes.get('appStoreState') or ''


def versions(client, limit=10):
    """iOS App Store versions, newest first: [{"id", "version", "state",
    "releaseType", "created", "build"}]."""
    app = client.app()
    data, included = client.pages(f'/apps/{app["id"]}/appStoreVersions',
                                  {'filter[platform]': 'IOS', 'include': 'build', 'limit': 50},
                                  200, 'list App Store versions')
    numbers = {i['id']: i['attributes'].get('version') for i in included if i.get('type') == 'builds'}
    rows = []
    for v in data:
        a = v.get('attributes', {})
        attached = (((v.get('relationships') or {}).get('build') or {}).get('data') or {}).get('id')
        rows.append({'id': v['id'], 'version': a.get('versionString'), 'state': _state(a),
                     'releaseType': a.get('releaseType'), 'created': a.get('createdDate'),
                     'build': numbers.get(attached)})
    rows.sort(key=lambda r: r['created'] or '', reverse=True)
    return rows[:limit]


def status(client):
    """What TestFlight and the App Store hold right now."""
    return {'app': client.app(), 'testflight': builds(client, 5), 'versions': versions(client, 3)}


def plan_submission(client, build):
    """What sending `build` to App Store review will do, read-only.

    The version is the build's own x.y.z. An editable version (being prepared,
    or rejected) is reused, renamed to that x.y.z if it differs; otherwise a
    new one is made. A version already with Apple stops it: a second
    submission waits until that review is over.
    """
    if build['state'] != 'VALID':
        raise UsageError(f'build {build["build"]} is {build["state"]}, not processed yet',
                         hint='Apple processes a build in a few minutes; `mkit status --platform ios` '
                              'shows when it is VALID.', code='BUILD_NOT_READY')
    if build['expired']:
        raise UsageError(f'build {build["build"]} has expired on TestFlight', code='BUILD_EXPIRED',
                         hint='Upload a new build with `mkit deploy --platform ios`.')
    if build['encryption'] is None:
        raise MkitError(f'build {build["build"]} has no export compliance answer',
                        hint='Set ITSAppUsesNonExemptEncryption in ios/Runner/Info.plist (false when '
                             'the app only uses standard HTTPS and the platform crypto) and deploy '
                             'again, or answer it once in App Store Connect > TestFlight.',
                        code='EXPORT_COMPLIANCE')
    rows = versions(client, 50)
    busy = next((v for v in rows if v['state'] in REVIEWING), None)
    if busy:
        raise Conflict(f'App Store version {busy["version"]} is {busy["state"]}',
                       hint='One version goes through review at a time. Wait for it, or remove it '
                            'from review in App Store Connect.', code='ALREADY_IN_REVIEW')
    editable = next((v for v in rows if v['state'] in EDITABLE), None)
    live = next((v for v in rows if v['state'] in LIVE), None)
    return {'build': build, 'version': build['version'], 'reuse': editable,
            'first_release': not any(v['state'] in LIVE or v['state'] == 'REPLACED_WITH_NEW_VERSION'
                                     for v in rows),
            'live': live['version'] if live else None}


def submit(client, plan, notes, release, dry_run=False):
    """Make or reuse the version, attach the build, write What's New, and send
    it for review. Returns {"version", "build", "versionId", "whatsNew",
    "submissionId", "releaseType"}."""
    build, name = plan['build'], plan['version']
    out = output.out
    result = {'version': name, 'build': build['build'], 'releaseType': release, 'whatsNew': [],
              'versionId': plan['reuse']['id'] if plan['reuse'] else None, 'submissionId': None}
    if dry_run:
        out.detail(('would reuse' if plan['reuse'] else 'would create') + f' App Store version {name}')
        out.detail(f'would attach build {build["build"]} and submit it for review')
        return result

    app = client.app()
    if plan['reuse']:
        version_id = plan['reuse']['id']
        client.update('appStoreVersions', version_id, {'versionString': name, 'releaseType': release},
                      f'update version {name}')
        out.detail(f'version {name} reused ({plan["reuse"]["state"]})')
    else:
        version_id = client.create('appStoreVersions',
                                   {'platform': 'IOS', 'versionString': name, 'releaseType': release},
                                   {'app': ('apps', app['id'])}, f'create version {name}')['id']
        out.detail(f'version {name} created')
    result['versionId'] = version_id
    client.request('PATCH', f'/appStoreVersions/{version_id}/relationships/build',
                   body={'data': {'type': 'builds', 'id': build['id']}}, what='attach the build')
    out.detail(f'build {build["build"]} attached')

    if notes and not plan['first_release']:
        data, _ = client.pages(f'/appStoreVersions/{version_id}/appStoreVersionLocalizations',
                               {'limit': 50}, 200, "read What's New")
        locales = {d['attributes']['locale']: d['id'] for d in data}
        for locale, text in match_notes(notes, list(locales)).items():
            client.update('appStoreVersionLocalizations', locales[locale], {'whatsNew': text},
                          f"What's New ({locale})")
            result['whatsNew'].append(locale)
        out.detail(f"What's New for {len(result['whatsNew'])} language(s)")
    elif notes:
        out.detail("first release: the App Store takes no What's New yet")

    submission = _open_submission(client, app['id'])
    if submission is None:
        submission = client.create('reviewSubmissions', {'platform': 'IOS'},
                                   {'app': ('apps', app['id'])}, 'start a review submission')['id']
    items, _ = client.pages(f'/reviewSubmissions/{submission}/items', {'include': 'appStoreVersion'},
                            200, 'read the submission')
    if not any((((i.get('relationships') or {}).get('appStoreVersion') or {}).get('data') or {}).get('id')
               == version_id for i in items):
        client.create('reviewSubmissionItems', None,
                      {'reviewSubmission': ('reviewSubmissions', submission),
                       'appStoreVersion': ('appStoreVersions', version_id)}, 'add the version to review')
    client.update('reviewSubmissions', submission, {'submitted': True}, 'submit for review')
    result['submissionId'] = submission
    return result


def _open_submission(client, app_id):
    """A submission still being put together (not yet sent), to reuse."""
    data, _ = client.pages('/reviewSubmissions', {'filter[app]': app_id, 'filter[platform]': 'IOS',
                                                  'filter[state]': 'READY_FOR_REVIEW'},
                           50, 'look for an open submission')
    return data[0]['id'] if data else None


# ------------------------------------------------------------------ reviews

def _epoch(iso):
    if not iso:
        return None
    try:
        return str(int(datetime.fromisoformat(iso.replace('Z', '+00:00')).timestamp()))
    except ValueError:
        return None


def reviews(client, limit=50):
    """Customer reviews, newest first, in the shape `mkit reviews list` uses
    for Play, plus title and territory."""
    app = client.app()
    data, included = client.pages(f'/apps/{app["id"]}/customerReviews',
                                  {'sort': '-createdDate', 'include': 'response',
                                   'limit': min(limit, 200)}, limit, 'App Store reviews')
    responses = {i['id']: i['attributes'] for i in included
                 if i.get('type') == 'customerReviewResponses'}
    rows = []
    for r in data:
        a = r.get('attributes', {})
        answered = (((r.get('relationships') or {}).get('response') or {}).get('data') or {}).get('id')
        reply = responses.get(answered)
        rows.append({'id': r['id'], 'store': 'appstore', 'author': a.get('reviewerNickname', ''),
                     'stars': a.get('rating'), 'title': a.get('title') or '',
                     'text': (a.get('body') or '').strip(), 'language': None,
                     'territory': a.get('territory'), 'version': None, 'device': None,
                     'date': _epoch(a.get('createdDate')), 'replied': bool(answered),
                     'reply': (reply or {}).get('responseBody')})
    return rows


OWN_REVIEW_SCAN = 2000     # how many of the app's newest reviews are searched for the one being answered


def require_own_review(client, review_id):
    """A review id belongs to no app in the API (a customer review has no app relationship), so the only
    proof is that the app's own review list holds it. Under a company an id that is not found there is
    refused: it may be another app's review on the same developer account."""
    app = client.app()
    data, _ = client.pages(f'/apps/{app["id"]}/customerReviews',
                           {'sort': '-createdDate', 'fields[customerReviews]': 'rating', 'limit': 200},
                           OWN_REVIEW_SCAN, 'App Store reviews')
    if str(review_id) not in {r['id'] for r in data}:
        raise NotFound(f'review {review_id} is not among the newest {OWN_REVIEW_SCAN} reviews of '
                       f'{app.get("name") or "this app"}', code='REVIEW_NOT_THIS_APP',
                       hint='Take the id from `mkit reviews list`. Nothing was posted.')


def reply(client, review_id, text):
    """Answer a review in public. App Store Connect replaces an earlier answer."""
    if len(text) > REPLY_LIMIT:
        raise UsageError(f'reply is {len(text)} characters; the App Store allows {REPLY_LIMIT}',
                         code='REPLY_TOO_LONG')
    if safe_env.bound(getattr(client.ctx, 'project', None)):
        require_own_review(client, review_id)
    return client.create('customerReviewResponses', {'responseBody': text},
                         {'review': ('customerReviews', review_id)}, 'reply to the review')


# ------------------------------------------------------------------ upload

def ipa_version(path):
    """(version, build) from inside an IPA: Payload/<app>.app/Info.plist."""
    import plistlib
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist()
                        if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist', n))
            info = plistlib.loads(z.read(name))
    except (OSError, StopIteration, zipfile.BadZipFile, ValueError) as e:
        raise MkitError(f'{path} is not a readable IPA ({type(e).__name__})', code='BAD_IPA') from None
    return info.get('CFBundleShortVersionString'), info.get('CFBundleVersion')


def _altool_messages(text):
    """The sentences out of altool's JSON answer, or [] when it gave none."""
    start = text.find('{')
    if start < 0:
        return []
    try:
        body = json.loads(text[start:text.rfind('}') + 1])
    except ValueError:
        return []
    found = []
    for error in body.get('product-errors', []) or []:
        info = error.get('userInfo') or {}
        found.append(info.get('NSLocalizedFailureReason') or error.get('message') or '')
    return [m for m in found if m]


@contextmanager
def key_file(ctx):
    """The API key as an AuthKey_<id>.p8 file, readable only by this user, for
    the Xcode tools that will not take it any other way; removed on exit.
    Yields (key, path)."""
    key = ctx.secrets.json(SECRET)
    check_key(key)
    folder = tempfile.mkdtemp(prefix='mkit-asc-')
    try:
        p8 = Path(folder) / f'AuthKey_{key["key_id"]}.p8'
        fd = os.open(p8, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(_pem(key['private_key']) + '\n')
        yield key, p8
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def altool(ctx, action, ipa, build=None):
    """Upload (action='upload') or only validate (action='validate') an IPA
    with Xcode's altool and the API key. Returns {"ipa", "action", "delivery"}."""
    xcrun = toolchain.tool('xcrun')
    with key_file(ctx) as (key, p8):
        argv = [xcrun, 'altool', '--upload-package' if action == 'upload' else '--validate-app',
                str(ipa), '--api-key', key['key_id'], '--api-issuer', key['issuer_id'],
                '--p8-file-path', str(p8), '--output-format', 'json']
        try:
            tail = proc.stream(argv, f'altool {action}', interesting=proc.never, env=safe_env.build_env(ctx))
        except proc.ToolFailed as failed:
            text = '\n'.join(failed.lines)
            messages = _altool_messages(text)
            if _DUPLICATE.search(text):
                raise Conflict(f'App Store Connect already has build {build or "with this number"}',
                               hint='Bump before releasing again; `mkit deploy` bumps and builds together.',
                               code='VERSION_CODE_USED') from None
            if messages:
                raise MkitError(f'App Store Connect refused the {action}: {messages[0]}',
                                code='UPLOAD_REFUSED', lines=messages[1:]) from None
            raise
    joined = '\n'.join(tail)
    delivery = re.search(r'"delivery-uuid"\s*:\s*"([^"]+)"', joined)
    return {'ipa': str(ipa), 'action': action, 'delivery': delivery.group(1) if delivery else None}


def signing_hint(team):
    team = team or "in the Xcode project"
    return (f'Nothing on this Mac may sign for team {team}. Any one of '
            'these fixes it: give the App Store Connect key the Admin role (Users and Access > '
            'Integrations), so Xcode can use a cloud-managed distribution certificate; sign in to '
            'Xcode > Settings > Accounts with an Apple ID on that team; or install the team\'s Apple '
            'Distribution certificate (.p12) in the keychain.')


def export_ipa(ctx, kind):
    """Export the archive `flutter build ipa` made, with the API key.

    flutter's own export signs only with what is in this Mac's keychain and
    Xcode's accounts, and exits 0 when that fails. Exporting with the key lets
    Xcode use a cloud-managed distribution certificate (the key needs the Admin
    role), so a Mac with no certificates installed can still sign; when it
    cannot, the reason is Xcode's own words rather than a missing file.
    """
    archive = kind.archive_path
    if not archive.is_dir():
        raise MkitError(f'no archive at {archive} to export', code='NO_ARCHIVE')
    with key_file(ctx) as (key, p8):
        argv = [toolchain.tool('xcodebuild'), '-exportArchive', '-archivePath', str(archive),
                '-exportPath', str(kind.ipa_dir), '-exportOptionsPlist', str(kind.export_options()),
                '-allowProvisioningUpdates', '-authenticationKeyPath', str(p8),
                '-authenticationKeyID', key['key_id'], '-authenticationKeyIssuerID', key['issuer_id']]
        try:
            proc.stream(argv, 'xcodebuild -exportArchive', interesting=proc.never, env=safe_env.build_env(ctx))
        except proc.ToolFailed as failed:
            errors = list(dict.fromkeys(
                re.sub(r'^error:\s*(exportArchive:?\s*)?', '', line).strip()
                for line in failed.lines if line.startswith('error:')))
            if errors:
                raise MkitError(f'the IPA could not be signed: {errors[0]}', code='SIGNING',
                                hint=signing_hint(kind.ios_team()), lines=errors[1:]) from None
            raise
    ipa = kind.last_ipa()
    if not ipa:
        raise MkitError(f'xcodebuild exported no .ipa into {kind.ipa_dir}', code='NO_IPA')
    return ipa
