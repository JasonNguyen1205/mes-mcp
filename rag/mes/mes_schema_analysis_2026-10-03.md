# TRACE + LINECONTROL schema analysis — 2026-10-03

## Scope and evidence

- Base-object inventory: 231 tables/materialized views (TRACE 218, LINECONTROL 13). Logical data-object scope: **312 distinct names** (332 dictionary rows because 20 MVs also appear as TABLE rows). Full non-APEX `ALL_OBJECTS` scope: **1,421 dictionary rows / 1,290 distinct owner-name identities** (131 additional object-type rows), with **2,740 dependency edges** (1,135 cross-owner). See `schema_full_object_dependency_inventory_2026-10-03.json`.
- Metadata candidates: 39,090; **26 verified database mappings** (order, barcode master, SAP operations, DATA_MI station overlap, part master, line master and SMT/MES order-part); candidate edges remain unverified unless explicitly promoted below.
- Candidate metadata (names/types/index/constraint flags) is only a discovery signal. Promote a relationship only when full-table or appropriately scoped evidence supports it; see the verified sections below.
- Inventory samples are small and generally unordered; pseudonymized sample overlap cannot establish full-table cardinality. Live indexed probes are required.
- No FK assumptions; business-confirmed meanings remain distinct from database-verified mappings. APEX objects excluded.
- Domain labels in the object profile are heuristic name-based groupings for navigation, not verified functional ownership or process semantics.

## Schema coverage

### TRACE
- Objects: 218 ({'TABLE': 199, 'MATERIALIZED VIEW': 19})
- Sample rows: 614 across 206 objects
- Empty/no sample: DATA_SMD, PALLET_GROUP, REWORK_DETAIL, REWORK_HEADER, SAFETY_QUANTITY_BB, SAP_ROUTING_MAP, STATION, STIHL_SERIAL_EXPORT, TEMP_DOWNTIME, TEMP_PRICE_TO_CUSTOMER, TEMP_PROCESS_LOCK, TRS_PROD_HISTORY
- Domain distribution: {'other_configuration_or_transaction': 58, 'master_configuration': 13, 'production_test': 59, 'serial_identity': 28, 'material_inventory': 6, 'genealogy_link': 9, 'quality_performance': 13, 'packaging_shipping': 6, 'production_order_planning': 25, 'line_control': 1}

### LINECONTROL
- Objects: 13 ({'TABLE': 12, 'MATERIALIZED VIEW': 1})
- Sample rows: 25 across 9 objects
- Empty/no sample: SKILL_EVENTS, SKILL_LAYOUT, SKILL_LIST, SKILL_MATRIX
- Domain distribution: {'line_control': 11, 'production_test': 2}

## High-fanout shared columns

These are candidate-generation hubs, not relationships. Generic keys such as ID/ORDER_NO can create many false positives.

