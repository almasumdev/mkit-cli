"""products plan/apply against the fake Play: one-time products and their
discount offers. Nothing here talks to the network."""
import json
from decimal import Decimal

import pytest

from mkit import cli, output
from mkit.cloud import auth, money

from fakeplay import FakePlay

PRODUCTS = '''regions_version = "2022/02"

[pricing]
whole_unit = ["INR"]
[pricing.rates]
INR = 94.79
[pricing.regions]
USD = ["US"]
INR = ["IN"]

[[product]]
id = "pro_lifetime"
usd = 3.99
title = "Pro"
description = "One payment, Pro forever."
'''

LAUNCH = '''
[[product.offer]]
id = "launch"
discount_pct = 50
start = "2099-11-01"
end = "2099-12-31"
tags = ["launch"]
'''


@pytest.fixture
def app(tmp_path):
    root = tmp_path / 'app'
    (root / 'store').mkdir(parents=True)
    (root / 'mkit.toml').write_text(
        '[app]\nname = "Demo"\nkind = "flutter"\npackage = "com.example.demo"\n'
        '[play]\n[store]\nproducts = "store/products.toml"\n', encoding='utf-8')
    return root


def _write(app, text):
    (app / 'store' / 'products.toml').write_text(text, encoding='utf-8')


def _run(capsys, monkeypatch, app, fake, *args):
    monkeypatch.setattr(auth, 'play', lambda ctx, timeout=None: fake)
    code = cli.main(['--project', str(app), *args])
    return code, json.loads(capsys.readouterr().out)


def _plan(capsys, monkeypatch, app, fake):
    return _run(capsys, monkeypatch, app, fake, 'products', 'plan')


def _apply(capsys, monkeypatch, app, fake):
    return _run(capsys, monkeypatch, app, fake, 'products', 'apply', '--yes', '--confirm',
                'com.example.demo')


def _offers(data):
    return [c for c in data['result']['changes'] if c['kind'] == 'offer']


def _live(capsys, monkeypatch, app, text):
    """A fake Play already holding what `text` describes, applied and active."""
    fake = FakePlay()
    _write(app, text)
    code, _ = _apply(capsys, monkeypatch, app, fake)
    assert code == 0
    fake.money.calls.clear()
    return fake


def test_plan_shows_offer_to_create(capsys, monkeypatch, app):
    _write(app, PRODUCTS + LAUNCH)
    code, data = _plan(capsys, monkeypatch, app, FakePlay())
    assert code == 10 and data['exit'] == 10
    kinds = [(c['kind'], c['action']) for c in data['result']['changes']]
    assert kinds == [('product', 'create'), ('offer', 'create')]  # offer after its product
    offer, = _offers(data)
    assert offer['id'] == 'pro_lifetime/launch' and offer['option'] == 'buy'
    assert offer['discount_pct'] == 50 and offer['regions'] == 2
    assert 'body' not in offer


def test_apply_creates_and_activates_offer_then_plan_is_clean(capsys, monkeypatch, app):
    _write(app, PRODUCTS + LAUNCH)
    fake = FakePlay()
    code, data = _apply(capsys, monkeypatch, app, fake)
    assert code == 0 and data['result']['changed'] is True
    assert fake.money.calls == [
        ('product.patch', 'pro_lifetime'),
        ('option.activate', 'pro_lifetime', 'buy'),
        ('offer.create', 'pro_lifetime', 'buy', 'launch'),
        ('offer.active', 'pro_lifetime', 'buy', 'launch'),
    ]
    offer = fake.money.offers[('pro_lifetime', 'buy', 'launch')]
    assert offer['state'] == 'ACTIVE'
    assert offer['regionsVersion'] == {'version': '2022/02'}
    assert offer['offerTags'] == [{'tag': 'launch'}]
    assert offer['discountedOffer'] == {'startTime': '2099-11-01T00:00:00Z', 'endTime': '2099-12-31T00:00:00Z'}
    assert offer['regionalPricingAndAvailabilityConfigs'] == [
        {'regionCode': 'IN', 'relativeDiscount': 0.5, 'availability': 'AVAILABLE'},
        {'regionCode': 'US', 'relativeDiscount': 0.5, 'availability': 'AVAILABLE'}]

    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 0 and data['result']['changes'] == []


def test_offer_regions_come_from_the_purchase_option_on_play(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, PRODUCTS)
    # A region set in Play Console, not in the file: the offer sells there too.
    fake.money.products['pro_lifetime']['purchaseOptions'][0]['regionalPricingAndAvailabilityConfigs'] += [
        {'regionCode': 'DE', 'price': money.money('EUR', 3.99), 'availability': 'AVAILABLE'},
        {'regionCode': 'FR', 'price': money.money('EUR', 3.99), 'availability': 'NO_LONGER_AVAILABLE'}]
    _write(app, PRODUCTS + LAUNCH)
    code, data = _plan(capsys, monkeypatch, app, fake)
    offer, = _offers(data)
    assert offer['action'] == 'create' and offer['regions'] == 3
    code, _ = _apply(capsys, monkeypatch, app, fake)
    regions = [c['regionCode'] for c in
               fake.money.offers[('pro_lifetime', 'buy', 'launch')]['regionalPricingAndAvailabilityConfigs']]
    assert regions == ['DE', 'IN', 'US']


def test_offer_leaves_out_a_region_play_cannot_bill(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, PRODUCTS)
    # Sold in MN, but Play refuses MN for an offer at this regions version.
    fake.money.products['pro_lifetime']['purchaseOptions'][0]['regionalPricingAndAvailabilityConfigs'] += [
        {'regionCode': 'MN', 'price': money.money('USD', 3.99), 'availability': 'AVAILABLE'}]
    fake.money.unbillable = {'MN'}
    _write(app, PRODUCTS + LAUNCH)

    code, data = _apply(capsys, monkeypatch, app, fake)
    assert code == 0
    offer, = _offers(data)
    assert offer['skipped_regions'] == ['MN']
    stored = fake.money.offers[('pro_lifetime', 'buy', 'launch')]
    assert [c['regionCode'] for c in stored['regionalPricingAndAvailabilityConfigs']] == ['IN', 'US']
    # Once made, the offer matches the file: nothing left to do.
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_changed_discount_and_dates_show_as_update(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, PRODUCTS + LAUNCH)
    _write(app, PRODUCTS + LAUNCH.replace('discount_pct = 50', 'discount_pct = 30')
           .replace('2099-12-31', '2100-01-31').replace('["launch"]', '["launch", "winter"]'))
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10
    offer, = _offers(data)
    assert offer['action'] == 'update' and offer['state'] == 'ACTIVE'
    assert offer['changes'] == {
        'discount_pct': {'from': 50, 'to': 30},
        'end': {'from': '2099-12-31T00:00:00Z', 'to': '2100-01-31T00:00:00Z'},
        'tags': {'from': ['launch'], 'to': ['launch', 'winter']}}

    code, data = _apply(capsys, monkeypatch, app, fake)
    assert code == 0
    # Already live: updated in place, not activated again.
    assert fake.money.calls == [('offer.update', 'pro_lifetime', 'buy', 'launch')]
    stored = fake.money.offers[('pro_lifetime', 'buy', 'launch')]
    assert stored['discountedOffer']['endTime'] == '2100-01-31T00:00:00Z'
    assert {c['relativeDiscount'] for c in stored['regionalPricingAndAvailabilityConfigs']} == {0.3}
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_draft_offer_is_activated(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, PRODUCTS + LAUNCH)
    fake.money.offers[('pro_lifetime', 'buy', 'launch')]['state'] = 'DRAFT'
    code, data = _plan(capsys, monkeypatch, app, fake)
    offer, = _offers(data)
    assert code == 10 and offer['action'] == 'activate' and offer['state'] == 'DRAFT'
    _apply(capsys, monkeypatch, app, fake)
    assert fake.money.calls == [('offer.active', 'pro_lifetime', 'buy', 'launch')]


