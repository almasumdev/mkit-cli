"""The three kinds of app, and the only things that differ between them:
where the version lives, how a build is run, and where its outputs land.

    flutter        version: x.y.z+n in pubspec.yaml; Gradle project in android/
    android        versionCode/versionName in <module>/build.gradle(.kts), or
                   version.properties at the root if the project keeps it there
    android-wear   android, plus a `wear` module shipped on Play's Wear track

Every bump moves the name AND the code, and the code by exactly 1 whatever the
level: Play only needs it to increase, users only ever see the name, and moving
one without the other ships a build Play takes but users read as the old one.

Files are read and written with newline='' so a bump changes the version and
nothing else. (Reading in text mode turns CRLF into LF, and the whole file
would go back out rewritten in the bump commit.)
"""
import base64
import contextlib
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import proc
from .errors import MkitError, UsageError
from .toolchain import gradlew, tool

TEST_TASK = re.compile(r'test.*|connected.*Test|.*UnitTest')


def is_test_task(task):
    """A Gradle test task (test, testDebugUnitTest, connectedDebugAndroidTest),
    named with or without its project path."""
    return bool(TEST_TASK.fullmatch(task.rsplit(':', 1)[-1]))


def defines_in_file():
    """Windows starts flutter through flutter.bat, which cmd parses again: a value
    with & | % or ^ splits or changes. A JSON file has no shell in between."""
    return os.name == 'nt'


LEVELS = ('major', 'minor', 'patch')


@dataclass(frozen=True)
class Module:
    label: str        # "phone" / "watch": what a person calls it
    factor: str       # "phone" / "wear": which Play track family it ships on
    gradle: str       # Gradle module name
    aab: Path
    mapping: Path


def bump_name(name, level):
    if level not in LEVELS:
        raise UsageError(f'bump must be one of {", ".join(LEVELS)}, not "{level}"')
    parts = [int(p) for p in re.findall(r'\d+', name)[:3]]
    while len(parts) < 3:
        parts.append(0)
    major, minor, patch = parts
    if level == 'major':
        return f'{major + 1}.0.0'
    if level == 'minor':
        return f'{major}.{minor + 1}.0'
    return f'{major}.{minor}.{patch + 1}'


def _read(path):
    try:
        with open(path, encoding='utf-8', newline='') as f:
            return f.read()
    except FileNotFoundError:
        raise MkitError(f'{path} not found', code='NO_VERSION_FILE') from None


def _write(path, text):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


# A lookahead for the line end, never a match: trailing spaces and the CR of a
# CRLF file stay exactly where they were.
_EOL = r'(?=[ \t]*\r?$)'


class VersionSource:
    """One file holding versionName and versionCode."""
    def __init__(self, path):
        self.path = Path(path)

    def read(self):
        raise NotImplementedError

    def write(self, name, code):
        raise NotImplementedError


class PubspecVersion(VersionSource):
    RE = re.compile(r'^(version:[ \t]*)(\d+\.\d+\.\d+)\+(\d+)' + _EOL, re.M)

    def read(self):
        m = self.RE.search(_read(self.path))
        if not m:
            raise MkitError(f'no "version: x.y.z+n" line in {self.path}', code='NO_VERSION')
        return m.group(2), int(m.group(3))

    def write(self, name, code):
        text = self.RE.sub(lambda m: f'{m.group(1)}{name}+{code}', _read(self.path), count=1)
        _write(self.path, text)


class GradleVersion(VersionSource):
    CODE = re.compile(r'^([ \t]*versionCode[ \t]*=?[ \t]*)(\d+)' + _EOL, re.M)
    NAME = re.compile(r'''^([ \t]*versionName[ \t]*=?[ \t]*["'])([^"']+)(["'])''' + _EOL, re.M)

    def read(self):
        text = _read(self.path)
        code, name = self.CODE.search(text), self.NAME.search(text)
        if not code or not name:
            raise MkitError(f'no literal versionCode/versionName in {self.path}', code='NO_VERSION',
                            hint='Set version_file under [app] if the version lives elsewhere.')
        return name.group(2), int(code.group(2))

    def write(self, name, code):
        text = _read(self.path)
        text = self.CODE.sub(lambda m: f'{m.group(1)}{code}', text, count=1)
        text = self.NAME.sub(lambda m: f'{m.group(1)}{name}{m.group(3)}', text, count=1)
        _write(self.path, text)


