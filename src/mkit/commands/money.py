"""In-app products, subscriptions and prices."""
from .. import safety
from ..cloud import auth, money
from ..errors import DRIFT
from ..registry import Arg, command, group

group('products', 'one-time products, their offers, and subscriptions')
group('prices', "Google Play's regional prices")


def _svc(ctx):
    return auth.play(ctx, timeout=120), ctx.project.get('play.package') or ctx.project.package


@command('products list', 'What Play holds: every one-time product and subscription', risk='read',
         needs=('play',))
def products_list(ctx, args):
    svc, package = _svc(ctx)
    try:
        products, subs = money.list_remote(svc, package)
    except Exception as e:
        raise auth.translate(e, 'Play') from None
    rows = []
    for p in products:
        for o in p.get('purchaseOptions', []) or [{}]:
            rows.append({'kind': 'product', 'id': p['productId'], 'part': o.get('purchaseOptionId', ''),
                         'state': o.get('state', ''), 'title': (p.get('listings') or [{}])[0].get('title', '')})
    for s in subs:
        for b in s.get('basePlans', []) or [{}]:
            rows.append({'kind': 'subscription', 'id': s['productId'], 'part': b.get('basePlanId', ''),
                         'state': b.get('state', ''), 'title': (s.get('listings') or [{}])[0].get('title', '')})
    if not ctx.out.json:
        if rows:
            ctx.out.table([(r['kind'], r['id'], r['part'], r['state'], r['title']) for r in rows],
                          ('kind', 'id', 'option/plan', 'state', 'title'))
        else:
            ctx.out.line('no products or subscriptions on Play')
    return {'items': rows}


def _show(out, changes):
    if out.json:
        return
    if not changes:
        out.line('  no changes: Play matches the products file', 'green')
    for c in changes:
        detail = ''
        if c['kind'] == 'base_plan':
            detail = 'no new sales; people who subscribe already keep it'
        elif c['kind'] == 'offer':
            detail = _offer_detail(c)
        elif c['kind'] == 'trial':
            if c['action'] == 'update':
                parts = []
                if c.get('from') != c['trial']:
                    parts.append(f'length {c.get("from")} -> {c["trial"]}')
                if c.get('regions_added'):
                    parts.append(f'reach {len(c["regions_added"])} more regions')
                if c.get('paid'):
                    parts.append('phase becomes free (it charges now)')
                detail = ', '.join(parts)
            else:
                detail = {'create': f'free for {c["trial"]}, then activate',
                          'activate': f'state {c.get("state")} -> ACTIVE'}[c['action']]
        elif c['kind'] == 'intro':
            if c['action'] == 'update':
                parts = []
                if c.get('from') != c['intro_period']:
                    parts.append(f'length {c.get("from")} -> {c["intro_period"]}')
                if c.get('prices'):
                    parts.append('prices ' + ', '.join(f'{r} {v["from"]}->{v["to"]}'
                                                       for r, v in sorted(c['prices'].items())))
                if c.get('anchors'):
                    parts.append(_anchors_text(c['anchors']))
                if c.get('regions_added'):
                    parts.append(f'reach {len(c["regions_added"])} more regions')
                if c.get('unavailable') or c.get('other_regions_off'):
                    parts.append('turn on sales to new subscribers')
                if c.get('targeting'):
                    parts.append('only people who never had this subscription')
                if c.get('tags'):
                    parts.append('add the intro tag')
                if c.get('shape'):
                    parts.append(f'billing phases change: {c.get("phases")} phase(s), recurrence '
                                 f'{c.get("recurrence")} -> 1')
                detail = ', '.join(parts) or 'offer settings change'
            else:
                detail = {'create': f'{c["intro_usd"]} USD for {c["intro_period"]}, then activate',
                          'activate': f'state {c.get("state")} -> ACTIVE'}[c['action']]
        elif c['kind'] == 'subscription' and c['action'] == 'create':
            detail = 'base plans ' + ', '.join(c['base_plans'])
        elif c['kind'] == 'subscription' and len(c.get('base_plans', [])) > 1:
            parts = []
            for p in c['plans']:
                what = []
                if p['action'] == 'create':
                    what.append('add base plan')
                if p['prices']:
                    what.append('prices ' + ', '.join(f'{r} {v["from"]}->{v["to"]}'
                                                      for r, v in sorted(p['prices'].items())))
                if p.get('anchors'):
                    what.append(_anchors_text(p['anchors']))
                if p['action'] == 'update' and p.get('state') != 'ACTIVE':
                    what.append(f'state {p.get("state")} -> ACTIVE')
                parts.append(f'{p["id"]}: ' + ', '.join(what))
            if c['listings']:
                parts.append('listing ' + ', '.join(c['listings']))
            detail = '; '.join(parts)
        elif c['action'] == 'update':
            parts = []
            if c['prices']:
                parts.append('prices ' + ', '.join(f'{r} {v["from"]}->{v["to"]}' for r, v in sorted(c['prices'].items())))
            if c.get('anchors'):
                parts.append(_anchors_text(c['anchors']))
            if c['listings']:
                parts.append('listing ' + ', '.join(c['listings']))
            if c.get('state') != 'ACTIVE':
                parts.append(f'state {c.get("state")} -> ACTIVE')
            detail = '; '.join(parts)
        out.line(f'  {c["action"]:8} {c["kind"]:12} {c["id"]}  {detail}')


