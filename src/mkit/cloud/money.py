"""In-app products and subscriptions, described in a file and applied to Play.

The file is [store] products in mkit.toml (e.g. store/products.toml):

    regions_version = "2022/02"   # pinned: a region Google adds later does not re-price anything

    [pricing]                     # how an anchor USD price becomes local prices
    pin_nominal = ["USD", "EUR", "GBP"]   # 4.99 stays 4.99 in these
    ending      = "49/99"                 # optional: every region rounded up to a 49 or 99 price
                                          # ("99", "49/99", or "9": the next price ending in 9, never 09)
    whole_unit  = ["INR", "BDT"]          # prices like 499, not 4.99
    [pricing.rates]                        # units per USD, refresh by hand
    EUR = 0.86
    INR = 94.79
    [pricing.regions]                      # currency -> Play region codes set explicitly
    EUR = ["DE", "FR"]
    INR = ["IN"]

    [[product]]                   # one-time product
    id = "pro_lifetime"
    usd = 4.99
    title = "Pro"
    description = "One payment, Pro forever."

    [[product.offer]]             # a discount offer on that product's purchase option
    id = "launch"                 # offerId: lower-case letters, digits, hyphens
    discount_pct = 50             # 1..99, the same relative discount in every region it sells in
    start = "2026-11-01"          # optional; UTC midnight
    end = "2026-12-31"            # required
    tags = ["launch"]             # optional offer tags for the billing library
    purchase_option = "buy"       # optional; default: the product's own (single/legacy) option

    [[subscription]]
    id = "pro_monthly"
    base_plan = "monthly"
    period = "P1M"
    usd = 0.99
    grace = "P7D"
    account_hold = "P30D"
    title = "Pro, monthly"
    description = "Cancel any time."
    benefits = ["Unlimited layouts"]

    # One subscription with several base plans: repeat the id, one entry per base plan.
    # Title, description, benefits and listings must be the same in every entry.

A product or a base plan can charge another price by country level or by
region, and a product's offer can be an exact price instead of a percentage:

    [pricing.levels]                       # name -> Play region codes; other regions use `usd`
    lower = ["IN", "BD"]

    [[product]]
    usd = 9.99
    usd_by_level = { lower = 3.99 }        # the USD anchor in that level
    [product.prices]                       # exact local price by region; wins over everything
    IN = 399

    [[product.offer]]
    id = "launch"
    price_usd = 4.99                       # instead of discount_pct
    price_usd_by_level = { lower = 1.99 }
    prices = { IN = 199 }                  # exact launch price by region
    end = "2027-01-31"

A [[subscription]] entry takes `usd_by_level` and [subscription.prices] the
same way, for its own base plan (not together with `intro_usd`), and
`state = "inactive"` keeps that base plan switched off.

Every price is the smallest amount ending in 99 that is worth at least the
anchor: rounding up is what makes "never below the dollar price" true by
construction. Regions not listed get Play's own conversion from the USD/EUR
anchor. apply never deletes anything: not products, not offers.

Offers are created in DRAFT and then activated, like purchase options. An
offer is sold in every region its purchase option is available in, at the
same relative discount.

Uses monetization.onetimeproducts (the legacy inappproducts endpoint is
refused for new work), monetization.onetimeproducts.purchaseOptions.offers
and monetization.subscriptions.
"""
import datetime as _dt
import math
import re
import tomllib
from decimal import ROUND_CEILING, Decimal

from .. import output
from ..errors import Conflict, MkitError, UsageError
from . import auth

DEFAULT_REGIONS_VERSION = '2022/02'


def load(project):
    path = project.path('store.products')
    if not path or not path.is_file():
        raise UsageError(f'products file not found ({path or "set products under [store]"})',
                         code='NO_PRODUCTS')
    with open(path, 'rb') as f:
        data = tomllib.load(f)
    data.setdefault('pricing', {})
    _check_levels(path.name, data['pricing'])
    for kind in ('product', 'subscription'):
        for item in data.get(kind, []):
            for key in ('id', 'usd', 'title'):
                if key not in item:
                    raise UsageError(f'{path.name}: a [[{kind}]] has no {key}', code='BAD_PRODUCTS')
    for item in data.get('product', []):
        _check_offers(path.name, item)
        _check_country_prices(path.name, data['pricing'], item)
    for item in data.get('subscription', []):
        _check_plan_prices(path.name, data['pricing'], item)
        if item.get('state', 'active') not in PLAN_STATES:
            raise UsageError(f'{path.name}: {item["id"]}: state {item["state"]!r} must be "active" or '
                             f'"inactive"', code='BAD_PRODUCTS')
        if 'offer' in item:
            raise UsageError(f'{path.name}: [[subscription.offer]] is not supported; offers are for '
                             f'one-time products ([[product.offer]]); a free trial is `trial = "P7D"`',
                             code='BAD_PRODUCTS')
        if 'trial' in item and not TRIAL_RE.match(str(item['trial'])):
            raise UsageError(f'{path.name}: {item["id"]}: trial {item["trial"]!r} is not a duration '
                             f'like "P3D", "P1W" or "P1M"', code='BAD_PRODUCTS')
        if 'trial_id' in item and not (isinstance(item['trial_id'], str) and ID_RE.match(item['trial_id'])):
            raise UsageError(f'{path.name}: {item["id"]}: trial_id {item["trial_id"]!r}: a-z, 0-9 and '
                             f'hyphens, starting with a letter or digit', code='BAD_PRODUCTS')
        _check_intro(path.name, item)
    if 'subscription' in data:
        data['subscription'] = merge_subscriptions(path.name, data['subscription'])
    return data


# What one base plan decides; every other key of a [[subscription]] belongs to the
# subscription and must be the same in each entry that shares its id.
PLAN_KEYS = {'base_plan', 'period', 'usd', 'grace', 'account_hold', 'trial', 'trial_id',
             'intro_usd', 'intro_period', 'intro_id', 'state', 'usd_by_level', 'prices'}
# `state` of a base plan in the file. "inactive": off sale, and left as it is.
PLAN_STATES = ('active', 'inactive')


def merge_subscriptions(name, items):
    """[[subscription]] entries with one id are one subscription with several
    base plans. A merged subscription is its first entry plus `plans`, every
    entry in file order; a lone entry stays as it is."""
    groups = {}
    for item in items:
        groups.setdefault(item['id'], []).append(item)
    merged = []
    for sid, entries in groups.items():
        if len(entries) == 1:
            merged.append(entries[0])
            continue
        plan_ids = [e.get('base_plan', 'monthly') for e in entries]
        for plan_id in sorted(set(plan_ids)):
            if plan_ids.count(plan_id) > 1:
                raise UsageError(f'{name}: subscription {sid}: base plan {plan_id!r} appears more than once; '
                                 f'each [[subscription]] entry with this id needs its own base_plan',
                                 code='BAD_PRODUCTS')
        for key in sorted(set().union(*entries) - PLAN_KEYS - {'id'}):
            if any(e.get(key) != entries[0].get(key) for e in entries[1:]):
                raise UsageError(f'{name}: subscription {sid}: {key} differs between its base plan entries; '
                                 f'{key} belongs to the subscription, so it must be the same in every entry',
                                 code='BAD_PRODUCTS')
        merged.append(dict(entries[0], plans=entries))
    return merged


def plans_of(item):
    """The base plan entries of a subscription from the file."""
    return item.get('plans') or [item]


# offerId and purchaseOptionId: Play's own rule, up to 63 characters.
ID_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,62}\Z')
# Offer tags: RFC-1034 style, up to 20 characters.
TAG_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,19}\Z')
OFFER_KEYS = {'id', 'discount_pct', 'price_usd', 'price_usd_by_level', 'prices', 'start', 'end', 'tags',
              'purchase_option'}
# A free trial's length, as Play takes it: days, weeks or months.
TRIAL_RE = re.compile(r'^P[1-9][0-9]{0,2}[DWM]\Z')
TRIAL_ID = 'free-trial'
TRIAL_MASK = 'phases,regionalConfigs,otherRegionsConfig,targeting,offerTags'
# An intro price's length: days, weeks, months or years (P1M, P3M, P1Y).
INTRO_RE = re.compile(r'^P[1-9][0-9]{0,2}[DWMY]\Z')
INTRO_ID = 'intro'


def parse_time(value):
    """A products-file date or datetime as an aware UTC datetime.
    "2026-12-31" (or an unquoted TOML date) is UTC midnight."""
    if isinstance(value, _dt.datetime):
        moment = value
    elif isinstance(value, _dt.date):
        moment = _dt.datetime(value.year, value.month, value.day)
    elif isinstance(value, str):
        text = value.strip()
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', text):
            moment = _dt.datetime.fromisoformat(text)
        else:
            moment = _dt.datetime.fromisoformat(text.replace('Z', '+00:00'))
    else:
        raise ValueError(value)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=_dt.timezone.utc)
    return moment.astimezone(_dt.timezone.utc)


def rfc3339(moment):
    return moment.strftime('%Y-%m-%dT%H:%M:%SZ')