class PropertiesVersion(VersionSource):
    CODE = re.compile(r'^([ \t]*versionCode[ \t]*=[ \t]*)(\d+)' + _EOL, re.M)
    NAME = re.compile(r'^([ \t]*versionName[ \t]*=[ \t]*)([^\s#]+)' + _EOL, re.M)

    def read(self):
        text = _read(self.path)
        code, name = self.CODE.search(text), self.NAME.search(text)
        if not code or not name:
            raise MkitError(f'no versionCode/versionName in {self.path}', code='NO_VERSION')
        return name.group(2), int(code.group(2))

    def write(self, name, code):
        text = _read(self.path)
        text = self.CODE.sub(lambda m: f'{m.group(1)}{code}', text, count=1)
        text = self.NAME.sub(lambda m: f'{m.group(1)}{name}', text, count=1)
        _write(self.path, text)


def version_source(path):
    path = Path(path)
    if path.name == 'pubspec.yaml':
        return PubspecVersion(path)
    if path.suffix == '.properties':
        return PropertiesVersion(path)
    return GradleVersion(path)


_DEBUG_BLOCK = re.compile(r'(?:\bdebug\s*|getByName\(\s*"debug"\s*\)\s*|named\(\s*"debug"\s*\)\s*)\{')
_ID_SUFFIX = re.compile(r'''applicationIdSuffix\s*=?\s*["']([^"']*)["']''')


def gradle_debug_suffix(text):
    """The debug build type's applicationIdSuffix in a module's Gradle file
    (Groovy or Kotlin DSL), or '' when it sets none.

    Only the debug block counts: a suffix on another build type or a flavour
    says nothing about where a debug build installs.
    """
    for match in _DEBUG_BLOCK.finditer(text):
        depth, i = 1, match.end()
        while i < len(text) and depth:
            depth += {'{': 1, '}': -1}.get(text[i], 0)
            i += 1
        found = _ID_SUFFIX.search(text, match.end(), i)
        if found:
            return found.group(1)
    return ''


