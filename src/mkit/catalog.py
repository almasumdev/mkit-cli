"""Public, versioned feature definitions. Each new ID needs its introduction revision."""
from dataclasses import dataclass
from pathlib import Path
import tomllib

from . import optional

REVISION = 1
KINDS = ('android', 'android-wear', 'flutter')
NATIVE = KINDS[:2]
IOS = ('flutter',)

# Keep retired names reserved forever. Values are successor IDs or a retirement reason.
renames: dict[str, str] = {}
splits: dict[str, list[str]] = {}
removed: dict[str, str] = {}
deprecated: dict[str, str] = {}


@dataclass(frozen=True)
class Feature:
    id: str
    label: str
    help: str
    platforms: tuple = KINDS
    requires: tuple = ()
    enforcement: tuple = ()
    files: tuple = ()
    since: int = 1

    @property
    def kind(self):
        return ('group', 'module', 'rule')[self.id.count('.')]


CATALOG = {}


def add(key, label, help_text, **kwargs):
    CATALOG[key] = Feature(key, label, help_text, **kwargs)


add('core', 'Development', 'Build, run and inspect the app locally.')
add('release', 'Releases', 'Build and deliver releases to testers or stores.')
add('store', 'Store setup', 'Manage listings, products and testing.')
add('firebase', 'Firebase', 'Manage rules, app settings and signing keys.')
add('inapp', 'In-app guidance', 'Choose which app experiences to document.')
add('ui', 'User interface', 'Choose design guidance, checks and Compose files.')
add('stats', 'Reports and reviews', 'Inspect usage, stability and user feedback.')
add('support', 'Customer support', 'Choose guidance for answering users.')

ESSENTIAL = {'core.init', 'core.doctor', 'core.features', 'core.use', 'core.version'}
for name, label in {
    'init': 'Create project settings', 'doctor': 'Check project readiness',
    'features': 'Inspect features', 'use': 'Choose features', 'version': 'Read app version',
    'devices': 'List devices', 'run': 'Run on a device', 'logs': 'Read device logs',
    'gradle': 'Run Gradle tasks', 'bump': 'Change app version', 'emu': 'Start an emulator',
    'studio': 'Open Android Studio',
}.items():
    add('core.' + name, label, label + ' for local development.')

TARGETS = {}
for action, label in [('deploy', 'Upload builds'), ('promote', 'Promote releases')]:
    key = 'release.' + action
    add(key, label, label + ' on the selected stores.')
    apple = 'testflight' if action == 'deploy' else 'appstore'
    TARGETS[action] = {'android': key + '.play', 'ios': key + '.' + apple}
    add(key + '.play', 'Google Play', label + ' on Google Play.', requires=('play',))
    add(key + '.' + apple, 'TestFlight' if action == 'deploy' else 'App Store',
        label + ' for iOS.', platforms=IOS, requires=('appstore',))

for key, label, help_text, needs in [
    ('rollout', 'Staged rollout', 'Adjust a Play production rollout.', ('play',)),
    ('status', 'Release status', 'Read release status on configured stores.', ()),
    ('testflight', 'TestFlight', 'List or upload builds and set testing notes.', ('appstore',)),
    ('share', 'App sharing', 'Share an internal build on Play.', ('play',)),
    ('checks', 'Release notes', 'Choose optional release note checks.', ()),
    ('git', 'Git actions', 'Choose which Git actions run during a release.', ()),
    ('hooks', 'Project scripts', 'Run configured release hooks.', ('hooks',)),
    ('notify', 'Notifications', 'Send configured messages after a release.', ('notify.telegram',)),
]:
    add('release.' + key, label, help_text, requires=needs,
        platforms=IOS if key == 'testflight' else KINDS)
add('release.checks.note-style', 'Note style', 'Check wording and punctuation.', enforcement=('gate',))
add('release.checks.notes-changed', 'Fresh notes', 'Check for changes since the last release.', enforcement=('gate',))
add('release.git.snapshot', 'Commit pending changes', 'Commit everything before the version bump.')
add('release.git.push', 'Push commits', 'Push release commits to the upstream branch.')