def _check_intro(name, item):
    """Refuse a malformed intro price (`intro_usd`, `intro_period`, `intro_id`)
    on a [[subscription]] before anything talks to Play."""
    keys = [k for k in ('intro_usd', 'intro_period', 'intro_id') if k in item]
    if not keys:
        return
    where = f'{name}: {item["id"]}'

    def bad(problem):
        return UsageError(f'{where}: {problem}', code='BAD_PRODUCTS')
    if 'intro_usd' not in item:
        raise bad(f'{" and ".join(keys)} needs intro_usd, the discounted price in USD')
    price, recurring = item['intro_usd'], item['usd']
    for key, value in (('usd', recurring), ('intro_usd', price)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise bad(f'{key} {value!r} must be a number')
    # Play prices in cents: judge the amounts as they will be sent.
    if round(price, 2) < 0.01:
        raise bad(f'intro_usd {price!r} must be a price of at least 0.01')
    if round(price, 2) >= round(recurring, 2):
        raise bad(f'intro_usd {price!r} must be below the recurring price usd {recurring!r} '
                  f'(both are rounded to cents)')
    if 'intro_period' not in item:
        raise bad('intro_usd needs intro_period, how long the intro price lasts, like "P1M"')
    period = item['intro_period']
    if not isinstance(period, str) or not INTRO_RE.match(period):
        raise bad(f'intro_period {period!r} is not a duration like "P1W", "P1M", "P3M" or "P1Y"')
    intro_id = item.get('intro_id', INTRO_ID)
    if not isinstance(intro_id, str) or not ID_RE.match(intro_id):
        raise bad(f'intro_id {intro_id!r} must be text of a-z, 0-9 and hyphens, starting with a letter '
                  f'or digit, up to 63 characters')
    if 'trial' in item and intro_id == item.get('trial_id', TRIAL_ID):
        raise bad(f'intro_id {intro_id!r} is also the trial offer id; give one of them another id')


def level_map(pricing):
    """{region: level name} from [pricing.levels]."""
    return {region: level for level, regions in pricing.get('levels', {}).items() for region in regions}


def _file_currencies(pricing):
    """{region: currency} for the regions listed under [pricing.regions]."""
    return {region: currency for currency, regions in pricing.get('regions', {}).items() for region in regions}


def _check_levels(name, pricing):
    levels = pricing.get('levels', {})
    if not isinstance(levels, dict) or not all(
            isinstance(regions, list) and all(isinstance(r, str) for r in regions) for regions in levels.values()):
        raise UsageError(f'{name}: [pricing.levels] is level names, each with a list of region codes',
                         code='BAD_PRODUCTS')
    seen = {}
    for level, regions in levels.items():
        for region in regions:
            if seen.setdefault(region, level) != level:
                raise UsageError(f'{name}: [pricing.levels]: region {region} is in two levels, '
                                 f'{seen[region]} and {level}', code='BAD_PRODUCTS')


def _is_price(value):
    return (not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)
            and round(value, 2) >= 0.01)


def _check_by_level(where, key, pricing, table):
    """A `{level = usd}` table: known levels, prices above zero."""
    if not isinstance(table, dict):
        raise UsageError(f'{where}: {key} is a table of level = USD price', code='BAD_PRODUCTS')
    unknown = sorted(set(table) - set(pricing.get('levels', {})))
    if unknown:
        raise UsageError(f'{where}: {key}: unknown level {", ".join(unknown)}; name it under [pricing.levels]',
                         code='BAD_PRODUCTS')
    for level, value in table.items():
        if not _is_price(value):
            raise UsageError(f'{where}: {key}.{level} {value!r} must be a price above zero', code='BAD_PRODUCTS')


def _check_exact(where, pricing, table):
    """A `{region = local price}` table. The currency comes from [pricing.regions]:
    without it the number cannot be sent."""
    if not isinstance(table, dict):
        raise UsageError(f'{where}: prices is a table of region = local price', code='BAD_PRODUCTS')
    currencies = _file_currencies(pricing)
    for region, value in table.items():
        def bad(problem):
            return UsageError(f'{where}: prices.{region}: {problem}', code='BAD_PRODUCTS')
        currency = currencies.get(region)
        if currency is None:
            raise bad("the region's currency is unknown; list the region under [pricing.regions]")
        if not _is_price(value):
            raise bad(f'{value!r} must be a price above zero')
        if currency in ZERO_DECIMAL and value != int(value):
            raise bad(f'{currency} has no decimals, so {value!r} cannot be charged')
        if _dec(value) != _dec(value).quantize(Decimal('0.01')):
            raise bad(f'{value!r} has more than two decimals')


def _check_plan_prices(name, pricing, item):
    """`usd_by_level` and `[subscription.prices]` on one base plan's entry."""
    where = f'{name}: {item["id"]}/{item.get("base_plan", "monthly")}'
    keys = [k for k in ('usd_by_level', 'prices') if k in item]
    if 'usd_by_level' in item:
        _check_by_level(where, 'usd_by_level', pricing, item['usd_by_level'])
    if 'prices' in item:
        _check_exact(where, pricing, item['prices'])
    if keys and 'intro_usd' in item:
        raise UsageError(f'{where}: intro_usd cannot be used with {" or ".join(keys)}: an intro price has no '
                         f'level or exact prices of its own; remove intro_usd or {" and ".join(keys)}',
                         code='BAD_PRODUCTS')


def _check_country_prices(name, pricing, item):
    """`usd_by_level` and `[product.prices]` on a [[product]]."""
    where = f'{name}: product {item["id"]}'
    if 'usd_by_level' in item:
        _check_by_level(where, 'usd_by_level', pricing, item['usd_by_level'])
    if 'prices' in item:
        _check_exact(where, pricing, item['prices'])
    for offer in item.get('offer', []):
        at = f'{where}, offer {offer["id"]}'
        if 'price_usd_by_level' in offer:
            _check_by_level(at, 'price_usd_by_level', pricing, offer['price_usd_by_level'])
        if 'prices' in offer:
            _check_exact(at, pricing, offer['prices'])


def _check_offers(name, item):
    """Refuse a malformed [[product.offer]] before anything talks to Play."""
    offers = item.get('offer', [])
    if not isinstance(offers, list):
        raise UsageError(f'{name}: product {item["id"]}: write offers as [[product.offer]] tables',
                         code='BAD_PRODUCTS')
    seen = set()
    for offer in offers:
        where = f'{name}: product {item["id"]}, offer {offer.get("id", "?")}'

        def bad(problem):
            return UsageError(f'{where}: {problem}', code='BAD_PRODUCTS')
        unknown = sorted(set(offer) - OFFER_KEYS)
        if unknown:
            raise bad(f'unknown key {", ".join(unknown)} (allowed: {", ".join(sorted(OFFER_KEYS))})')
        oid = offer.get('id')
        if not isinstance(oid, str) or not ID_RE.match(oid):
            raise bad('id must start with a lower-case letter or digit and use only a-z, 0-9 and '
                      'hyphens, up to 63 characters')
        if ('discount_pct' in offer) == ('price_usd' in offer):
            raise bad('give exactly one of discount_pct (percent off) and price_usd (the offer price)')
        if 'price_usd' in offer:
            if not _is_price(offer['price_usd']):
                raise bad('price_usd must be a price above zero')
        else:
            pct = offer.get('discount_pct')
            if isinstance(pct, bool) or not isinstance(pct, (int, float)) or not 1 <= pct <= 99:
                raise bad('discount_pct must be a number from 1 to 99 (percent off)')
            extra = [k for k in ('price_usd_by_level', 'prices') if k in offer]
            if extra:
                raise bad(f'{" and ".join(extra)} goes with price_usd, not with discount_pct')
        if 'end' not in offer:
            raise bad('end is required for a discount offer ("YYYY-MM-DD", UTC midnight)')
        times = {}
        for key in ('start', 'end'):
            if key in offer:
                try:
                    times[key] = parse_time(offer[key])
                except (TypeError, ValueError):
                    raise bad(f'{key} = {offer[key]!r} is not a date ("YYYY-MM-DD") or ISO datetime') from None
        if 'start' in times and times['end'] <= times['start']:
            raise bad('end must be after start')
        tags = offer.get('tags', [])
        if not isinstance(tags, list) or len(tags) > 20 or not all(
                isinstance(t, str) and TAG_RE.match(t) for t in tags):
            raise bad('tags must be a list of up to 20 tags of a-z, 0-9 and hyphens, 20 characters each')
        option = offer.get('purchase_option')
        if option is not None and (not isinstance(option, str) or not ID_RE.match(option)):
            raise bad('purchase_option must be a purchase option id (a-z, 0-9, hyphens)')
        key = (option, oid)
        if key in seen:
            raise bad('the same offer id appears twice')
        seen.add(key)


def price_for(pricing, currency, usd):
    """The smallest price in `currency` ending in 99 worth at least `usd`, or,
    with `ending` under [pricing], the smallest with that ending ("49/99"
    keeps it closer: 4.12 -> 4.49, 412 -> 449). pin_nominal currencies keep the
    USD number; whole_unit and zero-decimal currencies get whole units only
    (97.5 -> 99, never 97.99) when `ending` is set."""
    if _nominal(pricing, currency):
        return round(usd, 2)
    rates = pricing.get('rates', {})
    if currency not in rates:
        raise UsageError(f'no rate for {currency} under [pricing.rates]', code='BAD_PRODUCTS')
    if pricing.get('ending') in ENDINGS:
        whole = is_whole_unit(pricing, currency)
        price = ending_price(_dec(usd) * _dec(rates[currency]), pricing['ending'], whole)
        return within_max(currency, price, pricing['ending'], whole)
    want = usd * rates[currency]
    if is_whole_unit(pricing, currency):
        hundreds = 0
        while hundreds * 100 + 99 < want:
            hundreds += 1
        return float(hundreds * 100 + 99)
    units = 0
    while units + 0.99 < want - 1e-9:
        units += 1
    return round(units + 0.99, 2)


def _nominal(pricing, currency):
    """True when `currency` keeps the USD number as is: the pin_nominal currencies,
    and with ending "9" USD itself, the anchor price, even when nothing is pinned."""
    return (currency in pricing.get('pin_nominal', ['USD', 'EUR', 'GBP'])
            or (currency == 'USD' and pricing.get('ending') == '9'))


def money(currency, amount):
    units = int(amount)
    return {'currencyCode': currency, 'units': str(units), 'nanos': int(round((amount - units) * 1e9))}


