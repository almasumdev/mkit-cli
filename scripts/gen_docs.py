"""Regenerate docs/commands.md from the command registry.

    uv run python scripts/gen_docs.py

tests/test_docs.py fails while the committed file is out of date.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mkit import commands  # noqa: F401  (registers every command)
from mkit.docgen import render, render_groups

target = Path(__file__).resolve().parents[1] / 'docs' / 'commands.md'
target.write_text(render(), encoding='utf-8', newline='\n')
print(f'wrote {target}')
groups = target.with_name('groups.md')
groups.write_text(render_groups(), encoding='utf-8', newline='\n')
print(f'wrote {groups}')
