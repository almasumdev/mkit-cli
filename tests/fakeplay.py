"""A stand-in for the Android Publisher client: enough of edits/tracks/bundles
to exercise promote, rollout, status and upload, and of monetization
(one-time products, their purchase options and offers, subscriptions) to
exercise products plan/apply, without the network."""
import copy
import json


def http_error(status, message):
    """The HttpError googleapiclient raises, with Play's JSON error body."""
    import httplib2
    from googleapiclient.errors import HttpError
    body = json.dumps({'error': {'code': status, 'message': message}}).encode()
    return HttpError(httplib2.Response({'status': status}), body)


class _Req:
    def __init__(self, fn):
        self.fn = fn

    def execute(self):
        return self.fn()


class _UploadReq:
    def __init__(self, fn):
        self.fn = fn

    def next_chunk(self, num_retries=0):
        return None, self.fn()


class FakePlay:
    def __init__(self, tracks=None, next_code=100, products=None, offers=None,
                 refuse_active_offer_edits=False, manual_review=False, in_review=False,
                 refuse_hold=False, bundle_codes=None, generated=None, apks=None, countries=None,
                 no_countries_commit=False):
        self.tracks_state = copy.deepcopy(tracks or {'internal': [], 'alpha': [], 'beta': [],
                                                      'production': []})
        self.money = FakeMonetization(products, offers, refuse_active_offer_edits)
        self.staged = None
        self.committed = []
        self.deleted = 0
        self.next_code = next_code
        self.commit_kwargs = None
        # Set to model an app with a rejected update or policy issue: Play
        # refuses to send an edit for review unless told not to.
        self.manual_review = manual_review
        # Changes (a declaration, say) already in review: a commit that asks
        # for ERROR_IF_IN_REVIEW is refused; one that sends no behaviour cancels them.
        self.in_review = in_review
        self.cancelled_reviews = 0
        # Play refusing changesNotSentForReview on this app, as it does for an app
        # that has nothing it would hold back.
        self.refuse_hold = refuse_hold
        self.commit_calls = 0
        # Bundles already uploaded, as versionCodes.
        self.bundle_codes = list(bundle_codes or [])
        # generatedapks: versionCode -> the `generatedApks` list Play answers with, and
        # downloadId -> the bytes of that APK. `downloads` records every download.
        self.generated = copy.deepcopy(generated or {})
        self.apks = dict(apks or {})
        self.downloads = []
        # edits.countryavailability.get: what the production track targets. The default is some countries.
        self.countries = copy.deepcopy(countries if countries is not None
                                       else {'countries': [{'countryCode': 'US'}], 'restOfWorld': True})
        self.countries_reads = 0
        # Play's 403 at commit for a production release while the track targets no countries.
        self.no_countries_commit = no_countries_commit

    # client shape: svc.edits().tracks().get(...).execute()
    def edits(self):
        return self

    # client shape: svc.monetization().onetimeproducts().purchaseOptions().offers()...
    def monetization(self):
        return self.money

    def insert(self, packageName, body):
        def go():
            self.staged = copy.deepcopy(self.tracks_state)
            return {'id': 'edit1'}
        return _Req(go)

    def delete(self, packageName, editId):
        def go():
            self.deleted += 1
            self.staged = None
            return {}
        return _Req(go)

    def _refuse_auto_review(self, kwargs):
        if self.manual_review and not kwargs.get('changesNotSentForReview'):
            raise http_error(400, 'Changes cannot be sent for review automatically. Please set '
                                  'the query parameter changesNotSentForReview to true.')

    def validate(self, packageName, editId):
        # The real client has no changesNotSentForReview on validate.
        def go():
            self._refuse_auto_review({})
            return {}
        return _Req(go)

    def countryavailability(self):
        outer = self

        class C:
            def get(self, packageName, editId, track):
                def go():
                    outer.countries_reads += 1
                    return copy.deepcopy(outer.countries)
                return _Req(go)
        return C()

    def commit(self, packageName, editId, **kwargs):
        def go():
            self.commit_calls += 1
            if self.no_countries_commit and self.staged.get('production') != self.tracks_state.get('production'):
                raise http_error(403, 'Release in track targeting no countries')
            if self.refuse_hold and kwargs.get('changesNotSentForReview'):
                raise http_error(400, 'Changes are sent for review automatically. The query '
                                      'parameter changesNotSentForReview must not be set.')
            self._refuse_auto_review(kwargs)
            if self.in_review:
                if kwargs.get('changesInReviewBehavior') == 'ERROR_IF_IN_REVIEW':
                    raise http_error(400, 'There are changes in review that this edit would cancel.')
                self.cancelled_reviews += 1
            self.commit_kwargs = kwargs
            self.tracks_state = copy.deepcopy(self.staged)
            self.committed.append(copy.deepcopy(self.staged))
            return {}
        return _Req(go)

    def tracks(self):
        return self

    def list(self, packageName, editId):
        return _Req(lambda: {'tracks': [{'track': t, 'releases': r} for t, r in self.staged.items()]})

    def get(self, packageName, editId, track):
        return _Req(lambda: {'track': track, 'releases': copy.deepcopy(self.staged[track])})

    def update(self, packageName, editId, track, body):
        def go():
            self.staged[track] = copy.deepcopy(body['releases'])
            return body
        return _Req(go)

    def bundles(self):
        outer = self

        class B:
            def upload(self, packageName, editId, media_body):
                def go():
                    outer.next_code += 1
                    outer.bundle_codes.append(outer.next_code)
                    return {'versionCode': outer.next_code}
                return _UploadReq(go)

            def list(self, packageName, editId):
                return _Req(lambda: {'bundles': [{'versionCode': c, 'sha256': 'x'}
                                                 for c in outer.bundle_codes]})
        return B()

    def generatedapks(self):
        outer = self

        class G:
            def list(self, packageName, versionCode):
                def go():
                    if versionCode not in outer.generated:
                        return {}
                    return {'generatedApks': copy.deepcopy(outer.generated[versionCode])}
                return _Req(go)

            def download_media(self, packageName, versionCode, downloadId):
                def go():
                    if downloadId not in outer.apks:
                        raise http_error(404, f'Download {downloadId} not found.')
                    outer.downloads.append(downloadId)
                    return outer.apks[downloadId]
                return _Req(go)
        return G()

    def deobfuscationfiles(self):
        class D:
            def upload(self, **kw):
                return _UploadReq(lambda: {})
        return D()


