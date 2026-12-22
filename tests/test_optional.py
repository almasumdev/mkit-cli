import pytest

import mkit
from mkit import optional


def test_an_absent_module_is_none():
    assert optional.load('no_such_module') is None and optional.load('commands.no_such_module') is None


def test_an_import_error_inside_a_present_module_is_raised(tmp_path, monkeypatch):
    (tmp_path / 'broken_extra.py').write_text('import mkit_no_such_dependency\n', encoding='utf-8')
    monkeypatch.setattr(mkit, '__path__', [*mkit.__path__, str(tmp_path)])
    with pytest.raises(ModuleNotFoundError, match='mkit_no_such_dependency'):
        optional.load('broken_extra')
