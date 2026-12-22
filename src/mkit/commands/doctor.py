"""`mkit doctor`: what this project uses, and whether each part can work.

Every feature in mkit.toml is shown as one of:

    on       switched on and everything it needs is present
    broken   switched on but a credential or tool is missing; steps using it
             are skipped in pipelines and fail when asked for directly
    off      not in mkit.toml; this app does not use it

Credentials are opened and parsed, and the non-secret parts (the service
account email and its Cloud project) are shown, because "the key is there but
it belongs to another project" is the mistake worth catching early.
"""
import os
import platform
import shutil
import sys
from pathlib import Path

from .. import __version__, company, config, kinds, optional, platforms
from ..errors import FAILED, MkitError
from ..registry import command

_LOCAL = optional.load('local_extras')

# feature -> credentials it cannot work without
FEATURE_CREDENTIALS = {
    'play': ('PLAY_SERVICE_ACCOUNT',),
    'appstore': ('APP_STORE_CONNECT',),
    'firebase': ('FIREBASE_SERVICE_ACCOUNT',),
    'notify.telegram': ('TELEGRAM',),
    **(_LOCAL.FEATURE_CREDENTIALS if _LOCAL else {}),
}

# Store keys with **no default**, and the commands that cannot run without
# them. Only these: `listing_dir` falls back to docs/store-listing, `art_dir` to
# store/ (or [art] out), and `icon` to the art folder's own icon.png, so their
# absence blocks nothing. The first version of this check listed all five and
# told two apps their art was broken when it was not.
#
# Not a problem either, even for these three: an app with no in-app purchases
# has no products file on purpose. It is a note about what this app cannot do.
STORE_KEYS = {
    'whatsnew_dir': "whatsnew check, and release notes on deploy",
    'datasafety': 'datasafety build/check/apply',
    'products': 'products plan/apply',
}

FEATURE_WHAT = {
    'play': 'Google Play: upload, tracks, listing, products, reviews, vitals',
    'appstore': 'App Store Connect: TestFlight upload, App Store review, reviews',
    'datasafety': 'data collection declarations',
    'store': 'store listing, art, what\'s new and data safety files',
    'firebase': 'Firestore rules, update doc, Remote Config, symbols',
    'notify.telegram': 'Telegram message after deploy and promote',
    'aso': 'keyword rank and winnability checks',
    'hooks': 'project-specific scripts at fixed pipeline points',
    'art': 'Play screenshots and the feature graphic, drawn from device captures',
    **(_LOCAL.FEATURE_WHAT if _LOCAL else {}),
    'ui': 'the shared UI kit, synced into the app as source and checked for hand edits',
}


def sdk_dir(project=None):
    for key in ('ANDROID_HOME', 'ANDROID_SDK_ROOT'):
        if os.environ.get(key):
            return Path(os.environ[key])
    if project:
        for props in (project.root / 'local.properties', project.root / 'android' / 'local.properties'):
            if props.is_file():
                for line in props.read_text(encoding='utf-8', errors='replace').splitlines():
                    if line.startswith('sdk.dir='):
                        return Path(line[8:].replace('\\:', ':').replace('\\\\', '\\'))
    guess = Path.home() / ('AppData/Local/Android/Sdk' if os.name == 'nt' else 'Android/Sdk')
    return guess if guess.is_dir() else None


def find_tool(name, project=None):
    if name == 'adb':
        # The SDK's adb first: other tools (scrcpy, phone suites) ship their own
        # adb on PATH, and two adb versions keep killing each other's server.
        sdk = sdk_dir(project)
        if sdk:
            exe = sdk / 'platform-tools' / ('adb.exe' if os.name == 'nt' else 'adb')
            if exe.is_file():
                return str(exe)
    return shutil.which(name)


