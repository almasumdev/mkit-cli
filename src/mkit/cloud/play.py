"""Google Play publishing: edits, bundle upload, tracks, promote, rollout.

Everything that changes Play happens inside an edit: open it, make changes,
validate, then commit or discard. A dry run does all of it on Play's servers
and only skips the commit, which catches a bad bundle or a permission gap
before anything goes live, and a discarded edit spends no versionCode.

Track names: the CLI uses Play Console's words (internal, closed, open, prod);
the API kept older ids (internal, alpha, beta, production). A raw id, such as a
custom closed track, is accepted as-is. A Wear OS module ships on its own
`wear:` track family, found by asking Play which tracks exist rather than by
building names, because Google's naming there is not reliably documented.
"""
import threading
import os
import re
from pathlib import Path

from .. import optional, output
from ..errors import Conflict, MkitError, NeedsConfirm, NotFound, UsageError
from . import auth

_LOCAL = optional.load('local_extras')
TRACKS = {'internal': 'internal', 'closed': 'alpha', 'open': 'beta',
          'prod': 'production', 'production': 'production'}
LABELS = {'internal': 'internal testing', 'alpha': 'closed testing', 'beta': 'open testing',
          'production': 'production'}
WEAR_PREFIX = 'wear:'
WEAR_SUFFIXES = {'internal': ('internal', 'qa'), 'alpha': ('alpha',), 'beta': ('beta',),
                 'production': ('production',)}

WHATSNEW_PREFIX = 'whatsnew-'
WHATSNEW_LIMIT = 500
UPLOAD_RETRIES = 6
_DRAFT_ONLY = 'Only releases with status draft may be created on draft app'
_EDIT_EXPIRED = 'This edit has expired'
# Play's refusal to send an edit for review by itself, which it gives while the
# app has a rejected update or an open policy issue.
_MANUAL_REVIEW = 'changesNotSentForReview'
MANUAL_REVIEW_NOTE = ('Play would not send these changes for review by itself (the app has a '
                      'rejected update or an open policy issue), so they are saved but not '
                      'submitted. Send them in Play Console > Publishing overview > Send '
                      'changes for review.')
# Play's refusal of changesNotSentForReview itself: HTTP 400 "Changes are sent for
# review automatically. The query parameter changesNotSentForReview must not be set."
_HOLD_REFUSED = 'must not be set'
HOLD_REFUSED = ("Play won't hold changes for this app right now; they would be sent for review "
                'straight away. Run without --hold-review when you are ready to send, or make the '
                'changes in Play Console.')
# What Play says when changesInReviewBehavior=ERROR_IF_IN_REVIEW finds changes in review.
_IN_REVIEW = re.compile(r'in review|under review|being reviewed|changesinreviewbehavior|'
                        r'error_if_in_review', re.I)
# The option that cancels a review on purpose, as promote, deploy and rollout spell it.
CANCEL_FLAG = '--in-review cancel'
IN_REVIEW_MODES = {'error': 'error', 'cancel': 'resubmit'}
HELD_NOTE = ('held: not sent for review; send it in Play Console > Publishing overview > Send '
             'changes for review.')

# What Play says (HTTP 403) when a release goes to a track that targets no countries: the production track of
# a new app, until its Countries / regions tab has been filled in. It is not a permission problem.
_NO_COUNTRIES = 'targeting no countries'

NO_WEAR_TRACK = ('No Wear OS track exists on Play, so the watch bundle was not uploaded. Add it '
                 'once in Play Console > Test and release > Advanced settings > Form factors > '
                 'Wear OS, and opt in to the Wear OS review policy on that page.')


COUNTRIES_BY_HAND = 'Add them in Play Console > Production > Countries / regions.'


def no_countries(ctx, detail=None):
    """The refusal for a production track that targets no countries: exit 6, saying how to fix it."""
    fix = _LOCAL.countries_hint(ctx.project.package) if _LOCAL else COUNTRIES_BY_HAND + ' Then run this again.'
    return NeedsConfirm(
        'the production track targets no countries' + (f' (Play said: {detail})' if detail else ''),
        code='PRODUCTION_NO_COUNTRIES',
        hint='This is not a permission problem. ' + fix)


def translate(ctx, error):
    """auth.translate for a Play call, except Play's 403 for a track with no countries, which is its own
    error (exit 6) that says how to set them."""
    if _NO_COUNTRIES in auth.api_message(error).lower():
        return no_countries(ctx, auth.api_message(error))
    return auth.translate(error, 'Play')


