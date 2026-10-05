-- Read-only large-table relationship checks. Samples are bounded; no raw identifiers returned.

-- Finished-good history against current finished-good and transaction rows.
WITH h AS (
  SELECT barcode, order_no, part_no
  FROM trace.finished_good_ps_history SAMPLE BLOCK (1) SEED (20261003)
  WHERE barcode IS NOT NULL AND ROWNUM <= 5000
)
SELECT COUNT(*) AS sample_rows,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p WHERE p.barcode=h.barcode) THEN 1 END) AS current_barcode_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_tr t WHERE t.barcode=h.barcode) THEN 1 END) AS tr_barcode_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p WHERE p.barcode=h.barcode AND p.order_no=h.order_no AND p.part_no=h.part_no) THEN 1 END) AS current_context_matches
FROM h;

-- Housing-link history against current housing links by business barcode fields.
WITH h AS (
  SELECT friwo_barcode, customer_barcode, order_no, part_no
  FROM trace.link_barcode_housing_history SAMPLE BLOCK (5) SEED (20261003)
  WHERE friwo_barcode IS NOT NULL AND ROWNUM <= 5000
)
SELECT COUNT(*) AS sample_rows,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.link_barcode_housing c WHERE c.friwo_barcode=h.friwo_barcode) THEN 1 END) AS current_friwo_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.link_barcode_housing c WHERE c.customer_barcode=h.customer_barcode) THEN 1 END) AS current_customer_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.link_barcode_housing c WHERE c.friwo_barcode=h.friwo_barcode AND c.customer_barcode=h.customer_barcode) THEN 1 END) AS current_pair_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.link_barcode_housing c WHERE c.friwo_barcode=h.friwo_barcode AND c.customer_barcode=h.customer_barcode AND c.order_no=h.order_no AND c.part_no=h.part_no) THEN 1 END) AS current_context_matches
FROM h;

-- Full small backup table against current panel links; current PCB and panel-code indexes are available.
SELECT COUNT(*) AS backup_rows,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.link_barcode_panel c WHERE c.pcb_barcode=b.pcb_barcode) THEN 1 END) AS pcb_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.link_barcode_panel c WHERE c.panel_id=b.panel_id) THEN 1 END) AS panel_id_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.link_barcode_panel c WHERE c.panel_barcode=b.panel_barcode AND c.panel_barcode2=b.panel_barcode2) THEN 1 END) AS panel_code_pair_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.link_barcode_panel c WHERE c.pcb_barcode=b.pcb_barcode AND c.order_no=b.order_no AND c.part_no=b.part_no) THEN 1 END) AS pcb_context_matches
FROM trace.link_barcode_panel_backup b;

-- Transfer history against current finished-good barcode identities.
WITH t AS (
  SELECT old_barcode, new_barcode, old_order_no, new_order_no, old_part_no, new_part_no
  FROM trace.transfer_barcode_history SAMPLE BLOCK (1) SEED (20261003)
  WHERE ROWNUM <= 5000
)
SELECT COUNT(*) AS sample_rows,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p WHERE p.barcode=t.old_barcode) THEN 1 END) AS old_current_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p WHERE p.barcode=t.new_barcode) THEN 1 END) AS new_current_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p WHERE p.barcode=t.old_barcode AND p.order_no=t.old_order_no AND p.part_no=t.old_part_no) THEN 1 END) AS old_context_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.finished_good_ps p WHERE p.barcode=t.new_barcode AND p.order_no=t.new_order_no AND p.part_no=t.new_part_no) THEN 1 END) AS new_context_matches
FROM t;

-- Order history against current master production schedule.
SELECT COUNT(*) AS history_rows,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.master_production_schedule m WHERE m.order_no=h.order_no AND m.part_no=h.part_no) THEN 1 END) AS mps_pair_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.master_production_schedule m WHERE m.order_no=h.order_no) THEN 1 END) AS mps_order_matches,
       COUNT(DISTINCT h.order_no) AS history_orders
FROM trace.shop_order_history h;
