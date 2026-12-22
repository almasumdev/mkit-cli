"""Country levels, exact local prices, offers with price_usd and base plans kept
off, against the fake Play. Nothing here talks to the network."""
from decimal import Decimal

import pytest

from mkit import cli
from mkit.cloud import auth, money

from fakeplay import FakePlay
from test_products import _apply, _offers, _plan, _run, _write, app  # noqa: F401

# US, DE, IN and JP are priced from the file's rates; NP, BR, NO and CL only Play knows.
FILE = '''regions_version = "2022/02"

[pricing]
ending = "49/99"
[pricing.rates]
EUR = 0.9
INR = 95.0
JPY = 156.0
[pricing.regions]
USD = ["US"]
EUR = ["DE"]
INR = ["IN"]
JPY = ["JP"]
[pricing.levels]
middle = ["BR", "CL"]
lower = ["IN", "NP"]

[[product]]
id = "pro_lifetime"
usd = 9.99
usd_by_level = { middle = 6.99, lower = 3.99 }
title = "Pro"
description = "One payment, Pro forever."
[product.prices]
IN = 399
DE = 8.99
'''

LAUNCH = '''
[[product.offer]]
id = "launch"
price_usd = 4.99
price_usd_by_level = { middle = 3.49, lower = 1.99 }
prices = { IN = 199, DE = 4.49 }
end = "2099-12-31"
'''

PCT = '''
[[product.offer]]
id = "launch"
discount_pct = 50
end = "2099-12-31"
'''

CONVERT = {'US': ('USD', 1), 'DE': ('EUR', 0.9), 'IN': ('INR', 95), 'JP': ('JPY', 156),
           'NP': ('USD', 1), 'BR': ('BRL', 5), 'NO': ('NOK', 10), 'CL': ('CLP', 1000)}

OFFER_KEY = ('pro_lifetime', 'buy', 'launch')


def _fake(**kw):
    fake = FakePlay(**kw)
    fake.money.convert = dict(CONVERT)
    return fake


def _live(capsys, monkeypatch, app, text):
    fake = _fake()
    _write(app, text)
    code, data = _apply(capsys, monkeypatch, app, fake)
    assert code == 0, data
    fake.money.calls.clear()
    return fake


def _amounts(configs, key):
    return {c['regionCode']: (c[key]['currencyCode'], money._money_value(c[key])) for c in configs}


def _normal(fake):
    option = fake.money.products['pro_lifetime']['purchaseOptions'][0]
    return _amounts(option['regionalPricingAndAvailabilityConfigs'], 'price')


def _paid(fake):
    """What the buyer pays during the offer: the option's price less the amount off."""
    off = _amounts(fake.money.offers[OFFER_KEY]['regionalPricingAndAvailabilityConfigs'], 'absoluteDiscount')
    normal = _normal(fake)
    assert all(off[r][0] == normal[r][0] for r in off)
    return {r: normal[r][1] - off[r][1] for r in off}


def D(value):
    return Decimal(value)


NORMAL = {
    'US': ('USD', D('9.99')),     # pinned
    'DE': ('EUR', D('8.99')),     # exact
    'IN': ('INR', D('399')),      # exact beats its level
    'JP': ('JPY', D('1599')),     # usd at the rate, whole
    'NP': ('USD', D('3.99')),     # level, nominal currency
    'BR': ('BRL', D('34.99')),    # level, Play's 49.95 x 6.99 / 9.99 = 34.95
    'NO': ('NOK', D('99.99')),    # no level: Play's 99.9
    'CL': ('CLP', D('6999')),     # level, zero decimals: Play's 9990 x 6.99 / 9.99 = 6990
}
LAUNCHED = {'US': D('4.99'), 'DE': D('4.49'), 'IN': D('199'), 'JP': D('799'), 'NP': D('1.99'),
            'BR': D('17.49'), 'NO': D('49.99'), 'CL': D('3499')}