class Kind:
    name = ''

    def __init__(self, project):
        self.project = project
        self.root = project.root
        self.module = project.get('app.module', 'app')

    # ---------------------------------------------------------------- version

    def default_version_file(self):
        raise NotImplementedError

    @property
    def version(self):
        custom = self.project.get('app.version_file')
        return version_source(self.root / custom if custom else self.default_version_file())

    def current_version(self):
        return self.version.read()

    def bump(self, level='patch'):
        """Rewrite the version file. Returns (old_name, old_code, new_name, new_code)."""
        old_name, old_code = self.current_version()
        new_name, new_code = bump_name(old_name, level), old_code + 1
        self.version.write(new_name, new_code)
        return old_name, old_code, new_name, new_code

    # ---------------------------------------------------------------- packages

    def module_gradle_file(self):
        for name in ('build.gradle.kts', 'build.gradle'):
            path = self.android_dir / self.module / name
            if path.is_file():
                return path
        return None

    def debug_package(self):
        """Where a debug build installs.

        `app.debug_suffix` in mkit.toml wins; otherwise it is read from the
        debug build type in Gradle. It used to be assumed to be ".debug", so on
        an app without a suffix `run -c` cleaned a package that did not exist
        and left the real one alone.
        """
        suffix = self.project.get('app.debug_suffix')
        if suffix is None:
            gradle = self.module_gradle_file()
            suffix = gradle_debug_suffix(gradle.read_text(encoding='utf-8')) if gradle else ''
        return self.project.package + suffix

    def installed_package(self, release=False):
        """The package a run of that variant puts on the device."""
        return self.project.package if release else self.debug_package()

    # ---------------------------------------------------------------- build

    @property
    def android_dir(self):
        return self.root

    def signing_candidates(self):
        return [self.android_dir / 'key.properties', self.root / 'keystore.properties',
                self.root / 'key.properties']

    def signing_file(self):
        custom = self.project.get('app.signing')
        if custom:
            path = self.root / custom
            return path if path.is_file() else None
        return next((p for p in self.signing_candidates() if p.is_file()), None)

    def modules(self):
        base = self.root / self.module / 'build' / 'outputs'
        return [Module('phone', 'phone', self.module,
                       base / 'bundle' / 'release' / f'{self.module}-release.aab',
                       base / 'mapping' / 'release' / 'mapping.txt')]

    def prepare(self, variant, env):
        """Anything that must run before Gradle for this variant."""

    def gradle_args(self):
        """Extra Gradle arguments for every build of this app."""
        return []

    def gradle_args_for(self, tasks):
        """gradle_args for tasks a person names (`mkit gradle`): none when one of
        them runs tests, which do not get build-time values (like `flutter test`)."""
        return [] if any(is_test_task(t) for t in tasks) else self.gradle_args()

    def pin_flutter_sdk_for_gradle(self):
        """Before a bare Gradle run: only Flutter apps have an SDK to point it at."""

    def bundle(self, env):
        """Build every module's release bundle. Returns the modules built."""
        self.prepare('release', env)
        tasks = [f':{m.gradle}:bundleRelease' for m in self.modules()]
        proc.stream([gradlew(self.android_dir), *tasks, *self.gradle_args()], 'gradlew ' + ' '.join(tasks),
                    cwd=self.android_dir, env=env)
        return self.modules()

    def apk_dir(self, variant):
        return self.root / self.module / 'build' / 'outputs' / 'apk' / variant

    def assemble(self, variant, env):
        """Build the phone APK for `variant`; return (applicationId, apk path)."""
        self.prepare(variant, env)
        task = f':{self.module}:assemble{variant.capitalize()}'
        proc.stream([gradlew(self.android_dir), task, *self.gradle_args()], f'gradlew {task}',
                    cwd=self.android_dir, env=env)
        directory = self.apk_dir(variant)
        meta_file = directory / 'output-metadata.json'
        if not meta_file.is_file():
            raise MkitError(f'no output-metadata.json in {directory}', code='NO_APK')
        meta = json.loads(meta_file.read_text(encoding='utf-8'))
        elements = meta.get('elements', [])
        if len(elements) != 1:
            raise MkitError('expected one APK for this variant; split APKs are not supported by run',
                            code='NO_APK')
        return meta['applicationId'], directory / elements[0]['outputFile']

    def test(self, device, env):
        """Run the project's tests against `device`. Returns the exit code."""
        task = f':{self.module}:connectedDebugAndroidTest'
        return proc.interactive([gradlew(self.android_dir), task], cwd=self.android_dir, env=env)

    # ---------------------------------------------------------------- iOS

    @property
    def ios_dir(self):
        """The Xcode project folder, or None for a kind that has no iOS app."""
        return None

    def ios_bundle_id(self):
        return self.project.get('appstore.bundle_id') or self.project.package

    def require_ios(self):
        if self.ios_dir is None:
            raise UsageError(f'[appstore] needs an app with an iOS project; kind "{self.name}" has none',
                             hint='iOS releases work for Flutter apps (kind = "flutter").',
                             code='NO_IOS')
        if not self.ios_dir.is_dir():
            raise MkitError(f'{self.ios_dir} not found', code='NO_IOS',
                            hint='Add the iOS app with `flutter create --platforms ios .`.')
        return self.ios_dir