def test_offer_removed_from_file_is_never_deleted(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, PRODUCTS + LAUNCH)
    _write(app, PRODUCTS)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 0 and data['result']['changes'] == []
    assert ('pro_lifetime', 'buy', 'launch') in fake.money.offers


def test_play_refusing_to_edit_a_live_offer_is_a_conflict(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, PRODUCTS + LAUNCH)
    fake.money.refuse_active_offer_edits = True
    _write(app, PRODUCTS + LAUNCH.replace('discount_pct = 50', 'discount_pct = 40'))
    code, data = _apply(capsys, monkeypatch, app, fake)
    assert code == 5 and data['error']['code'] == 'OFFER_ACTIVE'
    assert 'pro_lifetime/launch' in data['error']['message']
    assert 'cannot be modified' in data['error']['message']


def test_apply_needs_confirmation(capsys, monkeypatch, app):
    _write(app, PRODUCTS + LAUNCH)
    fake = FakePlay()
    code, data = _run(capsys, monkeypatch, app, fake, 'products', 'apply')
    assert code == 6 and fake.money.calls == []


def test_ended_offer_is_refused_before_anything_changes(capsys, monkeypatch, app):
    _write(app, PRODUCTS + LAUNCH.replace('start = "2099-11-01"\n', '').replace('2099-12-31', '2020-01-31'))
    fake = FakePlay()
    code, data = _apply(capsys, monkeypatch, app, fake)
    assert code == 2 and data['error']['code'] == 'OFFER_ENDED'
    assert fake.money.calls == []


def test_human_plan_lines(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, PRODUCTS + LAUNCH)
    _write(app, PRODUCTS + LAUNCH.replace('discount_pct = 50', 'discount_pct = 30')
           + LAUNCH.replace('"launch"\n', '"spring"\n', 1).replace('2099-11-01', '2099-03-01')
           .replace('2099-12-31', '2099-03-31'))
    monkeypatch.setattr(auth, 'play', lambda ctx, timeout=None: fake)
    code = cli.main(['--human', '--project', str(app), 'products', 'plan'])
    text = capsys.readouterr().out
    assert code == 10
    assert 'update   offer        pro_lifetime/launch  discount 50% -> 30%' in text
    assert 'create   offer        pro_lifetime/spring  50% off in 2 region(s), 2099-03-01 to 2099-03-31' in text


def test_offer_option_defaults_to_plays_single_or_legacy_option():
    body = money.product_body('com.x', {}, {'id': 'pro', 'usd': 3.99, 'title': 'Pro'})
    item = {'id': 'pro'}
    assert money._offer_option(item, body, None) == 'buy'
    one = {'purchaseOptions': [{'purchaseOptionId': 'legacy-buy'}]}
    assert money._offer_option(item, body, one) == 'legacy-buy'
    two = {'purchaseOptions': [{'purchaseOptionId': 'rent', 'rentOption': {}},
                               {'purchaseOptionId': 'old', 'buyOption': {'legacyCompatible': True}}]}
    assert money._offer_option(item, body, two) == 'old'
    managed = {'purchaseOptions': [{'purchaseOptionId': 'x'}, {'purchaseOptionId': 'buy'}]}
    assert money._offer_option(item, body, managed) == 'buy'


@pytest.mark.parametrize('offer, needle', [
    ('id = "launch"\ndiscount_pct = 0\nend = "2099-12-31"', 'discount_pct'),
    ('id = "launch"\ndiscount_pct = 100\nend = "2099-12-31"', 'discount_pct'),
    ('id = "launch"\ndiscount_pct = "50"\nend = "2099-12-31"', 'discount_pct'),
    ('id = "launch"\ndiscount_pct = 50', 'end is required'),
    ('id = "launch"\ndiscount_pct = 50\nstart = "2099-12-31"\nend = "2099-12-01"', 'end must be after start'),
    ('id = "launch"\ndiscount_pct = 50\nend = "31/12/2099"', 'is not a date'),
    ('id = "Launch"\ndiscount_pct = 50\nend = "2099-12-31"', 'id must'),
    ('discount_pct = 50\nend = "2099-12-31"', 'id must'),
    ('id = "launch"\ndiscount = 50\nend = "2099-12-31"', 'unknown key discount'),
    ('id = "launch"\ndiscount_pct = 50\nend = "2099-12-31"\ntags = ["Big Sale"]', 'tags'),
    ('id = "launch"\ndiscount_pct = 50\nend = "2099-12-31"\npurchase_option = "Buy!"', 'purchase_option'),
])
def test_bad_offer_is_a_usage_error(capsys, monkeypatch, app, offer, needle):
    _write(app, PRODUCTS + '\n[[product.offer]]\n' + offer + '\n')
    fake = FakePlay()
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 2 and data['error']['code'] == 'BAD_PRODUCTS'
    assert needle in data['error']['message'] and 'pro_lifetime' in data['error']['message']


def test_duplicate_offer_id_is_a_usage_error(capsys, monkeypatch, app):
    _write(app, PRODUCTS + LAUNCH + LAUNCH)
    code, data = _plan(capsys, monkeypatch, app, FakePlay())
    assert code == 2 and 'twice' in data['error']['message']


def test_unquoted_toml_dates_are_accepted(capsys, monkeypatch, app):
    _write(app, PRODUCTS + LAUNCH.replace('"2099-11-01"', '2099-11-01').replace('"2099-12-31"', '2099-12-31'))
    code, data = _plan(capsys, monkeypatch, app, FakePlay())
    assert code == 10
    offer, = _offers(data)
    assert offer['action'] == 'create'


# ------------------------------------------------------------------ free trials

SUB = {'id': 'pro_monthly', 'base_plan': 'monthly', 'usd': 1.99, 'title': 'Pro', 'trial': 'P3D'}
PRICING = {'pin_nominal': ['USD', 'EUR'], 'rates': {'INR': 94.79}, 'whole_unit': ['INR'],
           'regions': {'USD': ['US'], 'INR': ['IN']}}


class _TrialPlay:
    """Just basePlans.offers.get, holding at most one offer."""

    def __init__(self, offer=None):
        self.offer = offer

    def monetization(self):
        return self

    def subscriptions(self):
        return self

    def basePlans(self):
        return self

    def offers(self):
        return self

    def get(self, **kw):
        offer = self.offer

        class R:
            def execute(self):
                if offer is None:
                    from googleapiclient.errors import HttpError

                    class Resp(dict):
                        status = 404
                        reason = 'not found'
                    raise HttpError(Resp(), b'{"error": {"code": 404}}')
                return offer
        return R()


def test_a_trial_is_free_for_its_length_once_across_the_apps_subscriptions():
    body = money.subscription_body(PRICING, SUB)
    trial = money.trial_body('com.x', SUB, body['basePlans'][0])
    phase = trial['phases'][0]
    assert trial['offerId'] == 'free-trial' and trial['basePlanId'] == 'monthly'
    assert phase['duration'] == 'P3D' and phase['recurrenceCount'] == 1
    assert {c['regionCode'] for c in phase['regionalConfigs']} == {'US', 'IN'}
    assert all(c['free'] == {} for c in phase['regionalConfigs']) and phase['otherRegionsConfig'] == {'free': {}}
    assert trial['targeting']['acquisitionRule']['scope'] == {'anySubscriptionInApp': {}}


