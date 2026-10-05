-- Read-only bounded sample of panel backup records against current panel links.
-- No raw barcode values are selected.
WITH b AS (
  SELECT panel_id, panel_barcode, panel_barcode2, pcb_barcode, date_of_link
  FROM trace.link_barcode_panel_backup
  WHERE pcb_barcode IS NOT NULL AND ROWNUM <= 100
)
SELECT COUNT(*) AS sample_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.link_barcode_panel p
                             WHERE p.pcb_barcode = b.pcb_barcode) THEN 1 ELSE 0 END) AS pcb_match_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.link_barcode_panel p
                             WHERE p.pcb_barcode = b.pcb_barcode
                               AND p.panel_id = b.panel_id) THEN 1 ELSE 0 END) AS pcb_id_match_rows,
       SUM(CASE WHEN EXISTS (SELECT 1 FROM trace.link_barcode_panel p
                             WHERE p.pcb_barcode = b.pcb_barcode
                               AND p.panel_barcode = b.panel_barcode
                               AND p.panel_barcode2 = b.panel_barcode2) THEN 1 ELSE 0 END) AS panel_codes_match_rows
FROM b;