def production_countries(ctx, track='production'):
    """What the production track targets, read from Play: {'countries': [codes], 'rest_of_world': bool}, or None
    when Play would not say (the answer is then left to Play's own check at commit). Reads in an edit it discards."""
    from googleapiclient.errors import HttpError
    try:
        with Edit(ctx) as edit:
            got = edit.call(lambda e, p, i: e.countryavailability().get(packageName=p, editId=i, track=track),
                            'read production countries')
    except HttpError:
        return None
    return {'countries': [c.get('countryCode') for c in got.get('countries') or []],
            'rest_of_world': bool(got.get('restOfWorld'))}


def track_id(name):
    return TRACKS.get(name, name)


def label(track):
    base = track[len(WEAR_PREFIX):] if track.startswith(WEAR_PREFIX) else track
    text = LABELS.get(base, base)
    return f'Wear {text}' if track.startswith(WEAR_PREFIX) else text


def hold_review(ctx):
    """True when Play changes should wait in Publishing overview: --hold-review
    on the command line, or [play] hold_review = true in mkit.toml."""
    if getattr(ctx, 'hold_review', False):
        return True
    value = ctx.project.get('play.hold_review', False)
    if isinstance(value, str):  # MKIT_PLAY_HOLD_REVIEW=1 comes in as text
        return value.strip().lower() in ('1', 'true', 'yes', 'on')
    return bool(value)


class Edit:
    """One Play edit, discarded on exit unless it was committed."""

    def __init__(self, ctx, svc=None):
        self.ctx = ctx
        self.package = ctx.project.get('play.package') or ctx.project.package
        if not self.package:
            raise UsageError('app.package is not set in mkit.toml', code='BAD_CONFIG')
        self.svc = svc or auth.play(ctx)
        self.id = None
        self.committed = False
        # Set once Play refuses to send this edit for review by itself.
        self.manual_review = False
        # --hold-review or [play] hold_review: commit with changesNotSentForReview
        # from the start, so the changes wait in Publishing overview until sent.
        self.hold_review = hold_review(ctx)
        # The Google client is not thread-safe: each worker thread gets its
        # own (an injected test service is shared as is).
        self._local = threading.local()
        self._make = None if svc else (lambda: auth.play(ctx))

    def __enter__(self):
        from googleapiclient.errors import HttpError
        try:
            self.id = auth.retry(lambda: self.svc.edits().insert(packageName=self.package, body={}),
                                 'open edit')['id']
        except HttpError as e:
            err = auth.translate(e, 'Play')
            if auth.status_of(e) == 404:
                err = NotFound(f'Play has no app {self.package}',
                               hint='Create it in Play Console and upload once by hand; the API '
                                    'cannot create apps. See `mkit manual`.', code='NO_APP')
            raise err from None
        return self

    def __exit__(self, exc_type, exc, tb):
        if not self.committed and self.id:
            try:
                self.svc.edits().delete(packageName=self.package, editId=self.id).execute()
            except Exception:
                pass
        return False

    @property
    def edits(self):
        return self.svc.edits()

    def _edits(self):
        if self._make is None or threading.current_thread() is threading.main_thread():
            return self.svc.edits()
        if not hasattr(self._local, 'svc'):
            self._local.svc = self._make()
        return self._local.svc.edits()

    def call(self, fn, what):
        """fn(edits, package, edit_id) -> request, run with retry. Safe from
        worker threads: each has its own client."""
        return auth.retry(lambda: fn(self._edits(), self.package, self.id), what)

    def tracks(self):
        resp = self.call(lambda e, p, i: e.tracks().list(packageName=p, editId=i), 'list tracks')
        return resp.get('tracks', [])

    def track(self, track):
        return self.call(lambda e, p, i: e.tracks().get(packageName=p, editId=i, track=track),
                         f'read {track}')

    def set_track(self, track, releases):
        return self.call(lambda e, p, i: e.tracks().update(
            packageName=p, editId=i, track=track, body={'track': track, 'releases': releases}),
            f'stage {track}')

    @property
    def not_sent(self):
        """True when this edit is saved but will not be sent for review by itself."""
        return self.manual_review or self.hold_review

    def validate(self):
        """Validate. When Play will not send the edit for review by itself, it
        refuses to validate it too; the commit, marked to be sent from Play
        Console, then validates it instead (the client has no such mark on
        validate), and the rest of this edit remembers that."""
        from googleapiclient.errors import HttpError
        if self.manual_review:
            return
        try:
            self.call(lambda e, p, i: e.validate(packageName=p, editId=i), 'validate')
        except HttpError as error:
            if _MANUAL_REVIEW not in str(error):
                raise
            self.manual_review = True

    def _refusal(self, error, in_review, cancel_flag):
        """The MkitError for a commit Play refused for a reason we can name, or None."""
        message = auth.api_message(error)
        if self.hold_review and _HOLD_REFUSED in message and _MANUAL_REVIEW in message:
            # Never retry without the mark: that would send the changes for review.
            return MkitError(HOLD_REFUSED, code='HOLD_REVIEW_REFUSED',
                             hint='If [play] hold_review = true is set in mkit.toml, that holds '
                                  'changes too; set it to false.')
        if (in_review == 'error' and auth.status_of(error) < 500 and _MANUAL_REVIEW not in message
                and _IN_REVIEW.search(message)):
            how = f', or pass {cancel_flag} to cancel them and resubmit' if cancel_flag else ''
            return Conflict('Play has changes in review (for example a declaration); wait for '
                            f'review to finish{how}', hint=f'Play said: {message}',
                            code='CHANGES_IN_REVIEW')
        return None

    def commit(self, in_review='error', cancel_flag=None):
        """Commit. in_review='error' (the default) refuses instead of cancelling
        changes that are already in review, such as a declaration; 'resubmit'
        cancels them and sends everything again, and must be asked for by name.
        cancel_flag is the option that asks for it, named in the refusal."""
        from googleapiclient.errors import HttpError
        kwargs = {}
        if in_review == 'error':
            kwargs['changesInReviewBehavior'] = 'ERROR_IF_IN_REVIEW'

        def run():
            extra = {'changesNotSentForReview': True} if self.not_sent else {}
            self.call(lambda e, p, i: e.commit(packageName=p, editId=i, **kwargs, **extra),
                      'commit')
        try:
            run()
        except HttpError as error:
            refusal = self._refusal(error, in_review, cancel_flag)
            if refusal:
                raise refusal from None
            if self.not_sent or _MANUAL_REVIEW not in str(error):
                raise
            self.manual_review = True
            try:
                run()
            except HttpError as again:
                raise (self._refusal(again, in_review, cancel_flag) or again) from None
        self.committed = True
        if self.hold_review:
            output.out.warn(HELD_NOTE)
        elif self.manual_review:
            output.out.warn(MANUAL_REVIEW_NOTE)

    def finish(self, dry_run, in_review='error', cancel_flag=None):
        """Validate, then commit unless this is a dry run."""
        self.validate()
        if not dry_run:
            self.commit(in_review, cancel_flag)


