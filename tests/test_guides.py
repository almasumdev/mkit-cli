import json

import pytest

from mkit import cli, guides


def run(capsys, *argv):
    code = cli.main(list(argv))
    return code, json.loads(capsys.readouterr().out)


@pytest.fixture
def no_house(monkeypatch, tmp_path):
    """This checkout's own house rules stay out of what the tests read."""
    empty = tmp_path / 'no-house'
    empty.mkdir()
    monkeypatch.setenv('MKIT_GUIDE_HOUSE_DIR', str(empty))
    return empty


def user_config(isolated, text):
    (isolated / 'config.toml').write_text(text, encoding='utf-8')


@pytest.mark.parametrize('name', sorted(guides.GUIDES))
def test_every_guide_renders_with_nothing_left_unfilled(name, no_house):
    text, info = guides.render(name)
    assert '{{' not in text and '<!-- part:' not in text
    assert info['house'] is None


def test_studio_details_fill_the_guide(isolated, no_house):
    user_config(isolated, '[studio]\nemail = "hi@acme.dev"\nplay_developer_id = "42"\n')
    text, info = guides.render('about')
    assert 'mailto:hi@acme.dev' in text
    assert 'market://dev?id=42' in text
    assert 'studio.email' not in info['unset']


def test_an_unset_detail_is_shown_and_named(no_house):
    text, info = guides.render('about')
    assert '‹studio.email›' in text
    assert 'studio.email' in info['unset']


def test_about_words_have_defaults_and_can_be_reworded(isolated, no_house):
    text, _ = guides.render('about')
    assert 'Enjoying <App>?' in text
    user_config(isolated, '[about]\nrating_heading = "Like <App>?"\n')
    text, info = guides.render('about')
    assert '`Like <App>?`' in text and '`Enjoying <App>?`' not in text
    assert not any(k.startswith('about.') for k in info['unset'])


def test_about_parts_left_out_are_dropped(isolated, no_house):
    user_config(isolated, '[about]\nparts = ["mark", "name", "version", "what", "footer"]\n')
    text, info = guides.render('about')
    assert '**Rating**' not in text and '`Enjoying <App>?`' not in text
    assert 'mailto:' not in text and 'market://dev' not in text
    assert '**Footer**' in text and '**Mark**' in text
    assert 'studio.email' not in info['unset']


def test_raw_keeps_placeholders_and_parts(no_house):
    text, _ = guides.render('about', raw=True)
    assert '{{studio.email}}' in text and '<!-- part:ask -->' in text


def test_house_rules_are_appended_and_win(monkeypatch, tmp_path):
    house = tmp_path / 'house'
    house.mkdir()
    (house / 'about-screen.md').write_text('Stars route by number here.\n', encoding='utf-8')
    monkeypatch.setenv('MKIT_GUIDE_HOUSE_DIR', str(house))
    text, info = guides.render('about')
    assert info['house'] == str(house / 'about-screen.md')
    assert text.rstrip().endswith('Stars route by number here.')
    assert "## This studio's own rules" in text


def test_guide_command_lists_and_renders(capsys, isolated, no_house):
    code, env = run(capsys, 'guide')
    assert code == 0
    assert {g['name'] for g in env['result']['guides']} == set(guides.GUIDES)
    assert all(g['available'] for g in env['result']['guides'])

    user_config(isolated, '[support]\nsignoff = "The <App> team at Acme"\n')
    code, env = run(capsys, 'guide', 'support')
    assert code == 0
    assert 'The <App> team at Acme' in env['result']['text']


@pytest.mark.parametrize('preset', ['minimal-v1', 'full-v1'])
def test_the_branch_rule_needs_no_feature(capsys, isolated, no_house, tmp_path, monkeypatch, preset):
    root = tmp_path / 'bare'
    root.mkdir()
    (root / 'mkit.toml').write_text(f'requires = ">=0.9.0"\n[app]\nkind = "android"\n[use]\npreset = "{preset}"\n',
                                    encoding='utf-8')
    monkeypatch.chdir(root)
    code, env = run(capsys, 'guide')
    assert code == 0 and 'branches' in {g['name'] for g in env['result']['guides']}
    code, env = run(capsys, 'guide', 'branches')
    assert code == 0 and 'git merge --ff-only' in env['result']['text']

    # The app's own addition is read without feature markers.
    (root / 'docs' / 'guides').mkdir(parents=True)
    (root / 'docs' / 'guides' / 'branches.md').write_text('A release branch too.\n', encoding='utf-8')
    code, env = run(capsys, 'guide', 'branches')
    assert code == 0 and env['result']['text'].rstrip().endswith('A release branch too.')


def test_a_project_setting_beats_the_user_one(capsys, isolated, no_house, project, monkeypatch):
    user_config(isolated, '[studio]\nemail = "all@acme.dev"\n')
    with open(project / 'mkit.toml', 'a', encoding='utf-8') as f:
        f.write('[studio]\nemail = "demo@acme.dev"\n')
    monkeypatch.chdir(project)
    code, env = run(capsys, 'guide', 'about')
    assert code == 0
    assert 'mailto:demo@acme.dev' in env['result']['text']


