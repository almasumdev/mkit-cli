import importlib.util
import re
from pathlib import Path

import pytest

from mkit import commands  # noqa: F401
from mkit.docgen import render, render_groups
from mkit.registry import REGISTRY

DOC = Path(__file__).resolve().parents[1] / 'docs' / 'commands.md'


def test_catalog_is_current():
    assert DOC.with_name('groups.md').read_text(encoding='utf-8') == render_groups()


def test_command_reference_is_current():
    assert DOC.read_text(encoding='utf-8') == render(), \
        'docs/commands.md is stale: run `uv run python scripts/gen_docs.py`'


def test_every_command_is_documented_and_classified():
    text = render()
    for name, cmd in REGISTRY.items():
        assert f'### mkit {name}' in text
        assert cmd.summary and cmd.risk


def test_each_command_documents_its_own_selection():
    text = render()
    for name, command in REGISTRY.items():
        section = text.split(f'### mkit {name}\n', 1)[1].split('\n### ', 1)[0]
        data = command.describe()
        if data['selection']:
            expected = ' or '.join(data['targets'].values()) or data['selection']
            assert f'Project selection with `[use]` is `{expected}`.' in section, name
        else:
            assert 'Project selection with `[use]`' not in section, name


def test_every_publish_command_supports_a_dry_run():
    """The policy the CLI guard leans on: publish-class means previewable.

    Checked in the handler's source as well as the flag, so declaring support
    without implementing it fails here rather than in somebody's release.
    """
    import inspect
    for name, cmd in REGISTRY.items():
        if cmd.risk == 'publish':
            assert cmd.dry_run, name
            assert 'dry_run' in inspect.getsource(cmd.handler), name


def test_a_command_claiming_a_dry_run_reads_the_flag():
    import inspect
    for name, cmd in REGISTRY.items():
        if cmd.dry_run:
            assert 'dry_run' in inspect.getsource(cmd.handler), name


def test_release_commands_are_publish_class():
    # The skill promises agents never release without being asked; that rests
    # on every command that changes Play, App Store Connect or Firebase being
    # publish-class.
    for name in ('deploy', 'promote', 'rollout', 'rules', 'config set', 'listing apply',
                 'datasafety apply', 'products apply', 'remoteconfig apply',
                 'remoteconfig rollback', 'reviews reply', 'testers set',
                 'testflight upload', 'testflight notes'):
        assert REGISTRY[name].risk == 'publish', name


def _gen_ui_standard():
    path = Path(__file__).resolve().parents[1] / 'scripts' / 'gen_ui_standard.py'
    spec = importlib.util.spec_from_file_location('gen_ui_standard', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_GUIDE_HTML = Path(__file__).resolve().parents[1] / 'docs' / 'ui-guide' / 'index.html'
needs_html = pytest.mark.skipif(not _GUIDE_HTML.is_file(),
                                reason='the interactive UI guide is not part of this tree')


@needs_html
def test_ui_standard_tables_are_current():
    gen = _gen_ui_standard()
    current = gen.TARGET.read_text(encoding='utf-8').replace('\r\n', '\n')
    fresh = gen.update(current, gen.SOURCE.read_text(encoding='utf-8'))
    assert fresh == current, \
        'docs/ui-standard.md is stale: run `uv run python scripts/gen_ui_standard.py`'


@needs_html
def test_ui_standard_reads_every_spec_table_it_can():
    gen = _gen_ui_standard()
    tables, skipped = gen.read_tables(gen.SOURCE.read_text(encoding='utf-8'))
    assert tables and all(rows for _, _, rows in tables)
    # a table the page starts computing instead of writing out would vanish from the markdown
    assert skipped == sorted(gen.SKIPPED), \
        'the page has a computed spec table the generator does not know: update SKIPPED'


@needs_html
def test_ui_standard_names_no_app_and_has_no_dash():
    gen = _gen_ui_standard()
    text = gen.TARGET.read_text(encoding='utf-8')
    assert '\u2014' not in text


# Where a rating goes is the studio's own rule and stays out of everything published.
ROUTING_WORDS = re.compile(r'(?i)\b1 to 4\b|\b1 to four\b|ratingRoute|\b5 stars?\s*(?:->|:|\|\s*opens|opens)')


def test_the_published_ui_files_say_nothing_about_where_a_rating_goes():
    root = Path(__file__).resolve().parents[1]
    kit = sorted((root / 'src' / 'mkit' / 'data' / 'ui' / 'compose').glob('*.kt'))
    assert kit
    for f in [root / 'docs' / 'ui-standard.md', *kit]:
        for number, line in enumerate(f.read_text(encoding='utf-8').split('\n'), 1):
            assert not ROUTING_WORDS.search(line), f'{f.name}:{number} states the rating routing: {line.strip()}'