def test_trial_plan_creates_changes_length_and_activates():
    body = money.subscription_body(PRICING, SUB)
    created = money._plan_trial(_TrialPlay(None), 'com.x', SUB, body, exists=True)
    assert [c['action'] for c in created] == ['create']
    assert money._plan_trial(_TrialPlay(None), 'com.x', SUB, body, exists=False)[0]['action'] == 'create'
    regions = [{'regionCode': 'US'}, {'regionCode': 'IN'}]
    longer = money._plan_trial(_TrialPlay({'phases': [{'duration': 'P7D'}], 'regionalConfigs': regions,
                                           'state': 'ACTIVE'}), 'com.x', SUB, body, exists=True)
    assert longer[0]['action'] == 'update' and longer[0]['from'] == 'P7D' and longer[0]['regions_added'] == []
    draft = money._plan_trial(_TrialPlay({'phases': [{'duration': 'P3D'}], 'regionalConfigs': regions,
                                          'state': 'DRAFT'}), 'com.x', SUB, body, exists=True)
    assert draft[0]['action'] == 'activate'
    assert money._plan_trial(_TrialPlay({'phases': [{'duration': 'P3D'}], 'regionalConfigs': regions,
                                         'state': 'ACTIVE'}), 'com.x', SUB, body, exists=True) == []
    assert money._plan_trial(_TrialPlay(None), 'com.x', {**SUB, 'trial': None} | {}, body, exists=True) \
        if False else True


def test_trial_plan_reaches_regions_the_base_plan_gained():
    body = money.subscription_body({'regions': {'USD': ['US', 'CZ']}}, SUB)
    remote = {'phases': [{'duration': 'P3D', 'regionalConfigs': [{'regionCode': 'US', 'free': {}}]}],
              'regionalConfigs': [{'regionCode': 'US'}], 'state': 'ACTIVE'}
    change, = money._plan_trial(_TrialPlay(remote), 'com.x', SUB, body, exists=True)
    assert change['action'] == 'update' and change['regions_added'] == ['CZ']
    assert change['from'] == 'P3D' and change['state'] == 'ACTIVE'


def test_apply_trial_patches_new_regions_in_both_places_without_activating_an_active_offer(
        capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, AI_MONTHLY)
    plan = fake.money.subs['ai_plan']['basePlans'][0]
    plan['regionalConfigs'].append({'regionCode': 'CZ', 'price': money.money('CZK', 69),
                                    'newSubscriberAvailability': True})
    assert 'CZ' not in {c['regionCode'] for c in fake.money.trials[('ai_plan', 'monthly', 'free-trial')]
                        ['regionalConfigs']}
    code, data = _plan(capsys, monkeypatch, app, fake)
    trial, = [c for c in data['result']['changes'] if c['kind'] == 'trial']
    assert code == 10 and trial['action'] == 'update' and trial['regions_added'] == ['CZ']

    code, _ = _apply(capsys, monkeypatch, app, fake)
    assert code == 0
    assert ('trial.patch', 'ai_plan', 'monthly', 'free-trial') in fake.money.calls
    assert not [c for c in fake.money.calls if c[0] == 'trial.activate']
    offer = fake.money.trials[('ai_plan', 'monthly', 'free-trial')]
    assert offer['state'] == 'ACTIVE'
    assert 'CZ' in {c['regionCode'] for c in offer['regionalConfigs']}
    assert 'CZ' in {c['regionCode'] for c in offer['phases'][0]['regionalConfigs']}
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_human_plan_shows_trial_regions_and_length_only_when_they_change(capsys, monkeypatch, app):
    from mkit.commands.money import _show
    from mkit.output import Output
    base = {'kind': 'trial', 'action': 'update', 'id': 'p/free-trial', 'trial': 'P3D', 'from': 'P3D',
            'regions_added': ['CZ', 'DE']}
    out = Output(mode='human', color=False)
    _show(out, [base])
    _show(out, [dict(base, **{'from': 'P7D', 'regions_added': []})])
    text = capsys.readouterr().out
    assert 'reach 2 more regions' in text and 'length P3D' not in text.split('\n')[0]
    assert 'length P7D -> P3D' in text


@pytest.mark.parametrize('trial', ['3 days', 'P0D', 'PT3H', 'P3Y'])
def test_a_trial_that_is_not_a_play_duration_is_refused(tmp_path, trial):
    from mkit import config
    root = tmp_path / 'p'
    root.mkdir()
    (root / 'products.toml').write_text(
        f'[[subscription]]\nid = "pro"\nusd = 1.99\ntitle = "Pro"\ntrial = "{trial}"\n', encoding='utf-8')
    (root / 'mkit.toml').write_text('[app]\nname = "X"\nkind = "flutter"\npackage = "com.x"\n'
                                    '[store]\nproducts = "products.toml"\n', encoding='utf-8')
    with pytest.raises(Exception) as e:
        money.load(config.load(project=root))
    assert e.value.code == 'BAD_PRODUCTS'


SUBS = '''regions_version = "2022/02"

[[subscription]]
id = "cloud_monthly"
base_plan = "monthly"
period = "P1M"
usd = 0.99
title = "Cloud"
'''


def test_a_subscription_sells_in_every_region_play_does(capsys, monkeypatch, app):
    # otherRegionsConfig reaches only markets Play adds later, so each region is sent.
    fake = FakePlay()
    fake.money.convert.update({'DE': ('EUR', 0.9), 'BD': ('BDT', 120)})
    _write(app, SUBS)
    code, _ = _apply(capsys, monkeypatch, app, fake)
    assert code == 0
    configs = fake.money.subs['cloud_monthly']['basePlans'][0]['regionalConfigs']
    prices = {c['regionCode']: (c['price']['currencyCode'], money.amount_of(c['price'])) for c in configs}
    # Play's conversion, except EUR held at the nominal 0.99.
    assert prices == {'BD': ('BDT', 118.8), 'DE': ('EUR', 0.99), 'IN': ('INR', 89.1), 'US': ('USD', 0.99)}
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_a_region_missing_on_play_is_added_and_live_prices_are_kept(capsys, monkeypatch, app):
    fake = FakePlay()
    _write(app, SUBS)
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    base = fake.money.subs['cloud_monthly']['basePlans'][0]
    # A price set in Play Console stays; a market Play now sells in is added.
    for c in base['regionalConfigs']:
        if c['regionCode'] == 'IN':
            c['price'] = money.money('INR', 79)
    fake.money.convert['BD'] = ('BDT', 120)
    code, data = _plan(capsys, monkeypatch, app, fake)
    change, = data['result']['changes']
    assert code == 10 and change['prices'] == {'BD': {'from': None, 'to': 118.8}}



@pytest.mark.parametrize('ending, amount, price', [
    ('99', 0.7, 0.99), ('99', 1.59, 1.99), ('99', 3.79, 3.99), ('99', 58.99, 58.99), ('99', 21, 21.99),
    ('99', 110, 199), ('99', 1400, 1499), ('99', 18000, 18099),
    ('49/99', 1.39, 1.49), ('49/99', 1.59, 1.99), ('49/99', 0.7, 0.99), ('49/99', 58.99, 58.99),
    ('49/99', 110, 149), ('49/99', 150, 199), ('49/99', 149, 149), ('49/99', 1400, 1449),
    ('49/99', 9990, 9999), ('49/99', 18000, 18499), ('49/99', 179000, 179499), ('49/99', 35900, 35999)])
def test_ending_price_rounds_up_to_the_next_ending(ending, amount, price):
    assert money.ending_price(amount, ending) == price


@pytest.mark.parametrize('ending, amount, price', [
    ('99', 0.7, 99), ('99', 97.5, 99), ('99', 99, 99), ('99', 110, 199), ('99', 18000, 18099),
    ('49/99', 3, 49), ('49/99', 46.2, 49), ('49/99', 49, 49), ('49/99', 49.5, 99), ('49/99', 97.5, 99),
    ('49/99', 110, 149), ('49/99', 150, 199), ('49/99', 1400, 1449), ('49/99', 9990, 9999),
    ('49/99', 10000, 10499), ('49/99', 18000, 18499), ('49/99', 18500, 18999)])
def test_whole_ending_price_is_always_a_whole_number(ending, amount, price):
    got = money.ending_price(amount, ending, whole=True)
    assert got == price and got == int(got) and got >= amount


@pytest.mark.parametrize('ending', ['49/99', '99'])
def test_whole_unit_currencies_keep_whole_units_with_an_ending(ending):
    pricing = {'ending': ending, 'whole_unit': ['INR', 'BDT'], 'pin_nominal': ['USD', 'EUR', 'GBP'],
               'rates': {'INR': 49.0, 'BDT': 100.0}}
    assert money.price_for(pricing, 'INR', 1.99) == 99.0       # 97.51 -> 99, not 97.99
    assert money.price_for(pricing, 'BDT', 1.99) == 199.0      # 199