def _credential(ctx, name):
    if ctx.secrets.locked:
        return {'name': name, 'status': 'locked'}   # no company: no company secret is read
    source = ctx.secrets.source(name)
    if not source:
        return {'name': name, 'status': 'missing'}
    try:
        data = ctx.secrets.json(name)
    except MkitError as e:
        return {'name': name, 'status': 'unreadable', 'source': source, 'error': e.message}
    info = {'name': name, 'status': 'ok', 'source': source}
    for key in ('client_email', 'project_id', 'key_id', 'issuer_id'):
        if data.get(key):
            info[key] = data[key]
    if name == 'APP_STORE_CONNECT':
        from ..cloud import appstore
        try:
            appstore.token(data)  # signs one, which proves the .p8 text is a usable key
        except MkitError as e:
            info.update(status='unreadable', error=e.message)
    if name == 'TELEGRAM' and not (data.get('bot_token') and data.get('chat_id')):
        info.update(status='unreadable', error='needs bot_token and chat_id')
    return info


@command('doctor', 'Check tools, settings and credentials for this project', risk='read',
         needs_project=False, examples=('mkit doctor', 'mkit doctor --json'))
def doctor(ctx, args):
    out = ctx.out
    project = ctx.project
    report = {
        'engine': {'version': __version__, 'python': platform.python_version(),
                   'executable': sys.executable, 'home': str(config.home())},
        'project': None, 'tools': [], 'features': [], 'problems': [], 'unavailable': [],
    }

    if project is None:
        report['problems'].append('no mkit.toml here or above; run `mkit init` in the app folder')
    else:
        report['project'] = {'root': str(project.root), 'name': project.name,
                             'kind': project.kind, 'package': project.package}
        for key in ('app.kind', 'app.package'):
            if not project.get(key):
                report['problems'].append(f'{key} is not set in mkit.toml')

    if project is not None and project.company_state != 'legacy':
        _company_checks(ctx, report)

    if project and project.has('use'):
        wanted = []
        if any(project.allows(k) for k in ('release.deploy', 'core.bump', 'release.checks.notes-changed')):
            wanted.append('git')
        if any(project.allows(k) for k in ('core.run', 'core.devices', 'core.logs', 'firebase.debug-app')):
            wanted.append('adb')
        if project.kind == 'flutter' and (project.allows('core.run') or project.allows('release.deploy')):
            wanted.append('flutter')
        if platforms.is_mac() and project.allows('release.deploy.testflight'):
            wanted += ['xcrun', 'xcodebuild']
    else:
        ios = bool(project and project.has('appstore'))
        wanted = ['git'] + ([] if ios and not project.has('play') else ['adb'])
        if project and project.kind == 'flutter':
            wanted.append('flutter')
        if ios and platforms.is_mac():
            wanted += ['xcrun', 'xcodebuild']
    if project and project.allows('firebase.rules') and project.section('firebase').get('rules'):
        wanted.append('firebase')
    for tool in wanted:
        path = find_tool(tool, project)
        report['tools'].append({'name': tool, 'path': path, 'status': 'ok' if path else 'missing'})
        if not path:
            report['problems'].append(f'{tool} not found on PATH')

    if project:
        for feature in config.FEATURES:
            entry = {'feature': feature, 'what': FEATURE_WHAT.get(feature, ''), 'credentials': []}
            if feature == 'datasafety' and not project.has('use'):
                continue
            if not project.selection.uses_table(feature):
                entry['status'] = 'off'
            else:
                creds = [_credential(ctx, n) for n in FEATURE_CREDENTIALS.get(feature, ())]
                entry['credentials'] = creds
                bad = [c for c in creds if c['status'] != 'ok']
                entry['status'] = 'broken' if bad else 'on'
                if feature == 'appstore' and project.allows('release.deploy.testflight'):
                    _ios_checks(project, entry, report)
                if _LOCAL:
                    _LOCAL.doctor_checks(feature, project, entry, report)
                if feature == 'store':
                    missing = [k for k in STORE_KEYS if project.allows('store.' + k.removesuffix('_dir'))
                               and not project.get(f'store.{k}')]
                    entry['missing'] = missing
                    for key in missing:
                        report['unavailable'].append(
                            f'[store] has no {key}, so `mkit {STORE_KEYS[key]}` cannot run')
                for c in bad:
                    if c['status'] == 'locked':
                        continue   # the one "no company" problem below says it
                    report['problems'].append(
                        f'[{feature}] {c["name"]} is {c["status"]}'
                        + (f': {c["error"]}' if c.get('error') else
                           f'; add MKIT_{c["name"]}_JSON_BASE64 to .env'))
            report['features'].append(entry)

    if not out.json:
        _print_report(out, report)
    if report['problems']:
        ctx.exit_code = FAILED
    return report