for key, label, needs in [
    ('listing', 'Store listing', ('play',)), ('whatsnew', 'Release notes', ('store',)),
    ('datasafety', 'Data safety', ('store',)), ('art', 'Store artwork', ()),
    ('aso', 'Search visibility', ('aso',)), ('testers', 'Test groups', ('play',)),
    ('products', 'In-app products', ('play',)), ('prices', 'Local prices', ('play',)),
]:
    add('store.' + key, label, 'Manage ' + label.lower() + ' for the store.', requires=needs)
for key, label, actions in [
    ('rules', 'Firestore rules', {'command': 'Publish rules directly', 'deploy': 'Publish rules during deploy'}),
    ('update-doc', 'Update document', {'show': 'Read update settings', 'set': 'Write update settings',
                                       'deploy': 'Publish the version during deploy'}),
    ('remote-config', 'Remote Config', {}), ('sha', 'Signing fingerprints', {}),
    ('app-config', 'App configuration', {}), ('debug-app', 'Debug app', {}),
]:
    add('firebase.' + key, label, f'Manage {label} in Firebase.', requires=('firebase',))
    for action, title in actions.items():
        add(f'firebase.{key}.{action}', title, title + ' in Firebase.', requires=('firebase',))
for key, label in [('review', 'Rating requests'), ('update', 'App updates'), ('pro', 'Paid upgrades'),
                   ('about', 'About screen'), ('news', 'News notifications')]:
    add('inapp.' + key, label, 'Read guidance on ' + label.lower() + '.', enforcement=('guide',))
for key, label in [('installs', 'Install counts'), ('vitals', 'App health'), ('crashes', 'Crash reports'),
                   ('reviews', 'Store reviews'), ('aso-impact', 'Search performance')]:
    add('stats.' + key, label, 'Inspect ' + label.lower() + '.', requires=() if key == 'reviews' else ('play',))
add('stats.reviews.list', 'Read reviews', 'Read user reviews from configured stores.')
add('stats.reviews.reply', 'Reply publicly', 'Post a public reply to a review.')
add('support.replies', 'Email replies', 'Read guidance for support email.', enforcement=('guide',))

with (Path(__file__).parent / 'data/ui/compose/modules.toml').open('rb') as manifest:
    MODULES = tomllib.load(manifest)
SOURCES = {key.removeprefix('ui.kit.'): tuple(spec['files']) for key, spec in MODULES.items()}


def kit_closure(requested, excluded=()):
    """Follow implementation edges only. Report the complete path to a bad dependency."""
    resolved = set()

    def visit(key, path):
        if key in resolved:
            return
        chain = (*path, key)
        if key in path or key not in MODULES or key in excluded:
            from .features import invalid
            reason = 'cycle' if key in path else 'excluded' if key in excluded else 'unknown'
            invalid(f'{reason} kit dependency: {" -> ".join(chain)}')
        for dep in MODULES[key]['deps']:
            visit(dep, chain)
        resolved.add(key)

    for key in sorted(requested):
        visit(key, ())
    return resolved


add('ui.kit', 'Compose source', 'Sync selected Compose modules and their dependencies.',
    platforms=NATIVE, requires=('ui',))
for name in (*SOURCES, 'settings', 'colours', 'overlays', 'copy', 'drawer'):
    label = name.replace('-', ' ').capitalize()
    add('ui.' + name, label, 'Read design guidance for ' + label.lower() + '.', enforcement=('guide',))
    if name in SOURCES:
        files = SOURCES[name]
        key = 'ui.kit.' + name
        deps = sorted(kit_closure([key]) - {key})
        help_text = 'Request ' + ', '.join(files) + '.'
        if gradle := MODULES[key].get('gradle'):
            help_text += ' Requires a Gradle implementation dependency on ' + ', '.join(gradle) + '.'
        if deps:
            help_text += ' Automatically includes ' + ', '.join(deps) + '.'
        add(key, label, help_text, platforms=NATIVE,
            requires=('ui',), files=files, enforcement=('implemented',))