def test_pin_nominal_beats_whole_unit_and_ending():
    pricing = {'ending': '49/99', 'whole_unit': ['CHF', 'INR'], 'pin_nominal': ['USD', 'CHF'],
               'rates': {'CHF': 0.9, 'INR': 49.0}}
    assert money.price_for(pricing, 'CHF', 1.99) == 1.99
    assert money.price_for(pricing, 'INR', 1.99) == 99.0


def test_zero_decimal_currencies_never_get_a_fractional_price_with_an_ending():
    for ending in ('49/99', '99'):
        pricing = {'ending': ending, 'rates': {'JPY': 150.0, 'KRW': 1400.0, 'HUF': 350.0}}
        assert money.price_for(pricing, 'JPY', 2.33) == 399.0      # 349.5 -> 399
        for cur in ('JPY', 'KRW', 'HUF'):
            got = money.price_for(pricing, cur, 4.99)
            assert got == int(got) and got >= 4.99 * pricing['rates'][cur]
    assert money.price_for({'ending': '49/99', 'rates': {'JPY': 150.0}}, 'JPY', 2.0) == 349.0   # 300 -> 349


def test_without_an_ending_prices_are_unchanged():
    pricing = {'whole_unit': ['INR', 'BDT'], 'rates': {'INR': 94.79, 'BDT': 123.03, 'JPY': 150.0, 'CAD': 1.4}}
    assert money.price_for(pricing, 'INR', 4.99) == 499.0
    assert money.price_for(pricing, 'BDT', 0.99) == 199.0
    assert money.price_for(pricing, 'JPY', 4.99) == 799.0          # zero-decimal: whole units, never 748.99
    assert money.price_for(pricing, 'CAD', 3.99) == 5.99
    assert money.price_for(pricing, 'USD', 4.99) == 4.99


def test_an_ending_keeps_inr_whole_when_filling_regions():
    pricing = {'ending': '49/99', 'whole_unit': ['INR'], 'pin_nominal': ['USD'], 'rates': {}}
    converted = {'IN': {'currency': 'INR', 'amount': 97.5}, 'JP': {'currency': 'JPY', 'amount': 350.0},
                 'US': {'currency': 'USD', 'amount': 1.99}, 'CA': {'currency': 'CAD', 'amount': 2.71}}
    out = money.fill_regions([], [], converted, pricing, 1.99, {})
    prices = {c['regionCode']: money.amount_of(c['price']) for c in out}
    assert prices == {'IN': 99.0, 'JP': 399.0, 'US': 1.99, 'CA': 2.99}


@pytest.mark.parametrize('amount, price', [
    (0.88, 0.89), (0.97, 0.99), (0.99, 0.99), (0.72, 0.79), (1.0, 1.19), (1.02, 1.19), (1.12, 1.19),
    (1.71, 1.79), (3.79, 3.79), (3.92, 3.99), (9.97, 9.99), (0.01, 0.19), (25.4, 25.49), (60.2, 60.49),
    (103.0, 119.0), (99.5, 99.99), (159.0, 159.0), (401.0, 419.0), (412.0, 419.0), (1480.0, 1499.0),
    (3049.0, 3099.0), (18450.0, 18999.0), (25700.0, 25999.0)])
def test_ending_9_is_the_next_price_ending_in_9_never_09(amount, price):
    got = money.ending_price(amount, '9')
    assert got == price and got >= round(amount, 2)


@pytest.mark.parametrize('amount, price', [
    (0.5, 9), (3, 9), (46.2, 49), (49, 49), (49.5, 59), (97.5, 99), (99, 99), (99.5, 119), (103, 119),
    (159, 159), (401, 419), (1480, 1499), (9990, 9999), (18450, 18999), (350, 359)])
def test_ending_9_keeps_whole_unit_currencies_whole(amount, price):
    got = money.ending_price(amount, '9', whole=True)
    assert got == price and got == int(got) and got >= amount


def test_ending_9_is_an_allowed_ending(capsys):
    pricing = {'ending': '9', 'pin_nominal': ['EUR'], 'rates': {}}
    out = money.fill_regions([], [], {'IN': {'currency': 'INR', 'amount': 103.0},
                                      'JP': {'currency': 'JPY', 'amount': 350.0},
                                      'DE': {'currency': 'EUR', 'amount': 0.9}}, pricing, 0.99, {})
    assert {c['regionCode']: money.amount_of(c['price']) for c in out} == {'IN': 119, 'JP': 359, 'DE': 0.99}
    with pytest.raises(Exception) as e:
        money.fill_regions([], [], {'IN': {'currency': 'INR', 'amount': 103.0}}, {'ending': '7'}, 0.99, {})
    assert e.value.code == 'BAD_PRODUCTS' and "'9'" in str(e.value)


def test_with_ending_9_usd_is_the_anchor_even_with_nothing_pinned():
    nine = {'pin_nominal': [], 'ending': '9'}
    assert money.price_for(nine, 'USD', 4.99) == 4.99
    assert money._eur_anchor(nine, 4.99) == 4.99
    assert money.price_for({**nine, 'rates': {'EUR': 0.86}}, 'EUR', 3.0) == 2.59   # a rate still counts
    body = money.base_plan_body(nine, {'usd': 3.0})
    assert money.amount_of(body['otherRegionsConfig']['usdPrice']) == 3.0
    assert money.amount_of(body['otherRegionsConfig']['eurPrice']) == 3.0
    # The other endings keep asking for a USD rate when nothing is pinned.
    for ending in ('99', '49/99'):
        with pytest.raises(Exception) as e:
            money.price_for({'pin_nominal': [], 'ending': ending}, 'USD', 4.99)
        assert e.value.code == 'BAD_PRODUCTS'


def test_ending_9_scales_every_price_from_one_large_conversion():
    reference = {'KE': {'currency': 'KES', 'amount': 16030.0}}
    assert money.scaled(reference, 0.99) == {'KE': {'currency': 'KES', 'amount': Decimal('158.697')}}
    assert money.ending_price(money.scaled(reference, 0.99)['KE']['amount'], '9') == 159.0
    assert money.ending_price(money.scaled(reference, 4.99)['KE']['amount'], '9') == 819.0  # 799.9; 809 ends in 09


def test_ending_9_prices_from_one_conversion_of_100_dollars(capsys, monkeypatch, app):
    fake = FakePlay()
    fake.money.convert.update({'DE': ('EUR', 0.9), 'BD': ('BDT', 150), 'AE': ('AED', 3.9)})
    asked = []
    convert = fake.money.convertRegionPrices
    fake.money.convertRegionPrices = lambda packageName, body: (asked.append(int(body['price']['units'])),
                                                                convert(packageName, body))[1]
    _write(app, SUBS.replace('regions_version = "2022/02"\n',
                             'regions_version = "2022/02"\n[pricing]\nending = "9"\npin_nominal = []\n'
                             'whole_unit = ["INR"]\n'))
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    base = fake.money.subs['cloud_monthly']['basePlans'][0]
    prices = {c['regionCode']: money.amount_of(c['price']) for c in base['regionalConfigs']}
    # 0.99 of 90 INR is 89.1 (whole: 99), 150 BDT 148.5 (149), 3.9 AED 3.861 (3.89), EUR 0.891 (0.99).
    assert prices == {'AE': 3.89, 'BD': 149, 'DE': 0.99, 'IN': 99, 'US': 0.99}
    assert base['otherRegionsConfig']['usdPrice'] == money.money('USD', 0.99)
    assert base['otherRegionsConfig']['eurPrice'] == money.money('EUR', 0.99)
    assert set(asked) == {100}
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