- **TRACE.PART_NO** (131 objects): ATE_HEADER_REVISION, BARCODE, BARCODE_CABLE, BUS_SIGNAL_SETUP, CUSTOMER_VERSION_MASTER_DATA, DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_CUSTOMER_REPORT, DATA_EFFICIENCY, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1 …
- **TRACE.ORDER_NO** (100 objects): BARCODE, BARCODE_CABLE, CUSTOMER_VERSION_MASTER_DATA, DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_CUSTOMER_REPORT, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4 …
- **TRACE.CONTRACT** (86 objects): ACCOUNT, AREA, BARCODE, BARCODE_CABLE, DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4 …
- **TRACE.IDX** (79 objects): ATE_HEADER_REVISION, CERTIFY, DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_CUSTOMER_REPORT, DATA_EFFICIENCY, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4 …
- **TRACE.STATUS** (61 objects): CUSTOMER_VERSION_MASTER_DATA, DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY, DATA_FUNCTION_TEST …
- **TRACE.RELEASE_NO** (59 objects): BARCODE, BARCODE_CABLE, DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY …
- **TRACE.SEQUENCE_NO** (58 objects): BARCODE, BARCODE_CABLE, DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY …
- **TRACE.INPUT_DATE** (56 objects): DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY, DATA_FUNCTION_TEST, DATA_HIGH_VOLTAGE …
- **TRACE.BARCODE** (55 objects): BARCODE, BARCODE_CABLE, DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY …
- **TRACE.MONTHH** (53 objects): DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY, DATA_FUNCTION_TEST, DATA_HIGH_VOLTAGE …
- **TRACE.WEEK** (52 objects): DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_EFFICIENCY, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY, DATA_FUNCTION_TEST …
- **TRACE.YEARR** (52 objects): DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY, DATA_FUNCTION_TEST, DATA_HIGH_VOLTAGE …
- **TRACE.DAYY** (47 objects): DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY, DATA_FUNCTION_TEST, DATA_HIGH_VOLTAGE …
- **TRACE.OPERATION_NO** (47 objects): DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY, DATA_FUNCTION_TEST, DATA_HIGH_VOLTAGE …
- **TRACE.MACHINE_ID** (45 objects): DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY, DATA_FUNCTION_TEST, DATA_HIGH_VOLTAGE …
- **TRACE.TIMEE** (40 objects): DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY, DATA_FUNCTION_TEST, DATA_HIGH_VOLTAGE …
- **TRACE.RESULT_DATA** (39 objects): DATA_AOI, DATA_AOI_REWORK, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_ATS, DATA_BURN_STATION, DATA_BUS_SIGNAL, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_CABLE, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY, DATA_FUNCTION_TEST, DATA_HIGH_VOLTAGE …
- **TRACE.FT** (23 objects): DATA_AOI, DATA_ATE, DATA_ATE_PRE_POTTING, DATA_CABLE_DIMENSION_CHECK, DATA_CHECK_LED, DATA_FAN_TEST, DATA_FINAL_TEST, DATA_FINAL_TEST_1, DATA_FINAL_TEST_2, DATA_FINAL_TEST_3, DATA_FINAL_TEST_4, DATA_FINAL_TEST_TRANSFORMER, DATA_FREQUENCY, DATA_FUNCTION_TEST, DATA_HIGH_VOLTAGE, DATA_IC_UPLOADED_MEMORY, DATA_LASER_TRIMMING, DATA_LEAKAGE_CURRENT, DATA_PCBA_HEIGHT_CHECK, DATA_PIN_CHECK …
- **TRACE.REMARK** (23 objects): BARCODE, CUSTOMER_VERSION_MASTER_DATA, DATA_CUSTOMER_REPORT, DATA_REWORK, FINAL_RESULT_OF_FG, GUID_HUSQVARNA, HUID_SERIAL, LINK_BARCODE_HOUSING, LINK_BARCODE_HOUSING_HISTORY, OEE_DETAIL, OEE_METRIC, POTTING_MACHINES_MAINTENANCE, PRODUCTION_PLAN, REWORK_HEADER, SAP_MASTER_BOM, SCRAP, SHIFT, TEMP_DOWNTIME, THT_INSTRUCTION, THT_INSTRUCTION_ADJUST …
- **TRACE.ID** (19 objects): GSID_DRAEGER, GSID_SN_TRANSFER_LOG, GSID_SPECIAL_SN, PRODUCTION_PLAN_LINES, SI_DEPARTMENT, SI_EQUIPMENT_PLAN, SI_FAMILY, SI_MANUFACTURING_TOOL, SI_MANUF_TOOL_LINK, SI_MANUF_TOOL_TYPE, SI_PPH, SI_PPH_SMD, SI_PRODUCT, SI_PRODUCTION_LAYOUT, SI_STATION, THT_INSTRUCTION, VS_COORDINATES, VS_TYPE, WORKER_SKILL
- **TRACE.CREATED_DATE** (16 objects): ACCOUNT, AREA, BARCODE, BARCODE_CABLE, DEPARTMENT_RELATING, DOWNTIME_CODE, GSID_PATTERN, IC_INVENTORY, LINE, MES_INTERNAL_UID, MI_REFILL, OEE_DETAIL, ROUTING, SHIFT, STATION, TEMP_DOWNTIME
- **TRACE.WORK_CENTER_NO** (15 objects): previous-ERP logical object, MV_PROD_ORDER_MASTER_VIEW, OEE_STATE, PRODUCTION_PLAN_DWH_HISTORY, previous-ERP production-plan object, PRODUCTION_PLAN_SMT, SAP_OPERATION_LIST, SAP_ROUTING_MAP, SAP_WORK_CENTER, SI_EQUIPMENT_PLAN, SI_PPH, SI_PPH_SMD, SI_STATION, TEMP_EFFICIENCY_FOR_MONTH, TEMP_EFFICIENCY_FROM_SAP
- **TRACE.STATION** (14 objects): EFFICIENCY_OPERATOR, FPY_DAILY, FPY_DAILY_ATE, FPY_DAILY_ATS, FPY_DAILY_HIGH_VOLTAGE, HU_HISTORY, INSTRUMENT_SETUP, NG_CODE, PLANNING, PROCESS_LOCK, TEMP_PROCESS_LOCK, TRS_PROD_HISTORY, TRS_PROD_LAYOUT, UPH
- **TRACE.QUANTITY** (12 objects): DATA_SMD, HUID_SERIAL, HU_HISTORY, MATERIAL_TRANSFER, MATERIAL_TRANSFER_BB, MATERIAL_TRANSFER_SMD, MV_PURCHASE_ORDERS, PROD_ORDER_REF, SEMI_GOOD_SMD, TEMP_EFFICIENCY_FOR_MONTH, TEMP_EFFICIENCY_FROM_SAP, WAREHOUSE_TRANSFER
- **TRACE.SIT** (12 objects): ACCOUNT, AREA, DEPARTMENT_RELATING, DOWNTIME_CODE, EFFICIENCY, LINE, MODEL_PROPERTIES, OEE_DETAIL, OEE_METRIC, PLANNING, PRODUCTION_STAFF, TEMP_DOWNTIME
- **LINECONTROL.ID** (11 objects): LINE_COMMENTS, LINE_EVENTS, LINE_STATE, PROD_LINE_LAYOUT, PROD_LINE_LAYOUT_BACKUP, PROD_LINE_LAYOUT_HISTORY, PROD_WORK_INSTRUCTION, SKILL_EVENTS, SKILL_LAYOUT, SKILL_LIST, SKILL_MATRIX
- **TRACE.AREA** (11 objects): DATA_EFFICIENCY, DATA_REWORK, EFFICIENCY_OPERATOR, LINE, MASTER_PRODUCTION_SCHEDULE, ROUTING_STATION, SAP_WORK_CENTER, SCRAP, TEMP_EFFICIENCY_FOR_MONTH, TEMP_EFFICIENCY_FROM_SAP, WIP_AREA
- **TRACE.CREATOR** (11 objects): AREA, DEPARTMENT_RELATING, DOWNTIME_CODE, GSID_PATTERN, IC_INVENTORY, LINE, OEE_DETAIL, ROUTING, SHIFT, STATION, TEMP_DOWNTIME
- **TRACE.DEPARTMENT_NO** (11 objects): previous-ERP logical object, LINE, MV_PROD_ORDER_MASTER_VIEW, PRODUCTION_PLAN_DWH_HISTORY, previous-ERP production-plan object, PRODUCTION_PLAN_LINES, PRODUCTION_PLAN_SMT, SAP_WORK_CENTER, SI_DEPARTMENT, SI_PPH, SI_PPH_SMD
- **TRACE.DESCRIPTION** (11 objects): GSID_PATTERN_DETAIL, MODEL_PROPERTIES, MV_PURCHASE_ORDERS, SAP_PCB_IN_BOM, SAP_SHOP_ORDERS, SAP_WORK_CENTER, SI_DEPARTMENT, SI_MANUFACTURING_TOOL, SI_PM_HISTORY, SI_STATION, VS_TYPE
- **TRACE.LINE_ID** (11 objects): EFFICIENCY, FINISHED_GOOD_PS, FINISHED_GOOD_TR, FINISHED_PRE_POTTING_PS, LINE, OEE_DETAIL, PRODUCTION_PLAN_LINES, SEMI_GOOD_SMD, TEMP_DOWNTIME, THT_INSTRUCTION, THT_INSTRUCTION_ADJUST
- **TRACE.PART_DESCRIPTION** (11 objects): CUSTOMER_VERSION_MASTER_DATA, GSID_PATTERN, LOGISTIC_MASTER_DATA, MV_PROD_ORDER_MASTER_VIEW, PRODUCTION_PLAN, PRODUCTION_PLAN_DWH_HISTORY, previous-ERP production-plan object, PRODUCTION_PLAN_SMT, SHOP_ORDER_HISTORY, TEMP_PPH, WAREHOUSE_TRANSFER
- **TRACE.FAMILY** (10 objects): DATA_CUSTOMER_REPORT, DATA_EFFICIENCY, GSID_DYNAMIC_PLATFORM, GSID_PATTERN, GSID_SERIAL_ID, MODEL_PROPERTIES, PLANNING, SHOP_ORDER_HISTORY, SI_FAMILY, TEMP_PPH
- **TRACE.MATNR** (10 objects): MV_MASTER_PRICE, MV_MASTER_ROUTING_SAP, MV_MATERIAL_GROUP, MV_PRICE_TO_CUSTOMER, MV_PRICE_TO_GER, MV_PRICE_VN_TO_CUSTOMER, SAP_OPERATION_LIST, SAP_PCB_IN_BOM, SAP_SHOP_ORDERS, TEMP_PRICE_TO_CUSTOMER
- **TRACE.DRAWING_NO** (9 objects): DATA_EFFICIENCY, MODEL_PROPERTIES, PLANNING, PRODUCTION_PLAN, PRODUCTION_PLAN_DWH_HISTORY, previous-ERP production-plan object, PRODUCTION_PLAN_SMT, SAP_PCB_IN_BOM, SAP_SHOP_ORDERS
- **TRACE.REVISED_QTY_DUE** (9 objects): CUSTOMER_VERSION_MASTER_DATA, previous-ERP logical object, MASTER_PRODUCTION_SCHEDULE, MV_PRODUCTION_STATE, MV_PROD_ORDER_MASTER_VIEW, PRODUCTION_PLAN_DWH_HISTORY, previous-ERP production-plan object, PRODUCTION_PLAN_SMT, SHOP_ORDER_HISTORY
- **TRACE.UPDATED_DATE** (9 objects): ACCOUNT, AREA, DEPARTMENT_RELATING, DOWNTIME_CODE, IC_INVENTORY, OEE_DETAIL, SHIFT, STATION, TEMP_DOWNTIME
- **TRACE.BARCODE_ID** (8 objects): BARCODE, BARCODE_CABLE, FINISHED_GOOD_PS, FINISHED_GOOD_PS_HISTORY, FINISHED_GOOD_TR, LINK_BARCODE_HOUSING, LINK_BARCODE_HOUSING_HISTORY, SEMI_GOOD_SMD
- **TRACE.DEPARTMENT** (8 objects): ACCOUNT, MV_PROD_ORDER_MASTER_VIEW, PRODUCTION_PLAN_DWH_HISTORY, previous-ERP production-plan object, PRODUCTION_PLAN_SMT, SAP_WORK_CENTER, SI_PPH, SI_PPH_SMD
- **TRACE.LINE** (8 objects): FINISHED_GOOD_PS_HISTORY, MATERIAL_TRANSFER, MATERIAL_TRANSFER_BB, MATERIAL_TRANSFER_SMD, OUTPUT_TIMELINE, PLANNING, SI_PROGRAMS_ASM, TRS_PROD_HISTORY

## Object-by-object profile

