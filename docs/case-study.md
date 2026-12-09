# Case study — Reliable monthly taxi-data ingestion and operational analytics

## Business problem

A recurring public mobility feed contains multiple months of trip data, changing optional fields, and records that violate operational quality thresholds. Analysts need stable daily and zone-level views; engineers need to understand why rows are rejected and recover safely if a monthly reload fails.

This is an **independent engineering demonstration**, not a commissioned NYC TLC deployment or a production claim. All portfolio visuals and example values are **synthetic/offline**.

## Solution

1. Ingest a configured monthly Parquet source, or generate a synthetic dataset locally without network access.
2. Standardize trip columns, timestamps and optional CBD congestion fees.
3. Classify bad rows with explainable reject reasons and retain accepted rows.
4. Store canonical rows in SQLite, replacing a month within a transaction so failed inserts roll back.
5. Verify prior completed months against the manifest and warehouse rather than treating JSON metadata alone as proof.
6. Materialize SQL marts covering daily KPIs, hourly demand, pickup zones and route performance.
7. Export CSVs plus a reproducible case-study report and SVG charts from the actual offline pipeline.

## Reproducible evidence

The published [synthetic report](../examples/portfolio_summary.json) is produced by `scripts/build_portfolio_preview.py` using the **actual Python/SQLite pipeline**, not manually invented chart values.

| Verified offline metric | Value |
|---|---:|
| Generated source trip rows | 500 |
| Accepted after quality checks | 497 |
| Rejected with reasons | 3 |
| SQLite trip fact rows | 497 |
| Rows represented by each SQL mart | 497 |

Invalid fixture cases: negative distance, dropoff before pickup, and implausibly large total. The recorded rejections are visible in the generated quality summary.

![Synthetic quality results](assets/taxi-batch-quality-synthetic.svg)

[Hourly pickup demand (synthetic)](assets/taxi-hourly-demand-synthetic.svg) · [Top pickup zones (synthetic)](assets/taxi-top-zones-synthetic.svg)

## Engineering decisions and test evidence

- **Compatibility:** The data model tolerates older files without the post-2025 CBD fee column, assigning an explicit zero default when it is absent.
- **Data quality:** Non-finite required metrics are rejected. Existing business thresholds are unchanged.
- **Transactional month replacement:** A failed SQLite insert restores that month's previous fact rows. The warehouse is not a distributed transaction across output files.
- **Source file safety:** Downloads write to a same-directory temporary file, then rename after a complete non-empty response.
- **Manifest checks:** Reprocessing occurs if the saved source or warehouse month is missing or the persisted row count disagrees.
- **Analytical keys:** Routes retain pickup and dropoff **numeric location IDs**, preventing equal display names from merging distinct zones.

The regression suite uses local files, simulated downloads and real SQLite transactions. The published case-study charts can be regenerated exactly with `--write` and checked with `--verify`.

## What this would deliver for a client

A similar assignment could produce a small controlled batch ingestion service, versioned ingestion contract, rejected-record monitoring, recovery procedures, SQL reports and a reproducible operational handover. These are **capabilities demonstrated by code**, not measured client outcomes or endorsements.

## Production limitations

The live TLC downloader and Parquet reader have not been exercised against the publisher in this validation. Real months can exceed available memory because pandas reads entire Parquet datasets. SQL query/CSV publication and manifest updates are not a single atomic transaction with the SQLite commit; concurrent multi-process loads, crash-safe publication, schemas beyond Yellow Taxi, driver/location privacy, data license review, automated scheduling, cloud deployment, monitoring and backfills would require further engineering.

No external API calls, cloud services, GitHub Actions or paid tools were used to generate the portfolio evidence.
