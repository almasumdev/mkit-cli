import re

import pytest

from mkit import catalog, uikit
from mkit.errors import UsageError


def kotlin_dependencies(sources):
    """Index top-level declarations, including extension receivers and internal symbols."""
    declarations = re.compile(
        r'^(?:(?:internal|public|data|sealed|enum|annotation|const|inline|suspend|open|abstract)\s+)*'
        r'(?:fun|val|var|object|class|interface|typealias)\s+(?:<[^>]+>\s+)?(?:\w+\.)*(\w+)', re.M)
    symbols, uses = {}, {}
    for key, files in sources.items():
        uses[key] = set()
        for name in files:
            text = (uikit.kit_path('compose') / name).read_text(encoding='utf8')
            code = re.sub(r'//[^\n]*|/\*.*?\*/|"""[\s\S]*?"""|"(?:\\.|[^"\\])*"', ' ', text, flags=re.S)
            # Enum entries and nested trailing types shadow the Pill and ProTag composables.
            code = re.sub(r'\b(?:RowKind|RowTrailing)\.(?:Pill|ProTag)\b', '', code)
            code = re.sub(r'(?m)^\s+(?:class (?:Pill|ProTag)\b|Pill\(true\),)', '', code)
            symbols.update(dict.fromkeys(declarations.findall(code), key))
            uses[key].update(re.findall(r'\b\w+\b', code))
    return {key: {symbols[token] for token in tokens if token in symbols} - {key}
            for key, tokens in uses.items()}


def test_declared_dependencies_match_kotlin():
    sources = {key: spec['files'] for key, spec in catalog.MODULES.items()}
    files = [name for paths in sources.values() for name in paths]
    assert sorted(files) == sorted(uikit.kit_files('compose'))
    assert set(sources['ui.kit.pro']) == {'ProContainer.kt', 'ProParts.kt'}
    assert kotlin_dependencies(sources) == {key: set(spec['deps']) for key, spec in catalog.MODULES.items()}
    for key in sources.keys() - {'ui.kit.previews'}:
        assert 'ui.kit.previews' not in catalog.kit_closure([key])


def test_invalid_dependencies(monkeypatch):
    with pytest.raises(UsageError, match='excluded.*ui.kit.rows -> ui.kit.buttons'):
        catalog.kit_closure(['ui.kit.rows'], {'ui.kit.buttons'})
    monkeypatch.setitem(catalog.MODULES['ui.kit.touch'], 'deps', ['ui.kit.row-layout'])
    with pytest.raises(UsageError, match='cycle'):
        catalog.kit_closure(['ui.kit.rows'])
    with pytest.raises(UsageError, match='unknown'):
        catalog.kit_closure(['ui.kit.unknown'])
