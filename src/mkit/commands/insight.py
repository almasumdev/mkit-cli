"""How the app is doing: installs, conversion, vitals, crashes, reviews."""
import re
from datetime import datetime, timezone

from .. import platforms, safety
from ..cloud import appstore, auth, insight
from ..errors import UsageError
from ..registry import Arg, command, group

group('reviews', 'Play and App Store reviews: read and reply')

# App Store review ids are UUIDs; Play's are not.
_UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', re.I)


def _wrap(fn, what):
    try:
        return fn()
    except Exception as e:
        raise auth.translate(e, what) from None


@command('stats', 'Installs, uninstalls, active devices, store conversion, ratings, countries',
         risk='read', needs=('play',),
         args=(Arg('days', 'daily rows to show (human output)', type=int, default=14),))
def stats(ctx, args):
    data = _wrap(lambda: insight.stats(ctx), 'Play reports bucket')
    out = ctx.out
    if not out.json:
        if data['window']:
            out.line(f'{ctx.project.name}   {data["window"][0]} to {data["window"][1]}   '
                     '(Play reports lag 3-7 days)', 'dim')
        s, i, r = data['store'], data['installs'], data['ratings']
        out.heading('store listing')
        out.line(f'  visitors {s["visitors"]}   acquisitions {s["acquisitions"]}'
                 + (f'   conversion {s["conversion"]}%' if s['conversion'] is not None else ''))
        out.heading('installs')
        out.line(f'  installs {i["installs"]}   uninstalls {i["uninstalls"]}   '
                 f'net {i["installs"] - i["uninstalls"]:+d}')
        out.line(f'  active devices: latest {i["active_latest"]}, peak {i["active_peak"]}')
        out.heading('ratings')
        out.line(f'  {r["count"]} rating(s)' + (f', average {r["average"]}' if r['average'] else ''))
        if data['countries']:
            out.heading('installs by country')
            out.line('  ' + '   '.join(f'{c} {n}' for c, n in list(data['countries'].items())[:12] if n))
        if data['daily']:
            out.heading('daily')
            out.table([(d['date'], d['installs'], d['uninstalls'], d['active'])
                       for d in data['daily'][-args.days:]], ('date', 'installs', 'uninstalls', 'active'))
    return data


@command('vitals', 'Crash and ANR rates per version (Play Developer Reporting API)', risk='read',
         needs=('play',), args=(Arg('days', 'window in days', type=int, default=28),))
def vitals(ctx, args):
    data = insight.vitals(ctx, args.days)
    if not ctx.out.json:
        for key, label, rate, perceived in (('crash', 'crashes', 'crashRate', 'userPerceivedCrashRate'),
                                            ('anr', 'ANRs', 'anrRate', 'userPerceivedAnrRate')):
            block = data[key]
            ctx.out.heading(f'{label}' + (f'   {block["window"][0]} to {block["window"][1]}' if block.get('window') else ''))
            if not block['rows']:
                ctx.out.line(f'  {block.get("note", "no data")}')
                continue
            ctx.out.table([(r['versionCode'], r['users'], f'{r.get(rate, 0):.2f}%', f'{r.get(perceived, 0):.2f}%')
                           for r in block['rows']], ('versionCode', 'users', label, 'user-perceived'))
        ctx.out.line()
        ctx.out.line("Play's bad-behaviour thresholds: user-perceived crashes 1.09%, ANRs 0.47%", 'dim')
    return data


@command('crashes', 'Top crash and ANR clusters with where they happen', risk='read', needs=('play',),
         args=(Arg('limit', 'how many', type=int, default=10),
               Arg('days', 'how far back, in days', type=int, default=30)))
def crashes(ctx, args):
    issues = insight.crashes(ctx, args.limit, args.days)
    if not ctx.out.json:
        if not issues:
            ctx.out.line(f'no crash or ANR clusters in the last {args.days} days')
        for i in issues:
            ctx.out.line(f'  {i["reports"]:>5} reports  {i["users"]:>4} users  {i["type"]}  '
                         f'v{i["firstVersion"]}-{i["lastVersion"]}')
            ctx.out.line(f'        {i["cause"] or ""}', 'bold')
            ctx.out.line(f'        {i["location"] or ""}', 'dim')
    return {'issues': issues}


@command('reviews list', 'Reviews with text: Play from the last 7 days (the API limit), App Store all',
         risk='read',
         args=(Arg('limit', 'how many, per store', type=int, default=50),
               Arg('translate', 'Play: translate into this language, e.g. en'),
               Arg('unanswered', 'only reviews without a reply', kind='flag'),
               platforms.ARG),
         examples=('mkit reviews list', 'mkit reviews list --unanswered', 'mkit reviews list --platform ios'))
def reviews_list(ctx, args):
    stores = platforms.chosen(ctx.project, args.platform)
    items = []
    if 'android' in stores:
        items += [dict(r, store='play') for r in
                  _wrap(lambda: insight.reviews(ctx, args.limit, args.translate), 'Play reviews')]
    if 'ios' in stores:
        items += appstore.reviews(appstore.Client(ctx), args.limit)
    if args.unanswered:
        items = [r for r in items if not r['replied']]
    if not ctx.out.json:
        if not items:
            ctx.out.line('no reviews with text' + (' in the last 7 days (older ones: `mkit stats` has ratings)'
                                                   if stores == ['android'] else ''))
        for r in items:
            when = datetime.fromtimestamp(int(r['date']), timezone.utc).date() if r['date'] else ''
            where = ('App Store ' + (r.get('territory') or '')) if r['store'] == 'appstore' else 'Play'
            ctx.out.line(f'  {"*" * (r["stars"] or 0):5} {when}  {r["author"]}  {where}  v{r["version"] or "?"}  '
                         f'{"replied" if r["replied"] else "NO REPLY"}   id {r["id"]}')
            if r.get('title'):
                ctx.out.line(f'        {r["title"]}', 'bold')
            ctx.out.line(f'        {r["text"]}')
    return {'reviews': items}


def _review_store(ctx, review_id, wanted):
    """Which store a review id belongs to: --platform if given, the only store
    this app has, or the id's own shape (App Store ids are UUIDs)."""
    if wanted == 'both':
        raise UsageError('a reply goes to one store; pass --platform android or ios')
    stores = platforms.chosen(ctx.project, wanted)
    if len(stores) == 1:
        return stores[0]
    return 'ios' if _UUID.fullmatch(review_id) else 'android'


@command('reviews reply', 'Reply to a review in public (Play 350 characters, App Store 5970)',
         risk='publish',
         args=(Arg('id', 'review id from `mkit reviews list`', kind='positional'),
               Arg('text', 'the reply', kind='positional'),
               platforms.ARG))
def reviews_reply(ctx, args):
    store = _review_store(ctx, args.id, args.platform)
    safety.confirm(ctx, f'Post a public reply to a {platforms.STORES[store]} review', [args.text])
    if ctx.dry_run:
        return {'id': args.id, 'text': args.text, 'store': store, 'dry_run': True}
    if store == 'ios':
        appstore.reply(appstore.Client(ctx), args.id, args.text)
    else:
        _wrap(lambda: insight.reply(ctx, args.id, args.text), 'Play reviews')
    return {'id': args.id, 'replied': True, 'store': store}