def _anchors_text(anchors):
    """The price for markets Play adds later, as `later markets usd 2.59->3.0`."""
    return 'later markets ' + ', '.join(f'{k} {v["from"]}->{v["to"]}' for k, v in sorted(anchors.items()))


def _day(value):
    """2026-12-31T00:00:00Z reads as 2026-12-31; any other time stays whole."""
    if isinstance(value, str) and value.endswith('T00:00:00Z'):
        return value[:10]
    return value


def _paid(p):
    """`9.99/4.99`, the normal and the offer price; `9.99/50% off` for a percentage."""
    if p is None:
        return 'none'
    if 'launch' in p:
        offer = money.price_text(p['launch'])
    else:
        offer = f'{p["discount_pct"]}% off' if 'discount_pct' in p else 'no discount'
    return f'{money.price_text(p["normal"])}/{offer}'


def _prices_text(prices):
    return 'normal/offer ' + ', '.join(f'{r} {p["currency"]} {_paid(p)}' for r, p in sorted(prices.items()))


def _offer_detail(c):
    window = c['body']['discountedOffer']
    if c['action'] == 'create':
        when = f'until {_day(window["endTime"])}'
        if 'startTime' in window:
            when = f'{_day(window["startTime"])} to {_day(window["endTime"])}'
        if 'price_usd' in c:
            return (f'{money.price_text(c["price_usd"])} USD offer price in {c["regions"]} region(s), {when}, '
                    f'then activate; {_prices_text(c["prices"])}')
        return f'{c["discount_pct"]}% off in {c["regions"]} region(s), {when}, then activate'
    parts = []
    for field, v in c['changes'].items():
        if field == 'regions':
            parts.append(f'add region(s) {", ".join(v["added"])}')
        elif field == 'price':
            parts.append('normal/offer ' + ', '.join(
                f'{r} {d["to"]["currency"]} {_paid(d["from"])} -> {_paid(d["to"])}' for r, d in sorted(v.items())))
        elif field == 'discount_pct':
            fix = f' (fix {", ".join(v["regions"])})' if v.get('regions') else ''
            parts.append(f'discount {v["from"]}% -> {v["to"]}%{fix}')
        elif field == 'tags':
            parts.append(f'tags {v["from"]} -> {v["to"]}')
        else:
            parts.append(f'{field} {_day(v["from"]) or "none"} -> {_day(v["to"])}')
    if c.get('state') != 'ACTIVE':
        parts.append(f'state {c.get("state")} -> ACTIVE')
    if c['action'] == 'activate' and c.get('prices'):
        parts.append(_prices_text(c['prices']))
    return '; '.join(parts)


def _public(changes):
    return [{k: v for k, v in c.items() if k != 'body'} for c in changes]


@command('products plan', 'Compare the products file with Play (changes nothing)', risk='plan',
         needs=('play', 'store'))
def products_plan(ctx, args):
    data = money.load(ctx.project)
    svc, package = _svc(ctx)
    try:
        changes = money.plan(svc, package, data)
    except Exception as e:
        raise auth.translate(e, 'Play') from None
    _show(ctx.out, changes)
    if changes:
        ctx.exit_code = DRIFT
    return {'changes': _public(changes)}


@command('products apply',
         'Create or update products, their offers and subscriptions to match the file, and activate them',
         risk='publish', needs=('play', 'store'))
def products_apply(ctx, args):
    data = money.load(ctx.project)
    svc, package = _svc(ctx)
    try:
        changes = money.plan(svc, package, data)
        _show(ctx.out, changes)
        if not changes:
            return {'changes': [], 'changed': False}
        safety.confirm(ctx, f'Apply {len(changes)} product change(s) to {package}',
                       [f'{c["action"]} {c["kind"]} {c["id"]}' for c in changes])
        if ctx.dry_run:
            return {'changes': _public(changes), 'dry_run': True}
        money.apply(svc, package, data, changes)
    except Exception as e:
        raise auth.translate(e, 'Play') from None
    if not ctx.out.json:
        ctx.out.line(f'{len(changes)} change(s) applied and activated', 'green')
    return {'changes': _public(changes), 'changed': True}


@command('prices convert', "Google Play's own local price for every region, from one price",
         risk='read', needs=('play',),
         args=(Arg('amount', 'price, tax exclusive, e.g. 4.99', kind='positional', type=float),
               Arg('currency', 'currency of the amount', default='USD')),
         examples=('mkit prices convert 4.99',))
def prices_convert(ctx, args):
    svc, package = _svc(ctx)
    try:
        result = money.convert(svc, package, args.amount, args.currency)
    except Exception as e:
        raise auth.translate(e, 'Play') from None
    if not ctx.out.json:
        ctx.out.table([(r, v['currency'], v['amount']) for r, v in sorted(result.items())],
                      ('region', 'currency', 'amount'))
    return {'amount': args.amount, 'currency': args.currency, 'regions': result}