def test_levels_and_exact_prices_reach_every_region_then_plan_is_clean(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, FILE)
    assert _normal(fake) == NORMAL
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_a_level_price_replaces_what_play_charges_even_without_an_ending(capsys, monkeypatch, app):
    text = FILE.replace('ending = "49/99"\n', '')
    fake = _live(capsys, monkeypatch, app, text[:text.index('[pricing.levels]')]
                 + text[text.index('[[product]]'):].replace('usd_by_level = { middle = 6.99, lower = 3.99 }\n', ''))
    assert _normal(fake)['BR'] == ('BRL', D('49.95'))
    _write(app, text)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10
    assert data['result']['changes'][0]['prices']['BR'] == {'from': 49.95, 'to': 34.95}
    assert data['result']['changes'][0]['prices']['CL'] == {'from': 9990.0, 'to': 6990.0}
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_price_usd_sends_the_exact_amount_off_after_the_new_price(capsys, monkeypatch, app):
    _write(app, FILE + LAUNCH)
    fake = _fake()
    code, data = _plan(capsys, monkeypatch, app, fake)
    offer, = _offers(data)
    assert offer['action'] == 'create' and offer['price_usd'] == 4.99 and offer['regions'] == 8
    assert offer['prices']['IN'] == {'currency': 'INR', 'normal': 399.0, 'launch': 199.0}
    assert offer['prices']['BR'] == {'currency': 'BRL', 'normal': 34.99, 'launch': 17.49}
    assert 'discount_pct' not in offer and 'body' not in offer
    assert {r: D(str(p['launch'])) for r, p in offer['prices'].items()} == LAUNCHED

    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert [c[0] for c in fake.money.calls] == ['product.patch', 'option.activate', 'offer.create',
                                                'offer.active']
    assert _paid(fake) == LAUNCHED
    stored = {c['regionCode']: c for c in fake.money.offers[OFFER_KEY]['regionalPricingAndAvailabilityConfigs']}
    assert stored['US'] == {'regionCode': 'US', 'availability': 'AVAILABLE',
                            'absoluteDiscount': {'currencyCode': 'USD', 'units': '5', 'nanos': 0}}
    assert stored['BR']['absoluteDiscount'] == {'currencyCode': 'BRL', 'units': '17', 'nanos': 500000000}
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_going_from_a_percentage_to_price_usd_is_an_offer_update(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, FILE.replace('usd = 9.99', 'usd = 4.99')
                 .replace('usd_by_level = { middle = 6.99, lower = 3.99 }\n', '').replace('IN = 399\nDE = 8.99\n', '')
                 + PCT)
    _write(app, FILE + LAUNCH)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10
    offer, = _offers(data)
    assert offer['action'] == 'update' and offer['state'] == 'ACTIVE'
    assert offer['changes']['price']['US'] == {
        'from': {'currency': 'USD', 'normal': 4.99, 'discount_pct': 50},
        'to': {'currency': 'USD', 'normal': 9.99, 'launch': 4.99}}
    assert offer['prices']['US'] == {'currency': 'USD', 'normal': 9.99, 'launch': 4.99}

    # The new price goes first: the old one is too small for the new amount off.
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert [c[0] for c in fake.money.calls] == ['product.patch', 'option.activate', 'offer.update']
    assert all('relativeDiscount' not in c
               for c in fake.money.offers[OFFER_KEY]['regionalPricingAndAvailabilityConfigs'])
    assert _paid(fake) == LAUNCHED
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_going_back_to_a_percentage_is_an_offer_update(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, FILE + LAUNCH)
    _write(app, FILE + PCT)
    code, data = _plan(capsys, monkeypatch, app, fake)
    offer, = _offers(data)
    assert offer['changes']['discount_pct'] == {'from': None, 'to': 50} and 'prices' not in offer
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