def _company_checks(ctx, report):
    """Which company this app belongs to, and every cross-check, read-only."""
    project = ctx.project
    report['company'] = company.report(project)
    if project.company is None:
        error = company.no_company(project)
        report['problems'].append(f'{error.message}. {error.hint}')
        return
    try:
        found = company.check(project, ctx.secrets)
    except MkitError as error:
        report['problems'].append(error.message)
        return
    report['company']['checks'] = found.as_dict()
    report['problems'].extend(found.as_dict()['problems'])
    ignored = list(getattr(ctx.secrets, 'rejected', None) or {})
    if ignored:
        report['company']['rejected_secrets'] = list(ctx.secrets.rejected.values())


def _ios_checks(project, entry, report):
    """What the iOS side of a release needs from the project itself."""
    kind = kinds.for_project(project)
    if kind.ios_dir is None or not kind.ios_dir.is_dir():
        report['problems'].append('[appstore] is on, but this app has no ios/ project'
                                  + ('' if kind.ios_dir else f' (kind "{project.kind}")'))
        return
    entry['bundle_id'] = kind.ios_bundle_id()
    entry['team_id'] = kind.ios_team()
    if not platforms.can_build_ios():
        report['unavailable'].append('this machine cannot build iOS (macOS with Xcode), so deploy '
                                     'skips TestFlight; status, reviews and promote --platform ios work')
    if not kind.declares_encryption():
        report['unavailable'].append('ios/Runner/Info.plist has no ITSAppUsesNonExemptEncryption, so '
                                     'every TestFlight build waits for an export compliance answer by hand')


def _print_report(out, report):
    eng = report['engine']
    out.heading(f'mkit {eng["version"]}')
    out.line(f'  python {eng["python"]}   user settings {eng["home"]}', 'dim')
    proj = report['project']
    if proj:
        out.heading(f'{proj["name"]}   {proj["kind"] or "?"}   {proj["package"] or "?"}')
        out.line(f'  {proj["root"]}', 'dim')
        me = report.get('company')
        if me:
            out.line(f'  company: {me["name"]} ({me["id"]})' if me.get('id') else
                     f'  company: none ({me["state"]}); profiles: {", ".join(me["profiles"]) or "none"}', 'dim')
            for item in me.get('rejected_overrides', []):
                out.line(f'  ignored override: {item["source"]} ({item["problem"]})', 'yellow')
            for item in me.get('rejected_secrets', []):
                out.line(f'  ignored: {item}', 'yellow')
    out.heading('tools')
    out.table([(t['name'], t['status'], t['path'] or '') for t in report['tools']],
              ('tool', 'status', 'path'))
    if report['features']:
        out.heading('features')
        rows = []
        for f in report['features']:
            creds = ', '.join(
                f'{c["name"]}: {c["status"]}' + (f' ({c["client_email"]})' if c.get('client_email') else
                                                 f' (key {c["key_id"]})' if c.get('key_id') else '')
                for c in f['credentials'])
            if _LOCAL:
                creds = _LOCAL.doctor_details(f, creds)
            if f.get('bundle_id'):
                creds += f'; {f["bundle_id"]}' + (f', team {f["team_id"]}' if f.get('team_id') else '')
            rows.append((f['feature'], f['status'], creds or f['what']))
        out.table(rows, ('feature', 'status', 'details'))
    out.line()
    if report.get('unavailable'):
        out.line('not configured, so these cannot run:', 'dim')
        for note in report['unavailable']:
            out.line(f'  {note}', 'dim')
        out.line()
    if report['problems']:
        out.line(f'{len(report["problems"])} problem(s):', 'yellow')
        for p in report['problems']:
            out.line(f'  - {p}', 'yellow')
    else:
        out.line('All good.', 'green')