def amount_of(m):
    return round(int(m.get('units', 0) or 0) + (m.get('nanos', 0) or 0) / 1e9, 2)


def regional_prices(pricing, usd, by_level=None, exact=None):
    """{region: (currency, amount)} for every explicitly listed region: its exact
    local price, else its level's USD price, else `usd`."""
    levels = level_map(pricing)
    out = {}
    for currency, regions in pricing.get('regions', {}).items():
        for region in regions:
            if region in (exact or {}):
                out[region] = (currency, float(exact[region]))
            else:
                out[region] = (currency, price_for(pricing, currency,
                                                   (by_level or {}).get(levels.get(region), usd)))
    return out


# Price endings per `[pricing] ending`, in cents: (from amount, step, endings).
# "49/99" steps up to thousands for big-unit currencies, so 18000 is 18499,
# not 18049.
ENDINGS = {
    '99': ((0, 100, (99,)), (100, 10000, (9900,))),
    '49/99': ((0, 100, (49, 99)), (100, 10000, (4900, 9900)), (10000, 100000, (49900, 99900))),
    # x.x9 under 10, x.49 and x.99 under 100, then ...9, ...99 and ...999.
    '9': ((0, 10, (9,)), (10, 50, (49,)), (100, 1000, (900,)), (1000, 10000, (9900,)),
          (10000, 100000, (99900,))),
}


# Whole-unit prices per `[pricing] ending` (units, not cents): (from amount, step, endings).
WHOLE_ENDINGS = {
    '99': ((0, 100, (99,)),),
    '49/99': ((0, 100, (49, 99)), (10000, 1000, (499, 999))),
    '9': ((0, 10, (9,)), (1000, 100, (99,)), (10000, 1000, (999,))),
}

# Endings that never land on 09 (1.09, 109, 409): a price that reads as a few
# cents or units past a round one. The next price with the ending is taken instead.
AVOID_09 = frozenset({'9'})

# Currencies Play prices without decimals; a fractional price is refused for them.
ZERO_DECIMAL = frozenset({'BIF', 'CLP', 'DJF', 'GNF', 'HUF', 'ISK', 'JPY', 'KMF', 'KRW', 'PYG', 'RWF',
                          'UGX', 'VND', 'VUV', 'XAF', 'XOF', 'XPF'})


def is_whole_unit(pricing, currency):
    """True when `currency` is priced in whole units: listed under whole_unit, or a
    zero-decimal currency."""
    return currency in pricing.get('whole_unit', []) or currency in ZERO_DECIMAL


def _ends_in_09(cents):
    """0.09, 1.09 (under 100) or 109, 409 (100 and up), given in cents."""
    return cents % 100 == 9 if cents < 10000 else cents // 100 % 100 == 9


def _dec(value):
    """An exact Decimal: a float by its shortest text (0.891, not 0.8910000000000000124...)."""
    if isinstance(value, Decimal):
        return value
    return Decimal(repr(value)) if isinstance(value, float) else Decimal(value)