@pytest.mark.parametrize('old, new, region, was, now', [
    ('IN = 199', 'IN = 149', 'IN', (399.0, 199.0), (399.0, 149.0)),
    # The offer price moves alone: a different amount off.
    ('price_usd = 4.99', 'price_usd = 5.99', 'US', (9.99, 4.99), (9.99, 5.99)),
    # Both move by the same amount: the amount off is equal, the price paid is not.
    ('IN = 399\nDE = 8.99', 'IN = 449\nDE = 8.99', 'IN', (399.0, 199.0), (449.0, 249.0)),
])
def test_a_changed_offer_price_is_shown(capsys, monkeypatch, app, old, new, region, was, now):
    fake = _live(capsys, monkeypatch, app, FILE + LAUNCH)
    text = (FILE + LAUNCH).replace(old, new)
    if region == 'IN' and now[1] == 249.0:
        text = text.replace('IN = 199', 'IN = 249')
    _write(app, text)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10
    offer, = _offers(data)
    change = offer['changes']['price'][region]
    assert (change['from']['normal'], change['from']['launch']) == was
    assert (change['to']['normal'], change['to']['launch']) == now
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert _paid(fake)[region] == D(str(now[1]))
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_human_plan_shows_normal_and_offer_price_per_region(capsys, monkeypatch, app):
    fake = _fake()
    _write(app, FILE + LAUNCH)
    monkeypatch.setattr(auth, 'play', lambda ctx, timeout=None: fake)
    assert cli.main(['--human', '--project', str(app), 'products', 'plan']) == 10
    text = capsys.readouterr().out
    assert '4.99 USD offer price in 8 region(s), until 2099-12-31, then activate' in text
    assert 'BR BRL 34.99/17.49' in text and 'IN INR 399/199' in text

    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    _write(app, FILE + LAUNCH.replace('IN = 199', 'IN = 149'))
    monkeypatch.setattr(auth, 'play', lambda ctx, timeout=None: fake)
    assert cli.main(['--human', '--project', str(app), 'products', 'plan']) == 10
    assert 'normal/offer IN INR 399/199 -> 399/149' in capsys.readouterr().out
    fake.money.offers[OFFER_KEY]['state'] = 'DRAFT'
    _write(app, FILE + LAUNCH)
    assert cli.main(['--human', '--project', str(app), 'products', 'plan']) == 10
    out = capsys.readouterr().out
    assert 'state DRAFT -> ACTIVE; normal/offer' in out and 'JP JPY 1599/799' in out


def test_play_refusing_to_edit_a_live_price_offer_is_still_a_conflict(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, FILE + LAUNCH)
    fake.money.refuse_active_offer_edits = True
    _write(app, FILE + LAUNCH.replace('IN = 199', 'IN = 149'))
    code, data = _apply(capsys, monkeypatch, app, fake)
    assert code == 5 and data['error']['code'] == 'OFFER_ACTIVE'


def test_an_offer_on_an_option_the_file_does_not_price_uses_plays_price(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, FILE)
    fake.money.products['pro_lifetime']['purchaseOptions'].append({
        'purchaseOptionId': 'old', 'state': 'ACTIVE', 'regionalPricingAndAvailabilityConfigs': [
            {'regionCode': 'US', 'price': money.money('USD', 7.99), 'availability': 'AVAILABLE'}]})
    _write(app, FILE + LAUNCH.replace('id = "launch"', 'id = "launch"\npurchase_option = "old"'))
    code, data = _plan(capsys, monkeypatch, app, fake)
    offer, = _offers(data)
    assert offer['prices'] == {'US': {'currency': 'USD', 'normal': 7.99, 'launch': 4.99}}


def test_an_ended_offer_is_left_alone_when_only_prices_move(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, FILE + LAUNCH)
    fake.money.offers[OFFER_KEY]['discountedOffer']['endTime'] = '2020-01-31T00:00:00Z'
    ended = LAUNCH.replace('2099-12-31', '2020-01-31')
    _write(app, FILE.replace('DE = 8.99', 'DE = 9.49') + ended)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10 and [c['kind'] for c in data['result']['changes']] == ['product']
    # New terms on an ended offer are still refused.
    _write(app, FILE + ended.replace('end =', 'tags = ["late"]\nend ='))
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 2 and data['error']['code'] == 'OFFER_ENDED'


