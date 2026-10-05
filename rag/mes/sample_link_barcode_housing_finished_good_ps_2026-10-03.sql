-- Read-only block sample of housing serials against current finished-good rows.
-- No raw identifiers or BLOBs are selected.
WITH h AS (
  SELECT friwo_barcode, customer_barcode, order_no, part_no
  FROM trace.link_barcode_housing SAMPLE BLOCK (0.1) SEED (20261003)
  WHERE friwo_barcode IS NOT NULL AND ROWNUM <= 5000
)
SELECT COUNT(*) AS sample_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p
                             WHERE p.internal_barcode = h.friwo_barcode) THEN 1 ELSE 0 END) AS friwo_to_fg_internal_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p
                             WHERE p.barcode = h.customer_barcode) THEN 1 ELSE 0 END) AS customer_to_fg_barcode_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p
                             WHERE p.serial_number = h.customer_barcode) THEN 1 ELSE 0 END) AS customer_to_fg_serial_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p
                             WHERE p.internal_barcode = h.friwo_barcode
                               AND p.barcode = h.customer_barcode) THEN 1 ELSE 0 END) AS both_same_fg_row,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p
                             WHERE p.internal_barcode = h.friwo_barcode
                               AND p.barcode = h.customer_barcode
                               AND p.order_no = h.order_no) THEN 1 ELSE 0 END) AS both_order_match,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p
                             WHERE p.internal_barcode = h.friwo_barcode
                               AND p.barcode = h.customer_barcode
                               AND p.part_no = h.part_no) THEN 1 ELSE 0 END) AS both_part_match,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p
                             WHERE p.internal_barcode = h.friwo_barcode
                               AND p.barcode = h.customer_barcode
                               AND p.order_no IS NULL) THEN 1 ELSE 0 END) AS fg_order_null_rows
FROM h;