def _tiered(tiers, amount, scale, avoid):
    """The smallest price at or above `amount` among the tiers' endings, as an
    integer count of 1/scale units. A tier's endings stop where the next tier
    starts: a candidate past that edge belongs to the next tier, so the search
    moves there (99.999 under "9" is 119, not 100.49)."""
    need = _dec(amount) * scale
    i = max(n for n, t in enumerate(tiers) if need >= t[0] * scale)
    while True:
        _, step, offsets = tiers[i]
        top = tiers[i + 1][0] * scale if i + 1 < len(tiers) else None
        base = int(need // step)
        # A few steps past the amount: the next one may be a 09 that is skipped.
        for c in sorted(k * step + o for k in range(max(base - 1, 0), base + 5) for o in offsets):
            if c < need or (avoid and _ends_in_09(c * (100 // scale))):
                continue
            if top is not None and c >= top:
                break
            return c
        if top is None:
            raise AssertionError(f'no price at or above {amount}')
        i += 1
        need = max(need, Decimal(tiers[i][0] * scale))


def _tiered_below(tiers, limit, scale, avoid):
    """The largest price at or under `limit` among the tiers' endings, or None."""
    cap = _dec(limit) * scale
    i = max((n for n, t in enumerate(tiers) if cap >= t[0] * scale), default=None)
    while i is not None and i >= 0:
        _, step, offsets = tiers[i]
        start = tiers[i][0] * scale
        base = int(cap // step)
        for c in sorted((k * step + o for k in range(max(base - 4, 0), base + 2) for o in offsets), reverse=True):
            if c < start:
                break
            if c <= cap and not (avoid and _ends_in_09(c * (100 // scale))):
                return c
        i -= 1
        cap = min(cap, Decimal(start - 1))
    return None


def ending_price(amount, ending='99', whole=False):
    """The smallest price at or above `amount` with one of the endings:
    "99": 3.79 -> 3.99, 110 -> 199; "49/99": 1.39 -> 1.49, 110 -> 149,
    1400 -> 1449, 18000 -> 18499. Whole units from 100 up. With `whole` the
    price is always a whole number (INR/JPY): "99": 97.5 -> 99, 110 -> 199;
    "49/99": 46.2 -> 49, 97.5 -> 99, 110 -> 149, 18000 -> 18499.
    "9" is the next price ending in 9 at the amount's own scale, never ending in 09:
    0.72 -> 0.79, 1.71 -> 1.79, 1.02 -> 1.19, 25.4 -> 25.49, 103 -> 119, 159 -> 159,
    401 -> 419, 1480 -> 1499, 18450 -> 18999. With `whole`, under 100 it is 9, 19 ... 99.
    The amount is compared exactly (0.891 is above 0.89), never rounded to the cent
    first, and may be a float, an int or a Decimal."""
    if whole:
        return float(_tiered(WHOLE_ENDINGS[ending], amount, 1, ending in AVOID_09))
    return _tiered(ENDINGS[ending], amount, 100, ending in AVOID_09) / 100


def ending_price_below(limit, ending='99', whole=False):
    """The largest price at or under `limit` with the ending (the mirror of
    ending_price), or None when there is none: 600000 -> 599999, 109.5 under "9" -> 99."""
    if whole:
        found = _tiered_below(WHOLE_ENDINGS[ending], limit, 1, ending in AVOID_09)
        return None if found is None else float(found)
    found = _tiered_below(ENDINGS[ending], limit, 100, ending in AVOID_09)
    return None if found is None else found / 100


# Play's highest price per currency. A price the ending pushes past it is refused
# by Play on apply, so it steps down to the largest price with the ending at or
# under the maximum. Only the maximums known are listed; add one when Play
# refuses a price.
MAX_PRICE = {'KRW': 600000}


def within_max(currency, price, ending, whole):
    """`price` kept at or under Play's maximum for `currency`: the largest price with
    the ending that fits, with a warning, or an error when none does."""
    limit = MAX_PRICE.get(currency)
    if limit is None or price <= limit:
        return price
    lower = ending_price_below(limit, ending, whole)
    if lower is None:
        raise UsageError(f'no price ending "{ending}" fits under the {currency} maximum of {limit}',
                         code='BAD_PRODUCTS')
    note = f'{currency} {price:g} is over Play\'s maximum of {limit}: priced at {lower:g}'
    if note not in _warned:
        _warned.add(note)
        output.out.warn(note)
    return lower


_warned = set()


def fill_regions(configs, current_configs, converted, pricing, usd, extra, by_level=None):
    """Every region Play sells in. otherRegionsConfig only reaches markets Play
    adds later, so a region the file leaves out is sold only if its price is
    sent: the file's own price first, then what Play already charges there
    (never changed behind the file's back), then Play's conversion of the USD
    price, nominal in the pin_nominal currencies.

    With `ending` under [pricing] ("99", "49/99" or "9") the file sets every region
    instead: Play's conversion rounded up to the next price with that ending,
    nominal in the pin_nominal currencies (and in USD with "9"), replacing what Play
    charges now.

    A region in a level of `by_level` gets that level's price with or without an
    ending: Play's conversion scaled by level USD / `usd` (the level's number in a
    nominal currency), replacing what Play charges now."""
    out = list(configs)
    seen = {c['regionCode'] for c in out}
    current = {c['regionCode']: c for c in current_configs or []}
    ending = pricing.get('ending')
    if ending is not None and ending not in ENDINGS:
        raise UsageError(f'[pricing] ending is {" or ".join(map(repr, ENDINGS))} or left out, '
                         f'not {ending!r}', code='BAD_PRODUCTS')
    levels = level_map(pricing)
    for region in sorted(set(current) | set(converted)):
        if region in seen:
            continue
        own = levels.get(region) in (by_level or {})
        region_usd = by_level[levels[region]] if own else usd
        if region in current and not ((ending or own) and region in converted):
            if own:
                output.out.warn(f'{region} is in level {levels[region]}, but Play converts no price for it: '
                                f'it keeps what Play charges now')
            out.append(current[region])
            continue
        v = converted[region]
        if _nominal(pricing, v['currency']):
            amount = round(region_usd, 2)
        else:
            whole = is_whole_unit(pricing, v['currency'])
            want = _dec(v['amount']) * _dec(region_usd) / _dec(usd) if own else v['amount']
            if ending:
                amount = within_max(v['currency'], ending_price(want, ending, whole), ending, whole)
            else:
                amount = _round_up(want, whole) if own else want
        out.append({'regionCode': region, 'price': money(v['currency'], amount), **extra})
    return sorted(out, key=lambda c: c['regionCode'])


def _round_up(amount, whole):
    """`amount` rounded up to the next whole unit or cent."""
    return float(_dec(amount).quantize(Decimal('1' if whole else '0.01'), rounding=ROUND_CEILING))


def keep_unmodelled(desired, current, skip=()):
    """Fields Play holds that the file does not model (a withdrawal right, offer
    tags), copied into the body: a patch replaces the whole option or plan."""
    for key, value in (current or {}).items():
        if key not in desired and key not in skip:
            desired[key] = value


def _listings(item):
    if 'listings' in item:
        return [dict(languageCode=lang, **v) for lang, v in item['listings'].items()]
    listing = {'languageCode': item.get('language', 'en-US'), 'title': item['title'],
               'description': item.get('description', '')}
    if item.get('benefits'):
        listing['benefits'] = item['benefits']
    return [listing]


def _eur_anchor(pricing, usd):
    """The EUR price for markets Play adds later. With ending "9" and no EUR rate
    (pin_nominal = [] sets every existing region itself) it is the nominal USD number."""
    if pricing.get('ending') == '9' and 'EUR' not in pricing.get('rates', {}) and not _nominal(pricing, 'EUR'):
        return round(usd, 2)
    return price_for(pricing, 'EUR', usd)


def product_body(package, pricing, item):
    usd_anchor = price_for(pricing, 'USD', item['usd'])
    eur_anchor = _eur_anchor(pricing, item['usd'])
    return {
        'packageName': package, 'productId': item['id'], 'listings': _listings(item),
        'purchaseOptions': [{
            'purchaseOptionId': item.get('option', 'buy'), 'state': 'ACTIVE',
            # Legacy-compatible so an older Billing Library still sees a buyable product.
            'buyOption': {'legacyCompatible': True, 'multiQuantityEnabled': False},
            'regionalPricingAndAvailabilityConfigs': [
                {'regionCode': r, 'price': money(c, a), 'availability': 'AVAILABLE'}
                for r, (c, a) in sorted(regional_prices(pricing, item['usd'], item.get('usd_by_level'),
                                                        item.get('prices')).items())],
            # Without this, a market Google adds later is silently unbuyable.
            'newRegionsConfig': {'usdPrice': money('USD', usd_anchor), 'eurPrice': money('EUR', eur_anchor),
                                 'availability': 'AVAILABLE'},
        }],
    }


def base_plan_body(pricing, item, legacy=True):
    usd_anchor = price_for(pricing, 'USD', item['usd'])
    eur_anchor = _eur_anchor(pricing, item['usd'])
    return {
        'basePlanId': item.get('base_plan', 'monthly'), 'state': 'ACTIVE',
        'autoRenewingBasePlanType': {
            'billingPeriodDuration': item.get('period', 'P1M'),
            'gracePeriodDuration': item.get('grace', 'P7D'),
            'accountHoldDuration': item.get('account_hold', 'P30D'),
            'resubscribeState': 'RESUBSCRIBE_STATE_ACTIVE',
            'prorationMode': 'SUBSCRIPTION_PRORATION_MODE_CHARGE_ON_NEXT_BILLING_DATE',
            'legacyCompatible': legacy,
        },
        'regionalConfigs': [{'regionCode': r, 'price': money(c, a), 'newSubscriberAvailability': True}
                            for r, (c, a) in sorted(regional_prices(pricing, item['usd'], item.get('usd_by_level'),
                                                                    item.get('prices')).items())],
        'otherRegionsConfig': {'usdPrice': money('USD', usd_anchor), 'eurPrice': money('EUR', eur_anchor),
                               'newSubscriberAvailability': True},
    }


def subscription_body(pricing, item, entries=None):
    """The body for `entries`, the base plans to send (default: every one)."""
    entries = plans_of(item) if entries is None else entries
    return {'productId': item['id'], 'listings': _listings(item),
            # Play allows one legacy-compatible base plan per subscription: the first.
            'basePlans': [base_plan_body(pricing, p, legacy=i == 0) for i, p in enumerate(entries)]}


def trial_body(package, item, base):
    """The free trial on a subscription's base plan: free for `trial`, then the
    base plan's price, offered in every region the base plan is sold in, once
    per person across all of this app's subscriptions (a trial on monthly and
    on yearly is still one trial)."""
    plan_id = base['basePlanId']
    regions = [c['regionCode'] for c in base['regionalConfigs']]
    return {
        'packageName': package, 'productId': item['id'], 'basePlanId': plan_id,
        'offerId': item.get('trial_id', TRIAL_ID), 'offerTags': [{'tag': 'trial'}],
        'phases': [{'recurrenceCount': 1, 'duration': item['trial'],
                    'regionalConfigs': [{'regionCode': r, 'free': {}} for r in regions],
                    'otherRegionsConfig': {'free': {}}}],
        'regionalConfigs': [{'regionCode': r, 'newSubscriberAvailability': True} for r in regions],
        'otherRegionsConfig': {'otherRegionsNewSubscriberAvailability': True},
        'targeting': {'acquisitionRule': {'scope': {'anySubscriptionInApp': {}}}},
    }


def _remote_trial(svc, package, product_id, plan_id, offer_id):
    from googleapiclient.errors import HttpError
    offers = svc.monetization().subscriptions().basePlans().offers()
    try:
        return offers.get(packageName=package, productId=product_id, basePlanId=plan_id,
                          offerId=offer_id).execute()
    except HttpError as e:
        if auth.status_of(e) == 404:
            return None
        raise


def _plan_trial(svc, package, item, body, exists, qualified=False):
    """The trial's change, if any: create, change its length, or activate.
    `item` is one base plan's entry; `qualified` puts the base plan in the
    change id (several base plans can each have a "free-trial")."""
    if 'trial' not in item:
        return []
    plan_id = item.get('base_plan', 'monthly')
    base = next(b for b in body['basePlans'] if b['basePlanId'] == plan_id)
    trial = trial_body(package, item, base)
    current = _remote_trial(svc, package, item['id'], plan_id, trial['offerId']) if exists else None
    change_id = f'{item["id"]}/{plan_id}/{trial["offerId"]}' if qualified else f'{item["id"]}/{trial["offerId"]}'
    change = {'kind': 'trial', 'id': change_id, 'product': item['id'],
              'plan': plan_id, 'offer': trial['offerId'], 'trial': item['trial'], 'body': trial}
    if current is None:
        return [dict(change, action='create')]
    have = [p.get('duration') for p in current.get('phases', [])]
    # `base` is region-filled already: a region added to the base plan since the
    # trial was applied is one the trial does not reach yet.
    wanted = {c['regionCode'] for c in base['regionalConfigs']}
    missing = sorted(wanted - {c['regionCode'] for c in current.get('regionalConfigs', [])})
    # A phase that charges (a paid intro offer under the same id) is not a free trial.
    paid = any(not _phase_is_free(p) for p in current.get('phases', []) or [])
    if have != [item['trial']] or missing or paid:
        return [dict(change, action='update', state=current.get('state'), regions_added=missing,
                     paid=paid, **{'from': have[0] if have else None})]
    if current.get('state') != 'ACTIVE':
        return [dict(change, action='activate', state=current.get('state'))]
    return []


def _phase_is_free(phase):
    """A billing phase that charges nothing in every region it names."""
    return (all('free' in c for c in phase.get('regionalConfigs') or [])
            and (phase.get('otherRegionsConfig') is None or 'free' in phase['otherRegionsConfig']))


def intro_body(package, pricing, item, base, prices):
    """The intro price on a subscription's base plan: ONE phase of `intro_period`
    at a fixed `intro_usd` price per region (`prices`, priced like the plan), then
    the base plan's price. Only for someone who never had this subscription.
    Sold in every region the base plan is sold in."""
    priced = {c['regionCode']: c['price'] for c in prices}
    # Every region the base plan sells in (one without a price is not sold).
    regions = [c['regionCode'] for c in base['regionalConfigs'] if 'price' in c]
    unpriced = [r for r in regions if r not in priced]
    if unpriced:
        raise UsageError(f'intro price of {item["id"]}/{base["basePlanId"]}: no price for region '
                         f'{", ".join(unpriced)}, which the base plan sells in; price it under '
                         f'[pricing.regions] or [pricing.rates]', code='BAD_PRODUCTS')
    usd = item['intro_usd']
    return {
        'packageName': package, 'productId': item['id'], 'basePlanId': base['basePlanId'],
        'offerId': item.get('intro_id', INTRO_ID), 'offerTags': [{'tag': 'intro'}],
        'phases': [{'recurrenceCount': 1, 'duration': item['intro_period'],
                    'regionalConfigs': [{'regionCode': r, 'price': priced[r]} for r in regions],
                    'otherRegionsConfig': {'otherRegionsPrices': {
                        'usdPrice': money('USD', price_for(pricing, 'USD', usd)),
                        'eurPrice': money('EUR', _eur_anchor(pricing, usd))}}}],
        'regionalConfigs': [{'regionCode': r, 'newSubscriberAvailability': True} for r in regions],
        'otherRegionsConfig': {'otherRegionsNewSubscriberAvailability': True},
        'targeting': {'acquisitionRule': {'scope': {'thisSubscription': {}}}},
    }


def _plan_intro(svc, package, pricing, item, body, converted, exists, qualified=False):
    """The intro offer's change, if any: create, change its price or length, or
    activate. A separate offer from the free trial; both can exist on one base plan."""
    if 'intro_usd' not in item:
        return []
    plan_id = item.get('base_plan', 'monthly')
    base = next(b for b in body['basePlans'] if b['basePlanId'] == plan_id)
    # Every region from the file's prices or Play's conversion of intro_usd: a price
    # Play holds now is not kept, or a changed intro_usd would never show.
    prices = fill_regions([{'regionCode': r, 'price': money(c, a)}
                           for r, (c, a) in sorted(regional_prices(pricing, item['intro_usd']).items())],
                          None, converted(item['intro_usd']), pricing, item['intro_usd'], {})
    intro = intro_body(package, pricing, item, base, prices)
    phase = intro['phases'][0]
    recurring = {c['regionCode']: c['price'] for c in base['regionalConfigs'] if 'price' in c}
    # Play refuses an intro price that is not below the plan's: stop here, before any request.
    too_high = [f'{c["regionCode"]} ({amount_of(c["price"]):g} against {amount_of(recurring[c["regionCode"]]):g})'
                for c in phase['regionalConfigs']
                if c['price'].get('currencyCode') == recurring[c['regionCode']].get('currencyCode')
                and amount_of(c['price']) >= amount_of(recurring[c['regionCode']])]
    if too_high:
        raise UsageError(f'intro price of {item["id"]}/{plan_id} is not below the recurring price in '
                         f'{", ".join(too_high)}; lower intro_usd or set that region\'s price',
                         code='BAD_PRODUCTS')
    current = _remote_trial(svc, package, item['id'], plan_id, intro['offerId']) if exists else None
    change_id = f'{item["id"]}/{plan_id}/{intro["offerId"]}' if qualified else f'{item["id"]}/{intro["offerId"]}'
    change = {'kind': 'intro', 'id': change_id, 'product': item['id'], 'plan': plan_id,
              'offer': intro['offerId'], 'intro_usd': item['intro_usd'], 'intro_period': item['intro_period'],
              'body': intro}
    if current is None:
        return [dict(change, action='create')]
    # Tags set in Play Console ride along; only a missing intro tag is a difference.
    have_tags = [t.get('tag') for t in current.get('offerTags', []) or []]
    intro['offerTags'] += [{'tag': t} for t in have_tags if t and t != 'intro']
    phases = current.get('phases') or []
    have = phases[0] if phases else {}
    prices_diff = _price_diff(have.get('regionalConfigs'), phase['regionalConfigs'], 'price')
    anchors = _anchor_diff((have.get('otherRegionsConfig') or {}).get('otherRegionsPrices'),
                           phase['otherRegionsConfig']['otherRegionsPrices'])
    on_offer = {c['regionCode']: c for c in current.get('regionalConfigs', []) or []}
    wanted = [c['regionCode'] for c in intro['regionalConfigs']]
    missing = sorted(r for r in wanted if r not in on_offer)
    off = sorted(r for r in wanted if r in on_offer and not on_offer[r].get('newSubscriberAvailability'))
    other_off = (current.get('otherRegionsConfig') or {}).get('otherRegionsNewSubscriberAvailability') is not True
    scope = ((current.get('targeting') or {}).get('acquisitionRule') or {}).get('scope')
    targeting = scope != {'thisSubscription': {}}
    tags = 'intro' not in have_tags
    shape = len(phases) != 1 or have.get('recurrenceCount') != 1
    if (shape or have.get('duration') != item['intro_period'] or prices_diff or anchors or missing or off
            or other_off or targeting or tags):
        return [dict(change, action='update', state=current.get('state'), prices=prices_diff,
                     anchors=anchors, regions_added=missing, unavailable=off, other_regions_off=other_off,
                     targeting=targeting, tags=tags, shape=shape, phases=len(phases),
                     recurrence=have.get('recurrenceCount'), **{'from': have.get('duration')})]
    if current.get('state') != 'ACTIVE':
        return [dict(change, action='activate', state=current.get('state'))]
    return []


def _apply_trial(svc, package, version, c):
    offers = svc.monetization().subscriptions().basePlans().offers()
    ids = dict(packageName=package, productId=c['product'], basePlanId=c['plan'], offerId=c['offer'])
    if c['action'] == 'create':
        auth.retry(lambda: offers.create(regionsVersion_version=version, body=c['body'], **ids), c['id'])
    elif c['action'] == 'update':
        # The body is built from the region-filled base plan, so every region
        # in regions_added is in the offer and in its phase.
        auth.retry(lambda: offers.patch(updateMask=TRIAL_MASK, regionsVersion_version=version,
                                        body=c['body'], **ids), c['id'])
        if c.get('state') == 'ACTIVE':
            return
    auth.retry(lambda: offers.activate(body=dict(ids), **ids), f'activate {c["id"]}')


def _get_product(svc, package, pid):
    from googleapiclient.errors import HttpError
    try:
        return svc.monetization().onetimeproducts().get(packageName=package, productId=pid).execute()
    except HttpError as e:
        if auth.status_of(e) == 404:
            return None
        raise


def _subscriptions(svc, package):
    out, token = {}, None
    while True:
        resp = svc.monetization().subscriptions().list(packageName=package, pageToken=token).execute()
        for s in resp.get('subscriptions', []):
            out[s['productId']] = s
        token = resp.get('nextPageToken')
        if not token:
            return out


def list_remote(svc, package):
    products, token = [], None
    while True:
        resp = svc.monetization().onetimeproducts().list(packageName=package, pageToken=token).execute()
        products += resp.get('oneTimeProducts', [])
        token = resp.get('nextPageToken')
        if not token:
            break
    return products, list(_subscriptions(svc, package).values())


def _anchor_diff(current, desired, keys=(('usd', 'usdPrice'), ('eur', 'eurPrice'))):
    """What changes in the prices Play uses for markets it adds later
    (newRegionsConfig on a product, otherRegionsConfig on a base plan)."""
    out = {}
    for name, key in keys:
        want = amount_of(desired[key])
        have = amount_of(current[key]) if (current or {}).get(key) else None
        if have != want:
            out[name] = {'from': have, 'to': want}
    return out


def _price_diff(current_configs, desired_configs, key):
    """{region: {from, to}} where the amount or the currency differs. A changed
    currency reads as "INR 89.99" so it never looks like no change."""
    have = {c['regionCode']: (c.get('price', {}).get('currencyCode'), amount_of(c.get('price', {})))
            for c in current_configs or []}
    out = {}
    for c in desired_configs:
        want = (c['price']['currencyCode'], amount_of(c['price']))
        got = have.get(c['regionCode'])
        if got == want:
            continue
        if got is not None and got[0] != want[0]:
            out[c['regionCode']] = {'from': f'{got[0]} {got[1]:g}', 'to': f'{want[0]} {want[1]:g}'}
        else:
            out[c['regionCode']] = {'from': got[1] if got else None, 'to': want[1]}
    return out


# ------------------------------------------------------------------ offers

OFFER_MASK = 'offerTags,regionalPricingAndAvailabilityConfigs,discountedOffer'
# A purchase option region an offer can be sold in.
OFFERABLE = ('AVAILABLE', 'AVAILABLE_FOR_OFFERS_ONLY')


def _offer_option(item, body, current):
    """The purchase option an offer attaches to: the one the offer names, else
    the one this file manages when Play has it (or is about to), else Play's
    only option, else its legacy-compatible buy option."""
    managed = body['purchaseOptions'][0]['purchaseOptionId']
    options = (current or {}).get('purchaseOptions', []) or []
    ids = [o.get('purchaseOptionId') for o in options]
    if 'option' in item or not options or managed in ids:
        return managed
    if len(options) == 1:
        return ids[0]
    legacy = [o.get('purchaseOptionId') for o in options
              if (o.get('buyOption') or {}).get('legacyCompatible')]
    return legacy[0] if legacy else managed


def _offer_regions(option_id, body, current):
    """Every region the purchase option sells in, after this apply."""
    regions = set()
    for o in (current or {}).get('purchaseOptions', []) or []:
        if o.get('purchaseOptionId') == option_id:
            regions |= {c['regionCode'] for c in o.get('regionalPricingAndAvailabilityConfigs', []) or []
                        if c.get('availability') in OFFERABLE}
    desired = body['purchaseOptions'][0]
    if desired['purchaseOptionId'] == option_id:
        regions |= {c['regionCode'] for c in desired['regionalPricingAndAvailabilityConfigs']
                    if c.get('availability', 'AVAILABLE') in OFFERABLE}
    return sorted(regions)


def offer_body(package, product_id, option_id, offer, regions, prices=None):
    """`prices` ({region: {currency, normal, launch}}, for an offer with
    price_usd) sends each region its own amount off; else every region gets
    discount_pct off."""
    window = {'endTime': rfc3339(parse_time(offer['end']))}
    if 'start' in offer:
        window['startTime'] = rfc3339(parse_time(offer['start']))
    if prices is None:
        discount = round(offer['discount_pct'] / 100, 4)
        # relativeDiscount is the fraction off: 0.5 turns $12 into $6.
        configs = [{'regionCode': r, 'relativeDiscount': discount, 'availability': 'AVAILABLE'} for r in regions]
    else:
        # absoluteDiscount is what comes off the purchase option's price, in Decimal
        # so the buyer pays exactly the launch price.
        configs = [{'regionCode': r, 'availability': 'AVAILABLE',
                    'absoluteDiscount': _exact_money(prices[r]['currency'],
                                                     _cents(prices[r]['normal']) - _cents(prices[r]['launch']))}
                   for r in regions]
    return {
        'packageName': package, 'productId': product_id, 'purchaseOptionId': option_id,
        'offerId': offer['id'],
        'offerTags': [{'tag': t} for t in offer.get('tags', [])],
        'regionalPricingAndAvailabilityConfigs': configs,
        'discountedOffer': window,
    }


def _cents(amount):
    return _dec(float(amount)).quantize(Decimal('0.01'))


def _exact_money(currency, amount):
    """A Money from a Decimal, without going through a float."""
    units = int(amount)
    return {'currencyCode': currency, 'units': str(units), 'nanos': int((amount - units) * 10 ** 9)}


def _money_value(m):
    """A Money as an exact Decimal."""
    return Decimal(int(m.get('units', 0) or 0)) + Decimal(int(m.get('nanos', 0) or 0)) / 10 ** 9


def _launch_amount(pricing, item, offer, region, currency, normal, converted=None):
    """What the buyer pays in `region` during an offer with price_usd, where the
    normal price is `normal` in `currency`: the offer's exact price, else its
    level's USD price (or price_usd) by the same rules as the normal price."""
    listed = _file_currencies(pricing).get(region)
    exact = offer.get('prices', {})
    if listed is not None and listed != currency:
        raise UsageError(f'offer {item["id"]}/{offer["id"]}: {region} is {listed} under [pricing.regions], '
                         f'but its normal price on Play is in {currency}', code='BAD_PRODUCTS')
    if region in exact:
        return float(exact[region])
    level = level_map(pricing).get(region)
    usd = offer.get('price_usd_by_level', {}).get(level, offer['price_usd'])
    if listed is not None:
        return price_for(pricing, currency, usd)
    if _nominal(pricing, currency):
        return round(usd, 2)
    ending = pricing.get('ending')
    whole = is_whole_unit(pricing, currency)
    quote = (converted or {}).get(region)
    if quote and quote['currency'] == currency:
        want = _dec(quote['amount']) * _dec(usd) / _dec(item['usd'])
    else:
        # Play converts no price here: scaled from the normal price, the only one there is.
        want = _dec(normal) * _dec(usd) / _dec(item.get('usd_by_level', {}).get(level, item['usd']))
    if ending:
        return within_max(currency, ending_price(want, ending, whole), ending, whole)
    return _round_up(want, whole)


def _check_below(item, offer, prices):
    high = [f'{r} ({p["currency"]} {price_text(p["launch"])} against {price_text(p["normal"])})'
            for r, p in sorted(prices.items()) if _cents(p['launch']) >= _cents(p['normal'])]
    if high:
        raise UsageError(f'offer {item["id"]}/{offer["id"]}: the offer price is not below the normal price in '
                         f'{", ".join(high)}; lower price_usd or set that region\'s price', code='BAD_PRODUCTS')


def price_text(value):
    """399.0 reads as 399, 4.5 as 4.5, and a large price never turns into 1e+06."""
    return f'{float(value):.2f}'.rstrip('0').rstrip('.')


def _check_launch_prices(pricing, data):
    """Every offer price the file alone decides (the regions under
    [pricing.regions]), judged before Play is asked anything."""
    for item in data.get('product', []):
        for offer in item.get('offer', []):
            if 'price_usd' not in offer or offer.get('purchase_option') not in (None, item.get('option', 'buy')):
                continue
            normals = regional_prices(pricing, item['usd'], item.get('usd_by_level'), item.get('prices'))
            _check_below(item, offer, {
                r: {'currency': c, 'normal': a, 'launch': _launch_amount(pricing, item, offer, r, c, a)}
                for r, (c, a) in normals.items()})


def _option_configs(product, option_id):
    """{region: config} of one purchase option on a product."""
    return {c['regionCode']: c for o in (product or {}).get('purchaseOptions', []) or []
            if o.get('purchaseOptionId') == option_id
            for c in o.get('regionalPricingAndAvailabilityConfigs', []) or []}


def _offer_prices(pricing, item, offer, option_id, regions, body, current, converted):
    """{region: {currency, normal, launch}}. The normal price is the one this apply
    leaves on Play: the file's for the option the file manages, else Play's."""
    if body['purchaseOptions'][0]['purchaseOptionId'] == option_id:
        configs = {c['regionCode']: c for c in body['purchaseOptions'][0]['regionalPricingAndAvailabilityConfigs']}
    else:
        configs = _option_configs(current, option_id)
    unpriced = [r for r in regions if not (configs.get(r) or {}).get('price')]
    if unpriced:
        raise UsageError(f'offer {item["id"]}/{offer["id"]}: no normal price for region {", ".join(unpriced)}, '
                         f'so there is nothing to take the offer price from', code='BAD_PRODUCTS')
    out = {}
    for region in regions:
        price = configs[region]['price']
        currency, normal = price.get('currencyCode'), amount_of(price)
        out[region] = {'currency': currency, 'normal': normal,
                       'launch': _launch_amount(pricing, item, offer, region, currency, normal, converted)}
    _check_below(item, offer, out)
    return out


def _was(option_config, offer_config):
    """What the buyer of one region pays today: {currency, normal, launch}, or
    {currency, normal, discount_pct} for a relative discount (Play rounds it)."""
    price = (option_config or {}).get('price')
    if not price or offer_config is None:
        return None
    out = {'currency': price.get('currencyCode'), 'normal': amount_of(price)}
    if offer_config.get('absoluteDiscount') is not None:
        out['launch'] = float(_money_value(price) - _money_value(offer_config['absoluteDiscount']))
    elif offer_config.get('relativeDiscount') is not None:
        out['discount_pct'] = _pct(float(offer_config['relativeDiscount']) * 100)
    return out


def _remote_offers(svc, package, product_id, option_id):
    offers = svc.monetization().onetimeproducts().purchaseOptions().offers()
    out, token = {}, None
    while True:
        resp = offers.list(packageName=package, productId=product_id, purchaseOptionId=option_id,
                           pageSize=1000, pageToken=token).execute()
        for o in resp.get('oneTimeProductOffers', []):
            out[o['offerId']] = o
        token = resp.get('nextPageToken')
        if not token:
            return out


def _time_of(value):
    try:
        return parse_time(value) if value else None
    except (TypeError, ValueError):
        return None


def _pct(value):
    """A percentage as 50, not 50.0; 12.5 stays 12.5."""
    value = round(float(value), 2)
    return int(value) if value == int(value) else value


def _discount_of(current):
    """The relative discount the remote offer uses, as whole percent, or the
    set of them when regions differ; None when any region is not relative."""
    values = set()
    for c in current.get('regionalPricingAndAvailabilityConfigs', []) or []:
        if c.get('availability', 'AVAILABLE') != 'AVAILABLE':
            continue
        d = c.get('relativeDiscount')
        values.add(None if d is None else _pct(float(d) * 100))
    if len(values) == 1:
        return values.pop()
    return None if None in values or not values else sorted(values)


def _offer_diff(current, body, offer, priced=(), prices=None, on_play=None):
    """What differs between Play's offer and the file's: {field: {from, to}}.

    A region missing from the offer counts only when the file prices it
    (`priced`). One the purchase option has from Play alone may be one Play
    will not bill at the file's regions version (see _send_offer), so it
    would never stop showing; it is still sent with any other change.

    With `prices` (an offer with price_usd) a region differs when its amount off
    or the price the buyer pays does; `on_play` is the option's {region: config}
    today, and diff['price'] is {region: {from, to}}."""
    diff = {}
    want_pct = _pct(offer['discount_pct']) if prices is None else None
    have_pct = _discount_of(current) if prices is None else None
    have = {c['regionCode']: c for c in current.get('regionalPricingAndAvailabilityConfigs', []) or []}
    missing, wrong, moved = [], [], {}
    for c in body['regionalPricingAndAvailabilityConfigs']:
        h = have.get(c['regionCode'])
        if prices is not None:
            region, off = c['regionCode'], c['absoluteDiscount']
            if h is None:
                if region not in priced:
                    continue
                missing.append(region)
            was, want = _was((on_play or {}).get(region), h), prices[region]
            same = (h is not None and h.get('availability') == 'AVAILABLE'
                    and h.get('absoluteDiscount') is not None
                    and h['absoluteDiscount'].get('currencyCode') == off['currencyCode']
                    and _money_value(h['absoluteDiscount']) == _money_value(off))
            # The same amount off a new normal price is still a new offer price.
            if not same or (was is not None and (was['currency'] != want['currency']
                                                 or _cents(was['launch']) != _cents(want['launch']))):
                moved[region] = {'from': was, 'to': dict(want)}
        elif h is None:
            if c['regionCode'] in priced:
                missing.append(c['regionCode'])
        elif (h.get('availability') != 'AVAILABLE' or h.get('relativeDiscount') is None
              or abs(float(h['relativeDiscount']) - c['relativeDiscount']) > 1e-6):
            wrong.append(c['regionCode'])
    if moved:
        diff['price'] = moved
    if have_pct != want_pct or wrong:
        diff['discount_pct'] = {'from': have_pct, 'to': want_pct}
        if have_pct == want_pct:
            diff['discount_pct']['regions'] = wrong
    if missing:
        diff['regions'] = {'added': missing}
    window = current.get('discountedOffer') or {}
    for key, field in (('start', 'startTime'), ('end', 'endTime')):
        if key not in offer:
            continue  # start left to Play when the file does not set it
        want = parse_time(offer[key])
        if _time_of(window.get(field)) != want:
            diff[key] = {'from': window.get(field), 'to': rfc3339(want)}
    have_tags = sorted(t.get('tag') for t in current.get('offerTags', []) or [])
    want_tags = sorted(offer.get('tags', []))
    if have_tags != want_tags:
        diff['tags'] = {'from': have_tags, 'to': want_tags}
    return diff


def _plan_offers(svc, package, pricing, item, body, current, now, converted=None):
    offers = item.get('offer', [])
    if not offers:
        return []
    changes = []
    remote_by_option = {}
    for offer in offers:
        option_id = offer.get('purchase_option') or _offer_option(item, body, current)
        regions = _offer_regions(option_id, body, current)
        if not regions:
            raise UsageError(f'offer {item["id"]}/{offer["id"]}: purchase option {option_id} is not available '
                             f'in any region on Play (does it exist?), so the offer could not be sold anywhere',
                             code='NO_OFFER_REGIONS')
        if option_id not in remote_by_option:
            known = any(o.get('purchaseOptionId') == option_id
                        for o in (current or {}).get('purchaseOptions', []) or [])
            remote_by_option[option_id] = _remote_offers(svc, package, item['id'], option_id) if known else {}
        have = remote_by_option[option_id].get(offer['id'])
        prices = (_offer_prices(pricing, item, offer, option_id, regions, body, current, converted)
                  if 'price_usd' in offer else None)
        wanted = offer_body(package, item['id'], option_id, offer, regions, prices)
        terms = 'discount_pct' if prices is None else 'price_usd'
        base = {'kind': 'offer', 'id': f'{item["id"]}/{offer["id"]}', 'product': item['id'],
                'option': option_id, 'offer': offer['id'], terms: offer[terms], 'body': wanted}
        if have is None:
            change = dict(base, action='create', state=None, regions=len(regions))
        else:
            desired = body['purchaseOptions'][0]
            # The file's own regions and the ones this apply adds; a region
            # only Play has may be one it will not bill (see _offer_diff).
            on_play = {c['regionCode'] for o in (current or {}).get('purchaseOptions', []) or []
                       if o.get('purchaseOptionId') == option_id
                       for c in o.get('regionalPricingAndAvailabilityConfigs', []) or []}
            priced = (({c['regionCode'] for c in desired['regionalPricingAndAvailabilityConfigs']} - on_play)
                      | set(_file_currencies(pricing))
                      if desired['purchaseOptionId'] == option_id else set())
            diff = _offer_diff(have, wanted, offer, priced, prices, _option_configs(current, option_id))
            # With country prices or price_usd a region left off the offer is never
            # silent. Play does not say which regions it refused, so one only Play
            # prices is a warning: as a change of its own it might never go away.
            if (prices is not None or pricing.get('levels') or 'prices' in item) and parse_time(offer['end']) > now:
                held = {c['regionCode'] for c in have.get('regionalPricingAndAvailabilityConfigs', []) or []}
                left = sorted(set(regions) - held - priced)
                if left and diff:
                    diff = _offer_diff(have, wanted, offer, priced | set(left), prices,
                                       _option_configs(current, option_id))
                elif left:
                    output.out.warn(f'offer {item["id"]}/{offer["id"]} is not on sale in {", ".join(left)}, where '
                                    f'the product is: Play may refuse to bill an offer there at this regions '
                                    f'version. The next change to the offer sends them again.')
            # An offer that ran to its end sells nothing: a price that has moved
            # since is no reason to edit it.
            if prices is not None and parse_time(offer['end']) <= now and not set(diff) - {'price', 'regions'}:
                diff = {}
            state = have.get('state')
            if diff:
                change = dict(base, action='update', changes=diff, state=state)
            elif state != 'ACTIVE' and parse_time(offer['end']) > now:
                change = dict(base, action='activate', changes={}, state=state)
            else:
                continue
        if parse_time(offer['end']) <= now:
            raise UsageError(f'offer {change["id"]}: end {offer["end"]} has already passed; '
                             f'set a future end or remove the offer from the file',
                             code='OFFER_ENDED')
        if prices is not None:
            # The regions this change is about: every one, or the ones an update moves.
            about = change['changes'].get('price', {}) if change['action'] == 'update' else prices
            change['prices'] = {r: prices[r] for r in sorted(about)}
        changes.append(change)
    return changes


_UNBILLABLE = re.compile(r'Region code (\w+) is not billable')


def _send_offer(offers, path, request, c):
    """Sends one offer, leaving out a region Play says is not billable at the
    file's regions version (a product can sell in a region added to Play after
    that version, which an offer pinned to it cannot name). The regions left
    out are recorded on the change as `skipped_regions`."""
    from googleapiclient.errors import HttpError
    configs = request['oneTimeProductOffer'].setdefault('regionalPricingAndAvailabilityConfigs', [])
    for _ in range(len(configs) + 1):
        try:
            return auth.retry(lambda: offers.batchUpdate(body={'requests': [request]}, **path),
                              f'offer {c["id"]}')
        except HttpError as e:
            m = _UNBILLABLE.search(auth.api_message(e) or '')
            if auth.status_of(e) != 400 or not m:
                raise
            region = m.group(1)
            kept = [r for r in configs if r.get('regionCode') != region]
            if len(kept) == len(configs):
                raise
            configs[:] = kept
            c.setdefault('skipped_regions', []).append(region)
    raise RuntimeError(f'offer {c["id"]}: no billable region left')


def _apply_offer(svc, package, version, c):
    offers = svc.monetization().onetimeproducts().purchaseOptions().offers()
    path = dict(packageName=package, productId=c['product'], purchaseOptionId=c['option'])
    if c['action'] in ('create', 'update'):
        request = {'oneTimeProductOffer': c['body'], 'regionsVersion': {'version': version},
                   'updateMask': OFFER_MASK, 'allowMissing': True}
        try:
            _send_offer(offers, path, request, c)
        except Exception as e:
            from googleapiclient.errors import HttpError
            if (c['action'] == 'update' and c.get('state') == 'ACTIVE' and isinstance(e, HttpError)
                    and auth.status_of(e) in (400, 409, 412)):
                raise Conflict(
                    f'Play refused to change the active offer {c["id"]}: {auth.api_message(e)}',
                    hint='Play may not allow editing a live offer. Deactivate it in Play Console and '
                         'give the new terms a new offer id, or put the file back to the live terms.',
                    code='OFFER_ACTIVE') from None
            raise
    if c.get('state') != 'ACTIVE':
        auth.retry(lambda: offers.batchUpdateStates(body={'requests': [{'activateOneTimeProductOfferRequest': {
            'packageName': package, 'productId': c['product'], 'purchaseOptionId': c['option'],
            'offerId': c['offer']}}]}, **path), f'activate {c["id"]}')


# ------------------------------------------------------------------ plan / apply

def _uses_country_prices(data):
    """True when the file uses levels, exact prices or price_usd."""
    return (bool(data['pricing'].get('levels'))
            or any('prices' in p or any('price_usd' in o for o in p.get('offer', []))
                   for p in data.get('product', []))
            or any('prices' in e for s in data.get('subscription', []) for e in plans_of(s)))


def _note_currencies(held, configs):
    """Adds the currency of every priced config to {region: {currency}}."""
    for c in configs or []:
        if (c.get('price') or {}).get('currencyCode'):
            held.setdefault(c['regionCode'], set()).add(c['price']['currencyCode'])


def _check_currencies(data, quoted, held):
    """The currency each region has under [pricing.regions] against Play's: its
    converter's, and for a region it converts no price for, the current price's.
    A number sent in the wrong currency is a wrong price, so a file with country
    prices is refused; an older file only gets the warning."""
    wrong = []
    for region, currency in sorted(_file_currencies(data['pricing']).items()):
        now_held = held.get(region, set()) - {currency}
        if region in quoted:
            if quoted[region] != currency:
                wrong.append(f'{region} ({currency} in the file, {quoted[region]} on Play)')
            elif now_held:
                output.out.warn(f'{region} is priced in {", ".join(sorted(now_held))} on Play now; Play converts '
                                f'it to {currency}, as the file says, so this changes its currency')
        elif now_held:
            wrong.append(f'{region} ({currency} in the file, {", ".join(sorted(now_held))} on Play)')
    if not wrong:
        return
    text = f'[pricing.regions] has the wrong currency for {", ".join(wrong)}'
    if _uses_country_prices(data):
        raise UsageError(f'{text}; move each region to the currency Play charges there', code='BAD_PRODUCTS')
    output.out.warn(text)


def plan(svc, package, data, now=None):
    pricing = data['pricing']
    now = now or _dt.datetime.now(_dt.timezone.utc)
    _warned.clear()
    _check_launch_prices(pricing, data)
    subs = _subscriptions(svc, package)
    changes, offer_changes = [], []
    rates = {}
    # {region: currency} Play converts to, and {region: {currency}} of the prices it holds now.
    quoted, held = {}, {}

    seen = []

    def converted(usd):
        if pricing.get('ending') == '9':
            # Play prices a small amount to its own price points (Kenya: 0.99 is 100 KES, 4.99
            # is 800), so every price is scaled from one large conversion: the same rate, tax
            # included, for every product.
            if REFERENCE_USD not in rates:
                rates[REFERENCE_USD] = convert(svc, package, REFERENCE_USD, versions=seen)
            return scaled(rates[REFERENCE_USD], usd)
        if usd not in rates:
            rates[usd] = convert(svc, package, usd, versions=seen)
        return rates[usd]
    for item in data.get('product', []):
        body = product_body(package, pricing, item)
        current = _get_product(svc, package, item['id'])
        option = next((o for o in (current or {}).get('purchaseOptions', [])
                       if o.get('purchaseOptionId') == body['purchaseOptions'][0]['purchaseOptionId']), {})
        body['purchaseOptions'][0]['regionalPricingAndAvailabilityConfigs'] = fill_regions(
            body['purchaseOptions'][0]['regionalPricingAndAvailabilityConfigs'],
            option.get('regionalPricingAndAvailabilityConfigs'), converted(item['usd']), pricing,
            item['usd'], {'availability': 'AVAILABLE'}, item.get('usd_by_level'))
        keep_unmodelled(body['purchaseOptions'][0], option, skip=('state',))
        quoted.update({r: v['currency'] for r, v in converted(item['usd']).items()})
        _note_currencies(held, option.get('regionalPricingAndAvailabilityConfigs'))
        offer_changes += _plan_offers(svc, package, pricing, item, body, current, now, converted(item['usd']))
        if current is None:
            changes.append({'kind': 'product', 'id': item['id'], 'action': 'create', 'body': body})
            continue
        prices = _price_diff(option.get('regionalPricingAndAvailabilityConfigs'),
                             body['purchaseOptions'][0]['regionalPricingAndAvailabilityConfigs'], 'price')
        anchors = _anchor_diff(option.get('newRegionsConfig'), body['purchaseOptions'][0]['newRegionsConfig'])
        listing = [l for l in body['listings'] if l not in current.get('listings', [])]
        if prices or anchors or listing or option.get('state') != 'ACTIVE':
            changes.append({'kind': 'product', 'id': item['id'], 'action': 'update', 'prices': prices,
                            'anchors': anchors, 'listings': [l['languageCode'] for l in listing],
                            'state': option.get('state'), 'body': body})
    for item in data.get('subscription', []):
        current = subs.get(item['id'])
        remote = {b.get('basePlanId'): b for b in (current or {}).get('basePlans', []) or []}
        entries = plans_of(item)
        # A base plan kept off is only ever switched off: no price, trial or intro.
        live = [e for e in entries if e.get('state', 'active') == 'active']
        deactivate = []
        for entry in entries:
            plan_id = entry.get('base_plan', 'monthly')
            if entry not in live and remote.get(plan_id, {}).get('state') == 'ACTIVE':
                ids = {'packageName': package, 'productId': item['id'], 'basePlanId': plan_id}
                deactivate.append({'kind': 'base_plan', 'id': f'{item["id"]}/{plan_id}', 'action': 'deactivate',
                                   'product': item['id'], 'plan': plan_id, 'state': 'ACTIVE', 'body': ids})
        if current is None and not live:
            continue
        body = subscription_body(pricing, item, live)
        # Play allows one legacy-compatible base plan: keep the one it already has.
        legacy_on_play = [pid for pid, b in remote.items()
                          if (b.get('autoRenewingBasePlanType') or {}).get('legacyCompatible')]
        if legacy_on_play:
            for plan_body in body['basePlans']:
                plan_body['autoRenewingBasePlanType']['legacyCompatible'] = plan_body['basePlanId'] in legacy_on_play
        details = []
        for entry, plan_body in zip(live, body['basePlans']):
            plan_id = plan_body['basePlanId']
            base = remote.get(plan_id, {})
            plan_body['regionalConfigs'] = fill_regions(
                plan_body['regionalConfigs'], base.get('regionalConfigs'), converted(entry['usd']),
                pricing, entry['usd'], {'newSubscriberAvailability': True}, entry.get('usd_by_level'))
            keep_unmodelled(plan_body, base, skip=('state',))
            quoted.update({r: v['currency'] for r, v in converted(entry['usd']).items()})
            _note_currencies(held, base.get('regionalConfigs'))
            offer_changes += _plan_trial(svc, package, entry, body, exists=plan_id in remote,
                                         qualified=len(entries) > 1)
            offer_changes += _plan_intro(svc, package, pricing, entry, body, converted,
                                         exists=plan_id in remote, qualified=len(entries) > 1)
            prices = _price_diff(base.get('regionalConfigs'), plan_body['regionalConfigs'], 'price')
            anchors = _anchor_diff(base.get('otherRegionsConfig'), plan_body['otherRegionsConfig'])
            if plan_id not in remote:
                action = 'create'
            elif prices or anchors or base.get('state') != 'ACTIVE':
                action = 'update'
            else:
                action = 'keep'
            details.append({'id': plan_id, 'action': action, 'prices': prices, 'anchors': anchors,
                            'state': base.get('state')})
        plan_ids = [d['id'] for d in details]
        if current is None:
            changes.append({'kind': 'subscription', 'id': item['id'], 'action': 'create',
                            'base_plans': plan_ids, 'body': body})
            continue
        listing = [l for l in body['listings'] if l not in current.get('listings', [])]
        changed = [d for d in details if d['action'] != 'keep']
        if changed or listing:
            # Play's own base plans the file does not name ride along untouched.
            body['basePlans'] += [b for pid, b in remote.items() if pid not in plan_ids]
            if len(details) == 1:
                prices, anchors = dict(details[0]['prices']), dict(details[0]['anchors'])
            else:
                prices = {f'{d["id"]}/{r}': v for d in changed for r, v in d['prices'].items()}
                anchors = {f'{d["id"]}/{r}': v for d in changed for r, v in d['anchors'].items()}
            changes.append({'kind': 'subscription', 'id': item['id'], 'action': 'update', 'prices': prices,
                            'anchors': anchors,
                            'listings': [l['languageCode'] for l in listing],
                            'state': next((d['state'] for d in details if d['state'] != 'ACTIVE'), 'ACTIVE'),
                            'base_plans': plan_ids, 'plans': changed, 'body': body})
        changes += deactivate
    _check_currencies(data, quoted, held)
    # Offers after what they hang on; apply orders them (_apply_order).
    declared = data.get('regions_version', DEFAULT_REGIONS_VERSION)
    if seen and seen[0] and seen[0] != declared:
        output.out.warn(f'Play prices regions at {seen[0]}, the file at {declared}: a region or currency '
                        f'that differs between them (a new market, a euro switch) is refused on apply. '
                        f'Set regions_version = "{seen[0]}".')
    return changes + offer_changes


def _apply_order(changes):
    """A product's offers go right after the product, so a new price spends as
    little time as possible under the old offer; base plans are switched off last."""
    offers = [c for c in changes if c['kind'] == 'offer']
    out = []
    for c in changes:
        if c['kind'] in ('offer', 'base_plan'):
            continue
        out.append(c)
        if c['kind'] == 'product':
            out += [o for o in offers if o['product'] == c['id']]
    out += [o for o in offers if o not in out]
    return out + [c for c in changes if c['kind'] == 'base_plan']


def _offer_left_behind(error, c):
    """The error for an offer that failed after its product's new price went out."""
    if c['action'] == 'update' and c.get('state') == 'ACTIVE':
        now = f'was not updated: the old offer {c["id"]} still applies to the new price'
    else:
        now = 'was not switched on: buyers pay the full new price'
    head = f'The new normal price of {c["product"]} is live, but offer {c["id"]} {now}.'
    tail = 'Nothing was rolled back, and the changes after this one were not sent.'
    error = auth.translate(error, 'Play')
    if not isinstance(error, MkitError):
        error = MkitError(f'{type(error).__name__}: {error}', code='OFFER_NOT_UPDATED', retryable=True)
    error.message = f'{head} {error.message} {tail}'
    error.args = (error.message,)
    error.hint = error.hint or 'Fix the cause and run `mkit products apply` again.'
    return error


def apply(svc, package, data, changes):
    """Create or update, then activate: Play creates purchase options and base
    plans in DRAFT whatever the body says, and a draft looks present but cannot
    be bought."""
    version = data.get('regions_version', DEFAULT_REGIONS_VERSION)
    mono = svc.monetization()
    repriced = set()
    for c in _apply_order(changes):
        body = c['body']
        if c['kind'] == 'offer':
            try:
                _apply_offer(svc, package, version, c)
            except Exception as e:
                if c['product'] not in repriced:
                    raise
                raise _offer_left_behind(e, c) from e
        elif c['kind'] in ('trial', 'intro'):
            _apply_trial(svc, package, version, c)
        elif c['kind'] == 'base_plan':
            auth.retry(lambda: mono.subscriptions().basePlans().deactivate(
                packageName=package, productId=c['product'], basePlanId=c['plan'], body=body),
                f'deactivate {c["id"]}')
        elif c['kind'] == 'product':
            auth.retry(lambda: mono.onetimeproducts().patch(
                packageName=package, productId=c['id'], allowMissing=True,
                updateMask='listings,purchaseOptions', regionsVersion_version=version, body=body), c['id'])
            if c.get('prices'):
                repriced.add(c['id'])
            option = body['purchaseOptions'][0]['purchaseOptionId']
            auth.retry(lambda: mono.onetimeproducts().purchaseOptions().batchUpdateStates(
                packageName=package, productId=c['id'], body={'requests': [{'activatePurchaseOptionRequest': {
                    'packageName': package, 'productId': c['id'], 'purchaseOptionId': option}}]}),
                f'activate {c["id"]}')
        else:
            if c['action'] == 'create':
                auth.retry(lambda: mono.subscriptions().create(
                    packageName=package, productId=c['id'], regionsVersion_version=version, body=body), c['id'])
            else:
                auth.retry(lambda: mono.subscriptions().patch(
                    packageName=package, productId=c['id'], updateMask='listings,basePlans',
                    regionsVersion_version=version, body=body), c['id'])
            for plan_id in c['base_plans']:
                auth.retry(lambda: mono.subscriptions().basePlans().activate(
                    packageName=package, productId=c['id'], basePlanId=plan_id,
                    body={'packageName': package, 'productId': c['id'], 'basePlanId': plan_id}),
                    f'activate {c["id"]}/{plan_id}')


# The amount whose conversion sets every region's rate for ending "9".
REFERENCE_USD = 100.0


def scaled(reference, usd, reference_usd=REFERENCE_USD):
    """A reference conversion scaled to `usd`: {region: {currency, amount}}, the
    amounts exact Decimals (no float, no rounding: 89.90 for $100 is 0.89001 for $0.99)."""
    return {region: {'currency': v['currency'], 'amount': _dec(v['amount']) * _dec(usd) / _dec(reference_usd)}
            for region, v in reference.items()}


def convert(svc, package, amount, currency='USD', versions=None):
    """Play's own conversion of an amount into every region it sells in. The
    regions version Play answered at is added to [versions] when given."""
    units = int(amount)
    body = {'price': {'currencyCode': currency, 'units': str(units),
                      'nanos': int(round((amount - units) * 1e9))}}
    resp = auth.retry(lambda: svc.monetization().convertRegionPrices(packageName=package, body=body),
                      'convert prices')
    if versions is not None:
        versions.append((resp.get('regionVersion') or {}).get('version'))
    return {region: {'currency': v['price']['currencyCode'], 'amount': amount_of(v['price'])}
            for region, v in resp.get('convertedRegionPrices', {}).items()}