class _NoPlay:
    """Any call to Play is a test failure."""

    def __getattr__(self, name):
        raise AssertionError(f'Play was asked for {name}')


@pytest.mark.parametrize('old, new, needle', [
    ('middle = 6.99, lower', 'mid = 6.99, lower', 'unknown level mid'),
    ('middle = 3.49, lower', 'mid = 3.49, lower', 'unknown level mid'),
    ('lower = ["IN", "NP"]', 'lower = ["IN", "NP", "BR"]', 'region BR is in two levels'),
    ('lower = ["IN", "NP"]', 'lower = "IN"', 'level names'),
    ('price_usd = 4.99', 'price_usd = 4.99\ndiscount_pct = 50', 'exactly one'),
    ('price_usd = 4.99\nprice_usd_by_level = { middle = 3.49, lower = 1.99 }\nprices = { IN = 199, DE = 4.49 }',
     '', 'exactly one'),
    ('price_usd = 4.99', 'discount_pct = 50', 'goes with price_usd'),
    ('price_usd = 4.99', 'price_usd = 0', 'price_usd must'),
    ('price_usd = 4.99', 'price_usd = 9.99', 'US (USD 9.99 against 9.99)'),
    ('IN = 199', 'IN = 399', 'IN (INR 399 against 399)'),
    # Without its exact offer price, IN gets the level's: the same as its normal price.
    ('lower = 1.99 }\nprices = { IN = 199, ', 'lower = 3.99 }\nprices = { ', 'IN (INR 399 against 399)'),
    ('IN = 399', 'IN = 399\nJP = 1500.5', 'JPY has no decimals'),
    ('IN = 199', 'JP = 700.5', 'JPY has no decimals'),
    ('IN = 399', 'IN = 399\nNP = 3.99', "currency is unknown"),
    ('IN = 199', 'BR = 9.99', "currency is unknown"),
    ('IN = 399', 'IN = -1', 'above zero'),
    ('IN = 399', 'IN = "399"', 'above zero'),
    ('DE = 8.99', 'DE = 8.999', 'more than two decimals'),
    ('lower = 3.99 }', 'lower = 0 }', 'above zero'),
])
def test_bad_country_prices_are_refused_before_play_is_asked(capsys, monkeypatch, app, old, new, needle):
    text = FILE + LAUNCH
    assert old in text
    _write(app, text.replace(old, new, 1))
    code, data = _plan(capsys, monkeypatch, app, _NoPlay())
    assert code == 2 and data['error']['code'] == 'BAD_PRODUCTS', data
    assert needle in data['error']['message'], data['error']['message']


def test_an_offer_price_not_below_a_play_only_price_stops_before_any_write(capsys, monkeypatch, app):
    # NP's currency comes from Play, so only plan can judge it: 4.99 against the level's 3.99.
    _write(app, FILE + LAUNCH.replace('lower = 1.99', 'lower = 4.99'))
    fake = _fake()
    code, data = _apply(capsys, monkeypatch, app, fake)
    assert code == 2 and data['error']['code'] == 'BAD_PRODUCTS'
    assert 'NP (USD 4.99 against 3.99)' in data['error']['message']
    assert fake.money.calls == []


def test_a_percentage_offer_takes_it_off_each_levels_own_price(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, FILE + PCT)
    assert _normal(fake) == NORMAL
    stored = fake.money.offers[OFFER_KEY]['regionalPricingAndAvailabilityConfigs']
    assert [c['regionCode'] for c in stored] == sorted(NORMAL)
    assert all(c['relativeDiscount'] == 0.5 and 'absoluteDiscount' not in c for c in stored)
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


# ------------------------------------------------------------------ base plans kept off

