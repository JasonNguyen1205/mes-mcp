-- Read-only logical barcode-key verification. No raw barcode values are selected.

SELECT COUNT(*) AS source_rows,
       COUNT(DISTINCT a.barcode) AS source_distinct_barcodes,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.barcode b
                             WHERE b.barcode = a.barcode) THEN 1 ELSE 0 END) AS matched_rows,
       SUM(CASE WHEN NOT EXISTS (SELECT 1 FROM trace.barcode b
                                 WHERE b.barcode = a.barcode) THEN 1 ELSE 0 END) AS unmatched_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.barcode b
                             WHERE b.barcode = a.barcode
                               AND b.order_no = a.order_no) THEN 1 ELSE 0 END) AS order_match_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.barcode b
                             WHERE b.barcode = a.barcode
                               AND b.order_no = a.order_no
                               AND b.part_no = a.part_no) THEN 1 ELSE 0 END) AS order_part_match_rows
FROM trace.finished_good_tr a
WHERE a.barcode IS NOT NULL;

SELECT COUNT(*) AS duplicate_groups,
       SUM(n - 1) AS duplicate_extra_rows,
       MAX(n) AS max_rows_per_barcode
FROM (SELECT COUNT(*) AS n
      FROM trace.finished_good_tr
      WHERE barcode IS NOT NULL
      GROUP BY barcode
      HAVING COUNT(*) > 1);

-- Negative control: BARCODE_ID is generated independently by separate triggers/sequences.
SELECT COUNT(*) AS id_join_rows,
       SUM(CASE WHEN a.barcode = b.barcode THEN 1 ELSE 0 END) AS same_barcode_rows,
       SUM(CASE WHEN a.order_no = b.order_no THEN 1 ELSE 0 END) AS same_order_rows,
       SUM(CASE WHEN a.part_no = b.part_no THEN 1 ELSE 0 END) AS same_part_rows
FROM trace.finished_good_tr a
JOIN trace.barcode b ON b.barcode_id = a.barcode_id;