| Schema | Object | Type | Estimated rows | Columns | Domain | Samples |
|---|---|---:|---:|---:|---|---:|
| LINECONTROL | `LINE_COMMENTS` | TABLE | 5719 | 4 | line_control | 3 |
| LINECONTROL | `LINE_EVENTS` | TABLE | 108539 | 18 | line_control | 3 |
| LINECONTROL | `LINE_LAST_STATE` | TABLE | 17 | 20 | production_test | 3 |
| LINECONTROL | `LINE_STATE` | TABLE | 14 | 6 | production_test | 3 |
| LINECONTROL | `MV_PRD_LAYOUT_STATUS` | MATERIALIZED VIEW | 169 | 12 | line_control | 3 |
| LINECONTROL | `PROD_LINE_LAYOUT` | TABLE | 25780 | 19 | line_control | 3 |
| LINECONTROL | `PROD_LINE_LAYOUT_BACKUP` | TABLE | 15294 | 18 | line_control | 3 |
| LINECONTROL | `PROD_LINE_LAYOUT_HISTORY` | TABLE | 15270 | 18 | line_control | 3 |
| LINECONTROL | `PROD_WORK_INSTRUCTION` | TABLE | 1 | 5 | line_control | 1 |
| LINECONTROL | `SKILL_EVENTS` | TABLE | 0 | 11 | line_control | 0 |
| LINECONTROL | `SKILL_LAYOUT` | TABLE | 0 | 5 | line_control | 0 |
| LINECONTROL | `SKILL_LIST` | TABLE | 0 | 4 | line_control | 0 |
| LINECONTROL | `SKILL_MATRIX` | TABLE | 0 | 6 | line_control | 0 |
| TRACE | `ACCOUNT` | TABLE | 113 | 9 | other_configuration_or_transaction | 3 |
| TRACE | `AREA` | TABLE | 11 | 8 | master_configuration | 3 |
| TRACE | `ATE_HEADER_REVISION` | TABLE | 9930 | 7 | production_test | 3 |
| TRACE | `BARCODE` | TABLE | 40906299 | 12 | serial_identity | 3 |
| TRACE | `BARCODE_CABLE` | TABLE | 17201 | 11 | serial_identity | 3 |
| TRACE | `BOSCH_SUB_PRODUCT_ID` | TABLE | 4 | 4 | other_configuration_or_transaction | 3 |
| TRACE | `BUS_SIGNAL_SETUP` | TABLE | 3 | 4 | other_configuration_or_transaction | 3 |
| TRACE | `CERTIFY` | TABLE | 612 | 4 | other_configuration_or_transaction | 3 |
| TRACE | `COMPONENT_USED` | TABLE | 192359 | 3 | material_inventory | 3 |
| TRACE | `CUSTOMER_VERSION_MASTER_DATA` | TABLE | 1399 | 11 | master_configuration | 3 |
| TRACE | `DATA_AOI` | TABLE | 10021283 | 20 | production_test | 3 |
| TRACE | `DATA_AOI_REWORK` | TABLE | 99252 | 17 | production_test | 3 |
| TRACE | `DATA_ATE` | TABLE | 48734113 | 21 | production_test | 3 |
| TRACE | `DATA_ATE_PRE_POTTING` | TABLE | 11878716 | 18 | production_test | 3 |
| TRACE | `DATA_ATS` | TABLE | 29763389 | 19 | production_test | 3 |
| TRACE | `DATA_BURN_STATION` | TABLE | 1243700 | 18 | production_test | 3 |
| TRACE | `DATA_BUS_SIGNAL` | TABLE | 3594 | 19 | production_test | 3 |
| TRACE | `DATA_CABLE_DIMENSION_CHECK` | TABLE | 1506 | 18 | production_test | 3 |
| TRACE | `DATA_CHECK_CABLE` | TABLE | 1626473 | 17 | production_test | 3 |
| TRACE | `DATA_CHECK_LED` | TABLE | 2910712 | 18 | production_test | 3 |
| TRACE | `DATA_CUSTOMER_REPORT` | TABLE | 166497 | 11 | production_test | 3 |
| TRACE | `DATA_EFFICIENCY` | TABLE | 1722 | 25 | production_test | 3 |
| TRACE | `DATA_FAN_TEST` | TABLE | 98338 | 20 | production_test | 3 |
| TRACE | `DATA_FINAL_TEST` | TABLE | 2009948 | 18 | production_test | 3 |
| TRACE | `DATA_FINAL_TEST_1` | TABLE | 6802991 | 18 | production_test | 3 |
| TRACE | `DATA_FINAL_TEST_2` | TABLE | 1407996 | 18 | production_test | 3 |
| TRACE | `DATA_FINAL_TEST_3` | TABLE | 1217101 | 18 | production_test | 3 |
| TRACE | `DATA_FINAL_TEST_4` | TABLE | 1122676 | 18 | production_test | 3 |
| TRACE | `DATA_FINAL_TEST_TRANSFORMER` | TABLE | 105 | 18 | production_test | 3 |
| TRACE | `DATA_FREQUENCY` | TABLE | 783629 | 18 | production_test | 3 |
| TRACE | `DATA_FUNCTION_TEST` | TABLE | 5 | 18 | production_test | 3 |
| TRACE | `DATA_HIGH_VOLTAGE` | TABLE | 150413977 | 18 | production_test | 3 |
| TRACE | `DATA_ICT` | TABLE | 64171093 | 18 | production_test | 3 |
| TRACE | `DATA_IC_UPLOADED_MEMORY` | TABLE | 2 | 18 | production_test | 3 |
| TRACE | `DATA_LASER_MARKING` | TABLE | 8384485 | 17 | production_test | 3 |
| TRACE | `DATA_LASER_TRIMMING` | TABLE | 5277867 | 18 | production_test | 3 |
| TRACE | `DATA_LEAKAGE_CURRENT` | TABLE | 999090 | 18 | production_test | 3 |
| TRACE | `DATA_LINK_CHILDREN_BOARD` | TABLE | 336938 | 6 | genealogy_link | 3 |
| TRACE | `DATA_LINK_CHILDREN_HISTORY` | TABLE | 1446 | 7 | genealogy_link | 3 |
| TRACE | `DATA_MI` | TABLE | 362 | 17 | production_test | 3 |
| TRACE | `DATA_PCBA_HEIGHT_CHECK` | TABLE | 12679 | 18 | production_test | 3 |
| TRACE | `DATA_PIN_CHECK` | TABLE | 84116 | 18 | production_test | 3 |
| TRACE | `DATA_POTTING` | TABLE | 4559260 | 21 | production_test | 3 |
| TRACE | `DATA_PRE_ATS_1` | TABLE | 1780 | 19 | production_test | 3 |
| TRACE | `DATA_REWORK` | TABLE | 701016 | 20 | production_test | 3 |
| TRACE | `DATA_SCREWING` | TABLE | 719417 | 18 | production_test | 3 |
| TRACE | `DATA_SMD` | TABLE | 0 | 16 | production_test | 0 |
| TRACE | `DATA_THT` | TABLE | 1541621 | 18 | production_test | 3 |
| TRACE | `DATA_UPLOADED_MEMORY` | TABLE | 7227136 | 17 | production_test | 3 |
| TRACE | `DATA_VACUUM_TEST` | TABLE | 8822 | 18 | production_test | 3 |
| TRACE | `DATA_VARNISH` | TABLE | 18673574 | 18 | production_test | 3 |
| TRACE | `DATA_VISUAL_INSPECTION` | TABLE | 40041 | 18 | production_test | 3 |
| TRACE | `DATA_WELDING` | TABLE | 15370975 | 17 | production_test | 3 |
| TRACE | `DENSITY_OF_MATERIAL` | TABLE | 219 | 8 | production_test | 3 |
| TRACE | `DEPARTMENT_RELATING` | TABLE | 14 | 8 | master_configuration | 3 |
| TRACE | `DOWNTIME_CODE` | TABLE | 25 | 12 | quality_performance | 3 |
| TRACE | `EFFICIENCY` | TABLE | 148661 | 13 | quality_performance | 3 |
| TRACE | `EFFICIENCY_OPERATOR` | TABLE | 17596 | 6 | quality_performance | 3 |
| TRACE | `FINAL_RESULT_OF_FG` | TABLE | 66126751 | 13 | other_configuration_or_transaction | 3 |
| TRACE | `FINISHED_GOOD_PS` | TABLE | 54471648 | 28 | packaging_shipping | 3 |
| TRACE | `FINISHED_GOOD_PS_HISTORY` | TABLE | 853796 | 26 | packaging_shipping | 3 |
| TRACE | `FINISHED_GOOD_TR` | TABLE | 295900 | 23 | packaging_shipping | 3 |
| TRACE | `FINISHED_PRE_POTTING_PS` | TABLE | 1698186 | 18 | other_configuration_or_transaction | 3 |
| TRACE | `FPY_DAILY` | TABLE | 29508 | 15 | quality_performance | 3 |
| TRACE | `FPY_DAILY_ATE` | TABLE | 39304 | 15 | production_test | 3 |
| TRACE | `FPY_DAILY_ATS` | TABLE | 41183 | 15 | production_test | 3 |
| TRACE | `FPY_DAILY_HIGH_VOLTAGE` | TABLE | 25045 | 15 | production_test | 3 |
| TRACE | `GSID_BOSCH_DIGIT` | TABLE | 12 | 3 | serial_identity | 3 |
| TRACE | `GSID_DRAEGER` | TABLE | 51 | 3 | serial_identity | 3 |
| TRACE | `GSID_DYNAMIC_ITEM` | TABLE | 57 | 5 | serial_identity | 3 |
| TRACE | `GSID_DYNAMIC_PLATFORM` | TABLE | 250 | 13 | serial_identity | 3 |
| TRACE | `GSID_HERO` | TABLE | 31 | 4 | serial_identity | 3 |
| TRACE | `GSID_PATTERN` | TABLE | 853 | 9 | serial_identity | 3 |
| TRACE | `GSID_PATTERN_DETAIL` | TABLE | 5277 | 8 | serial_identity | 3 |
| TRACE | `GSID_SERIAL_ID` | TABLE | 7642171 | 13 | serial_identity | 3 |
| TRACE | `GSID_SN_TRANSFER_LOG` | TABLE | 31 | 10 | serial_identity | 3 |
| TRACE | `GSID_SPECIAL_SN` | TABLE | 1 | 3 | serial_identity | 1 |
| TRACE | `GUID_HUSQVARNA` | TABLE | 2519114 | 9 | serial_identity | 3 |
| TRACE | `HUID_SERIAL` | TABLE | 1500142 | 12 | serial_identity | 3 |
| TRACE | `HU_HISTORY` | TABLE | 43 | 10 | other_configuration_or_transaction | 3 |
| TRACE | `ICT_HEADER` | TABLE | 1138 | 9 | production_test | 3 |
| TRACE | `IC_INVENTORY` | TABLE | 454403 | 12 | material_inventory | 3 |
| TRACE | `previous-ERP logical object` | TABLE | 27028 | 11 | production_order_planning | 3 |
| TRACE | `previous-ERP logical object` | TABLE | 616 | 6 | other_configuration_or_transaction | 3 |
| TRACE | `previous-ERP logical object` | TABLE | 37 | 5 | production_order_planning | 3 |
| TRACE | `previous-ERP material allocation object` | TABLE | 2220053 | 17 | production_test | 3 |
| TRACE | `INSTRUMENT_SETUP` | TABLE | 859 | 9 | other_configuration_or_transaction | 3 |
| TRACE | `ISSUE_HISTORY` | TABLE | 846093 | 6 | other_configuration_or_transaction | 3 |
| TRACE | `LEAD_BARCODE` | TABLE | 112 | 6 | serial_identity | 3 |
| TRACE | `LEAD_BARCODE_PRINTING` | TABLE | 173 | 8 | serial_identity | 3 |
| TRACE | `LINE` | TABLE | 129 | 10 | other_configuration_or_transaction | 3 |
| TRACE | `LINKED_ORDER_NO` | TABLE | 10034 | 4 | genealogy_link | 3 |
| TRACE | `LINK_BARCODE_HOUSING` | TABLE | 46443799 | 12 | serial_identity | 3 |
| TRACE | `LINK_BARCODE_HOUSING_HISTORY` | TABLE | 326626 | 13 | serial_identity | 3 |
| TRACE | `LINK_BARCODE_PANEL` | TABLE | 31879851 | 7 | serial_identity | 3 |
| TRACE | `LINK_BARCODE_PANEL_BACKUP` | TABLE | 12492 | 7 | serial_identity | 3 |
| TRACE | `LINK_ORDER_PCB` | TABLE | 173 | 7 | genealogy_link | 3 |
| TRACE | `LIST_JIG_BY_PART_NO` | TABLE | 2 | 3 | other_configuration_or_transaction | 2 |
| TRACE | `LIST_PCBA_BY_PCBRAW` | TABLE | 369 | 4 | other_configuration_or_transaction | 3 |
| TRACE | `LOGISTIC_MASTER_DATA` | TABLE | 1536 | 9 | master_configuration | 3 |
| TRACE | `MASTER_PCB_LEVEL` | TABLE | 171486 | 7 | master_configuration | 3 |
| TRACE | `MASTER_PRODUCTION_SCHEDULE` | TABLE | 8082 | 18 | production_order_planning | 3 |
| TRACE | `MATERIAL_TRANSFER` | TABLE | 695001 | 16 | genealogy_link | 3 |
| TRACE | `MATERIAL_TRANSFER_BB` | TABLE | 280324 | 15 | genealogy_link | 3 |
| TRACE | `MATERIAL_TRANSFER_SMD` | TABLE | 8955 | 14 | genealogy_link | 3 |
| TRACE | `MENU_OF_APPLICATION` | TABLE | 197 | 6 | other_configuration_or_transaction | 3 |
| TRACE | `MENU_PERMISSION` | TABLE | 3609 | 5 | other_configuration_or_transaction | 3 |
| TRACE | `MES_INTERNAL_UID` | TABLE | 14875228 | 27 | serial_identity | 3 |
| TRACE | `MI_QPA` | TABLE | 62440 | 3 | other_configuration_or_transaction | 3 |
| TRACE | `MI_REFILL` | TABLE | 203 | 8 | other_configuration_or_transaction | 3 |
| TRACE | `MODEL_PROPERTIES` | TABLE | 3878 | 39 | master_configuration | 3 |
| TRACE | `MV_8D_DOCUMENT` | MATERIALIZED VIEW | 389 | 5 | other_configuration_or_transaction | 3 |
| TRACE | `MV_FINISHED_GOOD_PS` | TABLE | 6521 | 5 | packaging_shipping | 3 |
| TRACE | `MV_HUSQVARNA_PCB_LV` | MATERIALIZED VIEW | 349 | 2 | other_configuration_or_transaction | 3 |
| TRACE | `MV_MASTER_PCB_LEVEL` | MATERIALIZED VIEW | 504386 | 7 | master_configuration | 3 |
| TRACE | `MV_MASTER_PRICE` | MATERIALIZED VIEW | 9421 | 3 | master_configuration | 3 |
| TRACE | `MV_MASTER_ROUTING_SAP` | MATERIALIZED VIEW | 95294 | 18 | production_order_planning | 3 |
| TRACE | `MV_MATERIAL_GROUP` | MATERIALIZED VIEW | 46348 | 5 | production_test | 3 |
| TRACE | `MV_MATERIAL_IN_OUT_SAP` | MATERIALIZED VIEW | 50 | 3 | production_test | 3 |
| TRACE | `MV_MATERIAL_ISSUE` | MATERIALIZED VIEW | 1553603 | 7 | production_test | 3 |
| TRACE | `MV_MATERIAL_ISSUE_SMT` | MATERIALIZED VIEW | 12801 | 7 | production_test | 3 |
| TRACE | `MV_PCB_LEVEL` | MATERIALIZED VIEW | 144977 | 7 | other_configuration_or_transaction | 3 |
| TRACE | `MV_PP_ORDER` | MATERIALIZED VIEW | 5635 | 14 | production_order_planning | 3 |
| TRACE | `MV_PP_ORDER_MIN` | MATERIALIZED VIEW | 31283 | 10 | production_order_planning | 3 |
| TRACE | `MV_PP_STATUS_HISTORY` | MATERIALIZED VIEW | 487551 | 6 | other_configuration_or_transaction | 3 |
| TRACE | `MV_PRICE_TO_CUSTOMER` | MATERIALIZED VIEW | 3478 | 3 | other_configuration_or_transaction | 3 |
| TRACE | `MV_PRICE_TO_GER` | MATERIALIZED VIEW | 2004 | 3 | other_configuration_or_transaction | 3 |
| TRACE | `MV_PRICE_VN_TO_CUSTOMER` | TABLE | 8575 | 3 | other_configuration_or_transaction | 3 |
| TRACE | `MV_PRODUCTION_SCHEDULE_LINK` | MATERIALIZED VIEW | 32632 | 3 | production_order_planning | 3 |
| TRACE | `MV_PRODUCTION_STATE` | MATERIALIZED VIEW | 8241 | 9 | production_test | 3 |
| TRACE | `MV_PROD_ORDER_MASTER_VIEW` | MATERIALIZED VIEW | 594 | 9 | production_order_planning | 3 |
| TRACE | `MV_PURCHASE_ORDERS` | MATERIALIZED VIEW | 6197 | 21 | production_order_planning | 3 |
| TRACE | `NG_CODE` | TABLE | 116 | 9 | quality_performance | 3 |
| TRACE | `OEE_DETAIL` | TABLE | 54150 | 30 | quality_performance | 3 |
| TRACE | `OEE_METRIC` | TABLE | 74 | 9 | quality_performance | 3 |
| TRACE | `OEE_STATE` | TABLE | 3 | 3 | production_test | 3 |
| TRACE | `OUTPUT_TIMELINE` | TABLE | 4 | 9 | other_configuration_or_transaction | 3 |
| TRACE | `PACKING_MASTER_LIST` | TABLE | 5282 | 27 | packaging_shipping | 3 |
| TRACE | `PALLET_GROUP` | TABLE | 0 | 4 | packaging_shipping | 0 |
| TRACE | `PLANNING` | TABLE | 10728293 | 16 | production_order_planning | 3 |
| TRACE | `POTTING_MACHINES_MAINTENANCE` | TABLE | 2 | 10 | other_configuration_or_transaction | 2 |
| TRACE | `PROCESS_LOCK` | TABLE | 8 | 4 | other_configuration_or_transaction | 3 |
| TRACE | `PRODUCTION_PLAN` | TABLE | 16099 | 23 | production_order_planning | 3 |
| TRACE | `PRODUCTION_PLAN_DWH_HISTORY` | TABLE | 71760 | 46 | production_order_planning | 3 |
| TRACE | `previous-ERP production-plan object` | TABLE | 1537 | 41 | production_order_planning | 3 |
| TRACE | `PRODUCTION_PLAN_LINES` | TABLE | 2195 | 9 | production_order_planning | 3 |
| TRACE | `PRODUCTION_PLAN_SMT` | TABLE | 200 | 24 | production_order_planning | 3 |
| TRACE | `PRODUCTION_STAFF` | TABLE | 136 | 7 | production_order_planning | 3 |
| TRACE | `PROD_ORDER_REF` | TABLE | 4638 | 7 | production_order_planning | 3 |
| TRACE | `REWORK_DETAIL` | TABLE | 0 | 7 | production_test | 0 |
| TRACE | `REWORK_HEADER` | TABLE | 0 | 13 | production_test | 0 |
| TRACE | `ROUTING` | TABLE | 24668 | 9 | production_order_planning | 3 |
| TRACE | `ROUTING_STATION` | TABLE | 89 | 8 | production_order_planning | 3 |
| TRACE | `SAFETY_QUANTITY` | TABLE | 2869 | 3 | other_configuration_or_transaction | 3 |
| TRACE | `SAFETY_QUANTITY_BB` | TABLE | 0 | 3 | other_configuration_or_transaction | 0 |
| TRACE | `SAFETY_QUANTITY_SMD` | TABLE | 51 | 3 | other_configuration_or_transaction | 3 |
| TRACE | `SAP_MASTER_BOM` | TABLE | 133142 | 8 | material_inventory | 3 |
| TRACE | `SAP_OPERATION_LIST` | TABLE | 1971 | 21 | other_configuration_or_transaction | 3 |
| TRACE | `SAP_ORDER_OBJECT_STATUS` | TABLE | 999776 | 3 | production_order_planning | 3 |
| TRACE | `SAP_PCB_IN_BOM` | TABLE | 15316 | 7 | material_inventory | 3 |
| TRACE | `SAP_ROUTING_MAP` | TABLE | 0 | 2 | production_order_planning | 0 |
| TRACE | `SAP_SHOP_ORDERS` | TABLE | 808 | 27 | production_order_planning | 3 |
| TRACE | `SAP_WORK_CENTER` | TABLE | 215 | 9 | other_configuration_or_transaction | 3 |
| TRACE | `SCRAP` | TABLE | 313268 | 19 | quality_performance | 3 |
| TRACE | `SCRAP_TYPE` | TABLE | 72 | 4 | quality_performance | 3 |
| TRACE | `SEMI_GOOD_SMD` | TABLE | 8841694 | 19 | material_inventory | 3 |
| TRACE | `SHIFT` | TABLE | 21 | 9 | master_configuration | 3 |
| TRACE | `SHOP_ORDER_HISTORY` | TABLE | 33539 | 13 | production_order_planning | 3 |
| TRACE | `SI_ATS_INVENTORY` | TABLE | 139 | 5 | production_test | 3 |
| TRACE | `SI_DEPARTMENT` | TABLE | 73 | 3 | master_configuration | 3 |
| TRACE | `SI_EQUIPMENT_PLAN` | TABLE | 29321 | 8 | production_order_planning | 3 |
| TRACE | `SI_FAMILY` | TABLE | 565 | 2 | other_configuration_or_transaction | 3 |
| TRACE | `SI_MANUFACTURING_TOOL` | TABLE | 6668 | 21 | other_configuration_or_transaction | 3 |
| TRACE | `SI_MANUF_TOOL_LINK` | TABLE | 7 | 3 | other_configuration_or_transaction | 3 |
| TRACE | `SI_MANUF_TOOL_TYPE` | TABLE | 145 | 9 | other_configuration_or_transaction | 3 |
| TRACE | `SI_PM_HISTORY` | TABLE | 49387 | 12 | other_configuration_or_transaction | 3 |
| TRACE | `SI_PPH` | TABLE | 3604 | 6 | other_configuration_or_transaction | 3 |
| TRACE | `SI_PPH_SMD` | TABLE | 860 | 8 | other_configuration_or_transaction | 3 |
| TRACE | `SI_PRODUCT` | TABLE | 1190 | 3 | other_configuration_or_transaction | 3 |
| TRACE | `SI_PRODUCTION_LAYOUT` | TABLE | 17283 | 13 | production_order_planning | 3 |
| TRACE | `SI_PROGRAMS_ASM` | TABLE | 806 | 5 | other_configuration_or_transaction | 3 |
| TRACE | `SI_PROGRAMS_AVAILABLE` | TABLE | 492 | 14 | other_configuration_or_transaction | 3 |
| TRACE | `SI_STATION` | TABLE | 1915 | 9 | master_configuration | 3 |
| TRACE | `SKILL` | TABLE | 102 | 5 | other_configuration_or_transaction | 3 |
| TRACE | `STATION` | TABLE | 0 | 7 | master_configuration | 0 |
| TRACE | `STIHL_SERIAL_EXPORT` | TABLE | 0 | 9 | serial_identity | 0 |
| TRACE | `STIHL_SERIAL_EXPORT_EMAIL` | TABLE | 595 | 9 | serial_identity | 3 |
| TRACE | `STIHL_SERIAL_NUMBER` | TABLE | 1652198 | 10 | serial_identity | 3 |
| TRACE | `STIHL_SN_MISSING` | TABLE | 8336 | 2 | serial_identity | 3 |
| TRACE | `STIHL_TRANSFER_STATE` | TABLE | 1163 | 10 | serial_identity | 3 |
| TRACE | `SUPPLIER_LINK` | TABLE | 1458956 | 8 | material_inventory | 3 |
| TRACE | `TARGET_FPY` | TABLE | 473 | 4 | quality_performance | 3 |
| TRACE | `TEMP_DOWNTIME` | TABLE | n/a | 30 | quality_performance | 0 |
| TRACE | `TEMP_EFFICIENCY_FOR_MONTH` | TABLE | 7247 | 16 | quality_performance | 3 |
| TRACE | `TEMP_EFFICIENCY_FROM_SAP` | TABLE | 15269 | 13 | quality_performance | 3 |
| TRACE | `TEMP_MANUF_TOOL_TYPE` | TABLE | 33 | 4 | other_configuration_or_transaction | 3 |
| TRACE | `TEMP_PCB_COMPLETE_LINK_FG` | TABLE | 700 | 2 | genealogy_link | 3 |
| TRACE | `TEMP_PPH` | TABLE | 864 | 8 | other_configuration_or_transaction | 3 |
| TRACE | `TEMP_PRICE_TO_CUSTOMER` | TABLE | 0 | 3 | other_configuration_or_transaction | 0 |
| TRACE | `TEMP_PROCESS_LOCK` | TABLE | n/a | 3 | other_configuration_or_transaction | 0 |
| TRACE | `TEMP_STIHL_SERIAL_EXPORT` | TABLE | 16800 | 9 | serial_identity | 3 |
| TRACE | `TEMP_TARGET_KPI` | TABLE | 1461 | 9 | other_configuration_or_transaction | 3 |
| TRACE | `TESTING_DEVICE` | TABLE | 23 | 4 | production_test | 3 |
| TRACE | `THT_INSTRUCTION` | TABLE | 524 | 9 | other_configuration_or_transaction | 3 |
| TRACE | `THT_INSTRUCTION_ADJUST` | TABLE | 110 | 9 | other_configuration_or_transaction | 3 |
| TRACE | `TOOL_LOCATION` | TABLE | 74 | 6 | other_configuration_or_transaction | 3 |
| TRACE | `TRANSFER_BARCODE_HISTORY` | TABLE | 2659862 | 8 | serial_identity | 3 |
| TRACE | `TRS_PROD_HISTORY` | TABLE | 0 | 7 | other_configuration_or_transaction | 0 |
| TRACE | `TRS_PROD_LAYOUT` | TABLE | 4 | 4 | line_control | 3 |
| TRACE | `UPH` | TABLE | 271519 | 5 | other_configuration_or_transaction | 3 |
| TRACE | `VS_COORDINATES` | TABLE | 1178 | 10 | production_test | 3 |
| TRACE | `VS_SAMPLE` | TABLE | 752 | 4 | other_configuration_or_transaction | 3 |
| TRACE | `VS_TYPE` | TABLE | 4 | 3 | other_configuration_or_transaction | 3 |
| TRACE | `WAREHOUSE_TRANSFER` | TABLE | 3585561 | 21 | genealogy_link | 3 |
| TRACE | `WAVE_PROFILES` | TABLE | 12 | 7 | other_configuration_or_transaction | 3 |
| TRACE | `WIP_AREA` | TABLE | 7 | 4 | master_configuration | 3 |
| TRACE | `WIP_CONTROL` | TABLE | 3 | 9 | other_configuration_or_transaction | 3 |
| TRACE | `WORKER_SKILL` | TABLE | 6349 | 5 | other_configuration_or_transaction | 3 |

