-- Read-only LINECONTROL runtime relationship checks. Aggregate counts only; no identifiers returned.

-- Event line IDs to TRACE line master.
SELECT COUNT(*) AS event_rows,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.line l WHERE l.line_id=e.line_id) THEN 1 END) AS mapped_event_rows,
       COUNT(DISTINCT e.line_id) AS distinct_event_line_ids,
       COUNT(DISTINCT CASE WHEN NOT EXISTS (SELECT 1 FROM trace.line l WHERE l.line_id=e.line_id) THEN e.line_id END) AS unmatched_distinct_line_ids
FROM linecontrol.line_events e;

-- Event state IDs to LINECONTROL state master.
SELECT COUNT(*) AS event_rows,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM linecontrol.line_state s WHERE s.id=e.state_id) THEN 1 END) AS mapped_event_rows,
       COUNT(DISTINCT e.state_id) AS distinct_event_state_ids
FROM linecontrol.line_events e;

-- Line last-state row grain vs layout status materialized view.
SELECT COUNT(*) AS source_rows,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM linecontrol.mv_prd_layout_status m
                                WHERE m.order_no=l.order_no AND m.part_no=l.part_no) THEN 1 END) AS composite_order_part_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM linecontrol.mv_prd_layout_status m WHERE m.order_no=l.order_no) THEN 1 END) AS order_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM linecontrol.mv_prd_layout_status m WHERE m.part_no=l.part_no) THEN 1 END) AS part_matches
FROM linecontrol.line_last_state l;

-- Current, backup and history layout IDs / business keys.
SELECT (SELECT COUNT(DISTINCT id) FROM linecontrol.prod_line_layout) AS current_ids,
       (SELECT COUNT(DISTINCT id) FROM linecontrol.prod_line_layout_backup) AS backup_ids,
       (SELECT COUNT(DISTINCT id) FROM linecontrol.prod_line_layout_history) AS history_ids,
       (SELECT COUNT(*) FROM (SELECT id FROM linecontrol.prod_line_layout INTERSECT SELECT id FROM linecontrol.prod_line_layout_backup)) AS current_backup_id_overlap,
       (SELECT COUNT(*) FROM (SELECT id FROM linecontrol.prod_line_layout INTERSECT SELECT id FROM linecontrol.prod_line_layout_history)) AS current_history_id_overlap,
       (SELECT COUNT(*) FROM (SELECT id FROM linecontrol.prod_line_layout_backup INTERSECT SELECT id FROM linecontrol.prod_line_layout_history)) AS backup_history_id_overlap
FROM dual;

SELECT (SELECT COUNT(*) FROM (SELECT DISTINCT part_no,position,station_name FROM linecontrol.prod_line_layout INTERSECT SELECT DISTINCT part_no,position,station_name FROM linecontrol.prod_line_layout_backup)) AS cur_bak_key_overlap,
       (SELECT COUNT(*) FROM (SELECT DISTINCT part_no,position,station_name FROM linecontrol.prod_line_layout INTERSECT SELECT DISTINCT part_no,position,station_name FROM linecontrol.prod_line_layout_history)) AS cur_hist_key_overlap,
       (SELECT COUNT(*) FROM (SELECT DISTINCT part_no,position,station_name FROM linecontrol.prod_line_layout_backup INTERSECT SELECT DISTINCT part_no,position,station_name FROM linecontrol.prod_line_layout_history)) AS bak_hist_key_overlap
FROM dual;

-- Current line-state rows against TRACE order and material-transfer domains.
SELECT COUNT(*) AS source_rows,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.production_plan_ifs p WHERE p.order_no=l.order_no AND p.part_no=l.part_no) THEN 1 END) AS plan_ifs_pair_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.master_production_schedule p WHERE p.order_no=l.order_no AND p.part_no=l.part_no) THEN 1 END) AS mps_pair_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.mv_prod_order_master_view p WHERE p.order_no=l.order_no AND p.part_no=l.part_no) THEN 1 END) AS prod_order_mv_pair_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.material_transfer p WHERE p.order_no=l.order_no AND p.part_no=l.part_no) THEN 1 END) AS mi_transfer_pair_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.material_transfer_bb p WHERE p.order_no=l.order_no AND p.part_no=l.part_no) THEN 1 END) AS bb_transfer_pair_matches
FROM linecontrol.line_last_state l;

-- Current line names against TRACE line master descriptions.
SELECT COUNT(*) AS source_rows,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.line t WHERE t.line_description=l.line) THEN 1 END) AS exact_line_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.line t WHERE TRIM(t.line_description)=TRIM(l.line)) THEN 1 END) AS trim_line_matches
FROM linecontrol.line_last_state l;