class FakeMonetization:
    """monetization.* as Play behaves: purchase options and offers are stored
    as DRAFT whatever the body says, and only batchUpdateStates activates
    them. `calls` records every write, in order."""

    def __init__(self, products=None, offers=None, refuse_active_offer_edits=False):
        self.products = copy.deepcopy(products or {})   # productId -> OneTimeProduct
        self.offers = copy.deepcopy(offers or {})       # (productId, optionId, offerId) -> offer
        self.subs = {}
        self.trials = {}                                # (productId, basePlanId, offerId) -> offer
        # Set to model Play refusing to edit an offer once it is live.
        self.refuse_active_offer_edits = refuse_active_offer_edits
        # Regions Play says are not billable at the request's regions version.
        self.unbillable = set()
        self.convert = dict(self.CONVERT)
        self.calls = []

    def onetimeproducts(self):
        return _Products(self)

    def subscriptions(self):
        return _Subscriptions(self)

    # Play's own conversion of a USD price: (currency, rate) per region it sells in.
    CONVERT = {'US': ('USD', 1), 'IN': ('INR', 90)}
    # The regions version Play's converter answers at.
    region_version = '2022/02'

    def convertRegionPrices(self, packageName, body):
        usd = int(body['price']['units']) + body['price'].get('nanos', 0) / 1e9

        def go():
            out = {}
            for region, (currency, rate) in self.convert.items():
                amount = round(usd * rate, 2)
                units = int(amount)
                out[region] = {'regionCode': region, 'price': {
                    'currencyCode': currency, 'units': str(units), 'nanos': int(round((amount - units) * 1e9))}}
            return {'convertedRegionPrices': out, 'regionVersion': {'version': self.region_version}}
        return _Req(go)


class _Subscriptions:
    def __init__(self, m):
        self.m = m

    def list(self, packageName, pageToken=None):
        return _Req(lambda: {'subscriptions': list(copy.deepcopy(self.m.subs).values())})

    def _store(self, productId, body, old):
        legacy = [b['basePlanId'] for b in body.get('basePlans', [])
                  if (b.get('autoRenewingBasePlanType') or {}).get('legacyCompatible')]
        if len(legacy) > 1:
            raise http_error(400, 'There should be at most one legacy compatible base plan.')
        # Base plans are DRAFT until activated, as on Play.
        states = {b['basePlanId']: b.get('state', 'DRAFT') for b in (old or {}).get('basePlans', [])}
        new = copy.deepcopy(body)
        for b in new.get('basePlans', []):
            b['state'] = states.get(b['basePlanId'], 'DRAFT')
        self.m.subs[productId] = new
        return copy.deepcopy(new)

    def create(self, packageName, productId, body, regionsVersion_version=None):
        def go():
            self.m.calls.append(('subscription.create', productId))
            return self._store(productId, body, None)
        return _Req(go)

    def patch(self, packageName, productId, body, updateMask='', regionsVersion_version=None):
        def go():
            self.m.calls.append(('subscription.patch', productId))
            return self._store(productId, body, self.m.subs[productId])
        return _Req(go)

    def basePlans(self):
        m = self.m

        class BasePlans:
            def activate(self, packageName, productId, basePlanId, body):
                def go():
                    m.calls.append(('plan.activate', productId, basePlanId))
                    for b in m.subs[productId]['basePlans']:
                        if b['basePlanId'] == basePlanId:
                            b['state'] = 'ACTIVE'
                    return {}
                return _Req(go)

            def deactivate(self, packageName, productId, basePlanId, body):
                def go():
                    m.calls.append(('plan.deactivate', productId, basePlanId))
                    for b in m.subs[productId]['basePlans']:
                        if b['basePlanId'] == basePlanId:
                            b['state'] = 'INACTIVE'
                    return {}
                return _Req(go)

            def offers(self):
                return _TrialOffers(m)
        return BasePlans()