SUBS = '''
[[subscription]]
id = "ai_plan"
base_plan = "monthly"
period = "P1M"
usd = 2.99
title = "AI"
description = "Replies."
trial = "P3D"

[[subscription]]
id = "ai_plan"
base_plan = "yearly"
period = "P1Y"
usd = 19.99
title = "AI"
description = "Replies."
trial = "P3D"
intro_usd = 9.99
intro_period = "P1Y"
'''

HEAD = FILE[:FILE.index('[pricing.levels]')]
OFF = SUBS.replace('trial = "P3D"', 'trial = "P3D"\nstate = "inactive"')


def _states(fake):
    return {b['basePlanId']: b['state'] for b in fake.money.subs['ai_plan']['basePlans']}


def test_an_inactive_base_plan_is_switched_off_once_and_left_alone(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, HEAD + SUBS)
    before = fake.money.subs['ai_plan']['basePlans']
    before = [dict(b, state='INACTIVE') for b in before]
    # New prices, a new trial length and a new intro price: none of them is planned or sent.
    text = (HEAD + OFF).replace('usd = 2.99', 'usd = 5.99').replace('usd = 19.99', 'usd = 49.99') \
        .replace('P3D', 'P7D').replace('intro_usd = 9.99', 'intro_usd = 1.99')
    _write(app, text)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10
    assert [(c['kind'], c['action'], c['id']) for c in data['result']['changes']] == [
        ('base_plan', 'deactivate', 'ai_plan/monthly'), ('base_plan', 'deactivate', 'ai_plan/yearly')]
    assert all('body' not in c for c in data['result']['changes'])
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert fake.money.calls == [('plan.deactivate', 'ai_plan', 'monthly'), ('plan.deactivate', 'ai_plan', 'yearly')]
    assert fake.money.subs['ai_plan']['basePlans'] == before
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 0 and data['result']['changes'] == []


def test_an_inactive_base_plan_is_never_created(capsys, monkeypatch, app):
    _write(app, HEAD + OFF)
    fake = _fake()
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 0 and data['result']['changes'] == []


def test_a_draft_or_inactive_base_plan_on_play_is_no_change(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, HEAD + SUBS)
    for base in fake.money.subs['ai_plan']['basePlans']:
        base['state'] = 'DRAFT'
    _write(app, HEAD + OFF)
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_one_inactive_plan_beside_an_active_one(capsys, monkeypatch, app):
    monthly_off = SUBS.replace('usd = 2.99', 'usd = 2.99\nstate = "inactive"')
    _write(app, HEAD + monthly_off)
    fake = _fake()
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert [(c['kind'], c['id']) for c in data['result']['changes']] == [
        ('subscription', 'ai_plan'), ('trial', 'ai_plan/yearly/free-trial'), ('intro', 'ai_plan/yearly/intro')]
    assert data['result']['changes'][0]['base_plans'] == ['yearly']
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert _states(fake) == {'yearly': 'ACTIVE'}
    assert fake.money.subs['ai_plan']['basePlans'][0]['autoRenewingBasePlanType']['legacyCompatible'] is True
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_a_listing_change_never_reactivates_an_inactive_plan(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, HEAD + SUBS)
    _write(app, HEAD + OFF)
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    fake.money.calls.clear()
    _write(app, HEAD + OFF.replace('"Replies."', '"Better replies."'))
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert fake.money.calls == [('subscription.patch', 'ai_plan')]
    assert _states(fake) == {'monthly': 'INACTIVE', 'yearly': 'INACTIVE'}
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_human_plan_says_what_deactivating_does(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, HEAD + SUBS)
    _write(app, HEAD + OFF)
    monkeypatch.setattr(auth, 'play', lambda ctx, timeout=None: fake)
    assert cli.main(['--human', '--project', str(app), 'products', 'plan']) == 10
    assert 'deactivate base_plan    ai_plan/monthly  no new sales' in capsys.readouterr().out


