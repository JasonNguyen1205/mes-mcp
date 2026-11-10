# Oracle DBMS_PREDICTIVE_ANALYTICS — Material Readiness (MR) Workflows

**Source**: Oracle Database 12c PL/SQL Packages and Types Reference  
**Environment**: OEE PROD at `10.100.10.80:1521/OEE`, user `ro_user`  
**Authorization**: READ-ONLY — no schema creation, table write, or production mutation

## Why DBMS_PREDICTIVE_ANALYTICS for MR

- **Zero infrastructure cost** — runs inside your existing Oracle 12c connection
- **No external dependencies** — no HANA instance, no hana-ml library installation
- **In-database execution** — data never leaves the database; results returned to Python client
- **Production-ready patterns**: ANOMALY DETECTION, ATTRIBUTE EXTRACTION, CLUSTERING, FEATURE EXTRACTION, FILTERING, MODEL BUILDING, PREDICTION, SCORING

## MR Workflow: Clustering (K-Means) — Identify Shortage Profiles

### Goal: Cluster orders by shortage pattern to identify common material readiness failure modes

```sql
-- Step 1: Prepare data view for clustering (bounded scope)
CREATE VIEW v_mr_clustering_data AS
SELECT 
    so.AUFNR,
    so.MATNR,
    so.WERK,
    so.NEED_DATE,
    GAMNG,                          -- Required qty
    NVL(stock_eligible.ELIGIBLE_QTY, 0) AS ELIGIBLE_STOCK,
    GR_COUNT,                       -- Count of eligible goods receipts
    DAYS_BEFORE_NEED                -- Days from today to NEED_DATE
FROM SAP_SR3.SAPSR3.SHOP_ORDERS@S4 so
LEFT JOIN (
    SELECT MATNR, WERK, SUM(CASE WHEN ... THEN QTY ELSE 0 END) AS ELIGIBLE_QTY
    FROM MV_MATERIAL_STOCK 
    WHERE STATUS = 'UNRESTRICTED'
    GROUP BY MATNR, WERK
) stock_eligible ON so.MATNR = stock_eligible.MATNR AND so.WERK = stock_eligible.WERK
LEFT JOIN (
    SELECT AUFNR, COUNT(*) AS GR_COUNT
    FROM MV_MATERIAL_ISSUE 
    WHERE MOVETYPE IN ('101','261')
    GROUP BY AUFNR
) gr ON so.AUFNR = gr.AUFNR
WHERE SO.NEED_DATE >= TRUNC(SYSDATE - 30) AND SO.NEED_DATE <= TRUNC(SYSDATE + 90);

-- Step 2: Run K-Means clustering (k=5 clusters typical for MR patterns)
BEGIN
    DBMS_PREDICTIVE_ANALYTICS.CLUSTERING(
        data_table_name   => 'V_MR_CLUSTERING_DATA',
        case_id_column_name => 'AUFNR',
        target_type       => NULL,  -- Unsupervised clustering
        case_group_columns => ARRAY['WERK'],  -- Group by plant
        output_view_name  => 'MR_CLUSTERS',
        num_clusters      => 5);
END;

-- Step 3: Analyze cluster distributions
SELECT CLUSTER_ID(CRDT_ML_MODEL_1024@v_mr_clustering_data) AS CLUSTER,
       COUNT(*) AS ORDER_COUNT,
       AVG(GAMNG) AS AVG_DEMAND_QTY,
       AVG(ELIGIBLE_STOCK) AS AVG_STOCK,
       AVG(DAYS_BEFORE_NEED) AS AVG_DAYS_TO_NEED
FROM MR_CLUSTERS 
GROUP BY CLUSTER_ID ORDER BY 1;
```

### Expected Cluster Types (domain knowledge)

| Cluster | Pattern | Interpretation |
|---------|---------|----------------|
| 0 | High qty, high stock, low days | **READY** — material available on time |
| 1 | High qty, zero stock, high days | **EARLY SHORTAGE** — discoverable early for intervention |
| 2 | Low qty, partial stock, medium days | **PARTIAL READINESS** — needs attention but not critical |
| 3 | Variable qty, no GR history | **UNVERIFIED** — insufficient supply evidence |
| 4 | High qty, low stock, critical days | **CRITICAL SHORTAGE** — immediate intervention required |

## MR Workflow: Prediction (Classification) — READY vs. SHORTAGE

### Goal: Predict readiness status from features (quantity, stock, GR count, time to need)

```sql
-- Training data: orders with KNOWN readiness outcome (labels = 1=READY, 0=SHORTAGE)
CREATE VIEW v_mr_training_data AS
SELECT 
    so.AUFNR, so.MATNR, so.WERK, GAMNG, NEED_DATE,
    NVL(stock_eligible.ELIGIBLE_QTY, 0) AS ELIGIBLE_STOCK,
    GR_COUNT,
    CASE WHEN stock_eligible.ELIGIBLE_QTY >= GAMNG 
         AND days_to_need <= 14 THEN 1 ELSE 0 END AS READINESS_LABEL
FROM SAP_SR3.SHOP_ORDERS@S4 so
-- ... joins as above ...;

-- Train classification model using Oracle's built-in algorithms
BEGIN
    DBMS_PREDICTIVE_ANALYTICS.BUILD_MODEL(
        data_table_name   => 'V_MR_TRAINING_DATA',
        target_column     => 'READINESS_LABEL',
        algorithm         => DBMS_PREDICTIVE_ANALYTICS.ALGO_RANDOM_FOREST,  -- or LOGISTIC_REGRESSION
        case_id_column    => 'AUFNR',
        case_group_col    => NULL,
        case_group_type   => NULL);
END;

-- Score (predict) on new orders
SELECT AUFNR, MATNR, GAMNG, ELIGIBLE_STOCK, GR_COUNT,
       PREDICTION(CRDT_ML_MODEL_1024@v_mr_training_data) AS PREDICTED_STATUS,
       PROBABILITIES(3, 576568974@v_mr_training_data) AS READINESS_PROBABILITY
FROM V_MR_CLUSTERING_DATA;
```