def test_the_wheel_packs_every_guide():
    """Where the build lists the guides, it lists all of them (the public pyproject)."""
    from pathlib import Path
    pyproject = Path(__file__).resolve().parents[1] / 'pyproject.toml'
    text = pyproject.read_text(encoding='utf-8') if pyproject.is_file() else ''
    if 'mkit/_guides/' not in text:
        pytest.skip('this build does not package the guides')
    for filename, _ in guides.GUIDES.values():
        assert f'"docs/{filename}" = "mkit/_guides/{filename}"' in text, filename


def test_every_guide_is_a_file_in_the_source_tree():
    """What `mkit guide <name>` reads: each GUIDES entry has its markdown file in docs/."""
    from pathlib import Path
    docs = Path(__file__).resolve().parents[1] / 'docs'
    for name, (filename, _) in guides.GUIDES.items():
        assert (docs / filename).is_file(), f'{name}: docs/{filename} is missing'
        assert guides._locate(filename) is not None, name


def test_the_ui_guide_is_the_ui_standard(no_house):
    assert guides.GUIDES['ui'][0] == 'ui-standard.md'
    text, _ = guides.render('ui')
    assert '# The UI standard' in text and 'mkit.ui.KitRow' in text
    assert '<!-- part:' not in text and '{{' not in text


def test_an_app_adds_its_own_rules_last(capsys, isolated, project, monkeypatch, tmp_path):
    house = tmp_path / 'house'
    house.mkdir()
    (house / 'ui-standard.md').write_text('Studio look.\n', encoding='utf-8')
    monkeypatch.setenv('MKIT_GUIDE_HOUSE_DIR', str(house))
    (project / 'docs' / 'guides').mkdir(parents=True)
    (project / 'docs' / 'guides' / 'ui-standard.md').write_text('Cards everywhere in {{app.name}}.\n',
                                                           encoding='utf-8')
    monkeypatch.chdir(project)
    code, env = run(capsys, 'guide', 'ui')
    text = env['result']['text']
    assert code == 0 and env['result']['app'] and not env['result']['replaced']
    assert '### Colours from one place' in text
    assert text.index('Studio look.') < text.index("## This app's own rules")
    assert text.rstrip().endswith('Cards everywhere in Demo.')


def test_an_app_can_replace_a_guide_outright(capsys, isolated, no_house, project, monkeypatch):
    with open(project / 'mkit.toml', 'a', encoding='utf-8') as f:
        f.write('[guide]\napp_dir = "design"\nreplace = ["about"]\n')
    (project / 'design').mkdir()
    (project / 'design' / 'about-screen.md').write_text('# Our About page\n\nOne line.\n',
                                                        encoding='utf-8')
    monkeypatch.chdir(project)
    code, env = run(capsys, 'guide', 'about')
    assert code == 0 and env['result']['replaced']
    assert env['result']['text'].strip() == '# Our About page\n\nOne line.'
    code, env = run(capsys, 'guide', 'ui')
    assert env['result']['app'] is None and '### Colours from one place' in env['result']['text']


def test_every_house_section_names_a_real_feature():
    """A house guide is scoped like the public ones: marked, balanced and pointing at the catalog."""
    import re
    from mkit import catalog
    house = guides._ENGINE.parents[1] / 'docs' / 'house'
    for path in sorted(house.glob('*.md')):
        text = path.read_text(encoding='utf-8')
        found = re.findall(r'^<!-- (/?)feature:([a-z0-9.-]+) -->$', text, re.M)
        assert found, f'{path.name} has no feature markers'
        assert {key for _, key in found} <= set(catalog.CATALOG), path.name
        guides._filter(text, None)      # balanced


def test_the_ui_guide_takes_only_the_settings_excerpt_of_a_related_house_guide(capsys, tmp_path, monkeypatch):
    house = tmp_path / 'house'
    house.mkdir()
    (house / 'in-app-review.md').write_text(
        '<!-- feature:inapp.review -->\nWHOLE REVIEW RULES\n<!-- /feature:inapp.review -->\n'
        '<!-- feature:ui.settings.feedback -->\nSETTINGS ROW RULE\n<!-- /feature:ui.settings.feedback -->\n',
        encoding='utf-8')
    monkeypatch.setenv('MKIT_GUIDE_HOUSE_DIR', str(house))
    root = tmp_path / 'app'
    root.mkdir()
    (root / 'mkit.toml').write_text('requires=">=0.9.0"\n[app]\nkind="android"\n[use]\npreset="full-v1"\n',
                                    encoding='utf-8')
    code, env = run(capsys, '--project', str(root), 'guide', 'ui')
    assert code == 0 and 'SETTINGS ROW RULE' in env['result']['text']
    assert 'WHOLE REVIEW RULES' not in env['result']['text']
    code, env = run(capsys, '--project', str(root), 'guide', 'review')
    assert 'WHOLE REVIEW RULES' in env['result']['text'] and 'SETTINGS ROW RULE' in env['result']['text']