## Next validation gate

1. Query exact indexed join-key candidates in bounded batches; compare normalized distinct counts and bidirectional coverage.
2. Record join direction, null rate, duplicate rate, temporal validity, and cardinality (1:1, 1:N, N:M).
3. Validate history/current-state transitions separately; unlink/cancel operations mean absence from current tables is not proof of nonexistence.
4. Confirm LINECONTROL-to-TRACE bridge keys from actual values and event semantics; do not equate numeric IDs with order numbers.
5. Promote only reproducible joins to VERIFIED_DATABASE_RELATIONSHIP; attach SQL, counts, sample window, timestamp, and evidence tier.

## Live bounded overlap checks (2026-10-03)

- `LINK_ORDER_PCB` ↔ `LINKED_ORDER_NO`: earlier 100-row and 10-row samples showed high overlap; these are superseded by the full-table two-column validation in the verified-relationship section below (171/173 exact pairs, with two unmatched exceptions).
- `LINK_BARCODE_HOUSING` ↔ `FINISHED_GOOD_PS`: sample attempt hit a 30-second Oracle call timeout while sampling the large finished-good object. No relationship conclusion.
- `FINISHED_GOOD_PS` → `FINISHED_GOOD_PS_HISTORY`: package DDL (`TRS_FINISHED_GOOD_PS_PKG`, `TRS_NG_PKG`) copies `BARCODE_ID`, barcode and process fields to history before deleting current rows. The history trigger is a no-op; `BARCODE_ID` is copied, and history index is nonunique. A safe first-1,000 sample found 0 history-to-current matches and 1 current-to-history ID+barcode match. See `MES_SERIAL_LOGIC_ANALYSIS_2026-10-03.md` and `sample_finished_good_ps_history_lineage_2026-10-03.sql`; the earlier broad fetch error is superseded.
- Other pairs outside the semantic sampler's discovery allowlist were not run; this is a tooling scope limitation, not evidence of no relationship.

