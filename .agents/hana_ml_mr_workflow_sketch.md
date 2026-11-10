# hana-ml Workflow Sketch — Material Readiness (MR) with SAP HANA ML

**Purpose**: Reference document showing how MR workflows would use hana-ml once SAP HANA connectivity is established.  
**Status**: SKETCH ONLY — no infrastructure changes, no model training without authorization.  
**Environment Gap**: Your current path is Oracle 12c via OEE PROD DB link; SAP HANA connection must be separately provisioned and authorized.

## Prerequisites (Not Yet Available)

| Requirement | Current State | Required Action |
|-------------|--------------|-----------------|
| SAP HANA instance | Not connected | Provision HANA Cloud or on-prem HANA 2.0+ |
| Connection credentials | N/A | Create user with SELECT + CREATE ANY privileges |
| hana-ml installed | Check pip list | `pip install hana-ml` (part of SAP's Python client SDK) |
| Data in HANA or accessible via DB link | Oracle only | Establish cross-database replication or direct HANA access |

## hana-ml Workflow: MR Readiness Pipeline

### 1. Connection Setup

```python
from hana_ml import connection as hdl_connection
from hana_ml.algorithms.pal import classification, clustering, analytics

conn = hdl_connection.ConnectionContext(
    address='hana-host.example.com',
    port=30015,                  # HANA HDI service port (typical)
    user='HANAML_USER',
    password='...',
    encrypt=True
)
```

### 2. Load MR Data into HANA DataFrame

**Option A: Direct table reference** (data already in HANA via replication):
```python
from hana_ml import dataframe as df

# Reference tables replicated from SAP/S4HANA
shop_orders = df.DataFrame(conn, schema='SAP_SR3', name='SHOP_ORDERS')
material_stock = df.DataFrame(conn, schema='TRACE', name='MV_MATERIAL_STOCK')
orders_detail = df.DataFrame(conn, schema='SAP_SR3', name='E_ORDER_ITEMS@S4')
```

**Option B: Create from Oracle DB link results** (bounded extract → load):
```python
# Extract bounded scope from Oracle, then upload to HANA
oracle_query_result = ...  # via oracle_mes_read_only_query, bounded WHERE clause
import pandas as pd
df_pandas = pd.DataFrame(oracle_query_result)

# Upload to HANA
shop_orders_df = df.create_dataframe_from_pandas(conn, df_pandas, 
                                                   table_name='MR_TEMP_EXTRACT', 
                                                   force=True)
```

### 3. Feature Engineering (HANA-side — no data transfer to Python)

```python
from hana_ml.algorithms.pal.preprocessing import FeatureEngineer

# Create readiness features in-database
fe = FeatureEngineer(conn, method='feature_engineering')

# Add derived columns: stock coverage ratio, days_to_need, urgency_level
fe.add_features(shop_orders, 
                output_table='MR_FEATURES',
                features=[
                    ('ELIGIBLE_STOCK / GAMNG', 'STOCK_COVERAGE_RATIO'),
                    ('NEED_DATE - CURRENT_DATE()', 'DAYS_TO_NEED'),
                    ('CASE WHEN STK_COV < 0.5 THEN 1 ELSE 0 END', 'URGENT_FLAG')
                ])

# Verify output schema
mr_features = df.DataFrame(conn, schema='TRACE', name='MR_FEATURES')
mr_features.head(20).collect()
```

### 4. Training: Random Forest for Readiness Classification

```python
from hana_ml.algorithms.pal.classification import RandomForestClassifier

# Labels: 1 = READY (stock >= demand AND GR received), 0 = SHORTAGE
rf_model = RandomForestClassifier(
    n_estimators=200,           # Number of trees
    max_depth=15,               # Prevent overfitting on small data
    min_samples_split=5,        # Minimum samples per split
    num_trees_parallel=-1       # Auto-detect parallelism
)

rf_model.fit(mr_features, 
             label_column='READINESS_LABEL',  # Ground truth labels
             feature_columns=['GAMNG', 'ELIGIBLE_STOCK', 'GR_COUNT', 'DAYS_TO_NEED'])

# Inspect model (in-memory on HANA — no data transfer needed)
print("Feature importances:")
for feat, imp in rf_model.feature_importance_.items():
    print(f"  {feat}: {imp:.4f}")

print("\nModel metrics:")
train_auc = rf_model.train_evaluation_metrics['AUC']
print(f"  Train AUC: {train_auc:.4f}")
```

### 5. Scoring — Predict Readiness for New Orders

```python
# Score against HANA data (no Python transfer)
predictions = rf_model.score(mr_features, 
                              output_table='MR_PREDICTIONS',
                              probability_columns=['PROB_READY'])

scored_df = df.DataFrame(conn, schema='TRACE', name='MR_PREDICTIONS')
scored_df.collect()  # Only now — bring results to Python for reporting
```

### 6. Clustering — Discover Shortage Profiles (Unsupervised)

```python
from hana_ml.algorithms.pal.clustering import KMeans

# Find natural groupings of orders by material pattern
km = KMeans(n_clusters=5, max_iter=100, n_init=10, tol=0.01)
km.fit(mr_features, feature_columns=['GAMNG', 'ELIGIBLE_STOCK', 'GR_COUNT', 'DAYS_TO_NEED'])

# Assign cluster labels back to data
clustered = df.DataFrame(conn, schema='TRACE', name='MR_CLUSTERS')
clustered.collect()  # Inspect cluster profiles
```

### 7. Anomaly Detection — Flag Unusual Orders

```python
from hana_ml.algorithms.pal.anomaly_detection import IsolationForest

iso_forest = IsolationForest(n_estimators=100, contamination=0.05)
iso_forest.fit(mr_features, feature_columns=['GAMNG', 'ELIGIBLE_STOCK', 'DAYS_TO_NEED'])

anomalies = df.DataFrame(conn, schema='TRACE', name='MR_ANOMALIES')
# Orders with isolation score > threshold → potential hidden shortages
```

## hana-ml PAL Algorithms for MR (Complete List)

| Category | Algorithm | MR Use Case |
|----------|-----------|-------------|
| **Classification** | RandomForestClassifier, DecisionTreeClassifier, LogisticRegression, SVM | READY/SHORTAGE prediction |
| **Regression** | GradientBoostingRegressor, RandomForestsRegressor | Predict demand coverage quantity |
| **Clustering** | KMeans, DBSCAN, OPTICS | Shortage profile discovery |
| **Anomaly Detection** | IsolationForest, OneClassSVM | Hidden shortage detection |
| **Feature Engineering** | FeatureEngineer (HANA-side) | In-database feature creation |
| **Time Series** | Prophet, ARIMA | Demand trend forecasting |
| **Association Rules** | Apriori | Material co-occurrence patterns |

## hana-ml vs. Oracle DBMS_PREDICTIVE_ANALYTICS Comparison

| Dimension | hana-ml PAL/APL | Oracle DBMS_PA |
|-----------|-----------------|---------------|
| **Data location** | In-memory on HANA (fast) | Stays in Oracle (no transfer) |
| **AutoML** | APL provides automated model selection | Manual algorithm selection only |
| **DataFrame API** | Rich `df.DataFrame` abstraction over SQL | Requires manual SQL views |
| **Explainability** | Feature importance, SHAP integration | ATTRIBUTE EXTRACTION only |
| **Scalability** | Parallel HANA execution | Oracle CPU-bound (no parallel) |
| **Setup cost** | Requires HANA instance + hana-ml install | Zero additional infrastructure |
| **Model persistence** | In-memory (session-scoped) or persistent tables | Schema objects in Oracle |

## Migration Path: Oracle → HANA ML

```
Phase 1 (Current): DBMS_PREDICTIVE_ANALYTICS on Oracle
    ├── K-Means clustering for shortage profiles
    └── ATTRIBUTE EXTRACTION for feature importance

Phase 2 (When HANA available): hana-ml PAL migration
    ├── Direct table references in HANA (no data transfer)
    ├── RandomForestClassifier with AUC evaluation
    └── In-database scoring → minimal Python transfer

Phase 3 (Optional): SAP AI Core for production deployment
    └── Deploy model to BTP, expose via REST API for MES integration
```

## Evidence Gates for ML in Production MR

| Gate | Requirement | Status if Missing |
|------|-------------|-------------------|
| Training data provenance | Source + row count + observation date in HANA | UNVERIFIED |
| Feature alignment | Features match current SAP schema version | CANDIDATE — feature drift possible |
| Model freshness | Retrained within last 90 days or on significant schema change | EXPIRED_MODEL |
| Scope completeness | Training data covers all plants/materials of interest | PARTIAL_SCOPE |
| Evaluation metrics | Train/validation/test AUC/accuracy reported | UNVERIFIED (no evaluation) |

## Recommendation for Your Environment

Since SAP HANA connectivity is not yet available, **start with Oracle DBMS_PREDICTIVE_ANALYTICS** (see `oracle_predictive_analytics_for_mr.md`) and document the patterns. When HANA becomes accessible:

1. Replicate a bounded scope of MR data to HANA
2. Run equivalent hana-ml workflows for comparison
3. Promote whichever performs better on your actual production data
4. Document the transition in RAG with evidence (AUC, feature importance, cluster stability)

The Oracle approach provides a solid baseline; the migration path is well-defined and requires no infrastructure changes until HANA is provisioned.
