"""Commands that describe mkit itself: for agents first, humans second."""
from .. import __version__
from ..errors import EXIT_CODES, NotFound
from ..registry import GROUPS, REGISTRY, RISKS, Arg, command


@command('commands', 'List every command with its risk class and what it needs',
         risk='read', needs_project=False,
         examples=('mkit commands', 'mkit commands --json'))
def commands(ctx, args):
    """Every registered command. In JSON mode each entry carries a JSON Schema of
    its input, so an agent can build a valid call without reading help text."""
    entries = [REGISTRY[n].describe() for n in sorted(REGISTRY)]
    out = ctx.out
    if not out.json:
        for risk in RISKS:
            rows = [(e['name'], e['summary']) for e in entries if e['risk'] == risk]
            if rows:
                out.heading(f'{risk}')
                out.table(rows, ('command', 'what'))
        out.line()
        out.line('publish commands always ask first; agents pass --yes --confirm <package>.', 'dim')
    return {'version': __version__, 'groups': GROUPS, 'commands': entries,
            'exit_codes': {str(k): v for k, v in EXIT_CODES.items()}}


@command('schema', 'Input schema and details of one command', risk='read', needs_project=False,
         args=(Arg('name', 'command name, e.g. "deploy" or "listing plan"', kind='positional', nargs='+'),),
         examples=('mkit schema deploy --json', 'mkit schema listing plan'))
def schema(ctx, args):
    name = ' '.join(args.name)
    if name not in REGISTRY:
        raise NotFound(f'no command "{name}"', hint='`mkit commands` lists them all.')
    entry = REGISTRY[name].describe()
    entry['description'] = REGISTRY[name].description
    if not ctx.out.json:
        ctx.out.heading(f'mkit {name}   [{entry["risk"]}]')
        ctx.out.line(entry['description'] or entry['summary'])
        props = entry['input']['properties']
        if props:
            ctx.out.table([(k, v.get('type'), v.get('description', '')) for k, v in props.items()],
                          ('argument', 'type', 'what'))
    return entry


# What the Play Developer API and the App Store Connect API cannot do, checked
# against their references on 2026-09-18 (Play) and 2026-10-23 (App Store).
# `applies` narrows the list to what matters for this app; `store` says where.
MANUAL = (
    {'store': 'play', 'id': 'create-app', 'what': 'Create the app and make its first upload',
     'where': 'Play Console > Create app', 'applies': 'new apps only'},
    {'store': 'play', 'id': 'privacy-policy', 'what': 'Set the privacy policy URL (needed before data safety)',
     'where': 'App content > Privacy policy', 'applies': 'every app'},
    {'store': 'play', 'id': 'datasafety-export', 'what': 'Read back the data safety answers Play holds (the API only uploads; `mkit datasafety build` writes the CSV from mkit.toml, `apply` uploads it)',
     'where': 'App content > Data safety > Export to CSV', 'applies': 'only to check what is declared now'},
    {'store': 'play', 'id': 'declarations', 'what': 'App content declarations other than data safety: ads, target '
     'audience, content rating, permissions and foreground services, account deletion URL',
     'where': 'App content', 'applies': 'every app, and again when the app changes'},
    {'store': 'play', 'id': 'production-access', 'what': 'Production access for a new personal developer '
     'account: 12 testers opted in for 14 days of closed testing, then apply',
     'where': 'Play Console > Testing > Closed testing, then Production', 'applies': 'new personal accounts'},
    {'store': 'play', 'id': 'app-access', 'what': 'Test credentials for an app behind a sign-in, so Play review '
     'can get past the login screen', 'where': 'App content > App access', 'applies': 'apps that need an account'},
    {'store': 'play', 'id': 'managed-publishing', 'what': 'Turn managed publishing on/off, press Publish, and "Send '
     'for review" for changes held back', 'where': 'Publishing overview', 'applies': 'when used'},
    {'store': 'play', 'id': 'tester-emails', 'what': 'Tester email lists (the API only takes Google Groups)',
     'where': 'Testing > Testers', 'applies': 'closed testing with email lists'},
    {'store': 'play', 'id': 'track-countries', 'what': 'Countries for a testing track (the API can only read them)',
     'where': 'Testing > track > Countries/regions', 'applies': 'testing tracks'},
    {'store': 'play', 'id': 'custom-listings', 'what': 'Custom store listings and store listing experiments',
     'where': 'Grow users > Store presence', 'applies': 'when used'},
    {'store': 'play', 'id': 'crashlytics', 'what': 'Crashlytics issues (no stable service-account API; `mkit crashes` '
     'reads Play vitals instead)', 'where': 'Firebase console > Crashlytics', 'applies': 'firebase apps'},
    {'store': 'appstore', 'id': 'asc-create-app', 'what': 'Create the app record (name, bundle id, SKU, '
     'primary language); register the bundle id first if Xcode has not', 'where': 'App Store Connect > '
     'Apps > New App', 'applies': 'new apps only'},
    {'store': 'appstore', 'id': 'asc-api-key', 'what': 'Make the team API key mkit uses (App Manager '
     'role) and download its .p8 once: Apple never shows it again', 'where': 'Users and Access > '
     'Integrations > App Store Connect API', 'applies': 'once per developer account'},
    {'store': 'appstore', 'id': 'asc-privacy', 'what': 'App Privacy answers (the App Store\'s data '
     'safety) and the privacy policy URL', 'where': 'App > App Privacy', 'applies': 'every app, and '
     'again when the data it collects changes'},
    {'store': 'appstore', 'id': 'asc-first-version', 'what': 'Everything the first review needs: '
     'screenshots per device size, description, keywords, support URL, age rating, category, price '
     'and availability, and review notes with a test account for an app behind a sign-in',
     'where': 'App > the version being prepared', 'applies': 'before the first `mkit promote --platform ios`'},
    {'store': 'appstore', 'id': 'asc-testers', 'what': 'TestFlight groups and testers, and Beta App '
     'Review for external testers (internal testers get every processed build on their own)',
     'where': 'App > TestFlight', 'applies': 'external testing'},
    {'store': 'appstore', 'id': 'asc-compliance', 'what': 'Export compliance for a build whose '
     'Info.plist does not answer it (ITSAppUsesNonExemptEncryption)', 'where': 'App > TestFlight > the '
     'build', 'applies': 'apps without the Info.plist key'},
    {'store': 'appstore', 'id': 'asc-release', 'what': 'Release an approved version held for a manual '
     'release, and phased release (seven days, no percentages)', 'where': 'App > the approved version',
     'applies': '[appstore] release = "manual", or phased release'},
)


@command('manual', 'What only Play Console or App Store Connect can do (no API), as a checklist',
         risk='read', needs_project=False, examples=('mkit manual', 'mkit manual --json'))
def manual(ctx, args):
    """In an app folder, only the stores it has switched on; anywhere else, both."""
    stores = {'play', 'appstore'}
    if ctx.project and (ctx.project.has('play') or ctx.project.has('appstore')):
        stores = {s for s in stores if ctx.project.has(s)}
    items = [m for m in MANUAL if m['store'] in stores]
    if not ctx.out.json:
        for store, title in (('play', 'Only in Play Console (no API)'),
                             ('appstore', 'Only in App Store Connect (no API)')):
            if store not in stores:
                continue
            ctx.out.heading(title)
            for m in items:
                if m['store'] == store:
                    ctx.out.line(f'  - {m["what"]}')
                    ctx.out.line(f'    {m["where"]}   ({m["applies"]})', 'dim')
    return {'manual': items}
