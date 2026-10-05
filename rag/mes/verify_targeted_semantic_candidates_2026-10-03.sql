-- Read-only full-table checks for selected semantic-key candidates. Aggregate counts only.

SELECT (SELECT COUNT(*) FROM trace.skill) AS skill_rows,
       (SELECT COUNT(DISTINCT skill_no2) FROM trace.skill) AS skill_keys,
       (SELECT COUNT(*) FROM trace.worker_skill) AS worker_skill_rows,
       (SELECT COUNT(DISTINCT skill_no2) FROM trace.worker_skill) AS worker_skill_keys,
       (SELECT COUNT(*) FROM (SELECT DISTINCT skill_no2 FROM trace.skill INTERSECT SELECT DISTINCT skill_no2 FROM trace.worker_skill)) AS key_overlap,
       (SELECT COUNT(*) FROM trace.worker_skill w WHERE EXISTS (SELECT 1 FROM trace.skill s WHERE s.skill_no2=w.skill_no2)) AS worker_rows_matched
FROM dual;

SELECT (SELECT COUNT(*) FROM trace.lead_barcode) AS lead_rows,
       (SELECT COUNT(DISTINCT barcode) FROM trace.lead_barcode) AS lead_keys,
       (SELECT COUNT(*) FROM trace.lead_barcode_printing) AS printing_rows,
       (SELECT COUNT(DISTINCT barcode) FROM trace.lead_barcode_printing) AS printing_keys,
       (SELECT COUNT(*) FROM (SELECT DISTINCT barcode FROM trace.lead_barcode INTERSECT SELECT DISTINCT barcode FROM trace.lead_barcode_printing)) AS key_overlap,
       (SELECT COUNT(*) FROM trace.lead_barcode a WHERE EXISTS (SELECT 1 FROM trace.lead_barcode_printing b WHERE b.barcode=a.barcode)) AS lead_rows_matched,
       (SELECT COUNT(*) FROM trace.lead_barcode_printing b WHERE EXISTS (SELECT 1 FROM trace.lead_barcode a WHERE a.barcode=b.barcode)) AS printing_rows_matched
FROM dual;

SELECT (SELECT COUNT(*) FROM trace.si_programs_asm) AS asm_rows,
       (SELECT COUNT(DISTINCT part_no) FROM trace.si_programs_asm) AS asm_parts,
       (SELECT COUNT(*) FROM trace.si_programs_available) AS available_rows,
       (SELECT COUNT(DISTINCT part_no) FROM trace.si_programs_available) AS available_parts,
       (SELECT COUNT(*) FROM (SELECT DISTINCT part_no FROM trace.si_programs_asm INTERSECT SELECT DISTINCT part_no FROM trace.si_programs_available)) AS part_overlap,
       (SELECT COUNT(*) FROM trace.si_programs_asm a WHERE EXISTS (SELECT 1 FROM trace.si_programs_available b WHERE b.part_no=a.part_no)) AS asm_rows_matched,
       (SELECT COUNT(*) FROM trace.si_programs_available b WHERE EXISTS (SELECT 1 FROM trace.si_programs_asm a WHERE a.part_no=b.part_no)) AS available_rows_matched
FROM dual;

SELECT (SELECT COUNT(*) FROM trace.master_production_schedule) AS mps_rows,
       (SELECT COUNT(DISTINCT order_no) FROM trace.master_production_schedule) AS mps_orders,
       (SELECT COUNT(*) FROM trace.production_plan_ifs) AS ifs_rows,
       (SELECT COUNT(DISTINCT order_no) FROM trace.production_plan_ifs) AS ifs_orders,
       (SELECT COUNT(*) FROM (SELECT DISTINCT order_no,part_no FROM trace.master_production_schedule INTERSECT SELECT DISTINCT order_no,part_no FROM trace.production_plan_ifs)) AS pair_overlap,
       (SELECT COUNT(*) FROM trace.master_production_schedule m WHERE EXISTS (SELECT 1 FROM trace.production_plan_ifs i WHERE i.order_no=m.order_no AND i.part_no=m.part_no)) AS mps_rows_matched,
       (SELECT COUNT(*) FROM trace.production_plan_ifs i WHERE EXISTS (SELECT 1 FROM trace.master_production_schedule m WHERE m.order_no=i.order_no AND m.part_no=i.part_no)) AS ifs_rows_matched
FROM dual;

SELECT (SELECT COUNT(*) FROM trace.mv_prod_order_master_view) AS mv_rows,
       (SELECT COUNT(*) FROM (SELECT DISTINCT order_no,part_no FROM trace.mv_prod_order_master_view)) AS mv_pairs,
       (SELECT COUNT(*) FROM trace.production_plan_ifs) AS ifs_rows,
       (SELECT COUNT(*) FROM (SELECT DISTINCT order_no,part_no FROM trace.production_plan_ifs)) AS ifs_pairs,
       (SELECT COUNT(*) FROM (SELECT DISTINCT order_no,part_no FROM trace.mv_prod_order_master_view INTERSECT SELECT DISTINCT order_no,part_no FROM trace.production_plan_ifs)) AS pair_overlap,
       (SELECT COUNT(*) FROM trace.mv_prod_order_master_view m WHERE EXISTS (SELECT 1 FROM trace.production_plan_ifs i WHERE i.order_no=m.order_no AND i.part_no=m.part_no)) AS mv_rows_matched