# ------------------------------------------------------------------ tracks

def resolve_track(available, factor, name):
    """The real track id for a form factor and a CLI name, or None."""
    wanted = track_id(name)
    if factor == 'phone':
        return wanted if wanted in available else None
    if wanted.startswith(WEAR_PREFIX):
        return wanted if wanted in available else None
    wear = [t for t in available if t.startswith(WEAR_PREFIX)]
    for suffix in WEAR_SUFFIXES.get(wanted, ()):
        if WEAR_PREFIX + suffix in wear:
            return WEAR_PREFIX + suffix
    if wanted != 'alpha':
        return None
    known = {WEAR_PREFIX + s for group in WEAR_SUFFIXES.values() for s in group}
    custom = [t for t in wear if t not in known]
    if len(custom) == 1:
        return custom[0]
    if len(custom) > 1:
        raise UsageError(f'several Wear closed tracks exist ({", ".join(custom)}); name one with --track')
    return None


def release_notes(project):
    """whatsnew-<locale> files in the configured folder, as Play releaseNotes.
    Checked here because Play rejects an over-long note only at commit, after
    the whole bundle has gone up."""
    folder = project.path('store.whatsnew_dir')
    if not folder or not folder.is_dir():
        return []
    notes = []
    for f in sorted(folder.iterdir()):
        if not f.name.startswith(WHATSNEW_PREFIX):
            continue
        text = f.read_text(encoding='utf-8').strip()
        if len(text) > WHATSNEW_LIMIT:
            raise UsageError(f'{f.name} is {len(text)} characters; Play allows {WHATSNEW_LIMIT}',
                             code='WHATSNEW_TOO_LONG')
        if text:
            notes.append({'language': f.name[len(WHATSNEW_PREFIX):], 'text': text})
    return notes