## Current completion state

Base-table/MV profiling covers 231 objects; logical dictionary analysis covers 312 distinct table/view/MV names (332 dictionary rows); full Oracle object/dependency inventory covers 1,421 dictionary rows / 1,290 distinct owner-name identities and 2,740 dependency edges. Relationship verification is **not complete**: the 39,090 table/MV metadata candidates are only partially validated, and cross-column genealogy probes remain sample-level. Do not use this report as a complete relational model.

### Additional live sample checks

- `LINK_BARCODE_PANEL` ↔ `LINK_BARCODE_HOUSING`: no shared pseudonym values found across the two 50-row samples. This is **not evidence of no relationship**; the sample windows may not contain corresponding units, and the relevant business key mapping still needs a targeted same-order/same-time probe.
- `LINK_BARCODE_HOUSING` → `LINK_BARCODE_HOUSING_HISTORY`: package DDL copies the current housing row to history with `DATE_OF_REMOVE` before deleting current. The bounded value sample only showed common order/part dimensions; row-level barcode identity/cardinality remains unverified. Do not treat the shared dimensions as the history key.
- `LINK_BARCODE_PANEL_BACKUP` → current panel links: a targeted 100-row sample found 100/100 PCB barcodes in current links, 0 same `PANEL_ID`, and 22 same panel-code pairs. This supersedes the earlier generic pseudonym sample with no overlaps; backup purpose/version semantics remain unresolved. See `sample_link_barcode_panel_backup_overlap_2026-10-03.sql`.