for key, label in {
    'settings.groups': 'Group related rows', 'settings.pro-first': 'Put the Pro row first',
    'settings.feedback': 'Rating, sharing and feedback', 'settings.appearance': 'Theme and language',
    'settings.update-row': 'Show available updates', 'rows.line-rule': 'Align long rows',
    'rows.control-drop': 'Move controls below narrow text', 'notice.action-placement': 'Place notice actions',
    'text.text-limit': 'Let text wrap', 'colours.raw-colour': 'Use theme colours',
    'dialog.material-dialog': 'Use the shared dialog', 'overlays.raw-overlay': 'Use shared overlays',
    'icons.back-icon': 'Choose the back arrow', 'icons.crown-icon': 'Choose the Pro crown',
    'copy.em-dash': 'Avoid long dashes',
}.items():
    lintable = key.split('.')[-1] in {
        'text-limit', 'raw-colour', 'material-dialog', 'raw-overlay', 'back-icon', 'crown-icon', 'em-dash'}
    add('ui.' + key, label, label + ' in the UI guide.',
        enforcement=('guide', 'lint') if lintable else ('guide',))
add('ui.lint', 'UI warnings', 'Scan Kotlin and English strings for selected UI rules.',
    platforms=NATIVE, enforcement=('lint',))
add('ui.integrity', 'Kit integrity', 'Always check owned source before release.', enforcement=('gate',))
add('ui.integrity.kit-edited', 'Protect owned files', 'Mandatory when the kit is owned.', enforcement=('gate',))

GUIDES = {name: 'inapp.' + name for name in ('review', 'update', 'pro', 'about', 'news')}
GUIDES.update(ui='ui', support='support.replies', store='store.listing', art='store.art', aso='store.aso')

# Exact names override command families. Discovery has no gate.
COMMANDS = {key.split('.')[1]: key for key in CATALOG if key.startswith(('core.', 'store.'))}
COMMANDS.update({
    'deploy': 'release.deploy', 'promote': 'release.promote', 'rollout': 'release.rollout',
    'status': 'release.status', 'share': 'release.share', 'testflight': 'release.testflight',
    'rules': 'firebase.rules.command', 'config show': 'firebase.update-doc.show',
    'config set': 'firebase.update-doc.set', 'remoteconfig': 'firebase.remote-config',
    'firebase': 'firebase.sha', 'firebase config': 'firebase.app-config', 'firebase debug-app': 'firebase.debug-app',
    'stats': 'stats.installs', 'vitals': 'stats.vitals', 'crashes': 'stats.crashes',
    'aso impact': 'stats.aso-impact', 'reviews list': 'stats.reviews.list', 'reviews reply': 'stats.reviews.reply',
    'ui sync': 'ui.kit', 'ui check': 'ui', 'company': 'core.use',
})

# The public distribution omits this optional extension.
if local_catalog := optional.load('local_catalog'):
    local_catalog.register(add, COMMANDS, GUIDES)

START = ('core', 'release.deploy.play', 'release.status', 'release.checks', 'store.whatsnew')
PRESETS = {
    'minimal-v1': (), 'legacy-v1': (), 'compose-standard-v1': ('ui',), 'compose-kit-v1': ('ui',),
    'android-v1': START, 'wear-v1': START, 'flutter-v1': START,
    'flutter-ios-v1': (*START, 'release.deploy.testflight', 'release.testflight'),
    'full-v1': tuple(k for k in CATALOG if '.' not in k),
}
PRESET_KINDS = {'android-v1': ('android',), 'wear-v1': ('android-wear',),
                'flutter-v1': IOS, 'flutter-ios-v1': IOS, 'compose-kit-v1': NATIVE, 'compose-standard-v1': NATIVE}


def command_id(name):
    return COMMANDS.get(name, COMMANDS.get(name.split()[0]))