FROM dual;

SELECT (SELECT COUNT(*) FROM trace.si_pph) AS si_pph_rows,
       (SELECT COUNT(DISTINCT part_no) FROM trace.si_pph) AS si_pph_parts,
       (SELECT COUNT(*) FROM trace.temp_pph) AS temp_pph_rows,
       (SELECT COUNT(DISTINCT part_no) FROM trace.temp_pph) AS temp_pph_parts,
       (SELECT COUNT(*) FROM (SELECT DISTINCT part_no FROM trace.si_pph INTERSECT SELECT DISTINCT part_no FROM trace.temp_pph)) AS part_overlap,
       (SELECT COUNT(*) FROM trace.temp_pph t WHERE EXISTS (SELECT 1 FROM trace.si_pph s WHERE s.part_no=t.part_no)) AS temp_rows_matched
FROM dual;

-- GSID pattern header/detail relationship.
SELECT (SELECT COUNT(*) FROM trace.gsid_pattern) AS pattern_rows,
       (SELECT COUNT(DISTINCT pattern_id) FROM trace.gsid_pattern) AS pattern_keys,
       (SELECT COUNT(*) FROM trace.gsid_pattern_detail) AS detail_rows,
       (SELECT COUNT(DISTINCT pattern_id) FROM trace.gsid_pattern_detail) AS detail_pattern_keys,
       (SELECT COUNT(*) FROM (SELECT DISTINCT pattern_id FROM trace.gsid_pattern INTERSECT SELECT DISTINCT pattern_id FROM trace.gsid_pattern_detail)) AS pattern_key_overlap,
       (SELECT COUNT(*) FROM trace.gsid_pattern_detail d WHERE EXISTS (SELECT 1 FROM trace.gsid_pattern p WHERE p.pattern_id=d.pattern_id)) AS detail_rows_matched
FROM dual;

-- Application menu to permission relationship.
SELECT (SELECT COUNT(*) FROM trace.menu_of_application) AS menu_rows,
       (SELECT COUNT(DISTINCT menu_id) FROM trace.menu_of_application) AS menu_keys,
       (SELECT COUNT(*) FROM trace.menu_permission) AS permission_rows,
       (SELECT COUNT(DISTINCT menu_id) FROM trace.menu_permission) AS permission_menu_keys,
       (SELECT COUNT(*) FROM (SELECT DISTINCT menu_id FROM trace.menu_permission INTERSECT SELECT DISTINCT menu_id FROM trace.menu_of_application)) AS menu_key_overlap,
       (SELECT COUNT(*) FROM trace.menu_permission p WHERE EXISTS (SELECT 1 FROM trace.menu_of_application m WHERE m.menu_id=p.menu_id)) AS permission_rows_matched
FROM dual;

-- SAP order identity in the IFS planning projection; preserve operation/order/part context.
SELECT COUNT(*) AS source_rows,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.sap_operation_list s WHERE s.aufnr=i.aufnr AND s.aufpl=i.aufpl) THEN 1 END) AS aufnr_aufpl_matches,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.sap_operation_list s WHERE s.aufnr=i.aufnr AND s.aufpl=i.aufpl AND s.order_no=i.order_no AND s.part_no=i.part_no) THEN 1 END) AS context_matches,
       COUNT(DISTINCT i.aufnr) AS distinct_aufnr,
       COUNT(DISTINCT i.aufpl) AS distinct_aufpl
FROM trace.production_plan_ifs i WHERE i.aufnr IS NOT NULL;

-- Work-center references to the unique SAP work-center master.
SELECT 'PRODUCTION_PLAN_IFS' AS source_object,
       COUNT(*) AS source_rows,
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.sap_work_center w WHERE w.work_center_no=p.work_center_no) THEN 1 END) AS matched_rows,
       COUNT(DISTINCT p.work_center_no) AS source_keys
FROM trace.production_plan_ifs p WHERE p.work_center_no IS NOT NULL
UNION ALL
SELECT 'MV_PROD_ORDER_MASTER_VIEW',
       COUNT(*),
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.sap_work_center w WHERE w.work_center_no=p.work_center_no) THEN 1 END),
       COUNT(DISTINCT p.work_center_no)
FROM trace.mv_prod_order_master_view p WHERE p.work_center_no IS NOT NULL
UNION ALL
SELECT 'PRODUCTION_PLAN_DWH_HISTORY',
       COUNT(*),
       COUNT(CASE WHEN EXISTS (SELECT 1 FROM trace.sap_work_center w WHERE w.work_center_no=p.work_center_no) THEN 1 END),
       COUNT(DISTINCT p.work_center_no)
FROM trace.production_plan_dwh_history p WHERE p.work_center_no IS NOT NULL;