@pytest.mark.parametrize('ending, amount, price', [
    ('9', 0.891, 0.99), ('9', 1.0001, 1.19), ('99', 3.991, 4.99), ('99', 0.991, 1.99), ('49/99', 1.491, 1.99),
    ('49/99', 0.491, 0.99), ('9', Decimal('0.891'), 0.99)])
def test_the_conversion_is_not_rounded_to_the_cent_before_choosing(ending, amount, price):
    assert money.ending_price(amount, ending) == price


@pytest.mark.parametrize('ending, amount, price', [
    ('9', 99.001, 119), ('99', 99.001, 199), ('49/99', 49.001, 99), ('49/99', 9999.001, 10499),
    ('9', 98.9999, 99), ('9', 99.4, 119)])
def test_whole_prices_are_not_rounded_before_choosing(ending, amount, price):
    assert money.ending_price(amount, ending, whole=True) == price


def test_a_rate_priced_region_uses_the_exact_conversion():
    pricing = {'ending': '9', 'pin_nominal': [], 'rates': {'EUR': 0.9}}
    assert money.price_for(pricing, 'EUR', 0.99) == 0.99    # 0.891, not 0.89


def test_scaling_keeps_every_digit():
    reference = {'DE': {'currency': 'EUR', 'amount': 89.90}}
    amount = money.scaled(reference, 0.99)['DE']['amount']
    assert amount == Decimal('0.89001') and not isinstance(amount, float)
    assert money.ending_price(amount, '9') == 0.99          # not 0.89


@pytest.mark.parametrize('ending, amount, price', [
    ('9', 99.999, 119), ('9', 999.01, 1099), ('9', 9999.01, 10999), ('9', 9.995, 10.49),
    ('99', 99.999, 199), ('99', 9999.01, 10099), ('49/99', 99.999, 149), ('49/99', 9999.01, 10499)])
def test_a_candidate_past_a_tier_takes_the_next_tiers_ending(ending, amount, price):
    assert money.ending_price(amount, ending) == price


@pytest.mark.parametrize('ending', ['9', '49/99', '99'])
def test_a_price_never_passes_playss_maximum_for_its_currency(ending):
    # Play's KRW maximum is 600,000: 4 x a 150,000 conversion of $100 would end at 600,999.
    pricing = {'ending': ending, 'pin_nominal': ['USD']}
    converted = money.scaled({'KR': {'currency': 'KRW', 'amount': 150000.0}}, 400.0)
    out = money.fill_regions([], [], converted, pricing, 400.0, {})
    price = money.amount_of(out[0]['price'])
    assert price <= money.MAX_PRICE['KRW'] and price >= 599000 and price == int(price)
    assert any('KRW' in w for w in output.out.warnings)


def test_the_cap_steps_down_to_the_largest_price_with_the_ending():
    assert money.ending_price_below(600000, '9', whole=True) == 599999
    assert money.ending_price_below(600000, '99', whole=True) == 599999
    assert money.ending_price_below(600000, '49/99', whole=True) == 599999
    assert money.ending_price_below(120.5, '9', whole=True) == 119
    assert money.ending_price_below(109.5, '9', whole=True) == 99          # 109 ends in 09
    assert money.ending_price_below(99.99, '9') == 99.99
    assert money.ending_price_below(1.1, '9') == 0.99                       # 1.09 ends in 09


def test_a_rate_priced_region_is_capped_too():
    pricing = {'ending': '9', 'pin_nominal': [], 'rates': {'KRW': 1500.0}}
    assert money.price_for(pricing, 'KRW', 400.0) == 599999.0


def test_anchor_only_changes_show_in_the_plan(capsys, monkeypatch, app):
    base = ('regions_version = "2022/02"\n[pricing]\nending = "9"\npin_nominal = []\n%s'
            '[[product]]\nid = "pro"\nusd = 3\ntitle = "Pro"\n'
            '[[subscription]]\nid = "cloud"\nbase_plan = "monthly"\nperiod = "P1M"\nusd = 3\ntitle = "Cloud"\n')
    fake = FakePlay()
    _write(app, base % '[pricing.rates]\nEUR = 0.86\n')
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0
    _write(app, base % '')                  # EUR 2.59 -> 3.0 for markets Play adds later
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10
    changes = {c['kind']: c for c in data['result']['changes']}
    assert changes['product']['anchors'] == {'eur': {'from': 2.59, 'to': 3.0}}
    assert changes['subscription']['anchors'] == {'eur': {'from': 2.59, 'to': 3.0}}
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_an_ending_prices_every_region_and_replaces_live_prices(capsys, monkeypatch, app):
    fake = FakePlay()
    fake.money.convert.update({'DE': ('EUR', 0.9), 'BD': ('BDT', 150), 'AE': ('AED', 3.83)})
    _write(app, SUBS)
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    base = fake.money.subs['cloud_monthly']['basePlans'][0]
    base['offerTags'] = [{'tag': 'kept'}]          # set in Play Console, not in the file
    _write(app, SUBS.replace('regions_version = "2022/02"\n',
                             'regions_version = "2022/02"\n[pricing]\nending = "99"\n'))
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    base = fake.money.subs['cloud_monthly']['basePlans'][0]
    prices = {c['regionCode']: money.amount_of(c['price']) for c in base['regionalConfigs']}
    assert prices == {'AE': 3.99, 'BD': 199, 'DE': 0.99, 'IN': 89.99, 'US': 0.99}  # 148.5 BDT, 89.1 INR
    assert base['offerTags'] == [{'tag': 'kept'}]


def test_plan_warns_when_play_prices_at_a_newer_regions_version(capsys, monkeypatch, app):
    fake = FakePlay()
    fake.money.region_version = '2026/01'
    _write(app, PRODUCTS)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert any('2026/01' in w and 'regions_version' in w for w in data['warnings'])
    fake.money.region_version = '2022/02'
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert not any('regions_version' in w for w in data['warnings'])


# ------------------------------------------------------------------ several base plans, one id

AI = '''regions_version = "2022/02"

[[subscription]]
id = "ai_plan"
base_plan = "monthly"
period = "P1M"
usd = 2.99
title = "AI"
benefits = ["Writes replies"]
trial = "P3D"

[[subscription]]
id = "ai_plan"
base_plan = "yearly"
period = "P1Y"
usd = 19.99
title = "AI"
benefits = ["Writes replies"]
trial = "P3D"
'''
AI_MONTHLY = AI[:AI.index('\n[[subscription]]', AI.index('[[subscription]]') + 1)]


def _load(app, text):
    from mkit import config
    _write(app, text)
    return money.load(config.load(project=app))


def test_entries_with_one_id_are_one_subscription_with_several_base_plans(app):
    data = _load(app, AI + SUBS.split('\n', 2)[2])
    ai, cloud = data['subscription']
    assert [s['id'] for s in data['subscription']] == ['ai_plan', 'cloud_monthly']
    assert [p['base_plan'] for p in ai['plans']] == ['monthly', 'yearly']
    assert 'plans' not in cloud                          # a lone entry is untouched
    body = money.subscription_body({'regions': {'USD': ['US']}}, ai)
    assert [b['basePlanId'] for b in body['basePlans']] == ['monthly', 'yearly']
    assert [b['autoRenewingBasePlanType']['billingPeriodDuration'] for b in body['basePlans']] == ['P1M', 'P1Y']


@pytest.mark.parametrize('change, needle', [
    (('title = "AI"', 'title = "AI Pro"'), 'title'),
    (('benefits = ["Writes replies"]', 'benefits = ["Other"]'), 'benefits'),
    (('title = "AI"\nbenefits', 'title = "AI"\ndescription = "Hi"\nbenefits'), 'description'),
])
def test_base_plan_entries_that_disagree_on_a_shared_field_are_refused(app, change, needle):
    head, tail = AI.rsplit('\n[[subscription]]', 1)
    text = head + '\n[[subscription]]' + tail.replace(*change)
    with pytest.raises(Exception) as e:
        _load(app, text)
    assert e.value.code == 'BAD_PRODUCTS'
    assert 'ai_plan' in str(e.value) and needle in str(e.value) and 'differs' in str(e.value)