## Database-verified relationship

### `TRACE.LINK_ORDER_PCB` → `TRACE.LINKED_ORDER_NO`

Read-only full-table aggregate and `EXISTS` joins support this two-column mapping:

- `LINK_ORDER_PCB.ORDER_NO` = `LINKED_ORDER_NO.ORDER_NO`
- `LINK_ORDER_PCB.CHILD_ORDER_NO` = `LINKED_ORDER_NO.LINKED_ORDER_NO`

Evidence: `LINK_ORDER_PCB` has 173 rows and 173 distinct parent/child pairs. 171/173 pairs match exactly in the stated direction; the reversed two-column mapping matches 0 pairs. Maximum observed fan-out is 4 child orders per parent and 2 parent orders per child. The two unmatched source pairs have neither parent nor child component present independently in `LINKED_ORDER_NO`. The target is broader and not a simple mirror: latest query returned 10,408 rows, 10,220 distinct pairs, 81 duplicate pair groups, and fan-out up to 6 linked orders per order / 197 orders per linked order. Treat target grain and lifecycle separately; the observed source mapping is consistent with the administrator-confirmed many-to-many semantics.

Detailed aggregate counts are in `trace_verified_relationships_2026-10-03.json`. No raw order identifiers were emitted.

## Candidate value-validation results

### Full-table checks on small indexed candidates

- 741 same-name, same-type candidate column pairs were selected where both columns were indexed and both objects had at most 10,000 estimated rows. All 741 full-table distinct-value overlap queries completed with no query errors; raw values were not returned or persisted.
- Results: 471 pairs had some overlap and 270 had zero overlap. Categories: 317 partial overlaps, 152 one-side subsets, 2 high bidirectional overlaps, and **0 exact value-set equalities**.
- A positive overlap is not proof of a relationship: generic `ID`/`IDX` values can collide across unrelated tables. Example candidates with high overlap include `DATA_MI.IDX` ↔ `LIST_PCBA_BY_PCBRAW.IDX` (330 shared distinct values; 362 vs 369) and `DATA_CABLE_DIMENSION_CHECK.IDX` ↔ `DATA_PRE_ATS_1.IDX` (1,510 shared; 1,592 vs 1,780); both remain unverified because `IDX` is a generic sequence-like field.
- Full results: `trace_linecontrol_small_indexed_candidate_validation_2026-10-03.json`.

### Bounded samples on large semantic-key candidates

- 785 indexed candidates on semantic-key column names were sampled across 73 unique table/column endpoints; up to 100 unordered non-null values were fetched per endpoint. All endpoint queries completed; raw values were compared in memory only and were not persisted.
- Results: 48/785 candidate pairs had sample overlap; 737/785 had no overlap in the bounded samples. Empty sample overlap does not prove absence of a full-table relationship.
- Strong sample signals include `DATA_HIGH_VOLTAGE.BARCODE` ↔ `DATA_LASER_MARKING.BARCODE` (98 shared values across 99 and 100 sampled distinct values). Numeric `BARCODE_ID` overlap is not a valid key where triggers assign IDs from independent sequences; see the rejected-candidate section below.
- Full results: `trace_large_semantic_candidate_sample_overlap_2026-10-03.json`.

### Verified logical barcode mapping and rejected numeric-ID joins

