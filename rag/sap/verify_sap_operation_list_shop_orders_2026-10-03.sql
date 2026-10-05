-- Read-only validation of the local SAP order/operation snapshots.
-- No order or part identifiers are selected.

SELECT (SELECT COUNT(*) FROM trace.sap_operation_list) AS operation_rows,
       (SELECT COUNT(DISTINCT order_no) FROM trace.sap_operation_list) AS operation_orders,
       (SELECT COUNT(*) FROM trace.sap_shop_orders) AS shop_order_rows,
       (SELECT COUNT(DISTINCT order_no) FROM trace.sap_shop_orders) AS shop_order_distinct_orders
FROM dual;

SELECT COUNT(*) AS operation_rows,
       COUNT(DISTINCT a.order_no) AS operation_distinct_orders,
       COUNT(DISTINCT CASE WHEN b.order_no IS NOT NULL THEN a.order_no END) AS matched_orders
FROM trace.sap_operation_list a
LEFT JOIN trace.sap_shop_orders b ON b.order_no = a.order_no;

SELECT COUNT(*) AS joined_rows,
       COUNT(DISTINCT a.order_no) AS distinct_orders,
       COUNT(DISTINCT a.order_no || CHR(1) || a.operation_no) AS distinct_order_operations,
       SUM(CASE WHEN a.part_no = b.part_no THEN 1 ELSE 0 END) AS part_match_rows,
       SUM(CASE WHEN a.part_no <> b.part_no THEN 1 ELSE 0 END) AS part_mismatch_rows
FROM trace.sap_operation_list a
JOIN trace.sap_shop_orders b ON b.order_no = a.order_no;

SELECT MAX(n) AS max_operations_per_order
FROM (SELECT COUNT(DISTINCT operation_no) AS n
      FROM trace.sap_operation_list GROUP BY order_no);
