"""Which stores a command works on: Google Play (android) and the App Store (ios).

A store is on when its table is in mkit.toml: [play] for Android, [appstore]
for iOS. A command that serves both (deploy, status, promote, reviews) does
every store this app has switched on, and --platform narrows it to one:

    [play] only            android
    [appstore] only        ios
    both                   android and ios; --platform android|ios for one

Naming a store the app has not switched on is a usage error, never a silent
no-op: it is almost always the wrong folder or a forgotten table.
"""
import shutil
import sys

from .errors import MkitError, UsageError
from .registry import Arg

FEATURES = {'android': 'play', 'ios': 'appstore'}
STORES = {'android': 'Google Play', 'ios': 'App Store'}
CHOICES = ('android', 'ios', 'both')

ARG = Arg('platform', 'android (Google Play), ios (App Store) or both; '
                      'default: every store this app has switched on', choices=CHOICES)


def configured(project):
    return [name for name, feature in FEATURES.items() if project.has(feature)]


def chosen(project, wanted=None, action=None):
    """The platforms to work on, in order (android first)."""
    have = configured(project)
    if action and project.has('use'):
        from .catalog import TARGETS
        targets = TARGETS[action]
        if wanted:
            for platform, key in targets.items():
                if wanted in ('both', platform):
                    project.selection.require(key)
        have = [p for p in have if project.allows(targets[p])]
        if not have:
            needed = ' or '.join(f'[{FEATURES[p]}]' for p, k in targets.items() if project.allows(k))
            raise UsageError(f'{action} needs a configured selected store. Add {needed or action}.',
                             code='FEATURE_OFF')
    if not have:
        raise UsageError('neither [play] nor [appstore] is in mkit.toml',
                         hint='Add [play] for Google Play, [appstore] for the App Store. '
                              '`mkit doctor` lists every feature.', code='FEATURE_OFF')
    if wanted in (None, 'both'):
        if wanted == 'both' and len(have) < len(FEATURES):
            missing = [FEATURES[p] for p in FEATURES if p not in have]
            raise UsageError(f'--platform both needs [play] and [appstore]; this app has no '
                             f'[{missing[0]}]', code='FEATURE_OFF')
        return have
    if wanted not in FEATURES:
        raise UsageError(f'--platform must be one of {", ".join(CHOICES)}')
    if wanted not in have:
        raise UsageError(f'[{FEATURES[wanted]}] is not in mkit.toml, so this app has no '
                         f'{STORES[wanted]}', hint=f'Add a [{FEATURES[wanted]}] table to switch it on.',
                         code='FEATURE_OFF')
    return [wanted]


def is_mac():
    return sys.platform == 'darwin'


def can_build_ios():
    """Building and uploading an iOS app needs macOS with Xcode. Reading App
    Store Connect (status, reviews, submitting a build) does not."""
    return is_mac() and shutil.which('xcrun') is not None


def require_mac(what='an iOS build'):
    if not can_build_ios():
        raise MkitError(f'{what} needs macOS with Xcode', code='NO_XCODE',
                        hint='Run it on a Mac with Xcode installed (xcode-select --install for the '
                             'command line tools is not enough to archive).')