- `FINISHED_GOOD_TR.BARCODE` = `BARCODE.BARCODE`: full-table check matched 317,506/317,964 source rows; 317,318 also matched `ORDER_NO`; 317,317 matched both `ORDER_NO` and `PART_NO`. There are 458 unmatched rows and 34 duplicate source barcode groups (maximum 2 rows per barcode). `BARCODE.BARCODE` is unique; preserve source row grain. Reproducible SQL: `verify_finished_good_tr_barcode_master_2026-10-03.sql`.
- **Rejected:** `FINISHED_GOOD_TR.BARCODE_ID` ↔ `BARCODE.BARCODE_ID` and `FINISHED_GOOD_TR.BARCODE_ID` ↔ `SEMI_GOOD_SMD.BARCODE_ID`. Their triggers use independent sequences. Full ID joins returned 313,743 and 309,494 rows respectively, but zero joined rows had matching barcode strings; the second also had zero order/part matches. These are numeric sequence collisions, not entity joins.
- **Rejected:** `LINK_BARCODE_HOUSING.BARCODE_ID` ↔ `BARCODE.BARCODE_ID`. Triggers use independent sequences; a 946/1,000 numeric sample overlap had zero order matches and only 9 part matches. Do not join these tables by this ID.
- Trigger-to-sequence assignments are cataloged in `trace_surrogate_key_sequence_map_2026-10-03.json`; rejected and verified evidence is in `trace_verified_relationships_2026-10-03.json`.

### Full-table validation on all small semantic-key candidates

- Exhaustive small-table pass: all **5,480** unique same-name/type metadata candidates where both endpoint tables had `NUM_ROWS <= 10,000` were compared by cached SHA-256 hashes of each endpoint's complete distinct value set. All 768 endpoint queries completed without errors; only aggregate counts were persisted.
- Results: 2,085 zero overlaps; 1,098 partial overlaps; 394/362 one-side subsets; 325 exact value-set equalities; 2 high bidirectional overlaps; 1,214 pairs had one or both endpoints empty (non-evidence). Exact equality is not automatically a key: 322/325 exact sets have at most 10 values; the other three are `MONTHH`, `WEEK`, and `DEPARTMENT_NO` domains, not entity keys.
- The two high bidirectional overlaps are `CUSTOMER_VERSION_MASTER_DATA.PART_NO` ↔ `PACKING_MASTER_LIST.PART_NO` (156 shared distinct values; 171 vs 166) and `GSID_PATTERN.PATTERN_ID` ↔ `GSID_PATTERN_DETAIL.PATTERN_ID` (844 shared IDs; code confirms a header/detail join, with orphan exceptions).
- Combined candidate coverage: **39,068/39,090 (99.9437%)** unique metadata pairs have value evidence: 5,480 full-table distinct comparisons for small tables and 33,588 bounded Oracle `SAMPLE(1)` comparisons for large-table pairs. Twenty-two pairs could not be compared because `FINAL_RESULT_OF_FG.REMARK` timed out. Earlier 741 indexed, 2,071 semantic and 785 large-sample runs are subsets of these comprehensive runs and must not be added.
- Large-sample results: 14,295 zero overlap, 9,780 positive overlap, 6,654 high bidirectional overlap, 2,797 one-empty, 62 both-empty and 22 endpoint errors. Of the 6,654 high overlaps, 6,332 have at most 10 distinct sampled values; higher-cardinality overlaps are mostly `DAYY`, `TIMEE`, `MONTHH`, `WEEK`, plus work-center fields. Treat them as domain overlap, not keys. Work-center mappings were separately validated against the unique master.
- Full results: `trace_all_small_metadata_candidate_validation_2026-10-03.json`; older targeted subsets: `trace_linecontrol_small_semantic_candidate_validation_2026-10-03.json`; consolidated metrics: `relationship_candidate_validation_summary_2026-10-03.json`.

### Additional verified SAP order-operation mapping

- `SAP_OPERATION_LIST.ORDER_NO` = `SAP_SHOP_ORDERS.ORDER_NO`: 1,971 operation rows across 661 distinct orders; all 661 orders match the 808 distinct shop-order records. The join yields exactly 1,971 rows and 1,971 distinct order/operation pairs; maximum 8 operations per order. `PART_NO` matches on all 1,971 joined rows (zero mismatches).
- This supports a header-to-operation-detail relationship in the local snapshots. No declared FK was found; upstream SAP refresh/lifecycle semantics remain separate.
- Reproducible SQL: `../sap/verify_sap_operation_list_shop_orders_2026-10-03.sql`; aggregate evidence is in `trace_verified_relationships_2026-10-03.json`.

### Verified DATA_MI station overlaps

- `DATA_MI.BARCODE` → `DATA_ICT.BARCODE`: all 362/362 source rows matched; all matched on `ORDER_NO` and `PART_NO`.
- `DATA_MI.BARCODE` → `DATA_ATS.BARCODE`: 172/362 source rows matched; all 172 also matched on `ORDER_NO` and `PART_NO`. This is a verified partial overlap, not a universal station dependency.
- Reproducible SQL: `verify_data_mi_ict_ats_barcode_2026-10-03.sql`; aggregate evidence is in `trace_verified_relationships_2026-10-03.json`.

### Part master, line master and SMT/MES-loaded material data mappings

- `MODEL_PROPERTIES.PART_NO` is an enabled unique primary key. Full distinct-value checks show complete source coverage: `MV_FINISHED_GOOD_PS` 738/738, `TARGET_FPY` 472/472, `PACKING_MASTER_LIST` 166/166, `CUSTOMER_VERSION_MASTER_DATA` 171/171, and `SAFETY_QUANTITY_SMD` 18/18.
- `PRODUCTION_PLAN_LINES.LINE_ID` → `LINE.LINE_ID`: 21/22 distinct plan-line IDs match the unique line master; one unmatched ID remains.
- `PRODUCTION_PLAN_SMT.ORDER_NO+PART_NO` → `previous-ERP production-plan object.ORDER_NO+PART_NO`: all 142/142 distinct pairs match; order-only coverage is also 142/142. Keep order/part context and source row grain.
- Reproducible SQL: `verify_small_dimension_relationships_2026-10-03.sql`; aggregate evidence is in `trace_verified_relationships_2026-10-03.json`.

## Cross-column genealogy probes (bounded samples)

Same-name candidate generation cannot discover business mappings where source and target columns have different names. Additional 1,000-row bounded probes found:

- `LINK_BARCODE_PANEL.PCB_BARCODE` → `BARCODE.BARCODE`: 1,000/1,000 first-row and 5,000/5,000 block-sampled rows matched; all matched on `ORDER_NO` and `PART_NO`. The full-table query timed out at 60 seconds, so this remains sample-only.
- `LINK_BARCODE_HOUSING.BARCODE_ID` → `BARCODE.BARCODE_ID`: 946/1,000 numeric values overlapped, but trigger DDL proves independent sequences. Treat as a sequence collision, not a key; order matched in 0 and part in 9.
- `MES_INTERNAL_UID.EXTERNAL_UID` → `GSID_SERIAL_ID.SERIAL_ID`: 100/1,000 sampled external UIDs matched; all 100 matched rows also agreed on `ORDER_NO_FA` and `PART_NO_FA`. This is sample-level evidence only.
- Housing-to-finished-good block sample: `FRIWO_BARCODE` matched `FINISHED_GOOD_PS.INTERNAL_BARCODE` in 4,960/5,000 rows; `CUSTOMER_BARCODE` matched `FINISHED_GOOD_PS.BARCODE` on the same FG row in 4,954/5,000. All matched `PART_NO`; only 2,230 matched `ORDER_NO` because 2,724 matching FG rows had `ORDER_NO` NULL. Strong sample-only mapping.
- The same housing sample found zero `FRIWO_BARCODE` → `BARCODE.BARCODE` and zero `CUSTOMER_BARCODE` → `GSID_SERIAL_ID.SERIAL_ID` matches, despite a code-defined supplier-link path. The current population/lifecycle discrepancy remains unresolved.
- `PANEL_BARCODE`, `PANEL_BARCODE2`, and sampled `MES_INTERNAL_UID.INTERNAL_UID` did not overlap with tested target fields; these are not proofs of absence. A broader housing-to-`MES_INTERNAL_UID.EXTERNAL_UID` probe timed out at 60 seconds.

Full aggregate counts, caveats and the timeout are recorded in `trace_cross_column_genealogy_sample_checks_2026-10-03.json`; no raw identifiers were persisted.

## Materialized-view dependency and refresh analysis

All 20 MVs were inspected; all DDL extractions succeeded. Every MV reports demand refresh mode. Four report `NEEDS_COMPILE`: `LINECONTROL.MV_PRD_LAYOUT_STATUS`, `TRACE.MV_PCB_LEVEL`, `TRACE.MV_PRODUCTION_STATE`, and `TRACE.MV_PROD_ORDER_MASTER_VIEW`. `TRACE.MV_PCB_LEVEL` last refreshed 2024-03-18; `TRACE.MV_8D_DOCUMENT` last refreshed 2023-11-02; `TRACE.MV_PP_ORDER` last refreshed 2026-09-28. `STALENESS=UNDEFINED` is not evidence of freshness. See `schema_mview_analysis_2026-10-03.md` and `schema_mview_ddl_2026-10-03.json`. No MV was refreshed or recompiled.

