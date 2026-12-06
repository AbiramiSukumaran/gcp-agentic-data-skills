# BigQuery 4-Part `P.C.N.T.` Joins, Time Travel Audits & AWS Federation Notes

## 1. Zero-Copy 4-Part `P.C.N.T.` Naming Convention

Query any Apache Iceberg table registered in a BigLake Iceberg REST Catalog directly from BigQuery with zero ETL copies:

```sql
SELECT
  i.<join_key>,
  i.<iceberg_metric>,
  b.<bq_dimension>
FROM `<PROJECT_ID>.<CATALOG_ID>.<NAMESPACE>.<ICEBERG_TABLE>` AS i
INNER JOIN `<PROJECT_ID>.<BQ_DATASET>.<BQ_TABLE>` AS b
  ON i.<join_key> = b.<join_key>
LIMIT 100;
```

> **Requirement:** Both the BigQuery dataset and the BigLake catalog/GCS bucket must share the same location (e.g., `US` ↔ `us`, `EU` ↔ `eu`, or matching single region).

---

## 2. Snapshot Time Travel Audit Template (`v1` vs. Current)

Copy `<SNAPSHOT_TIMESTAMP_UTC>` or `<SNAPSHOT_ID>` from `scripts/inspect_iceberg_vended.py`:

```sql
WITH historical_snapshot AS (
  SELECT
    <group_key>,
    COUNT(*) AS row_count,
    ROUND(SUM(<metric_col>), 2) AS metric_total
  FROM `<PROJECT_ID>.<CATALOG_ID>.<NAMESPACE>.<ICEBERG_TABLE>`
    FOR SYSTEM_TIME AS OF TIMESTAMP '<YYYY-MM-DD HH:MM:SS UTC>'
    -- Alternative: FOR SYSTEM_VERSION AS OF <SNAPSHOT_ID>
  GROUP BY <group_key>
),
current_snapshot AS (
  SELECT
    <group_key>,
    COUNT(*) AS row_count,
    ROUND(SUM(<metric_col>), 2) AS metric_total
  FROM `<PROJECT_ID>.<CATALOG_ID>.<NAMESPACE>.<ICEBERG_TABLE>`
  GROUP BY <group_key>
)
SELECT
  COALESCE(h.<group_key>, c.<group_key>) AS <group_key>,
  h.row_count AS before_rows,
  c.row_count AS current_rows,
  (c.row_count - h.row_count) AS rows_delta,
  h.metric_total AS before_total,
  c.metric_total AS current_total,
  ROUND(c.metric_total - h.metric_total, 2) AS metric_delta
FROM historical_snapshot AS h
FULL OUTER JOIN current_snapshot AS c
  ON h.<group_key> = c.<group_key>
ORDER BY ABS(metric_delta) DESC;
```

---

## 3. Governed View Bridging Iceberg → Knowledge Catalog

Publish a native BigQuery view over a BigQuery + Iceberg join so downstream BI tools and Knowledge Catalog (`LookupContext`) share one governed entry point:

```sql
CREATE OR REPLACE VIEW `<PROJECT_ID>.<BQ_DATASET>.v_<governed_view_name>`
OPTIONS (
  description = 'Governed zero-copy view joining native BigQuery tables with BigLake Apache Iceberg tables.'
) AS
SELECT
  ...
FROM `<PROJECT_ID>.<CATALOG_ID>.<NAMESPACE>.<ICEBERG_TABLE>` AS i
INNER JOIN `<PROJECT_ID>.<BQ_DATASET>.<BQ_TABLE>` AS b
  ON i.<join_key> = b.<join_key>;
```

---

## 4. Cross-Cloud AWS Glue / S3 Federation Note

BigQuery Omni and BigLake Cross-Cloud Catalog Federation require **per-project AWS IAM Role OIDC trust policies** (`accounts.google.com:sub`) pointing at the user's own AWS account and Glue catalog. Anonymous access to shared public S3 buckets is **not** supported.