# What a release note may not hold (docs/store.md): Play shows it as plain text
# under its own "What's new" heading, one change per line.
NOTE_BANNED = {'—': 'em dash', '–': 'en dash', '→': 'arrow', '←': 'arrow',
               '•': 'bullet', '●': 'bullet', '▪': 'bullet', '‣': 'bullet',
               '·': 'middle dot'}
NOTE_MARKERS = ('- ', '* ', '+ ')
NOTE_HEADINGS = {"what's new", 'whats new', 'new in this version', 'release notes'}
_EMOJI = re.compile('[🀀-🫿☀-➿️]')


def note_problems(text):
    """Why one note breaks the house style, as short phrases; empty when it is fine."""
    found = [name for ch, name in NOTE_BANNED.items() if ch in text]
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if ' - ' in text:
        found.append('hyphen used as a dash')
    if any(l.startswith(NOTE_MARKERS) for l in lines):
        found.append('list marker')
    if _EMOJI.search(text):
        found.append('emoji')
    # English only: a translated heading cannot be told from a first change.
    if lines and lines[0].rstrip(':').replace('’', "'").casefold() in NOTE_HEADINGS:
        found.append('heading line (Play shows its own)')
    return list(dict.fromkeys(found))


def check_note_style(notes):
    """Stop a release whose notes break the house style, naming every locale at once."""
    bad = {n['language']: note_problems(n['text']) for n in notes}
    bad = {lang: why for lang, why in bad.items() if why}
    if bad:
        raise UsageError('release notes break the house style: '
                         + '; '.join(f'{lang}: {", ".join(why)}' for lang, why in sorted(bad.items())),
                         code='WHATSNEW_STYLE',
                         hint='Plain lines, one change each: no bullets, dashes, arrows, emoji or '
                              'heading (docs/store.md). `mkit whatsnew check` lists them.')


def _is_draft_only(error):
    # Play answers a completed release on a never-published app with a clean
    # 400 on some tracks and a bare 500 on others; a 500 that survived retry
    # is treated as the same refusal and checked by re-staging as draft.
    from googleapiclient.errors import HttpError
    return isinstance(error, HttpError) and (_DRAFT_ONLY in str(error) or auth.status_of(error) >= 500)


def _releases_for(edit, track, release):
    """The releases to put on `track` for `release`. A staged one goes beside
    the track's completed release, which everyone outside the rollout keeps
    getting: alone on the track, Play gives a staged release to everyone."""
    if release['status'] not in ('inProgress', 'halted'):
        return [release]
    keep = [{k: v for k, v in r.items() if k in ('versionCodes', 'name', 'releaseNotes', 'status')}
            for r in edit.track(track).get('releases', [])
            if r.get('status') == 'completed' and r.get('versionCodes') != release['versionCodes']]
    return keep + [release]


def _stage(edit, track, release):
    """Stage `release` on `track` and validate; fall back to a draft release on
    an app Play still treats as a draft. Returns the status that validated."""
    from googleapiclient.errors import HttpError
    edit.set_track(track, _releases_for(edit, track, release))
    try:
        edit.validate()
        return release['status']
    except HttpError as error:
        if release['status'] == 'draft' or not _is_draft_only(error):
            raise
        draft = {k: v for k, v in release.items() if k != 'userFraction'}
        draft['status'] = 'draft'
        edit.set_track(track, [draft])
        try:
            edit.validate()
        except HttpError:
            raise error from None
        output.out.warn('the app is still a draft on Play, so this went up as a DRAFT release; '
                        'publish it once in Play Console, after which releases complete on their own')
        return 'draft'


# ------------------------------------------------------------------ upload

def _upload(request):
    """Run a resumable upload, reporting real transferred percentage and
    riding out stalls: the resumable session survives a dropped connection."""
    out = output.out
    response, stalls = None, 0
    while response is None:
        try:
            status, response = request.next_chunk(num_retries=5)
        except auth.TRANSIENT as error:
            stalls += 1
            if stalls > UPLOAD_RETRIES:
                raise
            out.warn(f'upload stalled ({type(error).__name__}), resuming [{stalls}/{UPLOAD_RETRIES}]')
            continue
        if status:
            out.upload(int(status.progress() * 100))
    out.upload(100)
    return response


def _media(path, chunk_mb):
    from googleapiclient.http import MediaFileUpload
    return MediaFileUpload(str(path), mimetype='application/octet-stream', resumable=True,
                           chunksize=chunk_mb * 1024 * 1024)