## Large process-station barcode overlap checks (block samples)

- `DATA_ATS.BARCODE` → `DATA_ICT.BARCODE`: 4,998/5,000 sampled rows matched by barcode; only 3,130 matched on order/part. Barcode-only joins can cross order contexts.
- `DATA_LASER_MARKING.BARCODE` → `DATA_HIGH_VOLTAGE.BARCODE`: 4,908/5,000 sampled rows matched by barcode and the same order/part.
- `DATA_ATE_PRE_POTTING.BARCODE` → `DATA_HIGH_VOLTAGE.BARCODE`: 4,762/5,000 matched by barcode; 4,159 also matched order/part.
- `DATA_HIGH_VOLTAGE.BARCODE` → `DATA_ATS.BARCODE`: 128/5,000 sampled rows matched, all with same order/part. `DATA_FINAL_TEST` → `DATA_HIGH_VOLTAGE`: 17/880 sampled rows matched (13 with same order/part).
- These are block samples, not full-table relations or process-sequence proof. Preserve event timestamps, order and part; do not infer station succession from barcode overlap alone. Results: `trace_process_station_barcode_checks_2026-10-03.json`.


## LINECONTROL live relationships and code semantics

- `LINECONTROL.LINE_EVENTS.LINE_ID` → `TRACE.LINE.LINE_ID`: 117,211/117,251 event rows map; 40 rows use one unmatched line ID. `LINE_EVENTS_TRG` confirms the lookup by `:NEW.LINE_ID` to `TRACE.LINE.LINE_DESCRIPTION`.
- `LINECONTROL.LINE_EVENTS.STATE_ID` → `LINECONTROL.LINE_STATE.ID`: 117,251/117,251 rows map across 14 distinct states. The insert trigger reads `DESCRIPTION_VN` using this ID.
- `LINECONTROL.LINE_LAST_STATE` → `LINECONTROL.MV_PRD_LAYOUT_STATUS` by `(ORDER_NO, PART_NO)`: 9/17 rows match both fields. Treat this as partial current-context overlap, not table equivalence.
- Cross-schema code confirms `LINE_LAST_STATE` is a current line/order/part bridge: `TRACE.P_UPDATE_OUTPUT_TIMELINE` reads order and part by line; `TRS_MATERIAL_TRANSFER_PGK` uses it to select MI/BB order context and optional WIP order; `GET_ADDITIONAL_DATA` uses line state to look up model properties. `P_GET_LINE_EFF` uses `LINE_EVENTS` as event-time input for MI/BB efficiency calculations.
- `LINE_EVENTS.ORDER_ID` is numeric while other order identifiers are often character values. The trigger writes `TO_CHAR(:NEW.ORDER_ID)` into `LINE_LAST_STATE.ORDER_NO`; consumers also compare `ORDER_ID` to character parameters. Do not silently equate it with a SAP order number without normalization and join validation.
- Live layout counts: current 26,137 rows, backup 15,294, history 15,270. IDs overlap current↔backup 12,916, current↔history 12,916, backup↔history 15,270; `(PART_NO, POSITION, STATION_NAME)` overlaps are 11,595, 11,595 and 15,243 respectively. However, history `DELETE_DATE` and `MODIFY_DATE` are null in all 15,270 rows; backup/history lifecycle semantics remain unresolved.
- Four skill tables (`SKILL_EVENTS`, `SKILL_LAYOUT`, `SKILL_LIST`, `SKILL_MATRIX`) are empty in the current database. Their zero-overlap candidate results are non-evidence, not rejected relationships.
- Reproducible aggregate SQL: `verify_linecontrol_relationships_2026-10-03.sql`; structured evidence: `linecontrol_runtime_relationship_analysis_2026-10-03.json`; source evidence is stored in `schema_code_relationship_analysis_2026-10-03.json`.

### Targeted semantic candidates beyond the promoted set

- `SKILL.SKILL_NO2` → `WORKER_SKILL.SKILL_NO2`: 92/92 distinct worker-skill values map to the unique skill master; all 6,632 worker-skill rows match. Promoted as a verified data mapping.
- `LEAD_BARCODE.BARCODE` ↔ `LEAD_BARCODE_PRINTING.BARCODE`: 80 distinct values overlap; 99/115 lead rows and 80/175 printing rows match. Direction/lifecycle remains unproven.
- `SI_PROGRAMS_ASM.PART_NO` ↔ `SI_PROGRAMS_AVAILABLE.PART_NO`: 182/211 ASM part values overlap; 739/806 ASM rows and 197/492 available rows match. Different row grains mean part-only joins may multiply records; test SIDE/LINE/SETUP_NAME.
- `MASTER_PRODUCTION_SCHEDULE.ORDER_NO+PART_NO` ↔ `previous-ERP production-plan object.ORDER_NO+PART_NO`: 402 distinct pairs overlap; 898/8,082 MPS rows and 1,383/1,537 MES-loaded material data rows match. MPS retains multiple schedule/lifecycle rows per pair.
- `MV_PROD_ORDER_MASTER_VIEW.ORDER_NO+PART_NO` ↔ `previous-ERP production-plan object.ORDER_NO+PART_NO`: 155/161 distinct MV pairs overlap; 573/594 MV rows match. Treat as high-overlap candidate, not a declared FK.
- `TEMP_PPH.PART_NO` → `SI_PPH.PART_NO`: 860/864 TEMP_PPH parts map; no searched source-code path establishes staging/refresh semantics.
- Reproducible SQL and aggregate results: `verify_targeted_semantic_candidates_2026-10-03.sql` and `trace_targeted_semantic_candidate_validation_2026-10-03.json`.

## Large history/current-state relationships established from PL/SQL

- `FINISHED_GOOD_PS_HISTORY` is populated by copying current `FINISHED_GOOD_PS` rows before deletion in packaging and NG/rework procedures. Some paths deduplicate by barcode; others insert snapshots. The history trigger is a no-op; `BARCODE_ID` is copied and nonunique. Therefore history is a lifecycle sink with potentially multiple rows per barcode, not a one-to-one current mirror.
- `LINK_BARCODE_HOUSING_HISTORY` receives copies before unlink/customer-barcode update; unlink sets `DATE_OF_REMOVE`. `P_UNLINK_SPATRONIC` may write the supplier barcode into `FRIWO_BARCODE`, so column meaning is operation-specific.
- `TRANSFER_BARCODE_HISTORY` records directional old/new barcode and order/part for conversion operations; it is a lineage log, not current state.
- `LINK_BARCODE_PANEL_BACKUP` uses the current panel sequence, but no copy procedure was found. Its sample overlap with current panel links remains bounded evidence only.
- A 60-second broad query against large history/current tables timed out; no zero-overlap conclusion is drawn. See `schema_code_relationship_analysis_2026-10-03.json` and `MES_SERIAL_LOGIC_ANALYSIS_2026-10-03.md`.

## Invalid object / materialized-view status (read-only)

- Current dictionary check finds 9 invalid objects: 4 materialized views, 3 views, 1 package body and 1 procedure. Only `TRACE.V_EXPORT_FESTOOL` has a visible compiler error (`ORA-12154` resolving `previous-ERP logical object`); the other 8 have no `ALL_ERRORS` rows.
- `TRACE.MV_PCB_LEVEL` is `NEEDS_COMPILE`, last refreshed 2024-03-18; `TRACE.MV_PROD_ORDER_MASTER_VIEW` depends on it and is also `NEEDS_COMPILE`. `TRACE.MV_PRODUCTION_STATE` and `LINECONTROL.MV_PRD_LAYOUT_STATUS` are also invalid/NEEDS_COMPILE, despite no visible compiler diagnostics.
- `TRACE.TRS_REPORT_PKG` references unresolved external `previous-ERP supplier lookup object`; `P_CHECK_LEAD_BARCODE` references `SYS_STUB_FOR_PURITY_ANALYSIS` with no visible status. `V_EXPORT_FESTOOL` DDL uses `previous-ERP order confirmation view@previous-ERP logical object` and also joins current FG barcode to housing customer barcode.
- No compile, refresh, grant or DDL action was performed. Treat these as operational follow-up items requiring separate change control, not as database relationships verified by this analysis. Structured details: `invalid_object_compile_status_2026-10-03.json`.