### Oracle Algorithms Available for MR Classification

| Algorithm | Best For | Notes |
|-----------|----------|-------|
| `ALGO_RANDOM_FOREST` | Multi-class readiness, feature importance | Robust to outliers |
| `ALGO_LOGISTIC_REGRESSION` | Binary READY/SHORTAGE | Interpretable coefficients |
| `ALGO_SUPPORT_VECTOR_MACHINES` | Non-linear boundaries | Better for complex patterns |
| `ALGO_NEURAL_NETWORK` | Complex multi-feature interactions | Requires more training data |

## MR Workflow: Anomaly Detection — Find Unusual Orders

### Goal: Detect orders with material patterns that deviate from normal readiness profiles

```sql
-- Identify orders whose feature vectors are anomalous (potential hidden shortages)
SELECT * FROM V_MR_ANOMALY_DATA;  -- View created by BUILD_MODEL

-- Score for anomalies
SELECT AUFNR, MATNR, GAMNG, ANOMALY_SCORE(CRDT_ML_MODEL_1024@v_mr_training_data) AS ANOMALY_SCORE,
       CASE 
           WHEN ANOMALY_SCORE > 3 THEN 'HIGH_ANOMALY'
           WHEN ANOMALY_SCORE > 1.5 THEN 'MODERATE_ANOMALY'
           ELSE 'NORMAL'
       END AS RISK_LEVEL
FROM V_MR_CLUSTERING_DATA;
```

## MR Workflow: Attribute Extraction — Identify Key Readiness Drivers

### Goal: Discover which features most strongly predict material readiness (feature importance)

```sql
-- Extract attribute importance from trained model
SELECT ATTRIBUTE_NAME, ATTRIBUTE_VALUE, IMPORTANCE
FROM V_MR_ATTR_EXTR_DATA
ORDER BY IMPORTANCE DESC;
```

**Expected top drivers for MR**: ELIGIBLE_STOCK ratio, GR_COUNT, DAYS_BEFORE_NEED, WERK (plant), MATNR category.

## Practical Implementation Notes

### Feature Engineering Recommendations

| Feature | Source Table | Description |
|---------|-------------|-------------|
| `ELIGIBLE_STOCK` | MV_MATERIAL_STOCK | Unrestricted + quality-release stock by plant/MATNR/WERK |
| `GR_COUNT` | MV_MATERIAL_ISSUE / PO history | Count of confirmed goods receipts for component |
| `DAYS_BEFORE_NEED` | NEED_DATE - SYSDATE | Urgency indicator |
| `STOCK_TO_DEMAND_RATIO` | ELIGIBLE_STOCK / GAMNG | Coverage ratio — key readiness signal |
| `RECENT_GR_TRENDS` | Last 7 days GR count per component | Acceleration/deceleration signal |

### Bounded Query Constraints (per your policy)

- Always use `WHERE NEED_DATE BETWEEN ... AND ...` to bound scope
- Limit training data to `ROWNUM <= 10000` or keyset pagination for large views
- Never train on the full SAP_SHOP_ORDERS table without explicit authorization
- Record model version, training date, and data scope in RAG after each run

### Python Client Pattern (via oracle_mes_read_only_query)

```python
# Pseudocode — execute via your MES MCP tool:
oracle_query(
    sql=f"""
        BEGIN 
            DBMS_PREDICTIVE_ANALYTICS.CLUSTERING(
                data_table_name => 'V_MR_CLUSTERING_DATA',
                case_id_column_name => 'AUFNR',
                num_clusters      => 5);
        END;
    """,
    timeout_ms=30000,
    auto_commit=False  # Production read-only — no DDL without auth
)
```

## Evidence Gates for MR Predictions

| Gate | Requirement | Status if Missing |
|------|-------------|-------------------|
| Training data provenance | Source table + row count + observation date | UNVERIFIED |
| Feature alignment | Features match current SAP schema | CANDIDATE — feature drift possible |
| Model freshness | Model trained within last 90 days | EXPIRED_MODEL (retrain required) |
| Scope completeness | Training data covers all plants/materials of interest | PARTIAL_SCOPE |

## Limitations vs. hana-ml PAL/APL

1. **No AutoML** — must select algorithm manually; no automated model selection like SAP APL
2. **No in-memory DataFrame operations** — all data stays in Oracle, not transferred to Python
3. **Feature engineering requires SQL views** — more manual setup than hana-ml's `DataFrame` abstraction
4. **Model persistence** — models created via DBMS_PREDICTIVE_ANALYTICS are schema objects; must be dropped and recreated for retraining
5. **No SHAP/explainability** — use ATTRIBUTE EXTRACTION for importance only

## Recommendation

For your current environment (Oracle 12c, no HANA), start with:
- **DBSCAN/K-Means clustering** → discover shortage profiles from historical orders
- **ATTRIBUTE EXTRACTION** → validate which features drive readiness
- **ANOMALY DETECTION** → flag unusual orders that may have hidden shortages

Promote to hana-ml PAL/APL only when SAP HANA connectivity is established. The Oracle models provide a solid baseline; the transition path is clear once you can move data to HANA for in-database ML operations.
