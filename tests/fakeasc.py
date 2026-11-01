"""A stand-in for App Store Connect: a requests-like session over an in-memory
store, enough of apps, builds, TestFlight notes, App Store versions, review
submissions and customer reviews to exercise mkit without the network."""
import copy
import itertools
import json
from urllib.parse import parse_qs, urlparse

API = 'https://api.appstoreconnect.apple.com/v1'


class Response:
    def __init__(self, status, body=None):
        self.status_code = status
        self._body = body
        self.text = '' if body is None else json.dumps(body)

    def json(self):
        if self._body is None:
            raise ValueError('no body')
        return self._body


def _error(status, detail, code='ENTITY_ERROR'):
    return Response(status, {'errors': [{'status': str(status), 'code': code, 'title': detail,
                                         'detail': detail}]})


class FakeASC:
    def __init__(self, bundle='com.example.demo', builds=(), versions=(), locales=('en-US',),
                 reviews=(), page_size=50):
        self.ids = (str(n) for n in itertools.count(1000))
        self.app = {'id': 'app1', 'attributes': {'name': 'Demo', 'bundleId': bundle,
                                                  'primaryLocale': 'en-US'}}
        self.builds = [dict(b) for b in builds]          # {id, version, build, state, expired, encryption}
        self.versions = [dict(v) for v in versions]      # {id, version, state, build_id, locales: {loc: text}}
        self.beta_locales = list(locales)
        self.build_notes = {}                            # build id -> {locale: {id, whatsNew}}
        self.submissions = []                            # {id, state, items: [version ids], submitted}
        self.reviews = [dict(r) for r in reviews]        # {id, rating, title, body, nick, date, territory, reply}
        self.page_size = page_size
        self.calls = []
        self.fail = {}                                   # (method, path) -> [Response, ...] served first
        self.headers = []

    # ------------------------------------------------------------ helpers

    def add_build(self, version, build, state='VALID', encryption=False, expired=False):
        row = {'id': next(self.ids), 'version': version, 'build': str(build), 'state': state,
               'expired': expired, 'encryption': encryption, 'uploaded': f'2026-10-{len(self.builds) + 10}T10:00:00Z'}
        self.builds.insert(0, row)
        return row

    def writes(self):
        return [(m, p) for m, p, _ in self.calls if m != 'GET']

    def _page(self, path, items, params, included=()):
        limit = min(int(params.get('limit', self.page_size)), self.page_size)
        offset = int(params.get('cursor', 0))
        body = {'data': items[offset:offset + limit], 'included': list(included)}
        if offset + limit < len(items):
            rest = {k: v for k, v in params.items() if k != 'cursor'}
            query = '&'.join(f'{k}={v}' for k, v in rest.items())
            body['links'] = {'next': f'{API}{path}?{query}&cursor={offset + limit}'}
        return Response(200, body)

    def _build_item(self, b):
        return {'type': 'builds', 'id': b['id'],
                'attributes': {'version': b['build'], 'processingState': b['state'],
                               'uploadedDate': b.get('uploaded'), 'expired': b['expired'],
                               'usesNonExemptEncryption': b['encryption']},
                'relationships': {'preReleaseVersion': {'data': {'type': 'preReleaseVersions',
                                                                 'id': 'pre-' + b['version']}}}}

    # ------------------------------------------------------------ requests

    def request(self, method, url, params=None, json=None, headers=None, timeout=None):
        parsed = urlparse(url)
        path = parsed.path[len('/v1'):]
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        query.update({k: str(v) for k, v in (params or {}).items()})
        self.calls.append((method, path, copy.deepcopy(json)))
        self.headers.append(headers or {})
        queued = self.fail.get((method, path))
        if queued:
            return queued.pop(0)
        return self.route(method, path, query, json)

    def route(self, method, path, q, body):
        parts = path.strip('/').split('/')
        data = (body or {}).get('data', {})
        attrs = data.get('attributes', {})
        rels = data.get('relationships', {})

        if method == 'GET' and path == '/apps':
            match = [self.app] if q.get('filter[bundleId]') == self.app['attributes']['bundleId'] else []
            return Response(200, {'data': match})

        if method == 'GET' and path == '/builds':
            rows = [b for b in self.builds
                    if ('filter[version]' not in q or b['build'] == q['filter[version]'])
                    and ('filter[preReleaseVersion.version]' not in q
                         or b['version'] == q['filter[preReleaseVersion.version]'])]
            included = [{'type': 'preReleaseVersions', 'id': 'pre-' + v, 'attributes': {'version': v}}
                        for v in {b['version'] for b in rows}]
            return self._page(path, [self._build_item(b) for b in rows], q, included)

        if method == 'GET' and parts[0] == 'apps' and parts[2:] == ['betaAppLocalizations']:
            return self._page(path, [{'type': 'betaAppLocalizations', 'id': f'bl-{l}',
                                      'attributes': {'locale': l}} for l in self.beta_locales], q)

        if method == 'GET' and parts[0] == 'builds' and parts[2:] == ['betaBuildLocalizations']:
            notes = self.build_notes.get(parts[1], {})
            return self._page(path, [{'type': 'betaBuildLocalizations', 'id': n['id'],
                                      'attributes': {'locale': l, 'whatsNew': n['whatsNew']}}
                                     for l, n in notes.items()], q)

        if method == 'POST' and path == '/betaBuildLocalizations':
            build = rels['build']['data']['id']
            if attrs['locale'] not in self.beta_locales:
                return _error(409, f'locale {attrs["locale"]} is not a TestFlight language')
            ident = next(self.ids)
            self.build_notes.setdefault(build, {})[attrs['locale']] = {'id': ident, 'whatsNew': attrs['whatsNew']}
            return Response(201, {'data': {'type': 'betaBuildLocalizations', 'id': ident}})

        if method == 'PATCH' and parts[0] == 'betaBuildLocalizations':
            for notes in self.build_notes.values():
                for n in notes.values():
                    if n['id'] == parts[1]:
                        n['whatsNew'] = attrs['whatsNew']
                        return Response(200, {'data': {'type': 'betaBuildLocalizations', 'id': parts[1]}})
            return _error(404, 'no such localization', 'NOT_FOUND')

        if method == 'GET' and parts[0] == 'apps' and parts[2:] == ['appStoreVersions']:
            items, included = [], []
            for v in self.versions:
                item = {'type': 'appStoreVersions', 'id': v['id'],
                        'attributes': {'versionString': v['version'], 'appVersionState': v['state'],
                                       'releaseType': v.get('releaseType'), 'createdDate': v.get('created', '2026-01-01')},
                        'relationships': {'build': {'data': {'type': 'builds', 'id': v['build_id']}
                                                    if v.get('build_id') else None}}}
                items.append(item)
                b = next((b for b in self.builds if b['id'] == v.get('build_id')), None)
                if b:
                    included.append({'type': 'builds', 'id': b['id'], 'attributes': {'version': b['build']}})
            return self._page(path, items, q, included)

        if method == 'POST' and path == '/appStoreVersions':
            ident = next(self.ids)
            self.versions.append({'id': ident, 'version': attrs['versionString'], 'state': 'PREPARE_FOR_SUBMISSION',
                                  'releaseType': attrs.get('releaseType'), 'created': '2026-10-23',
                                  'locales': {l: '' for l in self.beta_locales}})
            return Response(201, {'data': {'type': 'appStoreVersions', 'id': ident}})

        if parts[0] == 'appStoreVersions' and len(parts) > 1:
            version = next((v for v in self.versions if v['id'] == parts[1]), None)
            if version is None:
                return _error(404, 'no such version', 'NOT_FOUND')
            if method == 'PATCH' and len(parts) == 2:
                version['version'] = attrs.get('versionString', version['version'])
                version['releaseType'] = attrs.get('releaseType', version.get('releaseType'))
                return Response(200, {'data': {'type': 'appStoreVersions', 'id': version['id']}})
            if method == 'PATCH' and parts[2:] == ['relationships', 'build']:
                version['build_id'] = data['id']
                return Response(204)
            if method == 'GET' and parts[2:] == ['appStoreVersionLocalizations']:
                return self._page(path, [{'type': 'appStoreVersionLocalizations', 'id': f'{version["id"]}:{l}',
                                          'attributes': {'locale': l, 'whatsNew': t}}
                                         for l, t in version.setdefault('locales', {'en-US': ''}).items()], q)

        if method == 'PATCH' and parts[0] == 'appStoreVersionLocalizations':
            version_id, locale = parts[1].split(':')
            version = next(v for v in self.versions if v['id'] == version_id)
            version['locales'][locale] = attrs['whatsNew']
            return Response(200, {'data': {'type': 'appStoreVersionLocalizations', 'id': parts[1]}})

        if method == 'GET' and path == '/reviewSubmissions':
            rows = [s for s in self.submissions if s['state'] == q.get('filter[state]', s['state'])]
            return self._page(path, [{'type': 'reviewSubmissions', 'id': s['id'],
                                      'attributes': {'state': s['state']}} for s in rows], q)

        if method == 'POST' and path == '/reviewSubmissions':
            ident = next(self.ids)
            self.submissions.append({'id': ident, 'state': 'READY_FOR_REVIEW', 'items': [], 'submitted': False})
            return Response(201, {'data': {'type': 'reviewSubmissions', 'id': ident}})

        if parts[0] == 'reviewSubmissions' and len(parts) > 1:
            sub = next(s for s in self.submissions if s['id'] == parts[1])
            if method == 'GET' and parts[2:] == ['items']:
                return self._page(path, [{'type': 'reviewSubmissionItems', 'id': f'item-{v}',
                                          'relationships': {'appStoreVersion': {'data': {'type': 'appStoreVersions', 'id': v}}}}
                                         for v in sub['items']], q)
            if method == 'PATCH':
                if attrs.get('submitted'):
                    sub.update(submitted=True, state='WAITING_FOR_REVIEW')
                    for v in self.versions:
                        if v['id'] in sub['items']:
                            v['state'] = 'WAITING_FOR_REVIEW'
                return Response(200, {'data': {'type': 'reviewSubmissions', 'id': sub['id']}})

        if method == 'POST' and path == '/reviewSubmissionItems':
            sub = next(s for s in self.submissions if s['id'] == rels['reviewSubmission']['data']['id'])
            sub['items'].append(rels['appStoreVersion']['data']['id'])
            return Response(201, {'data': {'type': 'reviewSubmissionItems', 'id': next(self.ids)}})

        if method == 'GET' and parts[0] == 'apps' and parts[2:] == ['customerReviews']:
            items, included = [], []
            for r in self.reviews:
                reply = r.get('reply')
                items.append({'type': 'customerReviews', 'id': r['id'],
                              'attributes': {'rating': r['rating'], 'title': r['title'], 'body': r['body'],
                                             'reviewerNickname': r['nick'], 'createdDate': r['date'],
                                             'territory': r['territory']},
                              'relationships': {'response': {'data': {'type': 'customerReviewResponses',
                                                                      'id': 'resp-' + r['id']} if reply else None}}})
                if reply:
                    included.append({'type': 'customerReviewResponses', 'id': 'resp-' + r['id'],
                                     'attributes': {'responseBody': reply}})
            return self._page(path, items, q, included)

        if method == 'POST' and path == '/customerReviewResponses':
            review = next(r for r in self.reviews if r['id'] == rels['review']['data']['id'])
            review['reply'] = attrs['responseBody']
            return Response(201, {'data': {'type': 'customerReviewResponses', 'id': 'resp-' + review['id']}})

        return _error(404, f'fake has no route {method} {path}', 'NOT_FOUND')