@pytest.mark.parametrize('state', ['"paused"', '"ACTIVE"', 'false'])
def test_any_other_state_is_refused(capsys, monkeypatch, app, state):
    _write(app, HEAD + SUBS.replace('usd = 2.99', f'usd = 2.99\nstate = {state}'))
    code, data = _plan(capsys, monkeypatch, app, _NoPlay())
    assert code == 2 and data['error']['code'] == 'BAD_PRODUCTS' and 'inactive' in data['error']['message']


# ------------------------------------------------------------------ levels and exact prices on base plans

PRICED = '''
[[subscription]]
id = "ai_plan"
base_plan = "monthly"
period = "P1M"
usd = 9.99
usd_by_level = { middle = 6.99, lower = 3.99 }
title = "AI"
description = "Replies."
trial = "P3D"
[subscription.prices]
IN = 399
DE = 8.99

[[subscription]]
id = "ai_plan"
base_plan = "yearly"
period = "P1Y"
usd = 9.99
title = "AI"
description = "Replies."
trial = "P3D"
'''

LEVELS = FILE[:FILE.index('[[product]]')]


def _plan_prices(fake, plan_id):
    base = next(b for b in fake.money.subs['ai_plan']['basePlans'] if b['basePlanId'] == plan_id)
    return _amounts(base['regionalConfigs'], 'price'), base['otherRegionsConfig']


def test_each_base_plan_has_its_own_levels_and_exact_prices(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, LEVELS + PRICED)
    monthly, later = _plan_prices(fake, 'monthly')
    assert monthly == NORMAL
    # Markets Play adds later stay on usd.
    assert money._money_value(later['usdPrice']) == D('9.99')
    assert money._money_value(later['eurPrice']) == D('9.99')     # EUR is pinned by default
    yearly, _ = _plan_prices(fake, 'yearly')
    assert yearly['IN'] == ('INR', D('999')) and yearly['NP'] == ('USD', D('9.99'))
    assert yearly['DE'] == ('EUR', D('9.99')) and yearly['BR'] == ('BRL', D('49.99'))
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_a_new_level_price_on_a_live_base_plan_shows_and_applies(capsys, monkeypatch, app):
    text = LEVELS.replace('ending = "49/99"\n', '')
    fake = _live(capsys, monkeypatch, app, text + PRICED.replace('usd_by_level = { middle = 6.99, lower = 3.99 }\n', ''))
    _write(app, text + PRICED)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10
    change, = data['result']['changes']
    assert change['prices']['monthly/BR'] == {'from': 49.95, 'to': 34.95}
    assert change['prices']['monthly/NP'] == {'from': 9.99, 'to': 3.99}
    assert not any(k.startswith('yearly/') for k in change['prices'])
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


@pytest.mark.parametrize('old, new, needle', [
    ('middle = 6.99, lower = 3.99', 'mid = 6.99, lower = 3.99', 'unknown level mid'),
    ('IN = 399', 'BR = 9.99', 'currency is unknown'),
    ('IN = 399', 'JP = 700.5', 'JPY has no decimals'),
    ('lower = 3.99 }', 'lower = -1 }', 'above zero'),
    ('usd_by_level = { middle = 6.99, lower = 3.99 }', 'usd_by_level = 5', 'table of level'),
    ('trial = "P3D"\n[subscription.prices]', 'intro_usd = 1.99\nintro_period = "P1M"\n[subscription.prices]',
     'intro_usd cannot be used with usd_by_level or prices'),
])
def test_bad_base_plan_prices_are_refused_before_play_is_asked(capsys, monkeypatch, app, old, new, needle):
    assert old in PRICED
    _write(app, LEVELS + PRICED.replace(old, new, 1))
    code, data = _plan(capsys, monkeypatch, app, _NoPlay())
    assert code == 2 and data['error']['code'] == 'BAD_PRODUCTS', data
    assert needle in data['error']['message'] and 'ai_plan/monthly' in data['error']['message']


