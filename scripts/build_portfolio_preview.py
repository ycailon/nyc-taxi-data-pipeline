"""Generate/verify static portfolio assets from the actual synthetic taxi pipeline.

Uses only local fixture generation. NEVER invokes live TLC downloads.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def _text(value: object) -> str:
    return escape(str(value))


def _page(title: str, subtitle: str, body: str, width: int = 900, height: int = 380) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{_text(title)}">\n'
        f'<rect width="{width}" height="{height}" rx="20" fill="#101c31"/>\n'
        '<g font-family="Arial,Helvetica,sans-serif">\n'
        f'<text x="35" y="48" font-size="24" font-weight="bold" fill="#f2f7fc">{_text(title)}</text>\n'
        f'<text x="35" y="76" font-size="13" fill="#9eafc6">{_text(subtitle)}</text>\n'
        + body + '\n'
        f'<text x="35" y="{height-18}" font-size="11" fill="#9eafc6">'
        'Synthetic/offline data — NOT NYC TLC measured ridership</text>\n'
        '</g>\n</svg>\n'
    )


def _batch_chart(summary: dict, reasons: dict) -> str:
    raw = summary['source_rows']
    valid = summary['valid_rows']
    rejected = summary['rejected_rows']
    body = ''
    for i, (label, count, color) in enumerate([
        ('Source rows', raw, '#b9c8db'),
        ('Accepted', valid, '#23c1aa'),
        ('Rejected', rejected, '#f09a74'),
        ('Warehouse rows', summary['rows_loaded'], '#79aaf8'),
    ]):
        x = 35 + 212 * i
        body += (f'<rect x="{x}" y="112" width="194" height="105" rx="13" fill="#1c2c46"/>\n'
                 f'<text x="{x+15}" y="157" font-size="32" font-weight="bold" fill="{color}">{count}</text>\n'
                 f'<text x="{x+15}" y="190" font-size="14" fill="#d9e3f3">{label}</text>\n')
    body += '<text x="35" y="262" font-size="17" fill="#eaf1fc">Rejection reason counts</text>\n'
    for j, (reason, count) in enumerate(sorted(reasons.items())):
        body += (f'<text x="{35+j*284}" y="298" font-size="12" fill="#c6d5e8">{_text(reason)}</text>\n'
                 f'<text x="{35+j*284}" y="327" font-size="23" fill="#f09a74">{count}</text>\n')
    return _page('Batch quality & load outcome', '500 deterministic taxi-shaped records, January 2025', body)


def _bar_chart(title: str, subtitle: str, labels: list[str], values: list[int], *, max_value: int | None = None) -> str:
    top = max_value or max(values) or 1
    body = ''
    n = len(labels)
    barwidth = min(46, 720 / max(1, n) - 13)
    for i, (label, value) in enumerate(zip(labels, values)):
        x = 63 + i * (765 / n)
        height = 222 * value / top
        y = 319 - height
        body += (f'<rect x="{x:.1f}" y="{y:.1f}" width="{barwidth:.1f}" height="{height:.1f}" '
                 f'rx="5" fill="#23c1aa"/>\n'
                 f'<text x="{x+barwidth/2:.1f}" y="{y-7:.1f}" font-size="12" '
                 f'text-anchor="middle" fill="#ebf3ff">{value}</text>\n'
                 f'<text x="{x+barwidth/2:.1f}" y="339" text-anchor="middle" '
                 f'font-size="11" fill="#b8cce2">{_text(label)}</text>\n')
    body += '<path d="M52,319 H858" stroke="#56718d" stroke-width="1"/>\n'
    return _page(title, subtitle, body)


def generate() -> dict[str, bytes]:
    import sys
    sys.path.insert(0, str(ROOT / 'src'))
    from taxi_pipeline.config import load_config
    from taxi_pipeline.pipeline import run_demo

    with tempfile.TemporaryDirectory(prefix='taxi-portfolio-demo-') as location:
        temp = Path(location)
        (temp / 'config').mkdir()
        (temp / 'sql').mkdir()
        shutil.copy2(ROOT / 'config/pipeline.yaml', temp / 'config/pipeline.yaml')
        for fname in ('schema.sql', 'marts.sql'):
            shutil.copy2(ROOT / 'sql' / fname, temp / 'sql' / fname)
        result = run_demo(temp, load_config(temp / 'config/pipeline.yaml'), rows=500)
        with sqlite3.connect(temp / 'data/warehouse/taxi.db') as conn:
            warehouse_count = conn.execute('select count(*) from fact_trip').fetchone()[0]
            hourly = conn.execute('''select pickup_hour, sum(trip_count)
                from mart_hourly_demand group by pickup_hour order by pickup_hour''').fetchall()
            zones = conn.execute('''select pickup_zone, trip_count
                from mart_zone_performance order by trip_count desc, pickup_zone asc limit 8''').fetchall()
            reconciled = {
                name: conn.execute(f'select sum(trip_count) from {name}').fetchone()[0]
                for name in ('mart_daily_kpis', 'mart_hourly_demand', 'mart_zone_performance', 'mart_route_performance')
            }
        rejected = pd.read_csv(temp / 'output/rejected_2025_01.csv')
        reasons = Counter()
        for text in rejected['rejection_reason']:
            reasons.update(item.strip() for item in str(text).split(';') if item.strip())
        if result['valid_rows'] != warehouse_count or any(count != warehouse_count for count in reconciled.values()):
            raise AssertionError('Published sample cannot reconcile to the warehouse and SQL marts')
        report = {
            'data_classification': 'deterministic synthetic/offline fixture; not official NYC TLC observations',
            'dataset': result['dataset'], 'year': result['year'], 'month': result['month'],
            'source_rows': result['source_rows'], 'valid_rows': result['valid_rows'],
            'rejected_rows': result['rejected_rows'], 'rows_loaded': result['rows_loaded'],
            'warehouse_rows': warehouse_count, 'mart_trip_counts': reconciled,
            'rejection_reason_counts': dict(sorted(reasons.items())),
            'hourly_pickup_counts': [{'hour': int(hour), 'trips': int(count)} for hour, count in hourly],
            'top_pickup_zones': [{'zone': zone, 'trips': int(count)} for zone, count in zones],
        }
        charts = {
            'examples/portfolio_summary.json': (json.dumps(report, indent=2, ensure_ascii=False) + '\n'),
            'docs/assets/taxi-batch-quality-synthetic.svg': _batch_chart(result, reasons),
            'docs/assets/taxi-hourly-demand-synthetic.svg': _bar_chart(
                'Hourly demand', 'Trips by synthetic pickup hour, 00–23',
                [f'{int(hour):02d}' for hour, _ in hourly], [int(count) for _, count in hourly]),
            'docs/assets/taxi-top-zones-synthetic.svg': _bar_chart(
                'Pickup zone activity', 'Eight most frequent synthetic demo zones',
                [str(zone).removeprefix('Zone ') for zone, _ in zones], [int(count) for _, count in zones]),
        }
        return {filename: contents.encode('utf-8') for filename, contents in charts.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--write', action='store_true', help='Regenerate checked-in synthetic assets')
    action.add_argument('--verify', action='store_true', help='Verify assets byte-for-byte against a new offline run')
    args = parser.parse_args()
    assets = generate()
    for filename, content in assets.items():
        output = ROOT / filename
        if args.write:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(content)
            print('wrote', filename)
        elif not output.is_file() or output.read_bytes() != content:
            raise SystemExit(f'FAIL: asset not reproducible: {filename}')
        else:
            print('verified', filename)
    print(f'{len(assets)} assets {"generated" if args.write else "verified"}')


if __name__ == '__main__':
    main()
