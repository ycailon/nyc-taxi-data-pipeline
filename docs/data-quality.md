# Data quality rules

The pipeline rejects rows when:

- pickup/dropoff timestamps cannot be parsed;
- dropoff is not after pickup;
- trip duration exceeds the configured limit;
- trip distance is missing, non-finite, negative or beyond the configured limit;
- fare or total amount is missing or non-finite;
- fare or total amount is negative;
- total amount is implausibly high;
- pickup/dropoff taxi-zone IDs are missing, fractional, or outside the configured integer range.

Rejected records are exported separately with a reason. They are not silently deleted. Optional fee fields absent in historical files retain their documented default values; the value is not evidence of a genuinely zero fee in the original source.

The quality gate is deterministic and threshold-based, not an anomaly detector or a guarantee of TLC source accuracy. All current portfolio charts use a reproducible synthetic fixture.