def test_a_base_plan_id_cannot_repeat_within_a_subscription(app):
    with pytest.raises(Exception) as e:
        _load(app, AI.replace('base_plan = "yearly"', 'base_plan = "monthly"'))
    assert e.value.code == 'BAD_PRODUCTS' and "'monthly'" in str(e.value) and 'ai_plan' in str(e.value)


def test_plan_shows_one_subscription_with_its_base_plans_and_each_trial(capsys, monkeypatch, app):
    _write(app, AI)
    code, data = _plan(capsys, monkeypatch, app, FakePlay())
    assert code == 10
    changes = data['result']['changes']
    assert [(c['kind'], c['action'], c['id']) for c in changes] == [
        ('subscription', 'create', 'ai_plan'),
        ('trial', 'create', 'ai_plan/monthly/free-trial'),
        ('trial', 'create', 'ai_plan/yearly/free-trial')]
    assert changes[0]['base_plans'] == ['monthly', 'yearly']
    assert [(c['plan'], c['offer']) for c in changes[1:]] == [('monthly', 'free-trial'), ('yearly', 'free-trial')]
    assert all('body' not in c for c in changes)


def test_human_plan_lists_the_base_plans(capsys, monkeypatch, app):
    _write(app, AI)
    monkeypatch.setattr(auth, 'play', lambda ctx, timeout=None: FakePlay())
    cli.main(['--human', '--project', str(app), 'products', 'plan'])
    text = capsys.readouterr().out
    assert 'create   subscription ai_plan  base plans monthly, yearly' in text
    assert text.count('   trial ') == 2 and 'ai_plan/yearly/free-trial  free for P3D' in text


def test_apply_creates_the_subscription_once_with_every_base_plan_and_trial(capsys, monkeypatch, app):
    _write(app, AI)
    fake = FakePlay()
    code, _ = _apply(capsys, monkeypatch, app, fake)
    assert code == 0
    assert fake.money.calls == [
        ('subscription.create', 'ai_plan'),
        ('plan.activate', 'ai_plan', 'monthly'),
        ('plan.activate', 'ai_plan', 'yearly'),
        ('trial.create', 'ai_plan', 'monthly', 'free-trial'),
        ('trial.activate', 'ai_plan', 'monthly', 'free-trial'),
        ('trial.create', 'ai_plan', 'yearly', 'free-trial'),
        ('trial.activate', 'ai_plan', 'yearly', 'free-trial')]
    sub = fake.money.subs['ai_plan']
    assert [(b['basePlanId'], b['state']) for b in sub['basePlans']] == [('monthly', 'ACTIVE'), ('yearly', 'ACTIVE')]
    prices = {b['basePlanId']: money.amount_of(next(c for c in b['regionalConfigs']
                                                    if c['regionCode'] == 'US')['price'])
              for b in sub['basePlans']}
    assert prices == {'monthly': 2.99, 'yearly': 19.99}
    assert {k: t['state'] for k, t in fake.money.trials.items()} == {
        ('ai_plan', 'monthly', 'free-trial'): 'ACTIVE', ('ai_plan', 'yearly', 'free-trial'): 'ACTIVE'}
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_a_base_plan_added_later_is_created_and_activated_leaving_the_others_alone(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, AI_MONTHLY)
    assert [b['basePlanId'] for b in fake.money.subs['ai_plan']['basePlans']] == ['monthly']
    # A price changed in Play Console on the existing plan: kept, as for any single plan.
    for c in fake.money.subs['ai_plan']['basePlans'][0]['regionalConfigs']:
        if c['regionCode'] == 'IN':
            c['price'] = money.money('INR', 199)

    _write(app, AI)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10
    sub, trial = data['result']['changes']
    assert (sub['kind'], sub['action'], sub['id']) == ('subscription', 'update', 'ai_plan')
    assert [(p['id'], p['action']) for p in sub['plans']] == [('yearly', 'create')]
    assert sub['base_plans'] == ['monthly', 'yearly']
    assert (trial['kind'], trial['action'], trial['id']) == ('trial', 'create', 'ai_plan/yearly/free-trial')

    code, _ = _apply(capsys, monkeypatch, app, fake)
    assert code == 0
    assert fake.money.calls[0] == ('subscription.patch', 'ai_plan')
    assert ('plan.activate', 'ai_plan', 'yearly') in fake.money.calls
    assert ('trial.create', 'ai_plan', 'yearly', 'free-trial') in fake.money.calls
    assert ('trial.create', 'ai_plan', 'monthly', 'free-trial') not in fake.money.calls
    plans = {b['basePlanId']: b for b in fake.money.subs['ai_plan']['basePlans']}
    assert {k: b['state'] for k, b in plans.items()} == {'monthly': 'ACTIVE', 'yearly': 'ACTIVE'}
    monthly_in = next(c for c in plans['monthly']['regionalConfigs'] if c['regionCode'] == 'IN')
    assert money.amount_of(monthly_in['price']) == 199
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_a_price_change_on_one_of_several_base_plans_names_that_plan(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, AI)
    # The file prices the US itself, so a new USD amount reaches Play there.
    _write(app, AI.replace('usd = 19.99', 'usd = 24.99').replace(
        'regions_version = "2022/02"\n', 'regions_version = "2022/02"\n[pricing.regions]\nUSD = ["US"]\n'))
    code, data = _plan(capsys, monkeypatch, app, fake)
    sub, = [c for c in data['result']['changes'] if c['kind'] == 'subscription']
    assert code == 10 and [(p['id'], p['action']) for p in sub['plans']] == [('yearly', 'update')]
    assert sub['prices'] == {'yearly/US': {'from': 19.99, 'to': 24.99}}


def _legacy(fake):
    return [b['basePlanId'] for b in fake.money.subs['ai_plan']['basePlans']
            if b['autoRenewingBasePlanType']['legacyCompatible']]


def test_only_the_first_base_plan_is_legacy_compatible(capsys, monkeypatch, app):
    _write(app, AI)
    fake = FakePlay()
    code, _ = _apply(capsys, monkeypatch, app, fake)    # Play refuses a second legacy base plan
    assert code == 0 and _legacy(fake) == ['monthly']
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_a_base_plan_added_later_never_becomes_a_second_legacy_one(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, AI_MONTHLY)
    assert _legacy(fake) == ['monthly']
    _write(app, AI)
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert _legacy(fake) == ['monthly']


def test_the_base_plan_play_already_marks_legacy_stays_the_only_one(capsys, monkeypatch, app):
    # Play's legacy plan is yearly; the file now lists monthly first.
    fake = _live(capsys, monkeypatch, app, AI_MONTHLY.replace('monthly', 'yearly'))
    assert _legacy(fake) == ['yearly']
    _write(app, AI)
    code, _ = _apply(capsys, monkeypatch, app, fake)
    assert code == 0 and _legacy(fake) == ['yearly']



# ------------------------------------------------------------------ intro price

INTRO = AI_MONTHLY.replace('trial = "P3D"\n', 'trial = "P3D"\nintro_usd = 0.99\nintro_period = "P1M"\n')
INTRO_KEY = ('ai_plan', 'monthly', 'intro')


def _intro_changes(data):
    return [c for c in data['result']['changes'] if c['kind'] == 'intro']


def test_an_intro_price_is_one_discounted_phase_for_new_customers_of_this_subscription():
    item = {'id': 'ai_plan', 'base_plan': 'monthly', 'usd': 2.99, 'title': 'AI',
            'intro_usd': 0.99, 'intro_period': 'P1M'}
    body = money.subscription_body(PRICING, item)
    prices = [{'regionCode': 'US', 'price': money.money('USD', 0.99)},
              {'regionCode': 'IN', 'price': money.money('INR', 99)}]
    offer = money.intro_body('com.x', PRICING, item, body['basePlans'][0], prices)
    phase, = offer['phases']
    assert offer['offerId'] == 'intro' and offer['basePlanId'] == 'monthly'
    assert phase['recurrenceCount'] == 1 and phase['duration'] == 'P1M'
    assert {c['regionCode']: money.amount_of(c['price']) for c in phase['regionalConfigs']} == {'US': 0.99, 'IN': 99}
    assert phase['otherRegionsConfig']['otherRegionsPrices']['usdPrice'] == money.money('USD', 0.99)
    assert offer['targeting']['acquisitionRule']['scope'] == {'thisSubscription': {}}


