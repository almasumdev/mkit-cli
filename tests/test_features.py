import argparse
import json
from dataclasses import replace

import pytest

from mkit import catalog, cli, config, optional, platforms
from mkit.errors import UsageError
from mkit.features import Selection
from mkit.registry import REGISTRY


def app(root, use='', tables='', kind='android'):
    (root / 'mkit.toml').write_text(
        f'requires = ">=0.9.0"\n[app]\nkind = "{kind}"\n{tables}\n[use]\n{use}\n', encoding='utf8')
    return config.load(project=root)


def call(capsys, root, *args):
    code = cli.main(['--project', str(root), '--json', *args])
    result = json.loads(capsys.readouterr().out)
    assert code == result['exit']
    return result


def test_precedence(tmp_path, monkeypatch):
    monkeypatch.setenv('MKIT_USE_PRESET', 'full-v1')
    p = app(tmp_path, 'include=["ui.rows.line-rule","ui.*"]\nexclude=["ui.rows"]')
    assert p.allows('ui.rows.line-rule') and not p.allows('ui.rows.control-drop')
    assert p.allows('ui.kit.rows') and not p.allows('release.deploy')
    assert p.selection.describe('ui.rows.line-rule')['reason'].endswith('ui.rows.line-rule')
    assert app(tmp_path).selection.preset == 'minimal-v1'


@pytest.mark.parametrize('bad', ['include=["ui.*.a"]', 'include=["ui.rows","ui.row"]',
                                 'exclude=["ui.rows.*"]\ninclude=["ui.rows"]', 'preset="bad"',
                                 'catalog=true', 'catalog=999', 'include=["ui.rows.line-rule.*"]',
                                 'exclude="ui"', 'enabled=true', 'include=["release.deploy.testflight"]'])
def test_invalid(tmp_path, bad):
    with pytest.raises(UsageError):
        app(tmp_path, bad)