class _TrialOffers:
    """Subscription offers (free trials), kept per (product, base plan, offer):
    DRAFT until activated, and only on a base plan that exists."""

    def __init__(self, m):
        self.m = m

    def _plan(self, productId, basePlanId):
        sub = self.m.subs.get(productId)
        if sub is None or not any(b['basePlanId'] == basePlanId for b in sub.get('basePlans', [])):
            raise http_error(404, f'Base plan {productId}/{basePlanId} not found.')

    def get(self, packageName, productId, basePlanId, offerId):
        def go():
            self._plan(productId, basePlanId)
            key = (productId, basePlanId, offerId)
            if key not in self.m.trials:
                raise http_error(404, f'Offer {"/".join(key)} not found.')
            return copy.deepcopy(self.m.trials[key])
        return _Req(go)

    def create(self, packageName, productId, basePlanId, offerId, body, regionsVersion_version=None):
        def go():
            self._plan(productId, basePlanId)
            self.m.calls.append(('trial.create', productId, basePlanId, offerId))
            new = copy.deepcopy(body)
            new['state'] = 'DRAFT'
            self.m.trials[(productId, basePlanId, offerId)] = new
            return copy.deepcopy(new)
        return _Req(go)

    def patch(self, packageName, productId, basePlanId, offerId, body, updateMask='',
              regionsVersion_version=None):
        def go():
            key = (productId, basePlanId, offerId)
            self._plan(productId, basePlanId)
            self.m.calls.append(('trial.patch', *key))
            state = self.m.trials[key].get('state', 'DRAFT')
            new = copy.deepcopy(body)
            new['state'] = state
            self.m.trials[key] = new
            return copy.deepcopy(new)
        return _Req(go)

    def activate(self, packageName, productId, basePlanId, offerId, body):
        def go():
            key = (productId, basePlanId, offerId)
            self.m.calls.append(('trial.activate', *key))
            self.m.trials[key]['state'] = 'ACTIVE'
            return {}
        return _Req(go)


class _Products:
    def __init__(self, m):
        self.m = m

    def get(self, packageName, productId):
        def go():
            if productId not in self.m.products:
                raise http_error(404, f'Product {productId} not found.')
            return copy.deepcopy(self.m.products[productId])
        return _Req(go)

    def list(self, packageName, pageToken=None):
        return _Req(lambda: {'oneTimeProducts': list(copy.deepcopy(self.m.products).values())})

    def patch(self, packageName, productId, body, allowMissing=False, updateMask='',
              regionsVersion_version=None):
        def go():
            self.m.calls.append(('product.patch', productId))
            old = self.m.products.get(productId)
            if old is None and not allowMissing:
                raise http_error(404, f'Product {productId} not found.')
            states = {o['purchaseOptionId']: o.get('state', 'DRAFT')
                      for o in (old or {}).get('purchaseOptions', [])}
            new = copy.deepcopy(body)
            for o in new.get('purchaseOptions', []):
                o['state'] = states.get(o['purchaseOptionId'], 'DRAFT')
            self.m.products[productId] = new
            return copy.deepcopy(new)
        return _Req(go)

    def purchaseOptions(self):
        return _PurchaseOptions(self.m)


class _PurchaseOptions:
    def __init__(self, m):
        self.m = m

    def batchUpdateStates(self, packageName, productId, body):
        def go():
            for r in body['requests']:
                a = r['activatePurchaseOptionRequest']
                self.m.calls.append(('option.activate', productId, a['purchaseOptionId']))
                for o in self.m.products[productId]['purchaseOptions']:
                    if o['purchaseOptionId'] == a['purchaseOptionId']:
                        o['state'] = 'ACTIVE'
            return {}
        return _Req(go)

    def offers(self):
        return _Offers(self.m)