class Flutter(Kind):
    name = 'flutter'

    def default_version_file(self):
        return self.root / 'pubspec.yaml'

    @property
    def android_dir(self):
        return self.root / 'android'

    def modules(self):
        base = self.root / 'build' / 'app' / 'outputs'
        return [Module('phone', 'phone', 'app',
                       base / 'bundle' / 'release' / 'app-release.aab',
                       base / 'mapping' / 'release' / 'mapping.txt')]

    def apk_dir(self, variant):
        return self.root / 'build' / 'app' / 'outputs' / 'apk' / variant

    def dart_defines(self):
        """app.dart_defines: compile-time values every build gets, as
        ["KEY=value", ...]. A table of strings, e.g.
        dart_defines = { API_URL = "https://api.example.com" }."""
        table = self.project.get('app.dart_defines')
        if not table:
            return []
        if not isinstance(table, dict):
            raise UsageError('app.dart_defines must be a table, e.g. { API_URL = "https://..." }',
                             code='BAD_CONFIG')
        defines = []
        for key, value in table.items():
            if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]*', str(key)) or isinstance(value, (dict, list)):
                raise UsageError(f'app.dart_defines: "{key}" needs a plain name and a string, number or bool value',
                                 code='BAD_CONFIG')
            text = ('true' if value else 'false') if isinstance(value, bool) else str(value)
            defines.append(f'{key}={text}')
        return defines

    def gradle_args(self):
        """Gradle takes Flutter's defines as one property: each KEY=value
        base64 encoded, joined by commas (flutter_tools encodeDartDefines)."""
        defines = self.dart_defines()
        if not defines:
            return []
        encoded = ','.join(base64.b64encode(d.encode('utf-8')).decode('ascii') for d in defines)
        return [f'-Pdart-defines={encoded}']

    @contextlib.contextmanager
    def define_flags(self):
        """The flutter arguments that carry app.dart_defines, for one command.
        On Windows they go through a temporary --dart-define-from-file JSON file
        (Flutter 3.7+), deleted afterwards; elsewhere plain --dart-define flags."""
        defines = self.dart_defines()
        if not defines:
            yield []
        elif not defines_in_file():
            yield [f'--dart-define={d}' for d in defines]
        else:
            fd, name = tempfile.mkstemp(prefix='mkit-defines-', suffix='.json')
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    json.dump(dict(d.split('=', 1) for d in defines), f)
                yield [f'--dart-define-from-file={name}']
            finally:
                Path(name).unlink(missing_ok=True)

    def pin_flutter_sdk_for_gradle(self):
        """`mkit gradle` runs Gradle without flutter in front of it, so android/
        local.properties still names whatever SDK last wrote it. With flutter_sdk
        pinned, point its flutter.sdk key (only that key) at the pinned SDK."""
        from . import config
        bin_dir = config.flutter_sdk_bin(self.project)
        if bin_dir is None:
            return
        value = 'flutter.sdk=' + str(bin_dir.parent).replace('\\', '\\\\')
        path = self.android_dir / 'local.properties'
        raw = path.read_text(encoding='utf-8', newline='') if path.is_file() else ''
        newline = '\r\n' if '\r\n' in raw else '\n'
        lines = raw.split(newline) if raw else []
        for i, line in enumerate(lines):
            if re.match(r'\s*flutter\.sdk\s*[=:]', line):
                if line == value:
                    return
                lines[i] = value
                break
        else:
            if lines and lines[-1] == '':
                lines.insert(len(lines) - 1, value)
            else:
                lines.append(value)
                lines.append('')
        path.write_text(newline.join(lines), encoding='utf-8', newline='')

    def prepare(self, variant, env):
        """`flutter build apk --<variant> --config-only` regenerates the plugin
        registrant and Gradle config for this mode. A registrant last written by
        `flutter test` still names integration_test, which release does not
        compile in. Needs no JDK; the Gradle wrapper then builds with ours."""
        proc.stream([tool('flutter'), 'build', 'apk', f'--{variant}', '--config-only'],
                    f'flutter build apk --{variant} --config-only', cwd=self.root, env=env,
                    quiet=True)

    def test(self, device, env):
        flutter = tool('flutter')
        code = proc.interactive([flutter, 'test'], cwd=self.root, env=env)
        if code != 0 or not (self.root / 'integration_test').is_dir():
            return code
        return proc.interactive([flutter, 'test', 'integration_test', '-d', device],
                                cwd=self.root, env=env)

    # ---------------------------------------------------------------- iOS
    #
    # The pubspec version is the iOS version too: Info.plist reads it through
    # $(FLUTTER_BUILD_NAME) and $(FLUTTER_BUILD_NUMBER), so one bump moves both
    # stores and a build number is never reused on either.

    @property
    def ios_dir(self):
        return self.root / 'ios'

    def _pbxproj(self):
        path = self.ios_dir / 'Runner.xcodeproj' / 'project.pbxproj'
        return path.read_text(encoding='utf-8', errors='replace') if path.is_file() else ''

    def ios_bundle_id(self):
        """[appstore] bundle_id, else the Runner target's bundle id in Xcode,
        else the Android package."""
        configured = self.project.get('appstore.bundle_id')
        if configured:
            return configured
        found = [m for m in re.findall(r'PRODUCT_BUNDLE_IDENTIFIER = "?([\w.\-]+)"?;', self._pbxproj())
                 if not m.endswith('Tests')]
        return found[0] if found else self.project.package

    def ios_team(self):
        """[appstore] team_id, else the development team the Xcode project signs with."""
        configured = self.project.get('appstore.team_id')
        if configured:
            return configured
        found = re.search(r'DEVELOPMENT_TEAM = "?(\w+)"?;', self._pbxproj())
        return found.group(1) if found else None

    def info_plist(self):
        import plistlib
        path = self.ios_dir / 'Runner' / 'Info.plist'
        try:
            with open(path, 'rb') as f:
                return plistlib.load(f)
        except (OSError, ValueError, plistlib.InvalidFileException):
            return {}

    def declares_encryption(self):
        """Whether Info.plist answers export compliance. Without it every
        TestFlight build waits at "Missing Compliance" until someone answers by hand."""
        return 'ITSAppUsesNonExemptEncryption' in self.info_plist()

    @property
    def ipa_dir(self):
        return self.root / 'build' / 'ios' / 'ipa'

    def export_options(self):
        """The export options plist: [appstore] export_options if the app keeps
        its own, else one for automatic signing, the way Xcode archives."""
        import plistlib
        custom = self.project.get('appstore.export_options')
        if custom:
            path = self.root / custom
            if not path.is_file():
                raise MkitError(f'[appstore] export_options: {path} not found', code='BAD_CONFIG')
            return path
        options = {'method': 'app-store-connect', 'signingStyle': 'automatic',
                   'uploadSymbols': True, 'destination': 'export'}
        team = self.ios_team()
        if team:
            options['teamID'] = team
        path = self.root / 'build' / 'ios' / 'mkit-ExportOptions.plist'
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'wb') as f:
            plistlib.dump(options, f)
        return path

    def last_ipa(self):
        found = sorted(self.ipa_dir.glob('*.ipa'), key=lambda p: p.stat().st_mtime) \
            if self.ipa_dir.is_dir() else []
        return found[-1] if found else None

    @property
    def archive_path(self):
        return self.root / 'build' / 'ios' / 'archive' / 'Runner.xcarchive'

    def build_ipa(self, env):
        """Archive and export the release IPA. Returns the IPA, or None when
        the archive was made but flutter could not export it (it signs only
        with this Mac's keychain and Xcode accounts, and exits 0 when that
        fails); the caller then exports with the App Store Connect key.

        The last IPA and archive go first, so a failed build can never leave
        last week's binary to be exported or uploaded."""
        self.require_ios()
        for old in self.ipa_dir.glob('*.ipa') if self.ipa_dir.is_dir() else ():
            old.unlink()
        shutil.rmtree(self.archive_path, ignore_errors=True)
        options = self.export_options()
        with self.define_flags() as defines:
            proc.stream([tool('flutter'), 'build', 'ipa', '--release', f'--export-options-plist={options}',
                         *defines],
                        'flutter build ipa', cwd=self.root, env=env)
        ipa = self.last_ipa()
        if ipa:
            return ipa
        if not self.archive_path.is_dir():
            raise MkitError(f'flutter build ipa made no archive at {self.archive_path}', code='NO_ARCHIVE')
        return None

    def build_ios_app(self, env, simulator):
        """A Runner.app to install directly: for a simulator (debug) or a
        phone (release, which launches without a debugger attached)."""
        self.require_ios()
        flags = ['--simulator', '--debug'] if simulator else ['--release']
        with self.define_flags() as defines:
            proc.stream([tool('flutter'), 'build', 'ios', *flags, *defines],
                        'flutter build ios ' + ' '.join(flags),
                        cwd=self.root, env=env)
        app = self.root / 'build' / 'ios' / ('iphonesimulator' if simulator else 'iphoneos') / 'Runner.app'
        if not app.is_dir():
            raise MkitError(f'{app} was not built', code='NO_APP_BUNDLE')
        return app


class Android(Kind):
    name = 'android'

    def default_version_file(self):
        if (self.root / 'version.properties').is_file():
            return self.root / 'version.properties'
        for f in ('build.gradle.kts', 'build.gradle'):
            if (self.root / self.module / f).is_file():
                return self.root / self.module / f
        return self.root / self.module / 'build.gradle.kts'


class AndroidWear(Android):
    """A phone module plus a watch module. Play has required the watch to ship on
    its own Wear OS track since August 2023; the upload step resolves that."""
    name = 'android-wear'

    def modules(self):
        wear = self.project.get('app.wear_module', 'wear')
        base = self.root / wear / 'build' / 'outputs'
        return super().modules() + [
            Module('watch', 'wear', wear,
                   base / 'bundle' / 'release' / f'{wear}-release.aab',
                   base / 'mapping' / 'release' / 'mapping.txt')]


KINDS = {k.name: k for k in (Flutter, Android, AndroidWear)}


def for_project(project):
    kind = project.kind
    if kind not in KINDS:
        raise UsageError(f'app.kind is "{kind}"; set it to one of {", ".join(KINDS)} in mkit.toml',
                         code='BAD_CONFIG')
    return KINDS[kind](project)