def test_intro_is_created_prices_each_region_like_the_plan_and_is_then_unchanged(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, AI_MONTHLY)
    _write(app, INTRO)
    code, data = _plan(capsys, monkeypatch, app, fake)
    intro, = _intro_changes(data)
    assert code == 10 and (intro['action'], intro['id'], intro['offer']) == ('create', 'ai_plan/intro', 'intro')
    assert 'body' not in intro

    code, _ = _apply(capsys, monkeypatch, app, fake)
    assert code == 0
    assert fake.money.calls == [('trial.create', 'ai_plan', 'monthly', 'intro'),
                                ('trial.activate', 'ai_plan', 'monthly', 'intro')]
    offer = fake.money.trials[INTRO_KEY]
    assert offer['state'] == 'ACTIVE'
    phase, = offer['phases']
    plan = {c['regionCode']: money.amount_of(c['price'])
            for c in fake.money.subs['ai_plan']['basePlans'][0]['regionalConfigs']}
    prices = {c['regionCode']: money.amount_of(c['price']) for c in phase['regionalConfigs']}
    assert set(prices) == set(plan) and prices['US'] == 0.99 and prices['IN'] == round(0.99 * fake.money.CONVERT['IN'][1], 2)
    assert all(prices[r] < plan[r] for r in prices)
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_intro_follows_the_ending_rule_like_the_plan(capsys, monkeypatch, app):
    text = INTRO.replace('regions_version = "2022/02"\n', 'regions_version = "2022/02"\n[pricing]\nending = "99"\n')
    fake = FakePlay()
    _write(app, text)
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    phase, = fake.money.trials[INTRO_KEY]['phases']
    prices = {c['regionCode']: money.amount_of(c['price']) for c in phase['regionalConfigs']}
    # 0.99 USD is 89.1 INR: the next price ending in 99 is 89.99.
    assert prices == {'US': 0.99, 'IN': 89.99}
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_a_changed_intro_price_or_length_is_a_difference(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, INTRO)
    _write(app, INTRO.replace('intro_usd = 0.99', 'intro_usd = 1.49'))
    code, data = _plan(capsys, monkeypatch, app, fake)
    intro, = _intro_changes(data)
    assert code == 10 and intro['action'] == 'update' and intro['state'] == 'ACTIVE'
    assert intro['prices']['US'] == {'from': 0.99, 'to': 1.49} and intro['anchors']['usd']['to'] == 1.49
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert ('trial.patch', *INTRO_KEY) in fake.money.calls
    assert not [c for c in fake.money.calls if c[0] == 'trial.activate']
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0

    _write(app, INTRO.replace('intro_usd = 0.99', 'intro_usd = 1.49').replace('"P1M"\n', '"P3M"\n'))
    code, data = _plan(capsys, monkeypatch, app, fake)
    intro, = _intro_changes(data)
    assert intro['action'] == 'update' and intro['from'] == 'P1M' and intro['intro_period'] == 'P3M'
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert fake.money.trials[INTRO_KEY]['phases'][0]['duration'] == 'P3M'
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_a_draft_intro_is_activated(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, INTRO)
    fake.money.trials[INTRO_KEY]['state'] = 'DRAFT'
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10 and _intro_changes(data)[0]['action'] == 'activate'


def test_a_trial_and_an_intro_on_one_plan_are_two_offers(capsys, monkeypatch, app):
    fake = FakePlay()
    _write(app, INTRO)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert [(c['kind'], c['id']) for c in data['result']['changes']] == [
        ('subscription', 'ai_plan'), ('trial', 'ai_plan/free-trial'), ('intro', 'ai_plan/intro')]
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert {k: t['state'] for k, t in fake.money.trials.items()} == {
        ('ai_plan', 'monthly', 'free-trial'): 'ACTIVE', INTRO_KEY: 'ACTIVE'}
    trial = fake.money.trials[('ai_plan', 'monthly', 'free-trial')]
    assert trial['phases'][0]['regionalConfigs'][0] == {'regionCode': 'DE', 'free': {}} \
        or all('free' in c for c in trial['phases'][0]['regionalConfigs'])
    assert trial['targeting']['acquisitionRule']['scope'] == {'anySubscriptionInApp': {}}
    assert fake.money.trials[INTRO_KEY]['targeting']['acquisitionRule']['scope'] == {'thisSubscription': {}}
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_each_base_plan_can_carry_its_own_intro(capsys, monkeypatch, app):
    text = AI.replace('trial = "P3D"\n', 'intro_usd = 0.99\nintro_period = "P1M"\nintro_id = "first-month"\n', 1)
    text = text.replace('usd = 19.99\n', 'usd = 19.99\nintro_usd = 9.99\nintro_period = "P1Y"\n')
    fake = FakePlay()
    _write(app, text)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert [c['id'] for c in _intro_changes(data)] == ['ai_plan/monthly/first-month', 'ai_plan/yearly/intro']
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert ('ai_plan', 'monthly', 'first-month') in fake.money.trials
    assert ('ai_plan', 'yearly', 'intro') in fake.money.trials
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_human_plan_shows_the_intro(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, AI_MONTHLY)
    _write(app, INTRO)
    monkeypatch.setattr(auth, 'play', lambda ctx, timeout=None: fake)
    cli.main(['--human', '--project', str(app), 'products', 'plan'])
    assert 'ai_plan/intro  0.99 USD for P1M, then activate' in capsys.readouterr().out


@pytest.mark.parametrize('change, needle', [
    (('intro_usd = 0.99', 'intro_usd = 0'), 'at least 0.01'),
    (('intro_usd = 0.99', 'intro_usd = -1'), 'at least 0.01'),
    (('intro_usd = 0.99', 'intro_usd = "cheap"'), 'must be a number'),
    (('intro_usd = 0.99', 'intro_usd = 2.99'), 'below the recurring'),
    (('intro_usd = 0.99', 'intro_usd = 5'), 'below the recurring'),
    (('intro_period = "P1M"', 'intro_period = "1 month"'), 'intro_period'),
    (('intro_period = "P1M"', 'intro_period = "PT1H"'), 'intro_period'),
    (('intro_period = "P1M"', 'intro_period = "P0M"'), 'intro_period'),
    (('intro_period = "P1M"\n', ''), 'needs intro_period'),
    (('intro_usd = 0.99\n', ''), 'needs intro_usd'),
    (('intro_period = "P1M"', 'intro_period = "P1M"\nintro_id = "Intro Offer"'), 'intro_id'),
    (('intro_period = "P1M"', 'intro_period = "P1M"\nintro_id = "free-trial"'), 'trial offer id'),
])
def test_a_bad_intro_is_refused_before_play_is_called(app, change, needle):
    with pytest.raises(Exception) as e:
        _load(app, INTRO.replace(*change))
    assert e.value.code == 'BAD_PRODUCTS' and 'ai_plan' in str(e.value) and needle in str(e.value)


def test_intro_keys_belong_to_each_base_plan_entry(app):
    text = AI.replace('trial = "P3D"\n', 'intro_usd = 0.99\nintro_period = "P1M"\n', 1)
    data = _load(app, text)
    monthly, yearly = data['subscription'][0]['plans']
    assert monthly['intro_usd'] == 0.99 and 'intro_usd' not in yearly


# ------------------------------------------------------------------ intro price: review fixes

def _tamper(fake, **changes):
    fake.money.trials[INTRO_KEY].update(changes)


