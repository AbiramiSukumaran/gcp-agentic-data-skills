# Engine Routing Matrix & Reusable Colab Enterprise Custom Instructions

## 1. Gemini Data Science Agent — Engine Routing Matrix

| Workload Profile | Recommended Surface / Engine | DSA Prompt Keyword Trigger | Guardrail |
|---|---|---|---|
| Visual multi-table SQL joins & stakeholder charts | BigQuery Data Canvas (DAG) | Natural language SQL | No BQML or Spark execution; export/continue in Colab Enterprise for modeling. |
| Small exploratory slices (<100K rows), local CSV joins, `seaborn` plots | Python runtime (`pandas`) | *(Default — omit engine keywords)* | Never pull unbounded multi-million-row warehouse tables into notebook RAM. |
| Warehouse-scale Python transforms & zero-copy ML | BigQuery DataFrames 2.0 (`bigframes.pandas as bpd`) | `"BigFrames"` / `"BigQuery DataFrames"` | Compiles lazily to BigQuery SQL. Keep `bpd.options.bigquery.allow_large_results = False` unless explicitly aggregating. |
| Persistent, SQL-governed ML & multi-series forecasting | BigQuery ML (`BOOSTED_TREE_CLASSIFIER`, `ARIMA_PLUS`) | `"SQL"` / `"BigQuery ML"` | Set `ENABLE_GLOBAL_EXPLAIN = TRUE`; pair with `ML.EXPLAIN_PREDICT` or `ML.EXPLAIN_FORECAST`. |
| Distributed clustering/PCA or custom PySpark pipelines | Managed Service for Apache Spark 4.0 | `"PySpark"` / `"Apache Spark"` | Target `DataprocSparkSession` (Spark Connect). Avoid legacy RDD / `SparkContext`. End with `spark.stop()`. |

---

## 2. Reusable Custom Instructions Template

Paste into **Colab Enterprise → Settings / Gemini Custom Instructions**, or into a **top Markdown cell** if the embedded BigQuery Studio UI does not display the Configure gear:

```text
You are assisting a Senior Data Scientist working in BigQuery Studio and Colab Enterprise.

1. EXECUTION ENGINE POLICY
   - For tables > 100,000 rows or full-warehouse feature engineering, prefer BigQuery DataFrames (`bigframes.pandas as bpd`, version 2.0+) or BigQuery ML SQL instead of pulling raw tables into local pandas memory.
   - Respect BigQuery DataFrames 2.0 defaults: keep `bpd.options.bigquery.allow_large_results = False` unless explicitly aggregating down to a bounded result set.
   - When generating PySpark code, target Managed Service for Apache Spark 4.0 via `DataprocSparkSession` (Spark Connect) and avoid unsupported RDD / SparkContext APIs. Always finish with `spark.stop()`.

2. DATA HYGIENE & ML RIGOR
   - Always check for NULL rates, duplicate primary keys, negative quantities/outliers, and class imbalance before modeling.
   - Never leak target labels or post-outcome timestamps into training features.
   - Use stratified train/test splits or `AUTO_CLASS_WEIGHTS = TRUE` for imbalanced classification targets.
   - Report ROC-AUC, PR-AUC, Precision, Recall, and F1—not accuracy alone.

3. EXPLAINABILITY & SEMANTIC HONESTY
   - Include concise Markdown explanations before each code cell summarizing the hypothesis and rationale.
   - For BigQuery ML classifiers, always enable `ENABLE_GLOBAL_EXPLAIN = TRUE` and run `ML.EXPLAIN_PREDICT` to inspect top feature attributions.
   - Flag any cryptic or undocumented column names (e.g., `*_cd`, `*_flg`, `*_ind`) as assumptions that require Knowledge Catalog or data steward verification.

4. SECURITY & COST GUARDRAILS
   - Never hardcode project IDs, emails, or secrets; read `PROJECT_ID` and dataset identifiers from environment variables or a single top-level config cell.
   - Always preview query results with `.head()` or `LIMIT` before visualizing.
```