def test_optional_errors(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    for text, code in [('requires=">=99"', 'ENGINE_TOO_OLD'), ('[use]', 'BAD_CONFIG'),
                       ('requires=">=0.8"\n[use]', 'BAD_CONFIG'), ('[', 'BAD_CONFIG')]:
        (tmp_path / 'mkit.toml').write_text(text)
        assert cli.main(['commands']) != 0
        assert json.loads(capsys.readouterr().out)['error']['code'] == code


def test_discovery_and_gates(tmp_path, monkeypatch, capsys):
    app(tmp_path, 'include=["firebase.sha"]', '[play]\n[firebase]')
    monkeypatch.setattr(cli, 'Secrets', lambda *_: pytest.fail('credential probe'))
    for name in ('remoteconfig versions', 'config show', 'ui check', 'products list', 'logs'):
        result = call(capsys, tmp_path, *name.split())
        assert result['exit'] == 2 and result['error']['code'] == 'FEATURE_OFF'
        assert catalog.command_id(name) in result['error']['message']
    result = call(capsys, tmp_path, 'features')['result']
    assert 'firebase sha' in result['commands'] and 'rules' not in result['commands']
    assert call(capsys, tmp_path, 'use', 'explain', 'firebase.sha')['result']['selected']
    assert call(capsys, tmp_path, 'use', 'validate')['result']['valid']
    assert call(capsys, tmp_path, 'use', 'list', 'ui.rows')['result']['features']
    assert call(capsys, tmp_path, 'use', 'list', '--presets')['result']['presets']


def test_targets_and_kit(tmp_path):
    p = app(tmp_path, 'include=["release.deploy.play","release.promote.appstore"]', '[appstore]\n[play]', 'flutter')
    assert platforms.chosen(p, action='deploy') == ['android']
    assert platforms.chosen(p, action='promote') == ['ios']
    with pytest.raises(UsageError):
        platforms.chosen(p, 'ios', 'deploy')
    with pytest.raises(UsageError):
        app(tmp_path, 'include=["ui.kit"]', kind='flutter')
    with pytest.raises(UsageError, match='Compose.*flutter'):
        app(tmp_path, 'include=["ui.kit.rows"]', kind='flutter')
    with pytest.raises(UsageError, match='ui.kit.rows -> ui.kit.buttons'):
        app(tmp_path, 'include=["ui.kit.rows"]\nexclude=["ui.kit.buttons"]')
    p = app(tmp_path, 'preset="compose-standard-v1"')
    assert not p.selection.gate and p.allows('ui.lint')
    p = app(tmp_path, 'include=["ui.kit.rows"]')
    with pytest.raises(UsageError, match='ui sync needs ui'):
        p.selection.check_command('ui sync', None)
    (tmp_path / 'mkit-ui.lock').touch()
    assert app(tmp_path, 'exclude=["ui.*"]').selection.gate


def test_registry_references():
    cli.build_parser()
    for name, cmd in REGISTRY.items():
        if name.split()[0] not in ('commands', 'schema', 'manual', 'self', 'guide'):
            assert cmd.describe()['selection'] in catalog.CATALOG, name


def test_frozen_wildcards(tmp_path, monkeypatch):
    p = app(tmp_path, 'preset="full-v1"\ninclude=["firebase.*"]')
    new = 'firebase.future'
    monkeypatch.setitem(catalog.CATALOG, new, replace(catalog.CATALOG['firebase.sha'], id=new, since=2))
    monkeypatch.setattr(catalog, 'REVISION', 2)
    assert not Selection(p).on(new)
    assert not app(tmp_path, 'catalog=2\npreset="full-v1"').allows(new)


def test_guidance_is_independent(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv('MKIT_GUIDE_HOUSE_DIR', str(tmp_path / 'empty'))
    app(tmp_path, 'include=["ui.settings"]\nexclude=["ui.settings.pro-first"]')
    text = call(capsys, tmp_path, 'guide', 'ui')['result']['text']
    assert 'Groups under' in text and 'The Pro row' not in text
    assert 'The Settings row' in text and 'The update row' in text
    assert '## Buttons' not in text and '<!-- feature:' not in text
    assert call(capsys, tmp_path, 'guide', 'review')['error']['code'] == 'FEATURE_OFF'
    assert '## Buttons' in call(capsys, tmp_path, 'guide', 'ui', '--anyway')['result']['text']
    app(tmp_path, 'include=["ui.rows"]\nexclude=["ui.rows.line-rule"]')
    assert '### 3 or more lines' not in call(capsys, tmp_path, 'guide', 'ui', '--raw')['result']['text']
    assert not call(capsys, tmp_path, 'ui', 'check', '--lint')['result']['lint']['ran']
    app(tmp_path, 'include=["inapp.review"]')
    assert 'Settings row' in call(capsys, tmp_path, 'guide', 'review')['result']['text']
    assert 'ui' not in [g['name'] for g in call(capsys, tmp_path, 'guide')['result']['guides']]


def test_unscoped_override(tmp_path, monkeypatch, capsys):
    app(tmp_path, 'include=["ui.settings"]')
    monkeypatch.setenv('MKIT_GUIDE_HOUSE_DIR', str(tmp_path))
    path = tmp_path / 'ui-standard.md'
    path.write_text('Private guidance')
    assert call(capsys, tmp_path, 'guide', 'ui')['error']['code'] == 'UNSCOPED_GUIDE'
    assert 'Private guidance' in call(capsys, tmp_path, 'guide', 'ui', '--anyway')['result']['text']
    path.write_text('<!-- feature:ui.rows -->\nHidden\n<!-- /feature:ui.rows -->\n')
    assert 'Hidden' not in call(capsys, tmp_path, 'guide', 'ui')['result']['text']


def test_marker_references():
    import re
    from mkit import guides
    files = [f for f, _ in guides.GUIDES.values()] + ['ui-sections.md']
    markers = set()
    for filename in files:
        text = guides._locate(filename).read_text(encoding='utf8')
        for key in re.findall('<!-- feature:([^ ]+) -->', text):
            assert key in catalog.CATALOG
            markers.add(key)
    for key, item in catalog.CATALOG.items():
        if key.startswith('ui.') and 'guide' in item.enforcement:
            assert any(k == key or k.startswith(key + '.') for k in markers), key


def test_retired_ids_have_mappings():
    from pathlib import Path
    old = set((Path(__file__).parent / 'fixtures/features/revision-1.txt').read_text().splitlines())
    retired = old - catalog.CATALOG.keys()
    assert retired <= catalog.renames.keys() | catalog.splits.keys() | catalog.removed.keys()
    assert not (catalog.CATALOG.keys() & (catalog.renames.keys() | catalog.splits.keys() | catalog.removed.keys()))
    from mkit.features import successors
    for key in retired:
        assert all(k in catalog.CATALOG for k in successors(key))


def test_questions(tmp_path, capsys):
    app(tmp_path, tables='[firebase]')
    def page(level=None):
        args = ['--level', level] if level else []
        pages = call(capsys, tmp_path, 'use', 'questions', *args)['result']['pages']
        for i, p in enumerate(pages, 1):
            assert p['multiSelect'] and p['page'] == i and 1 <= len(p['options']) <= 3
            assert p['all']['label'] == 'All'
            assert p['more'] == ({'page': i+1, 'label': 'More'} if i < len(pages) else None)
            if level:
                assert p['all']['select'] == [level + '.*']
        return {n['id']: n for p in pages for n in p['options']}
    groups = page()
    assert groups['firebase']['evidence'] and not groups['firebase']['default']
    assert groups['release']['children'] == len(page('release'))
    assert set(page('release.deploy')) == {'release.deploy.play'}
    modules = page('ui.kit')
    assert len(modules) == len(catalog.SOURCES)
    assert 'ui.kit.row-layout' in modules['ui.kit.pro-banner']['help']
    assert 'ui.kit.previews' not in modules['ui.kit.rows']['help']
    app(tmp_path, kind='flutter')
    assert 'ui.kit' not in page('ui')
    assert 'release.deploy.testflight' in page('release.deploy')


def test_apply_preserves_comments_and_preview(tmp_path, capsys):
    path = tmp_path / 'mkit.toml'
    original = b'# heading\r\nrequires = ">=0.1" # floor\r\n[app]\r\nkind="android"\r\n'
    path.write_bytes(original)
    args = ('use', 'apply', '--select', 'ui.settings', '--exclude', 'ui.settings.feedback')
    assert call(capsys, tmp_path, *args)['exit'] == 2
    assert call(capsys, tmp_path, *args, '--write', '--dry-run')['exit'] == 2
    preview = call(capsys, tmp_path, *args, '--dry-run')['result']
    assert not preview['written'] and path.read_bytes() == original
    saved = call(capsys, tmp_path, *args, '--write')['result']
    assert saved['written'] and preview['diff'] == saved['diff']
    assert b'# floor\r\n' in path.read_bytes() and b'\n' not in path.read_bytes().replace(b'\r\n', b'')
    assert not call(capsys, tmp_path, *args, '--write')['result']['diff']
    assert config.load(project=tmp_path).data['requires'] == '>=' + config.__version__
    assert not call(capsys, tmp_path, 'use', 'update', '--yes')['result']['written']
    app(tmp_path, 'include = [ # start\n "ui.rows", # keep me\n] # end\n', '[store]')
    call(capsys, tmp_path, 'use', 'apply', '--preset', 'full', '--write')
    assert config.load(project=tmp_path).selection.preset == 'full-v1'
    assert all(comment in path.read_text() for comment in ('# start', '# keep me', '# end'))


def test_catalog_update(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(catalog, 'REVISION', 2)
    monkeypatch.setitem(catalog.renames, 'ui.old', 'ui.rows')
    monkeypatch.setitem(catalog.splits, 'firebase.old', ['firebase.sha', 'firebase.remote-config'])
    monkeypatch.setitem(catalog.removed, 'store.old', 'No longer supported')
    monkeypatch.setitem(catalog.deprecated, 'ui.dialog', 'Use another dialog')
    new = 'firebase.future'
    monkeypatch.setitem(catalog.CATALOG, new, replace(catalog.CATALOG['firebase.sha'], id=new, since=2))
    p = app(tmp_path, 'catalog=1\ninclude=["ui.old","firebase.*","store.old","ui.dialog"]\nexclude=["firebase.old"]')
    assert not p.allows(new)
    plan = call(capsys, tmp_path, 'use', 'update')['result']
    assert plan['new'] == [new] and plan['renames'] and plan['splits'] and plan['removed'] and plan['deprecated']
    assert plan['questions']['pages'][0]['options'][0]['id'] == 'firebase'
    assert not plan['written'] and 'ui.rows' in plan['diff']
    assert call(capsys, tmp_path, 'use', 'update', '--yes')['exit'] == 2
    result = call(capsys, tmp_path, 'use', 'update', '--write')['result']
    assert result['written'] and new in result['use']['exclude']
    assert not config.load(project=tmp_path).allows(new)
    app(tmp_path, 'catalog=1')
    call(capsys, tmp_path, 'use', 'update', '--select', 'firebase.*', '--write')
    assert config.load(project=tmp_path).allows(new)
    app(tmp_path, 'catalog=1\npreset="full-v1"')
    assert call(capsys, tmp_path, 'use', 'update', '--yes')['result']['written']
    assert config.load(project=tmp_path).allows(new)


def test_doctor_ignores_disabled_tables(tmp_path, monkeypatch, capsys):
    from mkit.commands import doctor
    app(tmp_path, tables='package="com.example.app"\n[play]\n[appstore]\n[firebase]\nrules=true\n[notify.telegram]')
    monkeypatch.setattr(doctor, 'find_tool', lambda *_: pytest.fail('unselected tool'))
    monkeypatch.setattr(doctor, '_credential', lambda *_: pytest.fail('unselected credential'))
    report = call(capsys, tmp_path, 'doctor')['result']
    assert not report['problems']
    assert all(feature['status'] == 'off' for feature in report['features'])


def test_init_defaults(tmp_path, capsys):
    from mkit.commands.init import render_toml
    (tmp_path / 'mkit.toml').write_text(render_toml('Example', 'android', 'com.example.app'))
    p = config.load(project=tmp_path)
    assert p.selection.preset == 'minimal-v1' and not p.allows('release.git.snapshot')
    assert 'checkbox' in call(capsys, tmp_path, 'guide', 'setup')['result']['text']
    assert not any(o['default'] for page in call(capsys, tmp_path, 'use', 'questions')['result']['pages']
                   for o in page['options'])


def test_selected_configuration_problems(tmp_path, capsys):
    app(tmp_path, 'include=["release.deploy.play"]')
    assert call(capsys, tmp_path, 'features')['result']['problems']['deploy'] == ['play']
    assert call(capsys, tmp_path, 'use', 'validate')['exit'] == 2
    app(tmp_path, 'include=["store.datasafety"]', '[store]')
    assert call(capsys, tmp_path, 'datasafety', 'build', '--show')['error']['code'] == 'FEATURE_OFF'


def test_lint_without_source_obeys_selection(tmp_path, capsys):
    app(tmp_path, 'include=["ui.lint"]\nexclude=["ui.text.text-limit"]')
    src = tmp_path / 'app/src/main/java'
    src.mkdir(parents=True)
    (src / 'Title.kt').write_text('Text(title, maxLines = 1)')
    result = call(capsys, tmp_path, 'ui', 'check', '--lint')['result']
    assert result['lint']['ran']
    assert result['lint']['findings'] == []
    app(tmp_path, 'include=["ui.lint","ui.text.text-limit"]')
    result = call(capsys, tmp_path, 'ui', 'check', '--lint')['result']
    assert result['lint']['findings'][0]['rule'] == 'text-limit'
    assert not (tmp_path / 'mkit-ui.lock').exists()

def _future(monkeypatch, key):
    monkeypatch.setattr(catalog, 'REVISION', 2)
    monkeypatch.setitem(catalog.CATALOG, key, catalog.Feature(key, 'Future', 'New feature', since=2))


@pytest.mark.parametrize('wildcard,wanted', [('store', True), ('firebase', False)])
def test_moved_rule_keeps_pinned_state(tmp_path, monkeypatch, capsys, wildcard, wanted):
    _future(monkeypatch, 'firebase.new')
    monkeypatch.setitem(catalog.renames, 'store.old', 'firebase.new')
    p = app(tmp_path, f'catalog=1\ninclude=["{wildcard}.*"]')
    assert p.allows('firebase.new') is wanted
    assert call(capsys, tmp_path, 'use', 'update', '--write')['ok']
    assert config.load(project=tmp_path).allows('firebase.new') is wanted


def test_pipeline_requirements(tmp_path, capsys):
    app(tmp_path, 'include=["release.deploy.play","firebase.update-doc.deploy","release.notify"]', '[play]')
    report = call(capsys, tmp_path, 'features')['result']
    assert 'deploy' not in report['commands']
    error = call(capsys, tmp_path, 'use', 'validate')['error']
    assert 'firebase' in error['message'] and 'notify.telegram' in error['message']


@pytest.mark.parametrize('action', ['update', 'status'])
def test_engine_recovery(tmp_path, monkeypatch, capsys, action):
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'mkit.toml').write_text('requires=">=99"')
    cli.build_parser()
    name = 'self ' + action
    monkeypatch.setitem(REGISTRY, name, replace(REGISTRY[name], handler=lambda ctx, _: {'engine': ctx.project is None}))
    assert cli.main(['self', action]) == 0
    assert json.loads(capsys.readouterr().out)['result']['engine']


def test_update_specific_include(tmp_path, monkeypatch, capsys):
    _future(monkeypatch, 'release.git.new')
    app(tmp_path, 'preset="full-v1"\nexclude=["release.*"]\ninclude=["release.git"]')
    assert call(capsys, tmp_path, 'use', 'update', '--yes')['ok']
    assert config.load(project=tmp_path).allows('release.git.new')


@pytest.mark.parametrize('side', ['include', 'exclude'])
def test_future_selector_rejected(tmp_path, monkeypatch, side):
    _future(monkeypatch, 'release.git.new')
    with pytest.raises(UsageError, match='release.git.new.*catalog'):
        app(tmp_path, f'catalog=1\n{side}=["release.git.new"]')


def test_partial_sync_readiness(tmp_path, capsys):
    app(tmp_path, 'include=["ui.kit.rows","release.deploy.play"]', '[ui]\n[play]')
    report = call(capsys, tmp_path, 'features')['result']
    assert 'deploy' not in report['commands']
    assert 'ui sync' in call(capsys, tmp_path, 'use', 'validate')['error']['message']
    assert call(capsys, tmp_path, 'ui', 'sync')['ok']
    assert call(capsys, tmp_path, 'use', 'validate')['ok']


def test_guide_override_readiness(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('MKIT_GUIDE_HOUSE_DIR', str(tmp_path))
    (tmp_path / 'in-app-review.md').write_text('Unmarked')
    app(tmp_path, 'include=["ui.settings.feedback","inapp.review"]')
    report = call(capsys, tmp_path, 'features')['result']
    assert {'ui', 'review'}.isdisjoint(report['guides'])
    assert 'in-app-review.md' in call(capsys, tmp_path, 'use', 'validate')['error']['message']


def test_control_drop_isolated(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('MKIT_GUIDE_HOUSE_DIR', str(tmp_path))
    app(tmp_path, 'include=["ui.rows"]\nexclude=["ui.rows.control-drop"]')
    text = call(capsys, tmp_path, 'guide', 'ui')['result']['text']
    assert '3 or more lines' in text
    for leak in ('moves under', 'control under', 'UnderControlScope', '| Under |', 'A control moved under'):
        assert leak not in text


def test_legacy_doctor_rows(tmp_path, capsys):
    (tmp_path / 'mkit.toml').write_text('[app]\nkind="android"\npackage="com.app"\n[datasafety]')
    rows = call(capsys, tmp_path, 'doctor')['result']['features']
    extras = optional.load('local_extras')
    assert [r['feature'] for r in rows] == [
        'play', 'appstore', 'store', 'firebase', 'notify.telegram', 'aso', 'art', 'hooks',
        *(extras.FEATURES if extras else ()), 'ui']
    assert all(r['status'] == 'off' and r['credentials'] == [] for r in rows)


def test_legacy_guide_verbatim(tmp_path, capsys):
    (tmp_path / 'mkit.toml').write_text('[guide]\nreplace=["ui"]\napp_dir="."')
    text = '<!-- feature:ui.rows -->\nCustom'
    (tmp_path / 'ui-standard.md').write_text(text)
    assert call(capsys, tmp_path, 'guide', 'ui')['result']['text'] == text


def _full(tmp_path, use='preset="full-v1"', tables='[play]\n[firebase]\nrules=true\nupdate_doc="config/app"'):
    return app(tmp_path, use, tables, kind='flutter')


def test_all_with_unconfigured_tables_is_valid_with_warnings(tmp_path, capsys):
    _full(tmp_path)
    result = call(capsys, tmp_path, 'use', 'validate')
    assert result['exit'] == 0 and result['result']['valid']
    warnings = result['result']['warnings']
    assert warnings['release.hooks'] == ['hooks']
    assert {'appstore', 'notify.telegram', 'hooks'} <= set(warnings['deploy'])   # steps of deploy, all skipped
    assert 'hooks' in ' '.join(result['warnings'])
    report = call(capsys, tmp_path, 'features')['result']
    assert report['problems'] == {} and report['warnings'] == warnings
    # The command still runs, only the unconfigured step is skipped.
    assert 'deploy' in report['commands'] and 'promote' in report['commands']


def test_all_leaves_every_guide_readable(tmp_path, capsys):
    _full(tmp_path)
    report = call(capsys, tmp_path, 'features')['result']
    assert not [name for name in report['problems'] if name.startswith('guide ')]
    assert {'about', 'review', 'pro', 'update', 'aso', 'store', 'news', 'ui'} <= set(report['guides'])
    for name in ('about', 'ui', 'pro'):
        assert call(capsys, tmp_path, 'guide', name)['ok']


@pytest.mark.parametrize('use', ['include=["release.*"]', 'include=["release"]', 'preset="full-v1"'])
def test_bulk_selection_never_makes_missing_tables_an_error(tmp_path, capsys, use):
    _full(tmp_path, use, '[play]')
    assert call(capsys, tmp_path, 'use', 'validate')['exit'] == 0


@pytest.mark.parametrize('use,tables', [('include=["release.hooks"]', '[play]'),
                                        ('preset="full-v1"\ninclude=["release.hooks"]', '[play]')])
def test_a_named_feature_without_its_table_is_still_an_error(tmp_path, capsys, use, tables):
    _full(tmp_path, use, tables)
    result = call(capsys, tmp_path, 'use', 'validate')
    assert result['exit'] == 2 and 'release.hooks needs hooks' in result['error']['message']


def test_pipeline_steps_follow_the_same_rule(tmp_path):
    p = _full(tmp_path, tables='[play]')
    assert p.allows('release.hooks') and not p.runs('release.hooks')
    assert p.allows('release.notify') and not p.runs('release.notify')
    p.selection.check_command('deploy', argparse.Namespace(platform=None))      # no error
    named = _full(tmp_path, 'include=["release.deploy.play","release.hooks"]', '[play]')
    assert named.runs('release.hooks')
    with pytest.raises(UsageError, match='deploy needs hooks'):
        named.selection.check_command('deploy', argparse.Namespace(platform=None))


def test_a_command_with_no_table_still_refuses_to_run(tmp_path):
    p = _full(tmp_path, tables='[play]')
    with pytest.raises(UsageError, match='rules needs firebase'):
        p.selection.check_command('rules', argparse.Namespace(platform=None))


@pytest.mark.parametrize('argv', [['--select', 'core.*,release.*'], ['--select', 'core.*', '--select', 'release.*'],
                                  ['--select', 'core.*', 'release.*'], ['--select', 'core.*,', '--select', 'release.*']])
def test_select_takes_lists_commas_and_repeats(tmp_path, capsys, argv):
    app(tmp_path)
    result = call(capsys, tmp_path, 'use', 'apply', '--dry-run', *argv)['result']
    assert result['use']['include'] == ['core.*', 'release.*']


def test_exclude_and_update_select_take_the_same_forms(tmp_path, capsys):
    app(tmp_path)
    result = call(capsys, tmp_path, 'use', 'apply', '--dry-run', '--select', 'core.*,release.*',
                  '--exclude', 'release.git', '--exclude', 'release.hooks,release.share')['result']
    assert result['use']['exclude'] == ['release.git', 'release.hooks', 'release.share']
    args = cli.build_parser().parse_args(['use', 'update', '--select', 'a,b', '--select', 'c', 'd'])
    assert args.select == ['a', 'b', 'c', 'd']
    assert cli.build_parser().parse_args(['use', 'update']).select is None


@pytest.mark.parametrize('firebase', ['rule=true', 'rules=true\nupdate_doc=""', 'rules=false'])
def test_a_wrong_firebase_table_is_never_skipped(tmp_path, capsys, firebase):
    p = _full(tmp_path, tables=f'[play]\n[firebase]\n{firebase}')
    assert p.runs('firebase.rules.deploy') or p.runs('firebase.update-doc.deploy')
    result = call(capsys, tmp_path, 'use', 'validate')
    assert result['exit'] == 2 and 'firebase' in result['error']['message']
    with pytest.raises(UsageError, match='deploy needs'):
        p.selection.check_command('deploy', argparse.Namespace(platform=None))


@pytest.mark.parametrize('tables,use,needle', [
    ('[play]\n[[hooks]]\npre_deploy="x"', 'include=["release.*"]', 'release.hooks needs hooks'),
    ('[play]\n[notify.telegarm]', 'preset="full-v1"', 'release.notify needs notify.telegram'),
    ('[play]\n[notify.slack]', 'preset="full-v1"', 'release.notify needs notify.telegram')])
def test_a_present_but_wrong_optional_table_is_an_error(tmp_path, capsys, tables, use, needle):
    p = _full(tmp_path, use, tables)
    assert needle in call(capsys, tmp_path, 'use', 'validate')['error']['message']
    for command in ('deploy', 'promote'):
        with pytest.raises(UsageError, match=f'{command} needs'):
            p.selection.check_command(command, argparse.Namespace(platform=None))
    assert p.runs('release.notify') or p.runs('release.hooks')


def test_a_named_feature_checks_its_own_table(tmp_path, capsys):
    _full(tmp_path, 'include=["firebase.rules"]', '[play]')
    assert 'firebase.rules needs firebase' in call(capsys, tmp_path, 'use', 'validate')['error']['message']
    _full(tmp_path, 'include=["firebase.rules"]', '[play]\n[firebase]\nrules=true')
    assert call(capsys, tmp_path, 'use', 'validate')['exit'] == 0
    _full(tmp_path, 'include=["firebase.*"]', '[play]')       # a wildcard is "everything that fits"
    assert call(capsys, tmp_path, 'use', 'validate')['exit'] == 0


def test_a_named_kit_module_needs_the_ui_table(tmp_path, capsys):
    app(tmp_path, 'include=["ui.kit.rows"]')
    assert 'ui.kit.rows needs ui' in call(capsys, tmp_path, 'use', 'validate')['error']['message']


@pytest.mark.parametrize('flag,value', [('--exclude', ','), ('--exclude', ' , '), ('--select', ''), ('--select', ',')])
def test_an_empty_list_value_is_refused(tmp_path, capsys, flag, value):
    app(tmp_path, 'exclude=["release.git"]')
    before = (tmp_path / 'mkit.toml').read_bytes()
    with pytest.raises(SystemExit) as stop:
        cli.main(['--project', str(tmp_path), '--json', 'use', 'apply', '--dry-run', '--select', 'core.*', flag, value])
    assert stop.value.code == 2 and 'at least one ID' in capsys.readouterr().err
    assert (tmp_path / 'mkit.toml').read_bytes() == before