@pytest.mark.parametrize('key', ['usd_by_level = { lower = 1.0 }', 'prices = { IN = 99 }'])
def test_an_intro_price_is_refused_with_either_of_them(capsys, monkeypatch, app, key):
    _write(app, LEVELS + SUBS.replace('intro_period = "P1Y"', f'intro_period = "P1Y"\n{key}'))
    code, data = _plan(capsys, monkeypatch, app, _NoPlay())
    assert code == 2 and 'ai_plan/yearly: intro_usd cannot be used with' in data['error']['message']


# ------------------------------------------------------------------ apply order

def _second_product(text):
    return text + text[text.index('[[product]]'):].replace('pro_lifetime', 'pro_two')


def test_offers_follow_their_product_and_base_plans_go_off_last(capsys, monkeypatch, app):
    old = (FILE + PCT).replace('usd = 9.99', 'usd = 8.99').replace('IN = 399\nDE = 8.99\n', 'IN = 379\n')
    fake = _live(capsys, monkeypatch, app, _second_product(old) + SUBS)
    _write(app, _second_product(FILE + LAUNCH) + OFF)
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert [c[:2] for c in fake.money.calls] == [
        ('product.patch', 'pro_lifetime'), ('option.activate', 'pro_lifetime'), ('offer.update', 'pro_lifetime'),
        ('product.patch', 'pro_two'), ('option.activate', 'pro_two'), ('offer.update', 'pro_two'),
        ('plan.deactivate', 'ai_plan'), ('plan.deactivate', 'ai_plan')]


def test_an_offer_refused_after_a_new_price_says_what_is_live(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, FILE + PCT + SUBS)
    fake.money.refuse_active_offer_edits = True
    _write(app, FILE.replace('usd = 9.99', 'usd = 10.99') + LAUNCH + OFF)
    code, data = _apply(capsys, monkeypatch, app, fake)
    assert code == 5 and data['error']['code'] == 'OFFER_ACTIVE'
    message = data['error']['message']
    assert 'new normal price of pro_lifetime is live' in message
    assert 'the old offer pro_lifetime/launch still applies' in message
    assert 'cannot be modified' in message
    # Stopped there: no base plan was switched off, and nothing was put back.
    assert [c[0] for c in fake.money.calls] == ['product.patch', 'option.activate']
    assert _normal(fake)['US'] == ('USD', D('10.99'))


def test_a_new_offer_failing_after_a_new_price_says_buyers_pay_full_price(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, FILE)

    def broken(*args, **kw):
        raise ConnectionError('reset by peer')
    monkeypatch.setattr(money, '_send_offer', broken)
    _write(app, FILE.replace('usd = 9.99', 'usd = 10.99') + LAUNCH)
    code, data = _apply(capsys, monkeypatch, app, fake)
    assert code == 1 and data['error']['code'] == 'OFFER_NOT_UPDATED'
    assert 'offer pro_lifetime/launch was not switched on: buyers pay the full new price' in data['error']['message']
    assert 'reset by peer' in data['error']['message']


# ------------------------------------------------------------------ currencies

def test_a_wrong_currency_in_the_file_is_refused_before_any_write(capsys, monkeypatch, app):
    _write(app, FILE + LAUNCH)
    fake = _fake()
    fake.money.convert.update(DE=('USD', 1), JP=('USD', 1))
    code, data = _apply(capsys, monkeypatch, app, fake)
    assert code == 2 and data['error']['code'] == 'BAD_PRODUCTS'
    assert 'DE (EUR in the file, USD on Play), JP (JPY in the file, USD on Play)' in data['error']['message']
    assert fake.money.calls == []


def test_an_older_file_only_warns_about_a_wrong_currency(capsys, monkeypatch, app):
    text = FILE[:FILE.index('[pricing.levels]')] + '[[product]]\nid = "pro_lifetime"\nusd = 9.99\ntitle = "Pro"\n'
    _write(app, text + PCT)
    fake = _fake()
    fake.money.convert['DE'] = ('USD', 1)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10
    assert any('DE (EUR in the file, USD on Play)' in w for w in data['warnings'])


