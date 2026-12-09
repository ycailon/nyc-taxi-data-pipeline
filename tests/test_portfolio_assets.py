"""Check the published demo is generated, not illustrated from invented figures."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def _load_script():
    path = ROOT / 'scripts/build_portfolio_preview.py'
    spec = importlib.util.spec_from_file_location('portfolio_preview', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_portfolio_asset_generation_matches_committed_files():
    generated = _load_script().generate()
    assert len(generated) == 4
    for name, bytes_content in generated.items():
        assert (ROOT / name).read_bytes() == bytes_content, name


def test_portfolio_metrics_reconcile_with_sql_marts():
    data = json.loads((ROOT / 'examples/portfolio_summary.json').read_text())
    assert (data['source_rows'], data['valid_rows'], data['rejected_rows']) == (500, 497, 3)
    assert data['warehouse_rows'] == 497
    assert all(x == 497 for x in data['mart_trip_counts'].values())
    assert sum(x['trips'] for x in data['hourly_pickup_counts']) == 497
    assert data['data_classification'].startswith('deterministic synthetic')


def test_svg_assets_are_valid_and_explicitly_synthetic():
    for name in ('taxi-batch-quality-synthetic.svg', 'taxi-hourly-demand-synthetic.svg', 'taxi-top-zones-synthetic.svg'):
        content = (ROOT / 'docs/assets' / name).read_text(encoding='utf-8')
        element = ET.fromstring(content)
        assert element.tag.endswith('svg')
        assert 'Synthetic/offline data' in content
        assert 'viewBox=' in content


def test_readme_and_case_study_link_to_published_examples():
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    case = (ROOT / 'docs/case-study.md').read_text(encoding='utf-8')
    for name in ('taxi-batch-quality-synthetic.svg', 'taxi-hourly-demand-synthetic.svg', 'taxi-top-zones-synthetic.svg'):
        assert name in readme
    assert 'portfolio_summary.json' in case
    assert 'synthetic' in case.lower()