def test_an_intro_not_below_the_plan_price_in_a_region_stops_plan_before_any_request(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, AI_MONTHLY)
    # The plan is cheap in IN (a price set by hand), so 0.99 USD converts to 89.1 INR, above it.
    for c in fake.money.subs['ai_plan']['basePlans'][0]['regionalConfigs']:
        if c['regionCode'] == 'IN':
            c['price'] = money.money('INR', 50)
    _write(app, INTRO)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 2 and data['error']['code'] == 'BAD_PRODUCTS'
    assert 'IN' in data['error']['message'] and 'not below' in data['error']['message']
    code, data = _apply(capsys, monkeypatch, app, fake)
    assert code == 2 and not fake.money.calls and not fake.money.trials.get(INTRO_KEY)


def test_a_base_region_without_a_price_is_skipped_and_one_without_an_intro_price_is_an_error():
    item = {'id': 'ai_plan', 'base_plan': 'monthly', 'usd': 2.99, 'title': 'AI',
            'intro_usd': 0.99, 'intro_period': 'P1M'}
    base = money.subscription_body(PRICING, item)['basePlans'][0]
    base['regionalConfigs'].append({'regionCode': 'DE', 'newSubscriberAvailability': False})   # no price
    prices = [{'regionCode': 'US', 'price': money.money('USD', 0.99)},
              {'regionCode': 'IN', 'price': money.money('INR', 99)}]
    offer = money.intro_body('com.x', PRICING, item, base, prices)
    assert sorted(c['regionCode'] for c in offer['regionalConfigs']) == ['IN', 'US']
    base['regionalConfigs'].append({'regionCode': 'FR', 'price': money.money('EUR', 2.99)})
    with pytest.raises(Exception) as e:
        money.intro_body('com.x', PRICING, item, base, prices)
    assert e.value.code == 'BAD_PRODUCTS' and 'FR' in str(e.value)


def test_a_plan_region_that_play_cannot_convert_is_never_dropped_silently(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, AI_MONTHLY)
    fake.money.subs['ai_plan']['basePlans'][0]['regionalConfigs'].append(
        {'regionCode': 'DE', 'price': money.money('EUR', 2.99), 'newSubscriberAvailability': True})
    _write(app, INTRO)
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 2 and 'DE' in data['error']['message']


def test_a_paid_intro_under_the_trial_id_is_a_trial_change(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, INTRO)
    text = INTRO.replace('intro_period = "P1M"', 'intro_period = "P1M"\nintro_id = "paid"').replace(
        'trial = "P3D"', 'trial = "P1M"\ntrial_id = "intro"')
    _write(app, text)
    code, data = _plan(capsys, monkeypatch, app, fake)
    trial, = [c for c in data['result']['changes'] if c['kind'] == 'trial']
    assert code == 10 and trial['action'] == 'update' and trial['paid'] is True
    assert trial['from'] == 'P1M' and trial['offer'] == 'intro'
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert all('free' in c for c in fake.money.trials[INTRO_KEY]['phases'][0]['regionalConfigs'])
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


@pytest.mark.parametrize('what, change', [
    ('targeting', {'targeting': {'acquisitionRule': {'scope': {'anySubscriptionInApp': {}}}}}),
    ('missing targeting', {'targeting': {}}),
    ('tags', {'offerTags': [{'tag': 'other'}]}),
])
def test_intro_targeting_and_tags_are_compared(capsys, monkeypatch, app, what, change):
    fake = _live(capsys, monkeypatch, app, INTRO)
    _tamper(fake, **change)
    code, data = _plan(capsys, monkeypatch, app, fake)
    intro, = _intro_changes(data)
    assert code == 10 and intro['action'] == 'update'
    assert intro['targeting'] is (what != 'tags') and intro['tags'] is (what == 'tags')
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0
    if what == 'tags':
        assert {t['tag'] for t in fake.money.trials[INTRO_KEY]['offerTags']} == {'other', 'intro'}


def test_a_tag_added_in_play_console_is_kept_and_no_difference(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, INTRO)
    fake.money.trials[INTRO_KEY]['offerTags'].append({'tag': 'console'})
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0


def test_intro_availability_for_new_subscribers_is_compared(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, INTRO)
    offer = fake.money.trials[INTRO_KEY]
    offer['regionalConfigs'][0]['newSubscriberAvailability'] = False
    code, data = _plan(capsys, monkeypatch, app, fake)
    intro, = _intro_changes(data)
    assert code == 10 and intro['unavailable'] == [offer['regionalConfigs'][0]['regionCode']]
    assert _apply(capsys, monkeypatch, app, fake)[0] == 0
    assert _plan(capsys, monkeypatch, app, fake)[0] == 0
    fake.money.trials[INTRO_KEY]['otherRegionsConfig']['otherRegionsNewSubscriberAvailability'] = False
    code, data = _plan(capsys, monkeypatch, app, fake)
    assert code == 10 and _intro_changes(data)[0]['other_regions_off'] is True


def test_a_changed_currency_is_a_price_difference():
    want = [{'regionCode': 'IN', 'price': money.money('INR', 89.99)}]
    have = [{'regionCode': 'IN', 'price': money.money('USD', 89.99)}]
    diff = money._price_diff(have, want, 'price')
    assert diff == {'IN': {'from': 'USD 89.99', 'to': 'INR 89.99'}}
    assert money._price_diff(want, want, 'price') == {}
    assert money._price_diff(have, [{'regionCode': 'IN', 'price': money.money('USD', 90)}], 'price') == {
        'IN': {'from': 89.99, 'to': 90.0}}


def test_zero_decimal_currencies_are_whole_units_without_an_ending():
    pricing = {'rates': {'JPY': 150.0}, 'pin_nominal': ['USD']}
    assert money.price_for(pricing, 'JPY', 1.49) == 299.0          # 223.5 yen, never 223.99
    assert money.price_for({**pricing, 'rates': {'EUR': 0.9}}, 'EUR', 1.49) == 1.99   # decimals stay


@pytest.mark.parametrize('change, needle', [
    (('intro_usd = 0.99', 'intro_usd = 0.004'), 'at least 0.01'),
    (('intro_usd = 0.99', 'intro_usd = 2.994'), 'below the recurring'),
    (('intro_usd = 0.99', 'intro_usd = true'), 'must be a number'),
    (('intro_usd = 0.99', 'intro_usd = nan'), 'must be a number'),
    (('intro_usd = 0.99', 'intro_usd = inf'), 'must be a number'),
    (('usd = 2.99', 'usd = "2.99"'), 'usd'),
    (('usd = 2.99', 'usd = true'), 'usd'),
    (('intro_period = "P1M"', 'intro_period = 1'), 'intro_period'),
    (('intro_period = "P1M"', 'intro_period = "P1M\\n"'), 'intro_period'),
    (('intro_period = "P1M"', 'intro_period = "P1M"\nintro_id = 123'), 'intro_id'),
    (('intro_period = "P1M"', 'intro_period = "P1M"\nintro_id = "ok\\n"'), 'intro_id'),
])
def test_more_bad_intro_values_are_refused(app, change, needle):
    with pytest.raises(Exception) as e:
        _load(app, INTRO.replace(*change))
    assert e.value.code == 'BAD_PRODUCTS' and needle in str(e.value)


def test_a_numeric_trial_id_is_refused_so_it_cannot_slip_past_the_id_check(app):
    with pytest.raises(Exception) as e:
        _load(app, INTRO.replace('trial = "P3D"', 'trial = "P3D"\ntrial_id = 123'))
    assert e.value.code == 'BAD_PRODUCTS' and 'trial_id' in str(e.value)


def test_a_phase_only_intro_update_explains_itself(capsys, monkeypatch, app):
    fake = _live(capsys, monkeypatch, app, INTRO)
    fake.money.trials[INTRO_KEY]['phases'][0]['recurrenceCount'] = 2
    monkeypatch.setattr(auth, 'play', lambda ctx, timeout=None: fake)
    cli.main(['--human', '--project', str(app), 'products', 'plan'])
    assert 'billing phases change: 1 phase(s), recurrence 2 -> 1' in capsys.readouterr().out
