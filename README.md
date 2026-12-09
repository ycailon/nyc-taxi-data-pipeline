# NYC Taxi Data Pipeline

**Incremental Python data engineering · monthly Parquet ingestion · SQLite analytics · data quality · offline portfolio demonstration**

This independent project demonstrates how a recurring source feed can become a reliable, repeatable reporting dataset. It includes monthly ingestion, schema normalization, rejected-row diagnostics, warehouse loading, SQL marts and an offline-only synthetic demonstration. The real-data command exists but **the published charts and metrics are entirely synthetic**—not measured TLC demand, fares or fleet performance.

![Reproducible batch data quality dashboard (synthetic)](docs/assets/taxi-batch-quality-synthetic.svg)

**Explore:** [Project case study](docs/case-study.md) · [Hourly demand chart](docs/assets/taxi-hourly-demand-synthetic.svg) · [Pickup zone chart](docs/assets/taxi-top-zones-synthetic.svg) · [Verified data](examples/portfolio_summary.json) · [Local tests](docs/local-testing.md)

## Problem and approach

Public operational feeds evolve, may contain invalid or duplicate records, and may arrive as monthly partitions. A useful pipeline needs to ingest and reconcile data repeatedly without losing previously good records after an error. A business stakeholder needs understandable reporting, not just downloaded files.

```mermaid
flowchart LR
    A[NYC TLC monthly Parquet or synthetic demo CSV] --> B[Source schema normalization]
    B --> C[Quality classification]
    C -->|Accepted| D[(SQLite fact_trip)]
    C -->|Rejected| E[Reasoned reject CSV]
    D --> F[Four SQL analytics marts]
    F --> G[CSV exports and synthetic visuals]
    H[Monthly load manifest] <--> A
```

**Implemented capabilities:**

- Configured Yellow Taxi monthly Parquet ingestion and a network-free 500-row demonstration.
- Missing-column checks and backward-compatible handling of older fields such as `cbd_congestion_fee`.
- Validation of times, distance, fares, totals and taxi-zone identifiers; invalid records retain rejection reasons.
- SQLite month-level replacement with rollback on database insert errors; repeatable batch loads.
- Manifest checks to avoid skipping a month when the warehouse or source file is absent/inconsistent.
- SQL daily KPI, hourly-demand, pickup-zone and route marts; route identities retain location IDs.
- CSV marts and an offline synthetic report/charts generated from actual SQL output.

## Quick start

Requires Python **3.11+**. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"

python -m taxi_pipeline.cli demo --rows 500
python -m pytest -q
python scripts/build_portfolio_preview.py --verify
```

The demo invokes **no HTTP downloads**. Its expected outcomes are **500 input rows, 497 accepted, 3 rejected, 497 warehouse records**. See [local testing](docs/local-testing.md) for macOS/Linux, expected results and limitations.

Generated runtime files (not committed):

```text
data/generated/yellow_demo.csv
data/generated/taxi_zone_lookup.csv
data/warehouse/taxi.db
output/rejected_2025_01.csv
output/summary_2025_01.json
output/marts/mart_daily_kpis.csv
output/marts/mart_hourly_demand.csv
output/marts/mart_zone_performance.csv
output/marts/mart_route_performance.csv
```

## Analytical model

The warehouse has one trip fact table, `fact_trip`, plus a taxi-zone dimension, `dim_zone`. The SQL layer creates four views:

| View | Business question |
|---|---|
| `mart_daily_kpis` | How much trip volume and total fare occur by day? |
| `mart_hourly_demand` | How does pickup demand vary by hour? |
| `mart_zone_performance` | Which pickup zones have the highest volume? |
| `mart_route_performance` | Which pickup/dropoff location-ID pairs have the most activity? |

The [synthetic hourly demand](docs/assets/taxi-hourly-demand-synthetic.svg) and [synthetic zone activity](docs/assets/taxi-top-zones-synthetic.svg) are generated from these SQL outputs. Chart labels do not represent real geographic trends.

## Running the optional live path

This command is **not run by the test suite or preview generator**:

```powershell
python -m taxi_pipeline.cli load --year 2026 --month 5
```

It downloads the public NYC TLC Yellow Taxi Parquet and zone lookup. An already processed month is normally skipped only if the manifest, saved source and SQLite warehouse row count agree. Use `--force` to intentionally replace a loaded month. Large Parquet files may require substantial RAM and disk space. Check the publisher's data release calendar, usage conditions and schema before using live data. The live workflow has **not** been independently integration-tested here.

## Verification and production boundaries

```powershell
python -m pytest -q
python scripts/build_portfolio_preview.py --verify
python -m compileall -q src tests scripts
```

The initial local verification covers non-finite metrics, failure-safe downloads, month-replacement rollback, manifest validation/recovery and zone-ID aggregation. It does **not** prove atomicity across the SQLite warehouse, CSV exports and manifest. A database transaction protects the fact-table replacement, not every downstream artifact. See [engineering decisions](docs/engineering-decisions.md), [data quality](docs/data-quality.md), and the [case study](docs/case-study.md).

**Scope:** Yellow Taxi only; monthly batches; pandas whole-file ingestion; SQLite instead of distributed warehousing; no streaming, real-time orchestration, geographic boundary map, Airflow, dbt or cloud integration. The synthetic data is not representative of TLC statistics.

**License:** MIT. No client data or access credentials are included.