def test_the_price_play_holds_counts_where_it_converts_none(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, FILE)
    configs = fake.money.products['pro_lifetime']['purchaseOptions'][0]['regionalPricingAndAvailabilityConfigs']
    next(c for c in configs if c['regionCode'] == 'DE')['price'] = money.money('USD', 9.99)
    # Play converts DE to the file's currency: a change of currency, said out loud.
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10 and any('this changes its currency' in w for w in data['warnings'])
    del fake.money.convert['DE']
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 2 and 'DE (EUR in the file, USD on Play)' in data['error']['message']


# ------------------------------------------------------------------ regions left off an offer

@pytest.mark.parametrize('offer', [LAUNCH, PCT])
def test_a_play_only_region_left_off_the_offer_is_never_silent(capsys, monkeypatch, app, offer):
    _write(app, FILE + offer)
    fake = _fake()
    fake.money.unbillable = {'NO'}
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 0 and data['result']['changes'] == []
    assert any('not on sale in NO,' in w for w in data['warnings'])
    # With a change to make anyway, it is part of it.
    _write(app, FILE + offer.replace('2099-12-31', '2100-01-31'))
    code, data = _plan(capsys, monkeypatch, app, fake)
    change, = _offers(data)
    assert change['changes']['regions'] == {'added': ['NO']}
    assert offer is PCT or change['prices']['NO'] == {'currency': 'NOK', 'normal': 99.99, 'launch': 49.99}


# ------------------------------------------------------------------ levels, launch prices, rates, ended offers

def test_a_level_at_the_same_usd_still_sets_the_price(capsys, monkeypatch, app):
    text = LEVELS.replace('ending = "49/99"\n', '') + '[[product]]\nid = "pro_lifetime"\nusd = 9.99\ntitle = "Pro"\n'
    fake = _live(capsys, monkeypatch, app, text)
    configs = fake.money.products['pro_lifetime']['purchaseOptions'][0]['regionalPricingAndAvailabilityConfigs']
    next(c for c in configs if c['regionCode'] == 'BR')['price'] = money.money('BRL', 60)
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0
    _write(app, text + 'usd_by_level = { middle = 9.99 }\n')
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10 and data['result']['changes'][0]['prices']['BR'] == {'from': 60.0, 'to': 49.95}


def test_a_play_only_launch_price_is_scaled_from_the_conversion(capsys, monkeypatch, app):
    text = (FILE + LAUNCH).replace('ending = "49/99"\n', '')
    fake = _live(capsys, monkeypatch, app, text)
    # NO is in no level: it keeps the price Play holds, 150, but the offer price comes from Play's 99.90.
    configs = fake.money.products['pro_lifetime']['purchaseOptions'][0]['regionalPricingAndAvailabilityConfigs']
    next(c for c in configs if c['regionCode'] == 'NO')['price'] = money.money('NOK', 150)
    code, data = _plan(capsys, monkeypatch, app, fake)
    change, = _offers(data)
    assert change['prices'] == {'NO': {'currency': 'NOK', 'normal': 150.0, 'launch': 49.9}}


def test_exact_prices_need_no_rate(capsys, monkeypatch, app):
    text = (FILE + PCT).replace('USD = ["US"]', 'USD = ["US"]\nBDT = ["BD"]').replace('IN = 399', 'IN = 399\nBD = 499')
    fake = _fake()
    fake.money.convert['BD'] = ('BDT', 120)
    _write(app, text)
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert _normal(fake)['BD'] == ('BDT', D('499'))
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


@pytest.mark.parametrize('state', ['DRAFT', 'INACTIVE'])
def test_an_ended_offer_is_never_activated(capsys, monkeypatch, app, state):
    fake = _live(capsys, monkeypatch, app, FILE + LAUNCH)
    fake.money.offers[OFFER_KEY]['state'] = state
    fake.money.offers[OFFER_KEY]['discountedOffer']['endTime'] = '2020-01-31T00:00:00Z'
    _write(app, FILE + LAUNCH.replace('2099-12-31', '2020-01-31'))
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 0 and data['result']['changes'] == []