def upload_release(ctx, kind, track='internal', notes=None, dry_run=False, rollout=None,
                   release_name=None, attempts=3, in_review='error'):
    """Upload every module's bundle (and mapping) and point its track at it.

    One release per form factor: Play refuses a watch bundle inside the phone's
    release at review time. A watch bundle with no Wear track is not uploaded
    at all -- an artifact on no track spends a versionCode for nothing.

    An expired edit (someone committed in the Console meanwhile) restarts the
    whole upload on a fresh edit; the bundles in the dead edit went with it.
    Returns [{"module", "track", "versionCode", "status"}].
    """
    from googleapiclient.errors import HttpError
    out = output.out
    modules = kind.modules()
    missing = [str(m.aab) for m in modules if not m.aab.is_file()]
    if missing:
        raise MkitError('bundle not built: ' + ', '.join(missing), code='NO_BUNDLE',
                        hint='`mkit deploy` builds before uploading.')
    notes = release_notes(ctx.project) if notes is None else notes
    chunk = int(ctx.project.get('play.upload_chunk_mb', 4))
    for attempt in range(attempts):
        try:
            with Edit(ctx) as edit:
                available = [t['track'] for t in edit.tracks()]
                plan = []
                for m in modules:
                    target = resolve_track(available, m.factor, track)
                    if target:
                        plan.append((m, target))
                    elif m.factor == 'wear':
                        out.warn(f'{m.label}: {NO_WEAR_TRACK}')
                    else:
                        raise NotFound(f'Play has no "{track}" track for this app '
                                       f'(it has: {", ".join(available) or "none"})')
                out.detail(f"what's new for {len(notes)} locale(s)" if notes else "no what's new notes")
                results = []
                for m, target in plan:
                    out.detail(f'{m.label} bundle {m.aab.stat().st_size / 1_000_000:.1f} MB')
                    try:
                        uploaded = _upload(edit.edits.bundles().upload(
                            packageName=edit.package, editId=edit.id, media_body=_media(m.aab, chunk)))
                    except HttpError as e:
                        if 'already been used' in str(e):
                            raise Conflict(f'Play already has a {m.label} bundle with this versionCode',
                                           hint='Bump before releasing again; `mkit deploy` bumps and builds together.',
                                           code='VERSION_CODE_USED') from None
                        raise
                    code = str(uploaded['versionCode'])
                    if m.mapping.is_file():
                        _upload(edit.edits.deobfuscationfiles().upload(
                            packageName=edit.package, editId=edit.id, apkVersionCode=int(code),
                            deobfuscationFileType='proguard', media_body=_media(m.mapping, chunk)))
                        out.detail(f'{m.label} mapping uploaded')
                    release = {'versionCodes': [code], 'status': 'completed'}
                    if release_name:
                        release['name'] = release_name
                    if notes:
                        release['releaseNotes'] = notes
                    if rollout is not None and target.endswith('production'):
                        release.update(status='inProgress', userFraction=rollout)
                    status = _stage(edit, target, release)
                    out.detail(f'{m.label} versionCode {code} staged on {target} ({status})')
                    results.append({'module': m.label, 'track': target, 'versionCode': code,
                                    'status': status})
                if not dry_run:
                    edit.commit(in_review, CANCEL_FLAG)
                return results
        except HttpError as e:
            if _EDIT_EXPIRED in str(e) and attempt < attempts - 1:
                out.warn(f'Play expired the edit mid-upload; starting again ({attempt + 1}/{attempts - 1})')
                continue
            raise translate(ctx, e) from None


# ------------------------------------------------------------------ promote / rollout / status

def _source_release(releases):
    """A completed release first; a draft one will do on a never-published app."""
    for status in ('completed', 'inProgress', 'draft'):
        found = next((r for r in releases if r.get('status') == status and r.get('versionCodes')), None)
        if found:
            return found
    return None


