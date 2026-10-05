-- Read-only full distinct-value checks for small dimensions and planning tables.
-- No raw part/order/line identifiers are selected.

WITH s AS (SELECT DISTINCT part_no FROM trace.mv_finished_good_ps WHERE part_no IS NOT NULL)
SELECT 'MV_FINISHED_GOOD_PS.PART_NO -> MODEL_PROPERTIES.PART_NO' AS mapping,
       COUNT(*) AS source_distinct,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.model_properties m WHERE m.part_no=s.part_no) THEN 1 ELSE 0 END) AS matched_distinct
FROM s;

WITH s AS (SELECT DISTINCT part_no FROM trace.target_fpy WHERE part_no IS NOT NULL)
SELECT 'TARGET_FPY.PART_NO -> MODEL_PROPERTIES.PART_NO' AS mapping,
       COUNT(*) AS source_distinct,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.model_properties m WHERE m.part_no=s.part_no) THEN 1 ELSE 0 END) AS matched_distinct
FROM s;

WITH s AS (SELECT DISTINCT part_no FROM trace.packing_master_list WHERE part_no IS NOT NULL)
SELECT 'PACKING_MASTER_LIST.PART_NO -> MODEL_PROPERTIES.PART_NO' AS mapping,
       COUNT(*) AS source_distinct,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.model_properties m WHERE m.part_no=s.part_no) THEN 1 ELSE 0 END) AS matched_distinct
FROM s;

WITH s AS (SELECT DISTINCT part_no FROM trace.customer_version_master_data WHERE part_no IS NOT NULL)
SELECT 'CUSTOMER_VERSION_MASTER_DATA.PART_NO -> MODEL_PROPERTIES.PART_NO' AS mapping,
       COUNT(*) AS source_distinct,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.model_properties m WHERE m.part_no=s.part_no) THEN 1 ELSE 0 END) AS matched_distinct
FROM s;

WITH s AS (SELECT DISTINCT part_no FROM trace.safety_quantity_smd WHERE part_no IS NOT NULL)
SELECT 'SAFETY_QUANTITY_SMD.PART_NO -> MODEL_PROPERTIES.PART_NO' AS mapping,
       COUNT(*) AS source_distinct,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.model_properties m WHERE m.part_no=s.part_no) THEN 1 ELSE 0 END) AS matched_distinct
FROM s;

WITH s AS (SELECT DISTINCT line_id FROM trace.production_plan_lines WHERE line_id IS NOT NULL)
SELECT 'PRODUCTION_PLAN_LINES.LINE_ID -> LINE.LINE_ID' AS mapping,
       COUNT(*) AS source_distinct,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.line l WHERE l.line_id=s.line_id) THEN 1 ELSE 0 END) AS matched_distinct
FROM s;

WITH s AS (SELECT DISTINCT order_no FROM trace.production_plan_smt WHERE order_no IS NOT NULL)
SELECT 'PRODUCTION_PLAN_SMT.ORDER_NO -> PRODUCTION_PLAN_IFS.ORDER_NO' AS mapping,
       COUNT(*) AS source_distinct,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.production_plan_ifs i WHERE i.order_no=s.order_no) THEN 1 ELSE 0 END) AS matched_distinct
FROM s;

WITH s AS (SELECT DISTINCT order_no,part_no FROM trace.production_plan_smt WHERE order_no IS NOT NULL AND part_no IS NOT NULL)
SELECT 'PRODUCTION_PLAN_SMT.ORDER_NO+PART_NO -> PRODUCTION_PLAN_IFS.ORDER_NO+PART_NO' AS mapping,
       COUNT(*) AS source_pairs,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.production_plan_ifs i WHERE i.order_no=s.order_no AND i.part_no=s.part_no) THEN 1 ELSE 0 END) AS matched_pairs
FROM s;
