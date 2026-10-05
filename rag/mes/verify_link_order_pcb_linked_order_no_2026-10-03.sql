-- Read-only verification of TRACE order relationship candidates.
-- No order identifiers are selected or emitted.

-- 1) Source pair grain and observed fan-out.
SELECT COUNT(*) AS rows_total,
       COUNT(DISTINCT order_no) AS distinct_parent_orders,
       COUNT(DISTINCT child_order_no) AS distinct_child_orders,
       COUNT(DISTINCT order_no || CHR(1) || child_order_no) AS distinct_pairs
FROM trace.link_order_pcb;

SELECT MAX(n) AS max_children_per_parent
FROM (SELECT COUNT(*) AS n FROM trace.link_order_pcb GROUP BY order_no);

SELECT MAX(n) AS max_parents_per_child
FROM (SELECT COUNT(*) AS n FROM trace.link_order_pcb GROUP BY child_order_no);

-- 2) Component-level coverage, both source directions.
SELECT COUNT(*) AS source_rows,
       COUNT(DISTINCT a.order_no) AS source_distinct,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.linked_order_no b
                             WHERE b.order_no = a.order_no) THEN 1 ELSE 0 END) AS matched_rows
FROM trace.link_order_pcb a
WHERE a.order_no IS NOT NULL;

SELECT COUNT(*) AS source_rows,
       COUNT(DISTINCT a.child_order_no) AS source_distinct,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.linked_order_no b
                             WHERE b.linked_order_no = a.child_order_no) THEN 1 ELSE 0 END) AS matched_rows
FROM trace.link_order_pcb a
WHERE a.child_order_no IS NOT NULL;

-- 3) Test full two-column pair direction; reversed mapping is a negative control.
SELECT COUNT(*) AS matched_rows,
       COUNT(DISTINCT a.order_no || CHR(1) || a.child_order_no) AS matched_pairs
FROM trace.link_order_pcb a
JOIN trace.linked_order_no b
  ON b.order_no = a.order_no
 AND b.linked_order_no = a.child_order_no;

SELECT COUNT(*) AS reversed_matched_rows,
       COUNT(DISTINCT a.order_no || CHR(1) || a.child_order_no) AS reversed_matched_pairs
FROM trace.link_order_pcb a
JOIN trace.linked_order_no b
  ON b.linked_order_no = a.order_no
 AND b.order_no = a.child_order_no;

-- 4) Profile the target relation: it is broader than the LINK_ORDER_PCB subset.
SELECT COUNT(*) AS target_rows,
       COUNT(DISTINCT order_no) AS distinct_orders,
       COUNT(DISTINCT linked_order_no) AS distinct_linked_orders,
       COUNT(DISTINCT order_no || CHR(1) || linked_order_no) AS distinct_pairs
FROM trace.linked_order_no;

SELECT COUNT(*) AS duplicate_pair_groups
FROM (SELECT order_no, linked_order_no
      FROM trace.linked_order_no
      GROUP BY order_no, linked_order_no
      HAVING COUNT(*) > 1);

SELECT MAX(n) AS max_children_per_order
FROM (SELECT COUNT(DISTINCT linked_order_no) AS n
      FROM trace.linked_order_no GROUP BY order_no);

SELECT MAX(n) AS max_parents_per_linked_order
FROM (SELECT COUNT(DISTINCT order_no) AS n
      FROM trace.linked_order_no GROUP BY linked_order_no);

-- 5) Check whether unmatched source pairs have either component elsewhere.
SELECT COUNT(*) AS unmatched_pairs,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.linked_order_no b
                             WHERE b.order_no = a.order_no) THEN 1 ELSE 0 END) AS parent_component_present,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.linked_order_no b
                             WHERE b.linked_order_no = a.child_order_no) THEN 1 ELSE 0 END) AS child_component_present
FROM trace.link_order_pcb a
WHERE NOT EXISTS (SELECT 1 FROM trace.linked_order_no b
                  WHERE b.order_no = a.order_no
                    AND b.linked_order_no = a.child_order_no);