def promote(ctx, kind, source='internal', dest='prod', rollout=None, dry_run=False,
            notes=None, in_review='error', prepare=None):
    """Point `dest` at what `source` holds, for every form factor. No rebuild.

    The release name and "What's new" travel with the build: they are what the
    testers saw and belong to that binary, not to today's working tree. `notes`
    (releaseNotes entries, as release_notes() reads them) replace the source's,
    for a release that was uploaded by hand with none.
    `prepare`: called once, before the edit is opened, when the destination is production (the caller
    sets what a production release needs there, see commands/release.py).
    Returns [{"factor", "from", "to", "versionCodes", "status"}].
    """
    from googleapiclient.errors import HttpError
    if track_id(source) == track_id(dest):
        raise UsageError(f'from and to are both {dest}; nothing to promote')
    out = output.out
    factors = sorted({m.factor for m in kind.modules()}, key=lambda f: f != 'phone')
    if prepare is not None and track_id(dest) == 'production':
        prepare()
    try:
        with Edit(ctx) as edit:
            available = [t['track'] for t in edit.tracks()]
            moved = []
            for factor in factors:
                src, dst = resolve_track(available, factor, source), resolve_track(available, factor, dest)
                if not src or not dst:
                    out.warn(f'{factor}: no {"source" if not src else "destination"} track, skipped')
                    continue
                found = _source_release(edit.track(src).get('releases', []))
                if not found:
                    out.warn(f'{factor}: nothing on {src} to promote')
                    continue
                release = {'versionCodes': found['versionCodes'], 'status': 'completed'}
                for field in ('releaseNotes', 'name'):
                    if field in found:
                        release[field] = found[field]
                if notes:
                    release['releaseNotes'] = notes
                    out.detail(f"{factor}: what's new for {len(notes)} locale(s) from the whatsnew files")
                elif 'releaseNotes' not in release:
                    out.warn(f'{factor}: the promoted release has no release notes; '
                             'pass --notes whatsnew')
                if rollout is not None and dst.endswith('production'):
                    release.update(status='inProgress', userFraction=rollout)
                status = _stage(edit, dst, release)
                out.detail(f'{factor}: versionCode {", ".join(found["versionCodes"])} {src} -> {dst} ({status})')
                moved.append({'factor': factor, 'from': src, 'to': dst,
                              'versionCodes': found['versionCodes'], 'status': status,
                              'name': found.get('name'),
                              'notes': len(release.get('releaseNotes', []))})
            if not moved:
                raise NotFound(f'nothing on {source} to promote', hint='`mkit status` shows every track.')
            if not dry_run:
                edit.commit(in_review, CANCEL_FLAG)
            return moved
    except HttpError as e:
        raise translate(ctx, e) from None


def rollout(ctx, track, action, fraction=None, dry_run=False, in_review='error'):
    """Change a staged rollout: set a fraction, halt, resume, or complete."""
    from googleapiclient.errors import HttpError
    target = track_id(track)
    try:
        with Edit(ctx) as edit:
            releases = edit.track(target).get('releases', [])
            staged = next((r for r in releases if r.get('status') in ('inProgress', 'halted')), None)
            if not staged:
                raise NotFound(f'no staged rollout on {target}',
                               hint='Only a production release promoted with --rollout is staged.')
            release = {k: v for k, v in staged.items() if k in ('versionCodes', 'name', 'releaseNotes',
                                                                 'userFraction', 'countryTargeting')}
            if action == 'complete':
                release.pop('userFraction', None)
                release['status'] = 'completed'
            elif action == 'halt':
                release['status'] = 'halted'
            elif action == 'resume':
                release['status'] = 'inProgress'
            else:
                if not 0 < fraction < 1:
                    raise UsageError('rollout percentage must be between 0 and 100 (exclusive); '
                                     'use `complete` for 100')
                release.update(status='inProgress', userFraction=fraction)
            # Keep the completed release beside the staged one: it is what
            # everyone outside the rollout still gets.
            others = [r for r in releases if r is not staged and r.get('status') == 'completed']
            edit.set_track(target, others + [release] if action != 'complete' else [release])
            edit.finish(dry_run, in_review, CANCEL_FLAG)
            return {'track': target, 'versionCodes': release['versionCodes'],
                    'status': release['status'], 'userFraction': release.get('userFraction')}
    except HttpError as e:
        raise translate(ctx, e) from None


def status(ctx):
    """Every track and what it holds. Read-only: the edit is always discarded."""
    from googleapiclient.errors import HttpError
    try:
        with Edit(ctx) as edit:
            rows = []
            for t in sorted(edit.tracks(), key=lambda t: (':' in t['track'], t['track'])):
                for r in t.get('releases', []) or [{}]:
                    rows.append({'track': t['track'], 'status': r.get('status', 'empty'),
                                 'versionCodes': r.get('versionCodes', []), 'name': r.get('name', ''),
                                 'userFraction': r.get('userFraction'),
                                 'notes': len(r.get('releaseNotes', []))})
            return rows
    except HttpError as e:
        raise translate(ctx, e) from None
