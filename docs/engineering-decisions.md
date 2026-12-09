# Engineering decisions

## Monthly partitions instead of one giant file

TLC publishes the source by month, so the raw layer keeps monthly partitions. It makes retries and backfills easier and avoids rebuilding the entire dataset when only one month changes. The current Python implementation loads a complete monthly input into memory; streaming and chunk processing are not yet implemented.

## Manifest-backed idempotency with warehouse checks

Successful live loads are recorded in `data/manifest.json`. Before skipping a month, the pipeline checks the source file and confirms that SQLite fact-table row count matches the manifest. The manifest itself is written by a same-directory temporary file and rename, guarding against ordinary interrupted writes; it remains possible for a crash after the database commit and before manifest update to leave inconsistent status, in which case rerunning will reprocess the month.

## Schema normalization before loading

TLC has changed fields over time. The canonical model includes optional/newer fields and applies controlled defaults when an older source file legitimately does not have them. In particular, `cbd_congestion_fee` may be absent in earlier datasets and defaults to zero for demonstration/compatibility.

## Keep rejected records

Invalid trip timestamps, non-finite financial metrics and invalid zone IDs are rejected with diagnostic reasons. The synthetic preview uses the actual rejected CSV to count rejection classes.

## Transactional monthly replacement

A month is deleted and its new accepted rows inserted inside one SQLite transaction, without intermediate pandas `to_sql` commits. Failed inserts restore the previous month's fact rows. Zone dimension replacement, SQL view creation, CSV outputs, manifest update and download publication are not a single cross-artifact transaction; for production, introduce a staged generation/release mechanism and concurrent-load coordination.

## Distinct route identifiers

The route mart groups on `pickup_location_id` and `dropoff_location_id`, alongside readable zone labels. Two distinct taxi-zone IDs can share a display name; names alone are not a safe grouping key.

## SQLite for the portfolio

The implementation demonstrates indexed facts, dimension joins and analytical SQL without a database-server dependency. A future production target can use PostgreSQL or a managed data warehouse, but those adapters have not been tested or claimed here.
