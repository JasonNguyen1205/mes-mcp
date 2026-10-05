-- Read-only aggregate checks for LINECONTROL event order identifiers.
-- ORDER_ID is NUMBER; compare its character rendering to TRACE order strings.
WITH e AS (
  SELECT order_id, COUNT(*) AS event_rows
  FROM linecontrol.line_events
  WHERE order_id IS NOT NULL
  GROUP BY order_id
), h AS (
  SELECT order_no, COUNT(*) AS history_rows, COUNT(DISTINCT part_no) AS parts
  FROM trace.shop_order_history
  GROUP BY order_no
)
SELECT COUNT(*) AS event_order_ids,
       SUM(e.event_rows) AS event_rows,
       COUNT(CASE WHEN h.order_no IS NOT NULL THEN 1 END) AS matched_order_ids,
       SUM(CASE WHEN h.order_no IS NOT NULL THEN e.event_rows ELSE 0 END) AS matched_event_rows,
       COUNT(CASE WHEN h.parts > 1 THEN 1 END) AS matched_orders_multi_part,
       MAX(h.history_rows) AS max_hist_rows_match,
       MAX(h.parts) AS max_parts_per_matched_order
FROM e LEFT JOIN h ON h.order_no = TO_CHAR(e.order_id);

WITH e AS (
  SELECT DISTINCT TO_CHAR(order_id) AS order_text
  FROM linecontrol.line_events
  WHERE order_id IS NOT NULL
)
SELECT COUNT(*) AS event_order_ids,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.master_production_schedule m WHERE m.order_no=e.order_text) THEN 1 END) AS mps_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.production_plan_ifs p WHERE p.order_no=e.order_text) THEN 1 END) AS ifs_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM linecontrol.line_last_state l WHERE l.order_no=e.order_text) THEN 1 END) AS last_state_matches
FROM e;

SELECT COUNT(*) AS shop_history_rows,
       COUNT(DISTINCT order_no) AS distinct_order_no,
       COUNT(CASE WHEN order_no IS NULL THEN 1 END) AS null_order_no_rows
FROM trace.shop_order_history;
