"""Baseline captured before selection. Compare raw guide bytes after LF normalization."""
import hashlib
from pathlib import Path

import pytest

from mkit import config, guides, platforms


@pytest.mark.parametrize('folder,kind,stores,tables', [
    ('android', 'android', ['android'], {'play', 'store', 'ui', 'firebase'}),
    ('flutter', 'flutter', ['android'], {'play'}),
    ('dual', 'flutter', ['android', 'ios'], {'play', 'appstore'}),
    ('ios', 'flutter', ['ios'], {'appstore'}),
    ('wear', 'android-wear', ['android'], {'play'}),
    ('bare', 'android', [], set()),
])
def test_existing_projects(folder, kind, stores, tables, monkeypatch):
    p = config.load(project=Path(__file__).parent / 'fixtures' / 'features' / folder)
    assert p.kind == kind
    assert {key for key in config.FEATURES if p.has(key)} == tables
    assert platforms.configured(p) == stores
    if stores:
        assert platforms.chosen(p) == stores
    monkeypatch.setattr(guides, 'house_file', lambda *_: None)
    for guide, expected in {
        'ui': 'e4df998fa4ee2398af8ee7a6a782560de744af62f49cf855b5d5c3ad8d50436b',
        'review': '588079326716e11b28629e0924d5d817b6475d0af9bd550892a112bafcf436af',
        'update': '8402c644f5ede27bf9df623d4b6367517babc28dcfc448cf57b68f634af44390',
    }.items():
        raw, _ = guides.render(guide, p, raw=True)
        assert hashlib.sha256(raw.encode()).hexdigest() == expected
