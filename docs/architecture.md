# Architecture

```mermaid
flowchart LR
    A[NYC TLC Parquet or synthetic CSV] --> B[Download / local generator]
    B --> C[Schema normalization]
    C --> D[Data-quality classification]
    D -->|Accepted| E[(SQLite fact_trip)]
    D -->|Rejected| F[Rejection CSV]
    E --> G[Four SQL marts]
    G --> H[CSV analytics exports]
    H --> I[Offline portfolio SVGs]
    J[Live-load manifest] --> B
```

The live path stores each official TLC month as a separate raw Parquet file and uses manifest entries to avoid unnecessary repeat work after verifying warehouse row counts. Downloads are completed to temporary files before replacing their destination. A month’s fact rows are replaced in a SQLite transaction. SQL view/CSV publication and manifest writes are separate operations, so full crash-safe multi-artifact atomicity is outside this portfolio demo.

The synthetic path generates 500 fictional trip rows and test zones, uses the same normalization/validation/SQLite/SQL code, and requires no network service. The preview script isolates runtime output in temporary storage and only compares the committed synthetic report and SVGs.
