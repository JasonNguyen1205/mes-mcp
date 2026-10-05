-- Read-only full-table checks for the small DATA_MI source; no raw barcodes are selected.

SELECT COUNT(*) AS source_rows,
       COUNT(DISTINCT a.barcode) AS source_distinct_barcodes,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.data_ict b
                             WHERE b.barcode = a.barcode) THEN 1 ELSE 0 END) AS barcode_match_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.data_ict b
                             WHERE b.barcode = a.barcode
                               AND b.order_no = a.order_no) THEN 1 ELSE 0 END) AS order_match_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.data_ict b
                             WHERE b.barcode = a.barcode
                               AND b.order_no = a.order_no
                               AND b.part_no = a.part_no) THEN 1 ELSE 0 END) AS order_part_match_rows
FROM trace.data_mi a
WHERE a.barcode IS NOT NULL;

SELECT COUNT(*) AS source_rows,
       COUNT(DISTINCT a.barcode) AS source_distinct_barcodes,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.data_ats b
                             WHERE b.barcode = a.barcode) THEN 1 ELSE 0 END) AS barcode_match_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.data_ats b
                             WHERE b.barcode = a.barcode
                               AND b.order_no = a.order_no) THEN 1 ELSE 0 END) AS order_match_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.data_ats b
                             WHERE b.barcode = a.barcode
                               AND b.order_no = a.order_no
                               AND b.part_no = a.part_no) THEN 1 ELSE 0 END) AS order_part_match_rows
FROM trace.data_mi a
WHERE a.barcode IS NOT NULL;