def _merge_mask(old, new, mask):
    out = copy.deepcopy(old)
    for field in [f.strip() for f in mask.split(',') if f.strip()]:
        if field in new:
            out[field] = copy.deepcopy(new[field])
        else:
            out.pop(field, None)
    return out


class _Offers:
    def __init__(self, m):
        self.m = m

    def _option(self, productId, purchaseOptionId):
        product = self.m.products.get(productId)
        if product is None or not any(o['purchaseOptionId'] == purchaseOptionId
                                      for o in product.get('purchaseOptions', [])):
            raise http_error(404, f'Purchase option {productId}/{purchaseOptionId} not found.')

    def list(self, packageName, productId, purchaseOptionId, pageSize=None, pageToken=None):
        def go():
            self._option(productId, purchaseOptionId)
            return {'oneTimeProductOffers': [copy.deepcopy(o) for (p, po, _), o in sorted(self.m.offers.items())
                                             if p == productId and po == purchaseOptionId]}
        return _Req(go)

    def batchGet(self, packageName, productId, purchaseOptionId, body):
        def go():
            out = []
            for r in body['requests']:
                key = (r['productId'], r['purchaseOptionId'], r['offerId'])
                if key not in self.m.offers:
                    raise http_error(404, f'Offer {"/".join(key)} not found.')
                out.append(copy.deepcopy(self.m.offers[key]))
            return {'oneTimeProductOffers': out}
        return _Req(go)

    def batchUpdate(self, packageName, productId, purchaseOptionId, body):
        def go():
            out = []
            for r in body['requests']:
                offer = r['oneTimeProductOffer']
                assert r.get('regionsVersion', {}).get('version'), 'regionsVersion is required'
                assert offer['packageName'] == packageName
                for rc in offer.get('regionalPricingAndAvailabilityConfigs', []):
                    if rc['regionCode'] in self.m.unbillable:
                        raise http_error(400, f"Region code {rc['regionCode']} is not billable at "
                                              f"the specified regions version "
                                              f"{r['regionsVersion']['version']}.")
                self._option(offer['productId'], offer['purchaseOptionId'])
                self._check_amounts_off(offer)
                key = (offer['productId'], offer['purchaseOptionId'], offer['offerId'])
                old = self.m.offers.get(key)
                if old is None:
                    if not r.get('allowMissing'):
                        raise http_error(404, f'Offer {"/".join(key)} not found.')
                    new = copy.deepcopy(offer)
                    new['state'] = 'DRAFT'
                else:
                    if self.m.refuse_active_offer_edits and old.get('state') == 'ACTIVE':
                        raise http_error(400, 'An active offer cannot be modified.')
                    new = _merge_mask(old, offer, r['updateMask'])
                new['regionsVersion'] = copy.deepcopy(r['regionsVersion'])
                self.m.calls.append(('offer.update' if old else 'offer.create', *key))
                self.m.offers[key] = new
                out.append(copy.deepcopy(new))
            return {'oneTimeProductOffers': out}
        return _Req(go)

    def _check_amounts_off(self, offer):
        """An absoluteDiscount is under the option's price in that region, in its currency."""
        option = next(o for o in self.m.products[offer['productId']]['purchaseOptions']
                      if o['purchaseOptionId'] == offer['purchaseOptionId'])
        prices = {c['regionCode']: c.get('price') for c in option.get('regionalPricingAndAvailabilityConfigs', [])}

        def value(m):
            return int(m.get('units', 0)) * 10 ** 9 + m.get('nanos', 0)
        for rc in offer.get('regionalPricingAndAvailabilityConfigs', []):
            off, price = rc.get('absoluteDiscount'), prices.get(rc['regionCode'])
            if off is None:
                continue
            if (price is None or price['currencyCode'] != off['currencyCode']
                    or not 0 < value(off) < value(price)):
                raise http_error(400, f"Invalid absolute discount in {rc['regionCode']}.")

    def batchUpdateStates(self, packageName, productId, purchaseOptionId, body):
        def go():
            out = []
            for r in body['requests']:
                (kind, a), = r.items()
                key = (a['productId'], a['purchaseOptionId'], a['offerId'])
                if key not in self.m.offers:
                    raise http_error(404, f'Offer {"/".join(key)} not found.')
                state = {'activateOneTimeProductOfferRequest': 'ACTIVE',
                         'deactivateOneTimeProductOfferRequest': 'INACTIVE',
                         'cancelOneTimeProductOfferRequest': 'CANCELLED'}[kind]
                self.m.calls.append((f'offer.{state.lower()}', *key))
                self.m.offers[key]['state'] = state
                out.append(copy.deepcopy(self.m.offers[key]))
            return {'oneTimeProductOffers': out}
        return _Req(go)
