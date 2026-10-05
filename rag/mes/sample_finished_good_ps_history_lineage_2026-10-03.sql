-- Read-only bounded lineage samples. No raw barcode values or BLOBs are selected.

WITH h AS (
  SELECT barcode_id, barcode, order_no, part_no
  FROM trace.finished_good_ps_history
  WHERE barcode_id IS NOT NULL AND ROWNUM <= 1000
)
SELECT COUNT(*) AS sample_rows,
       COUNT(DISTINCT h.barcode_id) AS distinct_ids,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p
                             WHERE p.barcode_id = h.barcode_id) THEN 1 ELSE 0 END) AS id_match_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p
                             WHERE p.barcode_id = h.barcode_id
                               AND p.barcode = h.barcode) THEN 1 ELSE 0 END) AS id_barcode_match_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p
                             WHERE p.barcode_id = h.barcode_id
                               AND p.order_no = h.order_no
                               AND p.part_no = h.part_no) THEN 1 ELSE 0 END) AS id_order_part_match_rows
FROM h;

WITH p AS (
  SELECT barcode_id, barcode, order_no, part_no
  FROM trace.finished_good_ps
  WHERE barcode_id IS NOT NULL AND ROWNUM <= 1000
)
SELECT COUNT(*) AS sample_rows,
       COUNT(DISTINCT p.barcode_id) AS distinct_ids,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps_history h
                             WHERE h.barcode_id = p.barcode_id) THEN 1 ELSE 0 END) AS id_match_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps_history h
                             WHERE h.barcode_id = p.barcode_id
                               AND h.barcode = p.barcode) THEN 1 ELSE 0 END) AS id_barcode_match_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps_history h
                             WHERE h.barcode_id = p.barcode_id
                               AND h.order_no = p.order_no
                               AND h.part_no = p.part_no) THEN 1 ELSE 0 END) AS id_order_part_match_rows
FROM p;
