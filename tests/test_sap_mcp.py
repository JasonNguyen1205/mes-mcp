from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mes_mcp.connectors.sap_oracle import (
    SAP_COMPATIBILITY_OBJECTS,
    SAP_OBJECTS,
    SAP_NAMESPACED_OBJECTS,
    SAP_METADATA_OBJECTS,
    SAP_METADATA_ONLY_OBJECTS,
    SAP_REFERENCE_OBJECTS,
    _identifier,
    _metadata_identifier,
    _query_identifier,
    warehouse_managed_stock_evidence,
    _rows,
    _sap_matnr_lookup,
    _sap_rows,
    material_procurement_evidence,
    material_readiness_evidence,
    material_readiness_order_discovery,
    order_component_requirements,
    order_material_staging_readiness,
    query_sap_link,
    sample_sap_row,
    sap_link_health,
)
from mes_mcp.tools.sap import _sap_knowledge_search


class SapMaterialReadinessOrderDiscoveryTests(unittest.TestCase):
    def test_discovery_uses_mv_pp_order_and_cross_checks_aufk(self):
        mv_rows = [
            {"AUFNR": "000001031075", "AUART": "ZP01", "GSTRP": "20261103", "GAMNG": 100, "GMEIN": "ST"},
            {"AUFNR": "000001031090", "AUART": "ZP01", "GSTRP": "20261104", "GAMNG": 50, "GMEIN": "ST"},
        ]
        aufk_rows = [
            {"AUFNR": "000001031075", "AUART": "ZP01", "WERKS": "1020", "LOEKZ": ""},
            {"AUFNR": "000001031090", "AUART": "ZP01", "WERKS": "6730", "LOEKZ": ""},
        ]
        with (
            patch("mes_mcp.connectors.sap_oracle._rows", return_value=mv_rows) as mv_query,
            patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=aufk_rows) as aufk_query,
        ):
            result = material_readiness_order_discovery(limit=10)
        sql, binds = mv_query.call_args.args[:2]
        self.assertIn("FROM TRACE.MV_PP_ORDER", sql)
        self.assertNotIn("V_PRODUCTION_PLAN", sql)
        self.assertIn("AUART = 'ZP01'", sql)
        self.assertIn("LTRIM(AUFNR, '0') LIKE :order_prefix", sql)
        self.assertEqual(binds["order_prefix"], "%")
        self.assertEqual(result["source"], "TRACE.MV_PP_ORDER")
        self.assertTrue(result["scope_complete"])
        self.assertEqual([row["WERKS"] for row in result["rows"]], ["1020", "6730"])
        self.assertIn("FROM SAPSR3.AUFK@S4", aufk_query.call_args.args[0])

    def test_discovery_marks_missing_aufk_cross_check_incomplete(self):
        mv_rows = [{"AUFNR": "000001031075", "AUART": "ZP01"}]
        with (
            patch("mes_mcp.connectors.sap_oracle._rows", return_value=mv_rows),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[]),
        ):
            result = material_readiness_order_discovery(limit=10)
        self.assertEqual(result["status"], "UNVERIFIED_AUFK_CROSS_CHECK_INCOMPLETE")
        self.assertFalse(result["scope_complete"])
        self.assertEqual(result["missing_aufnr"], ["000001031075"])

    def test_explicit_order_missing_from_mv_pp_order_never_falls_back_to_aufk(self):
        with (
            patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]),
            patch("mes_mcp.connectors.sap_oracle._sap_rows") as aufk_query,
        ):
            result = material_readiness_order_discovery(explicit_orders=["1031075"], limit=10)
        self.assertEqual(result["source"], "TRACE.MV_PP_ORDER")
        self.assertTrue(result["scope_complete"])
        self.assertEqual(result["count"], 0)
        aufk_query.assert_not_called()

    def test_discovery_uses_aufnr_keyset_and_rejects_offset_paging(self):
        with (
            patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]) as mv_query,
            patch("mes_mcp.connectors.sap_oracle._sap_rows") as aufk_query,
        ):
            result = material_readiness_order_discovery(limit=10, after_aufnr="000001031075")
        sql, binds = mv_query.call_args.args[:2]
        self.assertIn("AUFNR > :after_aufnr", sql)
        self.assertEqual(binds["after_aufnr"], "000001031075")
        self.assertEqual(result["status"], "VERIFIED_EMPTY_AFTER_CURSOR")
        aufk_query.assert_not_called()
        with self.assertRaises(ValueError):
            material_readiness_order_discovery(page_offset=10)


class SapLinkHealthTests(unittest.TestCase):
    def test_z_custom_ppds_history_is_explicitly_allowlisted(self):
        self.assertEqual(_query_identifier("ZTB_PPDS_HISTORY"), "ZTB_PPDS_HISTORY")
        self.assertEqual(_metadata_identifier("ZTB_PPDS_HISTORY"), "ZTB_PPDS_HISTORY")
        self.assertIn("ZTB_PPDS_HISTORY", SAP_OBJECTS)
        self.assertIn("ZTB_PPDS_HISTORY", SAP_METADATA_OBJECTS)

    def test_namespaced_identifiers_are_explicitly_allowlisted(self):
        self.assertEqual(_query_identifier('/SCWM/AQUA'), '/SCWM/AQUA')
        self.assertEqual(_metadata_identifier('/SCWM/TMAPSTLOC'), '/SCWM/TMAPSTLOC')
        self.assertEqual(_metadata_identifier('/SAPAPO/MATMAP'), '/SAPAPO/MATMAP')
        self.assertEqual(_query_identifier('/SAPAPO/AHT_TRCO'), '/SAPAPO/AHT_TRCO')
        self.assertEqual(_metadata_identifier('/SAPAPO/AHT_TRCO'), '/SAPAPO/AHT_TRCO')
        self.assertEqual(SAP_NAMESPACED_OBJECTS, frozenset({'/SCWM/AQUA', '/SCWM/TMAPSTLOC', '/SCWM/QUAN', '/SCWM/TCATGT', '/SCWM/ORDIM_C', '/SCWM/ORDIM_L', '/SCWM/TCAT', '/SAPAPO/MATKEY', '/SAPAPO/MATMAP', '/SAPAPO/AHT_TRCO'}))
        with self.assertRaises(ValueError):
            _query_identifier('/SCWM/UNAPPROVED')
        with self.assertRaises(ValueError):
            _metadata_identifier('/EVIL/TABLE')

    def test_business_query_identifier_requires_explicit_allowlist(self):
        self.assertEqual(_query_identifier("AFKO"), "AFKO")
        with self.assertRaisesRegex(ValueError, "approved business-query allowlist"):
            _query_identifier("UNAPPROVED_TABLE")
        with self.assertRaisesRegex(ValueError, "approved business-query allowlist"):
            _query_identifier("KNA1")

    def test_sap_source_validator_accepts_quoted_namespace_with_s4(self):
        from mes_mcp.tools.sap import _validate_sap_source
        sql = 'SELECT MANDT, MATID FROM SAPSR3."/SAPAPO/MATMAP"@S4 WHERE MANDT = :mandt AND EXT_MATNR = :matnr'
        _validate_sap_source(sql, {"mandt": "500", "matnr": "20003565"}, {"/SAPAPO/MATMAP"})
        tracking_sql = 'SELECT * FROM SAPSR3."/SAPAPO/AHT_TRCO"@S4 WHERE MANDT = :mandt AND ORDERID = :order_id'
        _validate_sap_source(tracking_sql, {"mandt": "500", "order_id": "123"}, {"/SAPAPO/AHT_TRCO"})

    def test_change_document_queries_require_narrow_bound_scope(self):
        from mes_mcp.tools.sap import _validate_sap_source

        # Scope-guard regression only; DDIC fields were verified separately through live DD03L.
        cdhdr_sql = (
            "SELECT MANDANT, OBJECTCLAS, OBJECTID, CHANGENR, UDATE, UTIME "
            "FROM SAPSR3.CDHDR@S4 WHERE MANDANT=:mandant "
            "AND OBJECTCLAS=:object_class AND OBJECTID=:object_id "
            "AND UDATE >= :date_from AND UDATE <= :date_to "
            "ORDER BY UDATE, UTIME, CHANGENR"
        )
        cdhdr_binds = {
            "mandant": "500",
            "object_class": "EINKBELEG",
            "object_id": "4500095037",
            "date_from": "20261001",
            "date_to": "20261127",
        }
        self.assertEqual(
            _validate_sap_source(cdhdr_sql, cdhdr_binds, set(SAP_OBJECTS)),
            cdhdr_sql,
        )
        with self.assertRaisesRegex(ValueError, "bound UDATE range"):
            _validate_sap_source(
                cdhdr_sql.replace("AND UDATE >= :date_from AND UDATE <= :date_to", ""),
                cdhdr_binds,
                set(SAP_OBJECTS),
            )

        cdpos_sql = (
            "SELECT MANDANT, OBJECTCLAS, OBJECTID, CHANGENR, TABNAME, TABKEY, FNAME, "
            "CHNGIND, VALUE_OLD, VALUE_NEW FROM SAPSR3.CDPOS@S4 "
            "WHERE MANDANT=:mandant AND OBJECTCLAS=:object_class AND OBJECTID=:object_id "
            "AND CHANGENR IN (:change1,:change2) AND TABNAME=:table_name "
            "AND FNAME IN (:field1,:field2) ORDER BY CHANGENR, TABKEY, FNAME"
        )
        cdpos_binds = {
            "mandant": "500",
            "object_class": "EINKBELEG",
            "object_id": "4500095037",
            "change1": "0000000001",
            "change2": "0000000002",
            "table_name": "EKPO",
            "field1": "MENGE",
            "field2": "BANFN",
        }
        self.assertEqual(
            _validate_sap_source(cdpos_sql, cdpos_binds, set(SAP_OBJECTS)),
            cdpos_sql,
        )
        with self.assertRaisesRegex(ValueError, "bound TABNAME filter"):
            _validate_sap_source(
                cdpos_sql.replace("AND TABNAME=:table_name", ""),
                cdpos_binds,
                set(SAP_OBJECTS),
            )
        with self.assertRaisesRegex(ValueError, "bound FNAME filter"):
            _validate_sap_source(
                cdpos_sql.replace("AND FNAME IN (:field1,:field2)", ""),
                cdpos_binds,
                set(SAP_OBJECTS),
            )

    def test_query_sap_link_supports_only_quoted_allowlisted_namespace(self):
        sql = 'SELECT RAWTOHEX(MATID) AS MATID_HEX FROM SAPSR3."/SCWM/AQUA"@S4 WHERE MANDT = :mandt'
        with patch('mes_mcp.connectors.sap_oracle._sap_rows', return_value=[{'MATID_HEX': 'A' * 32}]) as rows:
            result = query_sap_link('/SCWM/AQUA', sql, limit=1, binds={'mandt': '500'})
        self.assertEqual(result['object'], '/SCWM/AQUA')
        self.assertEqual(result['rows_returned'], 1)
        self.assertIn('"/SCWM/AQUA"@S4', rows.call_args.args[0])
        with self.assertRaises(ValueError):
            query_sap_link('/SCWM/AQUA', 'SELECT * FROM SAPSR3.AQUA@S4', limit=1)

    def test_query_sap_link_requires_narrow_bom_validation_scopes(self):
        cases = {
            "AENR": (("MANDT", "mandt", "500"), ("AENNR", "aennr", "005000000001")),
            "AEOI": (("MANDT", "mandt", "500"), ("AENNR", "aennr", "005000000001"), ("AETYP", "aetyp", "02"), ("OBJKT", "objkt", "M00004141")),
            "T415S": (("MANDT", "mandt", "500"), ("STLST", "stlst", "01")),
            "T415T": (("MANDT", "mandt", "500"), ("SPRAS", "spras", "E"), ("STLST", "stlst", "01")),
            "T419S": (("MANDT", "mandt", "500"), ("AENST", "aenst", "02")),
            "T419T": (("MANDT", "mandt", "500"), ("SPRAS", "spras", "E"), ("AENST", "aenst", "02")),
            "TCC01": (("AETYP", "aetyp", "02"),),
        }
        for table, filters in cases.items():
            where = " AND ".join(f"{column} = :{bind}" for column, bind, _ in filters)
            binds = {bind: value for _, bind, value in filters}
            sql = f"SELECT * FROM SAPSR3.{table}@S4 WHERE {where}"
            with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[]) as rows:
                result = query_sap_link(table, sql, limit=10, binds=binds)
            self.assertEqual(result["rows_returned"], 0)
            rows.assert_called_once()
            for column, bind, _ in filters:
                missing_sql = sql.replace(f"{column} = :{bind}", "1 = 1")
                with self.subTest(table=table, column=column), self.assertRaisesRegex(ValueError, f"bound {column}"):
                    query_sap_link(table, missing_sql, limit=10, binds=binds)

    def test_query_sap_link_ddic_metadata_requires_source_specific_bound_filters(self):
        valid_cases = [
            ("DD04L", "ROLLNAME = :rollname", {"rollname": "KZBDP"}),
            ("DD04T", "ROLLNAME = :rollname AND DDLANGUAGE = :language", {"rollname": "KZBDP", "language": "E"}),
            ("DD07L", "DOMNAME = :domname", {"domname": "XFELD"}),
            ("DD07T", "DOMNAME = :domname AND DDLANGUAGE = :language", {"domname": "XFELD", "language": "E"}),
        ]
        for table, predicate, binds in valid_cases:
            sql = f"SELECT * FROM SAPSR3.{table}@S4 WHERE {predicate}"
            with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[]) as rows:
                result = query_sap_link("MARA", sql, limit=10, binds=binds)
            self.assertEqual(result["rows_returned"], 0)
            rows.assert_called_once()
        with self.assertRaisesRegex(ValueError, "bound ROLLNAME"):
            query_sap_link("MARA", "SELECT * FROM SAPSR3.DD04L@S4 WHERE 1=1", limit=10)
        with self.assertRaisesRegex(ValueError, "bound DDLANGUAGE"):
            query_sap_link("MARA", "SELECT * FROM SAPSR3.DD04T@S4 WHERE ROLLNAME=:rollname", limit=10, binds={"rollname": "KZBDP"})

    def test_ewm_stock_rejects_invalid_cursor_before_query(self):
        with patch('mes_mcp.connectors.sap_oracle._sap_rows') as rows:
            result = warehouse_managed_stock_evidence('20003565', '6730', '673D', '0000166037', after_cursor='bad')
        self.assertEqual(result['status'], 'UNVERIFIED')
        self.assertIn('64 hex', result['error'])
        rows.assert_not_called()

    def test_ewm_empty_aqua_result_is_scoped_no_quants_with_direct_guid(self):
        matid_hex = bytes(range(16)).hex().upper()
        verified_schema = {
            "results": [
                {"object": name, "status": "VERIFIED_FIELDS"}
                for name in ("/SCWM/TMAPSTLOC", "T000", "MARA", "/SCWM/AQUA")
            ]
        }
        with (
            patch("mes_mcp.connectors.sap_oracle.verify_sap_reference_schema", return_value=verified_schema),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=[
                [{"LGNUM": "WH01"}],
                [{"MATID_HEX": matid_hex}],
                [],
            ]),
        ):
            result = warehouse_managed_stock_evidence("20003565", "6730", "673D", "0000166037", limit=10)
        self.assertEqual(result["status"], "VERIFIED_SCOPE_NO_QUANTS")
        self.assertIn("SCM_MATID_GUID16", result["material_mapping"]["source"])
        self.assertTrue(result["page_exhausted"])
        self.assertFalse(result["page_may_be_incomplete"])

    def test_ewm_stock_returns_raw_rows_and_composite_next_cursor(self):
        raw_guid = bytes(range(16))
        matid_hex = raw_guid.hex().upper()
        parent1, stock1 = "1" * 32, "2" * 32
        parent2, stock2 = "3" * 32, "4" * 32

        def stock_row(parent, stock):
            return {
                "GUID_PARENT_HEX": parent, "GUID_STOCK_HEX": stock,
                "MATID_HEX": matid_hex, "LGNUM": "WH01", "CHARG": "0000166037",
                "CAT": "B", "QUAN": 5, "UNIT": "ST",
            }

        verified_schema = {
            "results": [
                {"object": name, "status": "VERIFIED_FIELDS"}
                for name in ("/SCWM/TMAPSTLOC", "T000", "MARA", "/SCWM/AQUA")
            ]
        }
        with (
            patch("mes_mcp.connectors.sap_oracle.verify_sap_reference_schema", return_value=verified_schema),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=[
                [{"LGNUM": "WH01"}],
                [{"MATID_HEX": matid_hex}],
                [stock_row(parent1, stock1), stock_row(parent2, stock2)],
            ]) as rows,
        ):
            result = warehouse_managed_stock_evidence("20003565", "6730", "673D", "0000166037", limit=1)
        self.assertEqual(result["status"], "VERIFIED_ROWS")
        self.assertEqual(result["rows_returned"], 1)
        self.assertTrue(result["page_may_be_incomplete"])
        self.assertEqual(result["next_cursor"], parent1 + stock1)
        self.assertIn("RAWTOHEX(a.MATID)", rows.call_args.args[0])
        self.assertIn("ORDER BY a.GUID_PARENT, a.GUID_STOCK", rows.call_args.args[0])
        self.assertIn("SCM_MATID_GUID16", rows.call_args_list[1].args[0])
        self.assertIn("JOIN SAPSR3.T000@S4", rows.call_args_list[0].args[0])

    def test_ewm_query_can_list_all_batches_in_exact_storage_location(self):
        matid_hex = bytes(range(16)).hex().upper()
        verified_schema = {
            "results": [
                {"object": name, "status": "VERIFIED_FIELDS"}
                for name in ("/SCWM/TMAPSTLOC", "T000", "MARA", "/SCWM/AQUA")
            ]
        }
        quant = {
            "GUID_PARENT_HEX": "1" * 32,
            "GUID_STOCK_HEX": "2" * 32,
            "MATID_HEX": matid_hex,
            "LGNUM": "6730",
            "CHARG": "0000132074",
            "CAT": "F2",
            "QUAN": 121,
            "UNIT": "ST",
        }
        with (
            patch("mes_mcp.connectors.sap_oracle.verify_sap_reference_schema", return_value=verified_schema),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=[
                [{"LGNUM": "6730"}],
                [{"MATID_HEX": matid_hex}],
                [quant],
            ]) as rows,
        ):
            result = warehouse_managed_stock_evidence("20002517", "6730", "673C", limit=10)
        self.assertEqual(result["status"], "VERIFIED_ROWS")
        self.assertEqual(result["rows"][0]["CHARG"], "0000132074")
        self.assertEqual(result["scope"]["quant_grain"], "warehouse-level; /SCWM/AQUA has no LGORT column")
        self.assertNotIn("CHARG = :batch", rows.call_args_list[2].args[0])

    def test_health_uses_exact_dual_query(self):
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[{"PING": 1}]) as rows:
            result = sap_link_health()
        self.assertEqual(rows.call_args.args[0], "SELECT 1 AS PING FROM SAPSR3.DUAL@S4 WHERE :probe_nonce IS NOT NULL")
        self.assertIn("probe_nonce", rows.call_args.args[1])
        self.assertEqual(result["status"], "HEALTHY")
        self.assertTrue(result["reachable"])
        self.assertEqual(result["link"], "S4")
        self.assertEqual(result["mode"], "read_only")
        self.assertTrue(result["checked_at"].endswith("+00:00"))

    def test_health_reports_remote_error_without_credentials(self):
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=RuntimeError("ORA-12541: TNS:no listener")):
            result = sap_link_health()
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertFalse(result["reachable"])
        self.assertEqual(result["error_type"], "RuntimeError")
        self.assertTrue(result["checked_at"].endswith("+00:00"))
        self.assertNotIn("password", result["error_message"].lower())

    def test_query_sap_link_wraps_existing_where_and_order_by(self):
        query = "SELECT AUFNR FROM SAPSR3.AUFK@S4 WHERE MANDT = '500' ORDER BY AUFNR"
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[{"AUFNR": "000001234567"}]) as rows:
            result = query_sap_link("AUFK", query, limit=1)

        executed_sql, executed_binds = rows.call_args.args[:2]
        self.assertIn("SELECT * FROM (SELECT AUFNR FROM SAPSR3.AUFK@S4 WHERE", executed_sql)
        self.assertIn("ORDER BY AUFNR) SAP_QUERY_PAGE WHERE ROWNUM <= :b_limit", executed_sql)
        self.assertEqual(executed_binds, {"b_limit": 1})
        self.assertEqual(result["rows_returned"], 1)
        self.assertEqual(rows.call_args.kwargs["timeout_ms"], 60000)

    def test_sample_sap_row_uses_required_star_rownum_query(self):
        with patch(
            "mes_mcp.connectors.sap_oracle._sap_rows",
            return_value=[{"MATNR": "000000000001962170"}],
        ) as rows:
            result = sample_sap_row("MARA", timeout_ms=60000)
        sql, binds = rows.call_args.args[:2]
        self.assertEqual(
            sql,
            "SELECT * FROM (SELECT * FROM SAPSR3.MARA@S4 WHERE ROWNUM <= 1) SAP_QUERY_PAGE WHERE ROWNUM <= :b_limit",
        )
        self.assertEqual(binds, {"b_limit": 1})
        self.assertEqual(result["status"], "VERIFIED_ROW")
        self.assertEqual(result["rows_returned"], 1)

    def test_query_sap_link_rejects_mismatched_remote_source(self):
        with self.assertRaisesRegex(ValueError, "does not match allowlisted object"):
            query_sap_link("AUFK", "SELECT USERNAME FROM SAPSR3.USR02@S4", limit=1)

    def test_connection_status_uses_currently_verified_dual_probe(self):
        from mes_mcp.connectors.sap_oracle import connection_status
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[{"REACHABLE": 1}]) as rows:
            result = connection_status()
        self.assertEqual(rows.call_args.args[0], "SELECT 1 AS REACHABLE FROM DUAL@S4 WHERE :probe_nonce IS NOT NULL")
        self.assertIn("probe_nonce", rows.call_args.args[1])
        self.assertTrue(result["reachable"])
        self.assertTrue(result["checked_at"].endswith("+00:00"))


class SapMcpAllowlistTests(unittest.TestCase):
    def test_known_standard_and_custom_objects(self):
        self.assertEqual(_identifier("resb"), "RESB")
        self.assertEqual(_identifier("zfwvn_po_sched"), "ZFWVN_PO_SCHED")

    def test_sap_tool_descriptors_explain_metadata_vs_business_row_access(self):
        from mes_mcp.tools.sap import build_sap_bundle
        descriptions = {tool.name: tool.description for tool in build_sap_bundle().tools}
        self.assertIn("metadata-only", descriptions["sap_allowed_objects"])
        self.assertIn("COLUMN_ID", descriptions["sap_object_columns"])
        self.assertIn("UNVERIFIED", descriptions["sap_order_component_requirements"])

    def test_sql_corrections_are_searchable_from_mes_sap_knowledge_tool(self):
        result = _sap_knowledge_search("VBEP EDATU Basic Start Date GSTRP", limit=20)
        sources = {item["source"] for item in result["results"]}
        self.assertIn("SAP_SQL_QUERY_CORRECTIONS.md", sources)
        self.assertTrue(any("VBEP.EDATU" in item["text"] for item in result["results"]))

    def test_user_provided_bom_stock_reference_is_searchable(self):
        from mes_mcp.tools.sap import _sap_knowledge_search
        result = _sap_knowledge_search("BOM phantom MAST STKO STAS STPO MARD stock", limit=20)
        sources = {item["source"] for item in result["results"]}
        self.assertIn("SAP_SD_PP_MM_BOM_STOCK_REFERENCE_2026-10-17.md", sources)
        hit = next(item for item in result["results"] if item["source"] == "SAP_SD_PP_MM_BOM_STOCK_REFERENCE_2026-10-17.md")
        self.assertIn("reference", hit["text"].lower())

    def test_policy_requires_explicit_business_object_allowlist(self):
        self.assertEqual(_identifier("MARA"), "MARA")
        for name in (
            "USR02",
            "ZCUSTOM_TABLE",
            "SYS",
            "SYSTEM",
            "SYS_USER_TABLE",
            "SYSTEM_CONFIG",
            "ZIFS_CUSTOM",
        ):
            with self.subTest(name=name), self.assertRaises(ValueError):
                _identifier(name)

    def test_rejects_injection(self):
        with self.assertRaises(ValueError):
            _identifier("RESB WHERE 1=1")

    def test_kna1_is_metadata_only_not_business_allowlisted(self):
        self.assertIn("KNA1", SAP_METADATA_ONLY_OBJECTS)
        self.assertIn("KNA1", SAP_METADATA_OBJECTS)
        self.assertNotIn("KNA1", SAP_OBJECTS)
        self.assertEqual(_metadata_identifier("kna1"), "KNA1")
        with self.assertRaisesRegex(ValueError, "approved metadata-discovery set"):
            _metadata_identifier("KNA1_UNAPPROVED")

    def test_allowlist_is_not_empty(self):
        self.assertIn("EKBE", SAP_OBJECTS)
        self.assertIn("MARD", SAP_OBJECTS)
        self.assertIn("MCHB", SAP_OBJECTS)
        self.assertIn("VBAK", SAP_REFERENCE_OBJECTS)
        self.assertIn("VBAK", SAP_OBJECTS)
        self.assertIn("ACDOCA", SAP_OBJECTS)
        self.assertIn("PLAF", SAP_OBJECTS)
        self.assertIn("QPCT", SAP_OBJECTS)
        # Narrow change-document access for exact PO/PR history; live query activation is separate.
        self.assertIn("CDHDR", SAP_OBJECTS)
        self.assertIn("CDPOS", SAP_OBJECTS)
        # Expanded QM/status discovery candidates; live DDIC existence remains unverified.
        for name in ("QBFA", "QAPL", "QAUF", "QMEL", "QMMA", "QPLM", "QPRU"):
            self.assertIn(name, SAP_OBJECTS)
        self.assertIn("MDKP", SAP_OBJECTS)
        # Project SAP references include plant and MRP customizing tables.
        self.assertIn("T001W", SAP_OBJECTS)
        self.assertIn("T438T", SAP_OBJECTS)
        for name in ("AENR", "AEOI", "T415S", "T415T", "T419S", "T419T", "TCC01"):
            self.assertIn(name, SAP_OBJECTS)
        self.assertEqual(_metadata_identifier("vbep"), "VBEP")
        self.assertIn("MKPF", SAP_COMPATIBILITY_OBJECTS)
        self.assertIn("MSEG", SAP_COMPATIBILITY_OBJECTS)
        self.assertEqual(_identifier("VBAK"), "VBAK")
        self.assertEqual(_identifier("MSEG"), "MSEG")

    def test_reference_tables_are_business_allowlisted_and_ddic_remains_scoped(self):
        from mes_mcp.tools.sap import _validate_sap_source

        sql = (
            "SELECT FIELDNAME FROM SAPSR3.DD03L@S4 "
            "WHERE TABNAME = :table_name ORDER BY POSITION"
        )
        self.assertEqual(
            _validate_sap_source(sql, {"table_name": "AFPO"}, set(SAP_OBJECTS)),
            sql,
        )
        with self.assertRaisesRegex(ValueError, "TABNAME"):
            _validate_sap_source(
                "SELECT FIELDNAME FROM SAPSR3.DD03L@S4 ORDER BY FIELDNAME",
                {},
                set(SAP_OBJECTS),
            )
        business_sql = "SELECT VBELN FROM SAPSR3.VBAK@S4 WHERE MANDT = :mandt"
        self.assertEqual(
            _validate_sap_source(business_sql, {"mandt": "500"}, set(SAP_OBJECTS)),
            business_sql,
        )
        with self.assertRaisesRegex(ValueError, "Missing bind values.*MANDT"):
            _validate_sap_source(business_sql, {}, set(SAP_OBJECTS))

    def test_bom_validation_sources_require_exact_client_and_business_keys(self):
        from mes_mcp.tools.sap import _validate_sap_source

        cases = {
            "AENR": (("MANDT", "mandt"), ("AENNR", "aennr")),
            "AEOI": (("MANDT", "mandt"), ("AENNR", "aennr"), ("AETYP", "aetyp"), ("OBJKT", "objkt")),
            "T415S": (("MANDT", "mandt"), ("STLST", "stlst")),
            "T415T": (("MANDT", "mandt"), ("SPRAS", "spras"), ("STLST", "stlst")),
            "T419S": (("MANDT", "mandt"), ("AENST", "aenst")),
            "T419T": (("MANDT", "mandt"), ("SPRAS", "spras"), ("AENST", "aenst")),
            "TCC01": (("AETYP", "aetyp"),),
        }
        values = {"mandt": "500", "aennr": "005000000001", "aetyp": "02", "objkt": "M00004141", "stlst": "01", "spras": "E", "aenst": "02"}
        for table, filters in cases.items():
            where = " AND ".join(f"{column} = :{bind}" for column, bind in filters)
            binds = {bind: values[bind] for _, bind in filters}
            sql = f"SELECT * FROM SAPSR3.{table}@S4 WHERE {where}"
            self.assertEqual(_validate_sap_source(sql, binds, set(SAP_OBJECTS)), sql)
            for column, bind in filters:
                missing_filter_sql = sql.replace(f"{column} = :{bind}", "1 = 1")
                with self.subTest(table=table, column=column), self.assertRaisesRegex(ValueError, f"bound {column}"):
                    _validate_sap_source(missing_filter_sql, binds, set(SAP_OBJECTS))
        t415t_sql = "SELECT * FROM SAPSR3.T415T@S4 WHERE MANDT = :mandt AND SPRAS = :spras AND STLST = :stlst"
        with self.assertRaisesRegex(ValueError, "bound SPRAS"):
            _validate_sap_source(t415t_sql.replace("AND SPRAS = :spras", ""), {"mandt": "500", "stlst": "01"}, set(SAP_OBJECTS))

    def test_ddic_metadata_sources_require_source_specific_bound_keys(self):
        from mes_mcp.tools.sap import _validate_sap_source

        cases = [
            ("DD03L", "TABNAME", "tabname", {"tabname": "T415S"}),
            ("DD04L", "ROLLNAME", "rollname", {"rollname": "KZBDP"}),
            ("DD04T", "ROLLNAME", "rollname", {"rollname": "KZBDP", "language": "E"}),
            ("DD07L", "DOMNAME", "domname", {"domname": "XFELD"}),
            ("DD07T", "DOMNAME", "domname", {"domname": "XFELD", "language": "E"}),
        ]
        for table, filter_column, bind_name, binds in cases:
            extra = " AND DDLANGUAGE = :language" if table in {"DD04T", "DD07T"} else ""
            sql = f"SELECT * FROM SAPSR3.{table}@S4 WHERE {filter_column} = :{bind_name}{extra}"
            self.assertEqual(_validate_sap_source(sql, binds, set(SAP_OBJECTS)), sql)
            with self.subTest(table=table), self.assertRaises(ValueError):
                _validate_sap_source(sql.replace(f"{filter_column} = :{bind_name}", "1 = 1"), binds, set(SAP_OBJECTS))
        dd04t_sql = "SELECT * FROM SAPSR3.DD04T@S4 WHERE ROLLNAME = :rollname"
        with self.assertRaisesRegex(ValueError, "DDLANGUAGE"):
            _validate_sap_source(dd04t_sql, {"rollname": "KZBDP"}, set(SAP_OBJECTS))

    def test_catalog_metadata_uses_select_star_and_bounded_pagination(self):
        from mes_mcp.connectors.sap_oracle import object_columns
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[
            {"OWNER": "SAPSR3", "TABLE_NAME": "MARA", "COLUMN_ID": 1, "COLUMN_NAME": "MANDT"},
        ]) as rows:
            result = object_columns("MARA", after_column_id=0, page_size=10, metadata_source="catalog")
        sql = rows.call_args.args[0]
        self.assertIn("SELECT *", sql)
        self.assertIn("FROM ALL_TAB_COLUMNS@S4", sql)
        self.assertEqual(rows.call_args.args[1], {"name": "MARA", "after_column_id": 0})
        self.assertEqual(rows.call_args.kwargs["limit"], 10)
        self.assertEqual(result[0]["COLUMN_NAME"], "MANDT")

    def test_reference_object_metadata_is_discovery_only_and_paginated(self):
        from mes_mcp.connectors.sap_oracle import object_columns, object_inventory
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[
            {"OWNER": "SAPSR3", "TABLE_NAME": "VBAK", "COLUMN_ID": 1, "COLUMN_NAME": "MANDT"},
            {"OWNER": "SAPSR3", "TABLE_NAME": "VBAK", "COLUMN_ID": 2, "COLUMN_NAME": "VBELN"},
        ]) as rows:
            columns = object_columns("VBAK", after_column_id=1, page_size=2)
        self.assertEqual([item["COLUMN_ID"] for item in columns], [1, 2])
        self.assertEqual(rows.call_args.args[1], {"name": "VBAK", "after_column_id": 1})
        self.assertEqual(rows.call_args.kwargs["limit"], 2)
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[]) as rows:
            inventory = object_inventory(["VBAK"])
        self.assertEqual(rows.call_args.args[1], {"name": "VBAK"})
        self.assertEqual(inventory["results"][0]["status"], "not_returned")

    def test_inventory_default_batch_is_bounded_to_ten(self):
        from mes_mcp.connectors.sap_oracle import object_inventory
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[] ) as rows:
            result = object_inventory()
        self.assertEqual(result["requested"], 10)
        self.assertEqual(rows.call_count, 10)

    def test_inventory_rejects_empty_explicit_batch(self):
        from mes_mcp.connectors.sap_oracle import object_inventory
        with self.assertRaises(ValueError):
            object_inventory([])

    def test_inventory_rejects_oversized_batch(self):
        from mes_mcp.connectors.sap_oracle import object_inventory
        with self.assertRaises(ValueError):
            object_inventory(sorted(SAP_OBJECTS)[:11])

    def test_component_requirements_uses_normalized_aufnr_and_mv_pp_order_dates_without_bridge(self):
        date_row = {"AUFNR": "000001027475", "OBJNR": "OR000001027475",
                    "GSTRP": "20261020", "GLTRP": "20261120",
                    "GSTRS": "20261021", "GLTRS": "20261121"}
        resb = [{"AUFNR": "000001027475", "MATNR": "000000000020000712",
                 "COMP_PART_NO": "20000712", "REQUIRED_QTY": 38400,
                 "WITHDRAWN_QTY": 0, "OPEN_QTY": 38400, "UOM": "ST",
                 "PLANT": "6730", "DELETION_FLAG": None}]
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[date_row]) as local_rows, \
             patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=resb) as sap_rows:
            result = order_component_requirements("1027475")
        self.assertEqual(local_rows.call_count, 1)
        self.assertIn("TRACE.MV_PP_ORDER", local_rows.call_args.args[0])
        self.assertNotIn("TRACE.SAP_SHOP_ORDERS", local_rows.call_args.args[0])
        self.assertIn("SAPSR3.RESB@S4", sap_rows.call_args.args[0])
        self.assertEqual(sap_rows.call_args.args[1]["aufnr_0"], "000001027475")
        self.assertEqual(result["evidence_status"], "VERIFIED_LIVE_RESB_ROWS")
        self.assertEqual(result["rows"][0]["COMP_PART_NO"], "20000712")
        self.assertEqual(result["so_no"], "1027475")
        self.assertEqual(result["normalized_aufnr"], "000001027475")
        self.assertEqual(result["identifier_resolution"], "VERIFIED_NORMALIZED_AUFNR")
        self.assertEqual(result["production_order_dates"]["source"], "TRACE.MV_PP_ORDER")
        self.assertEqual(result["production_order_dates"]["basic_start_date"], "20261020")
        self.assertEqual(result["production_order_dates"]["basic_finish_date"], "20261120")
        self.assertEqual(result["production_order_dates"]["scheduled_start_date"], "20261021")
        self.assertEqual(result["production_order_dates"]["scheduled_finish_date"], "20261121")
        self.assertEqual(result["component_demand_summary"][0]["open_qty"], 38400)
        self.assertEqual(result["component_demand_summary"][0]["sap_matnr"], "000000000020000712")
        self.assertEqual(result["component_demand_summary"][0]["component_material"], "20000712")
        self.assertEqual(result["procurement_references"][0]["sap_matnr"], "000000000020000712")

    def test_component_requirements_does_not_require_bridge_row_for_demand(self):
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]), \
             patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[]) as sap_rows:
            result = order_component_requirements("1027475")
        sap_rows.assert_called_once()
        self.assertEqual(sap_rows.call_args.args[1]["aufnr_0"], "000001027475")
        self.assertEqual(result["evidence_status"], "VERIFIED_QUERY_NO_ROWS")
        self.assertEqual(result["identifier_resolution"], "VERIFIED_NORMALIZED_AUFNR")
        self.assertEqual(result["bridge_source"], None)

    def test_component_requirements_rejects_non_numeric_identifier_without_bridge_fallback(self):
        with patch("mes_mcp.connectors.sap_oracle._rows") as local_rows, \
             patch("mes_mcp.connectors.sap_oracle._sap_rows") as sap_rows:
            result = order_component_requirements("MES-1")
        local_rows.assert_not_called()
        sap_rows.assert_not_called()
        self.assertEqual(result["evidence_status"], "UNVERIFIED_IDENTIFIER_FORMAT")
        self.assertEqual(result["identifier_resolution"], "UNVERIFIED_IDENTIFIER_FORMAT")

    def test_procurement_does_not_claim_eta_or_allocation(self):
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]):
            result = material_procurement_evidence("MAT-1")
        self.assertEqual(result["allocation_status"], "NOT_PROVEN_TO_PRODUCTION_ORDER")
        self.assertIn("do not label as ETD/ETA", result["date_semantics"])

    def test_readiness_stays_unverified(self):
        with patch("mes_mcp.connectors.sap_oracle.order_component_requirements",
                   return_value={"rows": [{"COMP_PART_NO": "MAT-1"}], "order_no": "MES-1"}), \
             patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]) as rows, \
             patch("mes_mcp.connectors.sap_oracle.order_material_staging_readiness",
                   return_value={"staging_status": "NOT_FOUND"}) as staging:
            result = material_readiness_evidence("MES-1")
        self.assertEqual(rows.call_count, 0)
        staging.assert_not_called()
        self.assertEqual(result["procurement_readiness"], "UNVERIFIED")
        self.assertNotIn("mes_line_staging", result)
        self.assertNotIn("mes_actual_issue", result)
        self.assertIn("no MES material-issue, staging, fulfillment or MI source used for Material Readiness", result["excluded_claims"])
        self.assertIn("no PO-to-order allocation by material number alone", result["excluded_claims"])

    def test_readiness_uses_production_order_plant_when_caller_plant_mismatches(self):
        demand = {"rows": [{"MATNR": "MAT-1", "COMP_PART_NO": "MAT-1", "PLANT": "6710"}], "order_no": "1020001",
                  "sap_aufnrs": ["000001020001"], "identifier_resolution": "VERIFIED_NORMALIZED_AUFNR"}
        with patch("mes_mcp.connectors.sap_oracle.order_component_requirements", return_value=demand), \
             patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]) as rows, \
             patch("mes_mcp.connectors.sap_oracle.order_material_staging_readiness",
                   return_value={"staging_status": "UNVERIFIED"}):
            result = material_readiness_evidence("MES-1", plant="6730")
        po_call = next(call for call in rows.call_args_list if "TRACE.MV_PURCHASE_ORDERS" in call.args[0])
        self.assertEqual(po_call.args[1]["plant"], "6710")
        procurement = result["candidate_procurement"]
        self.assertEqual(procurement["plant"], "6710")
        self.assertEqual(procurement["plant_resolution"], "SAPSR3.RESB.WERKS")
        self.assertEqual(procurement["requested_plant"], "6730")
        self.assertTrue(procurement["requested_plant_differs_from_order"])

    def test_sap_matnr_normalization_preserves_non_numeric_keys(self):
        self.assertEqual(_sap_matnr_lookup("01825591"), "000000000001825591")
        self.assertEqual(_sap_matnr_lookup("000000000001825591"), "000000000001825591")
        self.assertEqual(_sap_matnr_lookup("MAT-1"), "MAT-1")

    def test_readiness_uses_normalized_keys_and_retains_original_material_code(self):
        demand_rows = [
            {"MATNR": "000000000001825591", "COMP_PART_NO": "01825591"},
            {"MATNR": "000000000001847650", "COMP_PART_NO": "01847650"},
            {"MATNR": "MAT-1", "COMP_PART_NO": "MAT-1"},
        ]
        po_row = {"MATERIALNO": "000000000001825591", "PURCHASENO": "4500094400", "ITEM": "00010"}
        with patch("mes_mcp.connectors.sap_oracle.order_component_requirements",
                   return_value={"rows": [{**row, "PLANT": "6730"} for row in demand_rows], "order_no": "1029957",
                          "sap_aufnrs": ["000001029957"], "identifier_resolution": "VERIFIED_NORMALIZED_AUFNR"}), \
             patch("mes_mcp.connectors.sap_oracle._rows", return_value=[po_row]) as rows, \
             patch("mes_mcp.connectors.sap_oracle.order_material_staging_readiness",
                   return_value={"staging_status": "NOT_READY"}):
            result = material_readiness_evidence("1029957")
        po_call = next(call for call in rows.call_args_list
                       if "TRACE.MV_PURCHASE_ORDERS" in call.args[0])
        binds = po_call.args[1]
        self.assertIn("000000000001825591", binds.values())
        self.assertIn("000000000001847650", binds.values())
        self.assertIn("MAT-1", binds.values())
        self.assertEqual(result["candidate_procurement"]["rows"][0]["component_material_codes_original"], ["01825591"])
        self.assertEqual(result["candidate_procurement"]["rows"][0]["material_key_normalized"], "000000000001825591")
        mapping = result["candidate_procurement"]["material_key_mapping"]
        self.assertTrue(any(
            item["component_material_code_original"] == "01825591"
            and item["sap_matnr"] == "000000000001825591"
            and item["sap_matnr_normalized"] == "000000000001825591"
            for item in mapping
        ))
        self.assertTrue(result["candidate_procurement"]["raw_material_key_complete"])
        self.assertEqual(result["overall_material_readiness"], "UNVERIFIED")

    def test_component_summary_groups_by_raw_matnr_not_display_material(self):
        resb = [
            {"AUFNR": "000001027475", "RSNUM": "1", "RSPOS": "10",
             "MATNR": "RAW-MATNR-A", "COMP_PART_NO": "DISPLAY-X",
             "PLANT": "6730", "UOM": "ST", "REQUIRED_QTY": 10,
             "WITHDRAWN_QTY": 0, "OPEN_QTY": 10, "DELETION_FLAG": None},
            {"AUFNR": "000001027475", "RSNUM": "1", "RSPOS": "20",
             "MATNR": "RAW-MATNR-B", "COMP_PART_NO": "DISPLAY-X",
             "PLANT": "6730", "UOM": "ST", "REQUIRED_QTY": 20,
             "WITHDRAWN_QTY": 0, "OPEN_QTY": 20, "DELETION_FLAG": None},
        ]
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]), \
             patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=resb):
            result = order_component_requirements("1027475")

        summary = result["component_demand_summary"]
        self.assertEqual(len(summary), 2)
        self.assertEqual({item["sap_matnr"] for item in summary}, {"RAW-MATNR-A", "RAW-MATNR-B"})
        self.assertEqual({item["component_material"] for item in summary}, {"DISPLAY-X"})
        self.assertTrue(all(item["raw_material_key_status"] == "VERIFIED_RAW_KEY" for item in summary))

    def test_component_summary_keeps_missing_raw_key_unverified(self):
        resb = [{
            "AUFNR": "000001027475", "RSNUM": "1", "RSPOS": "10",
            "MATNR": None, "COMP_PART_NO": "01825591", "PLANT": "6730",
            "UOM": "ST", "REQUIRED_QTY": 10, "WITHDRAWN_QTY": 0,
            "OPEN_QTY": 10, "DELETION_FLAG": None,
        }]
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]), \
             patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=resb):
            result = order_component_requirements("1027475")

        summary = result["component_demand_summary"]
        self.assertEqual(len(summary), 1)
        self.assertIsNone(summary[0]["sap_matnr"])
        self.assertEqual(summary[0]["component_material"], "01825591")
        self.assertEqual(summary[0]["raw_material_key_status"], "UNVERIFIED_MISSING_RAW_KEY")
        self.assertFalse(result["raw_material_key_complete"])
        self.assertEqual(result["raw_material_key_missing_rows"], 1)

    def test_missing_raw_matnr_is_not_reconstructed_from_display_code(self):
        demand = {
            "rows": [{"AUFNR": "000001029957", "RSNUM": "1", "RSPOS": "10",
                      "MATNR": None, "COMP_PART_NO": "01825591", "PLANT": "6730"}],
            "order_no": "1029957",
            "sap_aufnrs": ["000001029957"],
            "identifier_resolution": "VERIFIED_NORMALIZED_AUFNR",
        }
        with patch("mes_mcp.connectors.sap_oracle.order_component_requirements", return_value=demand), \
             patch("mes_mcp.connectors.sap_oracle._rows") as rows:
            result = material_readiness_evidence("1029957")

        rows.assert_not_called()
        procurement = result["candidate_procurement"]
        self.assertEqual(procurement["normalized_keys_searched"], 0)
        self.assertFalse(procurement["coverage_complete"])
        self.assertEqual(procurement["unresolved_material_key_rows"][0]["component_material"], "01825591")
        self.assertIsNone(result["component_reconciliation"][0]["sap_matnr"])
        self.assertEqual(result["component_reconciliation"][0]["raw_material_key_status"], "UNVERIFIED_MISSING_RAW_MATNR")

    def test_staging_readiness_reads_custom_fulfillment_views_but_stays_unverified(self):
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[
            {"ORDER_NO": "MES-1", "BB_RECEIVED": 0}
        ]) as rows:
            result = order_material_staging_readiness("MES-1")
        self.assertEqual(rows.call_count, 2)
        self.assertIn("TRACE.V_MATERIAL_FULFILL_FG_STATUS", rows.call_args_list[0].args[0])
        self.assertIn("TRACE.V_MATERIAL_FULFILL_MI_STATUS", rows.call_args_list[1].args[0])
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertEqual(result["staging_status"], "UNVERIFIED")
        self.assertEqual(result["evidence"]["fg_fulfillment"]["status"], "VERIFIED_ROWS")

class SapRowsHelperTests(unittest.TestCase):
    """SAP helper queries must use the unified MES read-only query function."""

    def test_delegates_to_unified_mes_query_with_binds_and_limits(self):
        with patch(
            "mes_mcp.connectors.oracle_mes.read_only_query",
            return_value={"rows": [{"REACHABLE": 1}], "result_status": "VERIFIED"},
        ) as query:
            result = _sap_rows("SELECT 1 AS REACHABLE FROM DUAL@S4", {"p": 1}, limit=5, timeout_ms=999999)
        query.assert_called_once_with(
            sql="SELECT 1 AS REACHABLE FROM DUAL@S4",
            binds={"p": 1},
            limit=5,
            timeout_ms=999999,
        )
        self.assertEqual(result, [{"REACHABLE": 1}])

    def test_local_projection_reads_use_the_unified_mes_query_path(self):
        with patch(
            "mes_mcp.connectors.oracle_mes.read_only_query",
            return_value={"rows": [{"COUNT": 2}], "result_status": "VERIFIED"},
        ) as query:
            result = _rows("SELECT COUNT(*) AS COUNT FROM TRACE.MV_PURCHASE_ORDERS", limit=1)
        query.assert_called_once_with(
            sql="SELECT COUNT(*) AS COUNT FROM TRACE.MV_PURCHASE_ORDERS",
            binds={},
            limit=1,
            timeout_ms=15000,
        )
        self.assertEqual(result, [{"COUNT": 2}])

    def test_empty_success_is_empty_not_an_error(self):
        with patch(
            "mes_mcp.connectors.oracle_mes.read_only_query",
            return_value={"rows": [], "result_status": "NOT_FOUND"},
        ):
            self.assertEqual(_sap_rows("SELECT 1 FROM DUAL@S4", limit=1), [])

    def test_unverified_result_raises_and_is_not_converted_to_empty(self):
        with (
            patch(
                "mes_mcp.connectors.oracle_mes.read_only_query",
                return_value={"rows": [], "result_status": "UNVERIFIED", "error": "DPY-4011 timeout"},
            ),
            self.assertRaisesRegex(RuntimeError, "DPY-4011"),
        ):
            _sap_rows("SELECT 1 FROM DUAL@S4", limit=1)

    def test_validates_limit_bounds_before_query(self):
        with patch("mes_mcp.connectors.oracle_mes.read_only_query") as query:
            with self.assertRaises(ValueError):
                _sap_rows("SELECT 1 FROM DUAL@S4", limit=0)
            with self.assertRaises(ValueError):
                _sap_rows("SELECT 1 FROM DUAL@S4", limit=501)
        query.assert_not_called()


class MaterialReadinessWorkflowTests(unittest.TestCase):
    def test_all_component_keys_over_100_are_searched_in_bounded_batches(self):
        demand_rows = [{"MATNR": f"MAT-{i:03d}", "COMP_PART_NO": f"MAT-{i:03d}",
                        "REQUIRED_QTY": 1, "PLANT": "6730"} for i in range(101)]
        demand = {
            "rows": demand_rows, "evidence_status": "VERIFIED_LIVE_RESB_ROWS",
            "truncated_or_limited": False, "identifier_resolution": "VERIFIED_NORMALIZED_AUFNR",
            "sap_aufnrs": ["000001000001"], "mapped_production_order_count": 1,
        }
        with patch("mes_mcp.connectors.sap_oracle.order_component_requirements", return_value=demand), \
             patch("mes_mcp.connectors.sap_oracle._rows", side_effect=[[], []]) as rows:
            result = material_readiness_evidence("100001")
        po_calls = [call for call in rows.call_args_list if "TRACE.MV_PURCHASE_ORDERS" in call.args[0]]
        self.assertEqual(len(po_calls), 2)
        self.assertEqual([sum(1 for k in call.args[1] if k.startswith("material_")) for call in po_calls], [100, 1])
        procurement = result["candidate_procurement"]
        self.assertEqual(procurement["normalized_keys_searched"], 101)
        self.assertEqual(procurement["truncated_material_count"], 0)
        self.assertEqual(len(procurement["material_key_mapping"]), 101)
        self.assertTrue(procurement["coverage_complete"])
        self.assertEqual(result["overall_material_readiness"], "UNVERIFIED")

    def test_normalized_identifier_is_used_directly_without_bridge_pagination(self):
        with patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]) as local_rows, \
             patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[]) as sap_rows:
            result = order_component_requirements("1027475", limit=200)
        self.assertEqual(local_rows.call_count, 1)  # MV_PP_ORDER date lookup only
        self.assertIn("TRACE.MV_PP_ORDER", local_rows.call_args.args[0])
        self.assertNotIn("TRACE.SAP_SHOP_ORDERS", local_rows.call_args.args[0])
        self.assertEqual(sap_rows.call_count, 1)
        self.assertEqual(result["normalized_aufnr"], "000001027475")
        self.assertFalse(result["bridge_truncated_or_limited"])
        self.assertEqual(result["evidence_status"], "VERIFIED_QUERY_NO_ROWS")

    def test_workflow_checklist_has_blockers_and_never_claims_ready(self):
        demand = {
            "rows": [{"COMP_PART_NO": "MAT-1"}], "evidence_status": "UNVERIFIED",
            "truncated_or_limited": True, "bridge_truncated_or_limited": True,
            "bridge_rows": [{"WERKS": "6730"}],
        }
        with patch("mes_mcp.connectors.sap_oracle.order_component_requirements", return_value=demand), \
             patch("mes_mcp.connectors.sap_oracle._rows", return_value=[]):
            result = material_readiness_evidence("MES-1")
        checklist = result["workflow_checklist"]
        self.assertEqual(checklist["status"], "UNVERIFIED")
        self.assertTrue(checklist["blockers"])
        self.assertTrue(checklist["next_actions"])
        self.assertEqual(checklist["demand_coverage"], "UNVERIFIED")
        self.assertEqual(checklist["bridge_coverage"], "UNVERIFIED")
        self.assertEqual(result["overall_material_readiness"], "UNVERIFIED")


if __name__ == "__main__":
    unittest.main()


class SapMaterialStockToolTests(unittest.TestCase):
    def test_material_stock_evidence_uses_bounded_mard_query(self):
        from mes_mcp.connectors.sap_oracle import material_stock_evidence
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[{
            "MANDT": "500", "MATNR": "00000000000123456", "WERKS": "6730",
            "LGORT": "0001", "LABST": 10, "INSME": 0, "SPEME": 0,
            "UMLME": 0, "EINME": 0, "RETME": 0,
        }]) as rows:
            result = material_stock_evidence("123456", "6730", "0001", limit=10)
        sql, binds = rows.call_args.args[:2]
        self.assertIn("FROM SAPSR3.MARD@S4", sql)
        # Single-material binding uses '=' not 'IN'
        self.assertIn("MATNR = :matnr", sql)
        # _sap_material_key zero-pads numeric IDs to 18 chars; mandt hardcoded "500"
        self.assertEqual(binds["mandt"], "500")
        self.assertEqual(binds["matnr"], "000000000000123456")
        self.assertEqual(binds["plant"], "6730")
        self.assertEqual(rows.call_args.kwargs["timeout_ms"], 30000)
        self.assertTrue(result["read_only"])

    def test_material_stock_evidence_reports_query_error_as_unverified(self):
        from mes_mcp.connectors.sap_oracle import material_stock_evidence
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=RuntimeError("schema not verified")):
            result = material_stock_evidence("123456", "6730")
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertEqual(result["error_type"], "RuntimeError")
        self.assertEqual(result["rows"], [])

    def test_material_stock_evidence_validates_scope_and_limit(self):
        from mes_mcp.connectors.sap_oracle import material_stock_evidence
        with self.assertRaises(ValueError):
            material_stock_evidence("123456", "6730", limit=201)
        with self.assertRaises(ValueError):
            material_stock_evidence("123456", "6730; DROP TABLE X")


class SapBomAssignmentToolTests(unittest.TestCase):
    def test_bom_assignments_uses_bounded_mast_query(self):
        from mes_mcp.connectors.sap_oracle import bom_assignments
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[{
            "MANDT": "500", "MATNR": "000000000000123456", "WERKS": "6730",
            "STLAN": "1", "STLNR": "00001234", "STLAL": "01",
        }]) as rows:
            result = bom_assignments("123456", "6730", "1", limit=10)
        sql, binds = rows.call_args.args[:2]
        self.assertIn("FROM SAPSR3.MAST@S4", sql)
        self.assertIn("MATNR = :matnr", sql)
        # _sap_material_key zero-pads numeric IDs to 18 chars; mandt is hardcoded "500"
        self.assertEqual(binds["mandt"], "500")
        self.assertEqual(binds["matnr"], "000000000000123456")
        self.assertEqual(binds["plant"], "6730")
        self.assertEqual(binds["bom_usage"], "1")
        self.assertEqual(rows.call_args.kwargs["limit"], 10)
        self.assertEqual(rows.call_args.kwargs["timeout_ms"], 30000)
        self.assertEqual(result["status"], "VERIFIED_ROWS")
        self.assertIn("does not verify", result["interpretation"])

    def test_bom_assignments_reports_query_error_as_unverified(self):
        from mes_mcp.connectors.sap_oracle import bom_assignments
        with patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=RuntimeError("column unverified")):
            result = bom_assignments("123456", "6730")
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertEqual(result["error_type"], "RuntimeError")
        self.assertEqual(result["rows"], [])

    def test_bom_assignments_validates_scope_and_limit(self):
        from mes_mcp.connectors.sap_oracle import bom_assignments
        with self.assertRaises(ValueError):
            bom_assignments("123456", "6730", limit=201)
        with self.assertRaises(ValueError):
            bom_assignments("123456", "6730; DROP TABLE X")


class SapReferenceVerificationToolTests(unittest.TestCase):
    def test_reference_schema_check_reports_fields_and_expected_gaps(self):
        from mes_mcp.connectors.sap_oracle import verify_sap_reference_schema
        with patch("mes_mcp.connectors.sap_oracle.object_columns", return_value=[
            {"COLUMN_NAME": "MATNR", "COLUMN_ID": 1},
            {"COLUMN_NAME": "WERKS", "COLUMN_ID": 2},
        ]) as columns:
            result = verify_sap_reference_schema(
                objects=["MAST"], expected_fields={"MAST": ["MATNR", "WERKS", "STLNR"]}
            )
        columns.assert_called_once()
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertEqual(result["results"][0]["status"], "UNVERIFIED_FIELDS_MISSING")
        self.assertEqual(result["results"][0]["missing_expected_fields"], ["STLNR"])

    def test_reference_schema_check_keeps_metadata_errors_unverified(self):
        from mes_mcp.connectors.sap_oracle import verify_sap_reference_schema
        with patch("mes_mcp.connectors.sap_oracle.object_columns", side_effect=RuntimeError("metadata timeout")):
            result = verify_sap_reference_schema(objects=["STKO"])
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertEqual(result["results"][0]["status"], "UNVERIFIED_QUERY_ERROR")
        self.assertNotIn("absence", result["results"][0].get("error_message", "").lower())

    def test_material_document_evidence_uses_bounded_matdoc_query(self):
        from mes_mcp.connectors.sap_oracle import material_document_evidence

        schema_result = {
            "status": "VERIFIED_FOR_RETURNED_METADATA",
            "results": [{"object": "MATDOC", "status": "VERIFIED_FIELDS", "fields": ["MATNR"]}],
        }
        with patch("mes_mcp.connectors.sap_oracle.verify_sap_reference_schema", return_value=schema_result) as schema, \
             patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[{"MBLNR": "4900000001", "BWART": "101"}]) as rows:
            result = material_document_evidence("123456", "6730", "2026-10-01", "2026-10-07", limit=10)

        schema.assert_called_once()
        sql, binds = rows.call_args.args[:2]
        self.assertIn("FROM SAPSR3.MATDOC@S4", sql)
        self.assertIn("AND MATNR = :matnr", sql)
        self.assertIn("AND WERKS = :plant", sql)
        self.assertIn("AND BUDAT >= :date_from", sql)
        self.assertIn("AND BUDAT <= :date_to", sql)
        self.assertIn("ORDER BY BUDAT, MBLNR, MJAHR, ZEILE, LINE_ID, PARENT_ID, RECORD_TYPE", sql)
        self.assertNotIn("LIMIT", sql.upper())
        self.assertEqual(binds["matnr"], "000000000000123456")
        self.assertEqual(binds["plant"], "6730")
        self.assertEqual(binds["date_from"], "20261001")
        self.assertEqual(binds["date_to"], "20261007")
        self.assertEqual(rows.call_args.kwargs["limit"], 10)
        self.assertEqual(result["status"], "VERIFIED_ROWS")
        self.assertIn("reversal", result["interpretation"].lower())

    def test_material_document_evidence_supports_exact_batch_filter(self):
        from mes_mcp.connectors.sap_oracle import material_document_evidence

        schema_result = {
            "status": "VERIFIED_FOR_RETURNED_METADATA",
            "results": [{"object": "MATDOC", "status": "VERIFIED_FIELDS", "fields": ["CHARG"]}],
        }
        with (
            patch("mes_mcp.connectors.sap_oracle.verify_sap_reference_schema", return_value=schema_result),
            patch("mes_mcp.connectors.sap_oracle._sap_rows", return_value=[]) as rows,
        ):
            result = material_document_evidence(
                "20002518", "6730", "2020-01-01", "2026-10-28",
                limit=50, batch="0000132074",
            )
        sql, binds = rows.call_args.args[:2]
        self.assertIn("CHARG = :batch", sql)
        self.assertEqual(binds["batch"], "0000132074")
        self.assertEqual(result["batch"], "0000132074")
        self.assertEqual(result["status"], "NOT_FOUND_IN_SCOPE")

    def test_material_document_evidence_does_not_query_if_schema_incomplete(self):
        from mes_mcp.connectors.sap_oracle import material_document_evidence
        with patch("mes_mcp.connectors.sap_oracle.object_columns", return_value=[{"COLUMN_NAME": "MATNR"}]), \
             patch("mes_mcp.connectors.sap_oracle._sap_rows") as rows:
            result = material_document_evidence("123456", "6730", "2026-10-01", "2026-10-07")
        rows.assert_not_called()
        self.assertEqual(result["status"], "UNVERIFIED_SCHEMA")

    def test_material_document_evidence_requires_narrow_valid_date_range(self):
        from mes_mcp.connectors.sap_oracle import material_document_evidence
        with self.assertRaises(ValueError):
            material_document_evidence("123456", "6730", "2026-10-08", "2026-10-01")
        with self.assertRaises(ValueError):
            material_document_evidence("123456", "6730", "2026-10-01; DROP", "2026-10-07")

    def test_order_shortage_evidence_check_never_claims_shortage(self):
        from mes_mcp.connectors.sap_oracle import order_shortage_evidence_check
        with patch("mes_mcp.connectors.sap_oracle.order_component_requirements", return_value={
            "evidence_status": "VERIFIED_LIVE_RESB_ROWS",
            "rows": [{"COMP_PART_NO": "123456", "PLANT": "6730"}],
        }), patch("mes_mcp.connectors.sap_oracle.material_stock_evidence", return_value={"status": "VERIFIED_ROWS", "rows": [{"LABST": 10}]}) as stock:
            result = order_shortage_evidence_check("1027474", "6730", component_limit=5)
        stock.assert_called_once_with("123456", "6730", limit=100)
        self.assertEqual(result["status"], "EVIDENCE_COLLECTED_NOT_SHORTAGE_VERDICT")
        self.assertIn("GR and reversal reconciliation", result["missing_gates"])
        self.assertIn("not SAP CO24 or ATP", result["interpretation"])

    def test_order_shortage_evidence_check_caps_component_scope(self):
        from mes_mcp.connectors.sap_oracle import order_shortage_evidence_check
        rows = [{"COMP_PART_NO": f"{i:06d}", "PLANT": "6730"} for i in range(1, 5)]
        with patch("mes_mcp.connectors.sap_oracle.order_component_requirements", return_value={"evidence_status": "VERIFIED_LIVE_RESB_ROWS", "rows": rows}), \
             patch("mes_mcp.connectors.sap_oracle.material_stock_evidence", return_value={"status": "UNVERIFIED", "rows": []}) as stock:
            result = order_shortage_evidence_check("1027474", "6730", component_limit=2)
        self.assertEqual(stock.call_count, 2)
        self.assertTrue(result["component_scope_truncated"])
        self.assertEqual(result["status"], "UNVERIFIED")


class SapBomStructureEvidenceTests(unittest.TestCase):
    def test_bom_structure_checks_schema_before_business_queries(self):
        from mes_mcp.connectors.sap_oracle import bom_structure_evidence

        with patch("mes_mcp.connectors.sap_oracle.object_columns", side_effect=[
            [{"COLUMN_NAME": name} for name in ["MANDT", "MATNR", "WERKS", "STLAN", "STLNR", "STLAL"]],
            [{"COLUMN_NAME": name} for name in ["MANDT", "STLNR", "STLAL", "STKOZ", "DATUV", "AENNR", "LKENZ", "STLST", "BMENG", "BMEIN"]],
            [{"COLUMN_NAME": name} for name in ["MANDT", "STLNR", "STLAL", "STLKN", "DATUV", "AENNR", "LKENZ", "STLTY"]],
            [{"COLUMN_NAME": name} for name in ["MANDT", "STLNR", "STLKN", "IDNRK", "MENGE", "MEINS", "POSTP", "LKENZ"]],
        ]), patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=[
            [{"MATNR": "123456", "WERKS": "6730", "STLNR": "00001234", "STLAL": "01", "STLAN": "1"}],
            [{"STLNR": "00001234", "STLAL": "01", "STKOZ": "0001", "DATUV": "20260101", "LKENZ": ""}],
            [{"STLNR": "00001234", "STLAL": "01", "STLKN": "0010", "LKENZ": ""}],
            [{"STLNR": "00001234", "STLKN": "0010", "IDNRK": "000000000009876543", "MENGE": 2, "MEINS": "EA", "POSTP": "L", "LKENZ": ""}],
        ]) as rows:
            result = bom_structure_evidence("123456", "6730", "1", bom_alternative="01", assignment_limit=5, item_limit_per_bom=10)

        self.assertEqual(rows.call_count, 4)
        self.assertIn("STLAL = :bom_alternative", rows.call_args_list[0].args[0])
        self.assertEqual(rows.call_args_list[0].args[1]["bom_alternative"], "01")
        self.assertIn("FROM SAPSR3.MAST@S4", rows.call_args_list[0].args[0])
        self.assertIn("FROM SAPSR3.STKO@S4", rows.call_args_list[1].args[0])
        self.assertIn("FROM SAPSR3.STAS@S4", rows.call_args_list[2].args[0])
        self.assertIn("FROM SAPSR3.STPO@S4", rows.call_args_list[3].args[0])
        self.assertEqual(result["status"], "EVIDENCE_COLLECTED_NOT_VALIDATED_BOM")
        self.assertEqual(result["bom_evidence"][0]["items_returned"], 1)
        self.assertIn("not a validated BOM explosion", result["interpretation"])

    def test_bom_structure_reports_actual_truncation_with_sentinel_rows(self):
        from mes_mcp.connectors.sap_oracle import bom_structure_evidence

        metadata = [
            ["MANDT", "MATNR", "WERKS", "STLAN", "STLNR", "STLAL"],
            ["MANDT", "STLNR", "STLAL", "STKOZ", "DATUV", "AENNR", "LKENZ", "STLST", "BMENG", "BMEIN"],
            ["MANDT", "STLNR", "STLAL", "STLKN", "DATUV", "AENNR", "LKENZ", "STLTY"],
            ["MANDT", "STLNR", "STLKN", "IDNRK", "MENGE", "MEINS", "POSTP", "LKENZ"],
        ]
        assignments = [
            {"MATNR": "123456", "WERKS": "6730", "STLNR": "00001234", "STLAL": "01", "STLAN": "1"},
            {"MATNR": "123456", "WERKS": "6730", "STLNR": "00001235", "STLAL": "01", "STLAN": "1"},
        ]
        with patch("mes_mcp.connectors.sap_oracle.object_columns", side_effect=[
            [{"COLUMN_NAME": name} for name in fields] for fields in metadata
        ]), patch("mes_mcp.connectors.sap_oracle._sap_rows", side_effect=[
            assignments,
            [{"STLNR": "00001234", "STLAL": "01", "STKOZ": "0001", "DATUV": "20260101", "LKENZ": ""}],
            [{"STLNR": "00001234", "STLAL": "01", "STLKN": "0010", "LKENZ": ""}, {"STLNR": "00001234", "STLAL": "01", "STLKN": "0020", "LKENZ": ""}],
            [{"STLNR": "00001234", "STLKN": "0010", "IDNRK": "000000000009876543", "MENGE": 2, "MEINS": "EA", "POSTP": "L", "LKENZ": ""}, {"STLNR": "00001234", "STLKN": "0020", "IDNRK": "000000000009876544", "MENGE": 1, "MEINS": "EA", "POSTP": "L", "LKENZ": ""}],
        ]) as query:
            result = bom_structure_evidence("123456", "6730", "1", assignment_limit=1, item_limit_per_bom=1)

        self.assertTrue(result["assignment_truncated_or_limited"])
        evidence = result["bom_evidence"][0]
        self.assertTrue(evidence["selection_nodes_truncated_or_limited"])
        self.assertTrue(evidence["items_truncated_or_limited"])
        self.assertEqual(query.call_args_list[0].kwargs["limit"], 2)
        self.assertEqual(query.call_args_list[2].kwargs["limit"], 2)
        self.assertEqual(query.call_args_list[3].kwargs["limit"], 2)
        self.assertEqual(len(result["bom_evidence"]), 1)

    def test_bom_structure_stops_if_schema_is_unverified(self):
        from mes_mcp.connectors.sap_oracle import bom_structure_evidence
        with patch("mes_mcp.connectors.sap_oracle.object_columns", side_effect=RuntimeError("DDIC timeout")), \
             patch("mes_mcp.connectors.sap_oracle._sap_rows") as rows:
            result = bom_structure_evidence("123456", "6730")
        rows.assert_not_called()
        self.assertEqual(result["status"], "UNVERIFIED_SCHEMA")

    def test_bom_structure_enforces_query_bounds(self):
        from mes_mcp.connectors.sap_oracle import bom_structure_evidence
        with self.assertRaises(ValueError):
            bom_structure_evidence("123456", "6730", assignment_limit=21)
        with self.assertRaises(ValueError):
            bom_structure_evidence("123456", "6730", item_limit_per_bom=201)


class UnifiedReadOnlyQueryToolTests(unittest.IsolatedAsyncioTestCase):
    from mes_mcp.query_timeout import DEFAULT_QUERY_TIMEOUT_MS
    @staticmethod
    def _settings():
        from mes_mcp.config import AppSettings
        return AppSettings(
            name="phase1-test",
            version="0.0.0",
            library_name="phase1-test",
            library_namespace="phase1.test",
            library_description="phase 1 contract tests",
            environment="test",
            log_level="WARNING",
            transport="stdio",
            host="127.0.0.1",
            port=8000,
        )

    async def test_root_select_is_forwarded_to_unified_read_only_query(self):
        from fastmcp import Client

        from mes_mcp.app import create_server

        sql = "SELECT 1 AS PING FROM DUAL@S4 WHERE :probe_nonce IS NOT NULL"
        connector_result = {
            "rows": [{"PING": 1}],
            "count": 1,
            "read_only": True,
        }
        pool_metrics = {
            "state": "available",
            "sample_phase": "after_acquire",
            "opened": 4,
            "busy": 2,
            "idle": 2,
            "minimum": 1,
            "maximum": 12,
            "capacity_remaining": 8,
            "getmode": "TIMEDWAIT",
            "wait_timeout_ms": 5000,
            "acquire_latency_ms": 1.25,
        }
        with (
            patch("mes_mcp.tools.sap.read_only_query", return_value=connector_result) as query,
            patch("mes_mcp.tools.sap.oracle_pool_metrics", return_value=pool_metrics) as metrics,
        ):
            async with Client(create_server(self._settings())) as client:
                response = await client.call_tool(
                    "oracle_mes_read_only_query",
                    {
                        "sql": sql,
                        "binds": {"probe_nonce": "test"},
                        "limit": 1,
                        "timeout_ms": 5000,
                    },
                )

        self.assertFalse(response.is_error, [getattr(item, "text", "") for item in response.content])
        query.assert_called_once_with(
            sql=sql,
            binds={"probe_nonce": "test"},
            limit=1,
            timeout_ms=5000,
        )
        self.assertEqual(response.data["oracle_pool_metrics"], pool_metrics)
        metrics.assert_called_once_with()
        self.assertEqual(response.data["page_limit"], 1)
        self.assertTrue(response.data["page_may_be_incomplete"])
        self.assertFalse(response.data["page_exhausted"])
        self.assertFalse(response.data["scope_complete"])
        self.assertEqual(response.data["pagination_mode"], "caller_managed_keyset")
        self.assertIn("does not infer cursor columns", response.data["keyset_pagination_guidance"])

    async def test_sap_s4_timeout_policy_accepts_30_minutes_and_rejects_over_cap(self):
        from fastmcp import Client

        from mes_mcp.app import create_server

        sap_sql = (
            "SELECT MATNR FROM SAPSR3.MATDOC@S4 "
            "WHERE MANDT=:mandt ORDER BY MATNR"
        )
        with patch("mes_mcp.tools.sap.read_only_query", return_value={
            "rows": [{"MATNR": "000000000001234567"}],
            "count": 1,
            "result_status": "VERIFIED",
        }) as query:
            async with Client(create_server(self._settings())) as client:
                response = await client.call_tool(
                    "oracle_mes_read_only_query",
                    {"sql": sap_sql, "binds": {"mandt": "500"}, "limit": 10, "timeout_ms": 1_800_000},
                )
        self.assertFalse(response.is_error)
        query.assert_called_once_with(
            sql=sap_sql, binds={"mandt": "500"}, limit=10, timeout_ms=1_800_000
        )

        with patch("mes_mcp.tools.sap.read_only_query") as query:
            async with Client(create_server(self._settings())) as client:
                response = await client.call_tool(
                    "oracle_mes_read_only_query",
                    {"sql": sap_sql, "binds": {"mandt": "500"}, "limit": 10, "timeout_ms": 4_999},
                )
        self.assertEqual(response.data["status"], "REJECTED")
        self.assertIn("5000", response.data["error"])
        query.assert_not_called()

        with patch("mes_mcp.tools.sap.read_only_query") as query:
            async with Client(create_server(self._settings())) as client:
                response = await client.call_tool(
                    "oracle_mes_read_only_query",
                    {"sql": sap_sql, "binds": {"mandt": "500"}, "limit": 10, "timeout_ms": 1_800_001},
                )
        self.assertEqual(response.data["status"], "REJECTED")
        self.assertIn("1800000", response.data["error"])
        query.assert_not_called()

    async def test_non_sap_query_keeps_60_minute_cap_and_default(self):
        from fastmcp import Client

        from mes_mcp.app import create_server

        sql = "SELECT ORDER_NO FROM TRACE.V_PRODUCTION_PLAN WHERE ORDER_NO=:order_no ORDER BY ORDER_NO"
        with patch("mes_mcp.tools.sap.read_only_query", return_value={
            "rows": [{"ORDER_NO": "1021234"}], "count": 1, "result_status": "VERIFIED",
        }) as query:
            async with Client(create_server(self._settings())) as client:
                response = await client.call_tool(
                    "oracle_mes_read_only_query",
                    {"sql": sql, "binds": {"order_no": "1021234"}, "limit": 10},
                )
        self.assertFalse(response.is_error)
        query.assert_called_once_with(
            sql=sql, binds={"order_no": "1021234"}, limit=10, timeout_ms=self.DEFAULT_QUERY_TIMEOUT_MS
        )

        with patch("mes_mcp.tools.sap.read_only_query", return_value={
            "rows": [{"ORDER_NO": "1021234"}], "count": 1, "result_status": "VERIFIED",
        }) as query:
            async with Client(create_server(self._settings())) as client:
                response = await client.call_tool(
                    "oracle_mes_read_only_query",
                    {"sql": sql, "binds": {"order_no": "1021234"}, "limit": 10, "timeout_ms": 3_600_000},
                )
        self.assertFalse(response.is_error)
        query.assert_called_once_with(
            sql=sql, binds={"order_no": "1021234"}, limit=10, timeout_ms=3_600_000
        )

        with patch("mes_mcp.tools.sap.read_only_query") as query:
            async with Client(create_server(self._settings())) as client:
                response = await client.call_tool(
                    "oracle_mes_read_only_query",
                    {"sql": sql, "binds": {"order_no": "1021234"}, "limit": 10, "timeout_ms": 3_600_001},
                )
        self.assertEqual(response.data["status"], "REJECTED")
        self.assertIn("3600000", response.data["error"])
        query.assert_not_called()

    async def test_page_limit_is_bounded_and_where_keyword_must_be_real(self):
        from fastmcp import Client

        from mes_mcp.app import create_server

        server = create_server(self._settings())
        sql = "SELECT 1 AS PING FROM DUAL@S4 WHERE :probe_nonce IS NOT NULL"
        with patch("mes_mcp.tools.sap.read_only_query", return_value={
            "rows": [],
            "count": 0,
            "result_status": "VERIFIED_ROWS",
        }) as query:
            async with Client(server) as client:
                response = await client.call_tool(
                    "oracle_mes_read_only_query",
                    {
                        "sql": sql,
                        "binds": {"probe_nonce": "test"},
                        "limit": 1000,
                        "timeout_ms": 5000,
                    },
                )
        self.assertFalse(response.is_error)
        query.assert_called_once_with(
            sql=sql,
            binds={"probe_nonce": "test"},
            limit=1000,
            timeout_ms=5000,
        )
        self.assertEqual(response.data["page_limit"], 1000)

        comment_only_sql = "SELECT 1 AS PING FROM DUAL@S4 /* WHERE fake */"
        with patch("mes_mcp.tools.sap.read_only_query") as query:
            async with Client(create_server(self._settings())) as client:
                response = await client.call_tool(
                    "oracle_mes_read_only_query",
                    {
                        "sql": comment_only_sql,
                        "binds": {},
                        "limit": 501,
                        "timeout_ms": 5000,
                    },
                )
        self.assertFalse(response.is_error)
        self.assertEqual(response.data["status"], "REJECTED")
        query.assert_not_called()

    async def test_short_page_exhaustion_does_not_certify_scope_complete(self):
        from fastmcp import Client

        from mes_mcp.app import create_server

        sql = "SELECT 1 AS PING FROM DUAL@S4 WHERE :probe_nonce IS NOT NULL"
        with patch("mes_mcp.tools.sap.read_only_query", return_value={
            "rows": [{"PING": 1}],
            "count": 1,
            "result_status": "VERIFIED_ROWS",
        }):
            async with Client(create_server(self._settings())) as client:
                response = await client.call_tool(
                    "oracle_mes_read_only_query",
                    {
                        "sql": sql,
                        "binds": {"probe_nonce": "test"},
                        "limit": 10,
                        "timeout_ms": 5000,
                    },
                )

        self.assertFalse(response.is_error)
        self.assertFalse(response.data["page_may_be_incomplete"])
        self.assertTrue(response.data["page_exhausted"])
        self.assertFalse(response.data["scope_complete"])

    async def test_missing_count_does_not_claim_page_exhaustion(self):
        from fastmcp import Client

        from mes_mcp.app import create_server

        sql = "SELECT 1 AS PING FROM DUAL@S4 WHERE :probe_nonce IS NOT NULL"
        with patch("mes_mcp.tools.sap.read_only_query", return_value={
            "rows": [{"PING": 1}],
            "result_status": "VERIFIED_ROWS",
        }):
            async with Client(create_server(self._settings())) as client:
                response = await client.call_tool(
                    "oracle_mes_read_only_query",
                    {
                        "sql": sql,
                        "binds": {"probe_nonce": "test"},
                        "limit": 10,
                        "timeout_ms": 5000,
                    },
                )

        self.assertFalse(response.is_error)
        self.assertTrue(response.data["page_may_be_incomplete"])
        self.assertFalse(response.data["page_exhausted"])
        self.assertFalse(response.data["scope_complete"])

    async def test_query_error_never_claims_page_exhaustion(self):
        from fastmcp import Client

        from mes_mcp.app import create_server

        sql = "SELECT 1 AS PING FROM DUAL@S4 WHERE :probe_nonce IS NOT NULL"
        connector_result = {
            "rows": [],
            "count": 0,
            "error": "simulated timeout",
            "result_status": "UNVERIFIED",
        }
        with patch("mes_mcp.tools.sap.read_only_query", return_value=connector_result):
            async with Client(create_server(self._settings())) as client:
                response = await client.call_tool(
                    "oracle_mes_read_only_query",
                    {
                        "sql": sql,
                        "binds": {"probe_nonce": "test"},
                        "limit": 10,
                        "timeout_ms": 5000,
                    },
                )

        self.assertFalse(response.is_error)
        self.assertTrue(response.data["page_may_be_incomplete"])
        self.assertFalse(response.data["page_exhausted"])
        self.assertFalse(response.data["scope_complete"])

    async def test_unified_query_accepts_allowlisted_local_mes_and_scoped_metadata(self):
        from fastmcp import Client

        from mes_mcp.app import create_server

        cases = (
            (
                "SELECT ORDER_NO, CONTRACT FROM TRACE.V_PRODUCTION_PLAN WHERE ORDER_NO LIKE :prefix ORDER BY ORDER_NO, CONTRACT",
                {"prefix": "102%"},
            ),
            (
                "SELECT OWNER, TABLE_NAME, COLUMN_NAME, DATA_TYPE, COLUMN_ID FROM ALL_TAB_COLUMNS WHERE OWNER=:owner AND TABLE_NAME=:table_name ORDER BY COLUMN_ID",
                {"owner": "TRACE", "table_name": "V_PRODUCTION_PLAN"},
            ),
            (
                "SELECT OWNER, TABLE_NAME, COLUMN_NAME, DATA_TYPE, COLUMN_ID FROM ALL_TAB_COLUMNS@S4 WHERE OWNER=:owner AND TABLE_NAME=:table_name ORDER BY COLUMN_ID",
                {"owner": "SAPSR3", "table_name": "RESB"},
            ),
            (
                "SELECT OWNER, TABLE_NAME, COLUMN_NAME, DATA_TYPE, DATA_LENGTH, COLUMN_ID FROM ALL_TAB_COLUMNS@DWH_PROD WHERE OWNER = 'TRACE' AND TABLE_NAME = :table_name ORDER BY COLUMN_ID",
                {"table_name": "STATION"},
            ),
        )
        for sql, binds in cases:
            with self.subTest(sql=sql), patch("mes_mcp.tools.sap.read_only_query", return_value={
                "rows": [{"COLUMN_ID": 1}] if "ALL_TAB_COLUMNS" in sql else [{"ORDER_NO": "1020001", "CONTRACT": "7"}],
                "count": 1,
                "result_status": "VERIFIED",
            }) as query:
                async with Client(create_server(self._settings())) as client:
                    response = await client.call_tool(
                        "oracle_mes_read_only_query",
                        {"sql": sql, "binds": binds, "limit": 10, "timeout_ms": 5000},
                    )
                self.assertFalse(response.is_error)
                self.assertEqual(response.data.get("result_status"), "VERIFIED")
                query.assert_called_once()

    async def test_unified_query_rejects_unscoped_local_metadata(self):
        from fastmcp import Client

        from mes_mcp.app import create_server

        sql = "SELECT OWNER, TABLE_NAME FROM ALL_TAB_COLUMNS WHERE OWNER=:owner ORDER BY TABLE_NAME"
        with patch("mes_mcp.tools.sap.read_only_query") as query:
            async with Client(create_server(self._settings())) as client:
                response = await client.call_tool(
                    "oracle_mes_read_only_query",
                    {"sql": sql, "binds": {"owner": "TRACE"}, "limit": 10, "timeout_ms": 5000},
                )
        self.assertEqual(response.data["status"], "REJECTED")
        query.assert_not_called()

    async def test_unified_query_rejects_unscoped_dwh_metadata(self):
        from fastmcp import Client

        from mes_mcp.app import create_server

        cases = (
            (
                "SELECT OWNER, TABLE_NAME FROM ALL_TAB_COLUMNS@DWH_PROD WHERE OWNER = 'TRACE' ORDER BY TABLE_NAME",
                {},
            ),
            (
                "SELECT OWNER, TABLE_NAME FROM ALL_TAB_COLUMNS@DWH_PROD WHERE OWNER = 'SAPSR3' AND TABLE_NAME = :table_name",
                {"table_name": "RESB"},
            ),
        )
        for sql, binds in cases:
            with self.subTest(sql=sql), patch("mes_mcp.tools.sap.read_only_query") as query:
                async with Client(create_server(self._settings())) as client:
                    response = await client.call_tool(
                        "oracle_mes_read_only_query",
                        {"sql": sql, "binds": binds, "limit": 10, "timeout_ms": 5000},
                    )
            self.assertFalse(response.is_error)
            self.assertEqual(response.data["status"], "REJECTED")
            query.assert_not_called()

    async def test_all_views_metadata_requires_bound_view_name_for_local_s4_and_dwh(self):
        from fastmcp import Client

        from mes_mcp.app import create_server

        cases = (
            (
                "SELECT OWNER, VIEW_NAME FROM ALL_VIEWS WHERE OWNER=:owner AND VIEW_NAME=:view_name ORDER BY VIEW_NAME",
                {"owner": "TRACE", "view_name": "V_PRODUCTION_SCHEDULE_MI"},
                True,
            ),
            (
                "SELECT OWNER, VIEW_NAME FROM ALL_VIEWS WHERE OWNER=:owner AND TABLE_NAME=:table_name ORDER BY TABLE_NAME",
                {"owner": "TRACE", "table_name": "V_PRODUCTION_SCHEDULE_MI"},
                False,
            ),
            (
                "SELECT OWNER, VIEW_NAME FROM ALL_VIEWS@S4 WHERE OWNER=:owner AND VIEW_NAME=:view_name ORDER BY VIEW_NAME",
                {"owner": "TRACE", "view_name": "V_PRODUCTION_SCHEDULE_MI"},
                True,
            ),
            (
                "SELECT OWNER, VIEW_NAME FROM ALL_VIEWS@S4 WHERE OWNER=:owner AND TABLE_NAME=:table_name ORDER BY TABLE_NAME",
                {"owner": "TRACE", "table_name": "V_PRODUCTION_SCHEDULE_MI"},
                False,
            ),
            (
                "SELECT OWNER, VIEW_NAME FROM ALL_VIEWS@DWH_PROD WHERE OWNER='TRACE' AND VIEW_NAME=:view_name ORDER BY VIEW_NAME",
                {"view_name": "V_PRODUCTION_SCHEDULE_MI"},
                True,
            ),
            (
                "SELECT OWNER, VIEW_NAME FROM ALL_VIEWS@DWH_PROD WHERE OWNER='TRACE' AND TABLE_NAME=:table_name ORDER BY TABLE_NAME",
                {"table_name": "V_PRODUCTION_SCHEDULE_MI"},
                False,
            ),
        )
        for sql, binds, should_pass in cases:
            with self.subTest(sql=sql), patch(
                "mes_mcp.tools.sap.read_only_query",
                return_value={
                    "rows": [{"OWNER": "TRACE", "VIEW_NAME": "V_PRODUCTION_SCHEDULE_MI"}],
                    "count": 1,
                    "result_status": "VERIFIED",
                },
            ) as query:
                async with Client(create_server(self._settings())) as client:
                    response = await client.call_tool(
                        "oracle_mes_read_only_query",
                        {"sql": sql, "binds": binds, "limit": 5, "timeout_ms": 5000},
                    )
                self.assertFalse(response.is_error)
                if should_pass:
                    self.assertEqual(response.data.get("result_status"), "VERIFIED")
                    query.assert_called_once()
                else:
                    self.assertEqual(response.data.get("status"), "REJECTED")
                    query.assert_not_called()

    async def test_unsafe_sql_and_unapproved_source_never_reach_connector(self):
        from fastmcp import Client

        from mes_mcp.app import create_server

        cases = (
            ("DELETE FROM SAPSR3.MARD@S4", "DML"),
            ("SELECT 1 FROM DUAL@S4; DELETE FROM SAPSR3.MARD@S4", "multiple statements"),
            ("SELECT 1 FROM OTHER_SCHEMA.MARD@S4", "unapproved source"),
            ("SELECT 1 FROM SAPSR3.MARD@S4, OTHER_SCHEMA.MARD@S4", "comma-joined unapproved source"),
            ("SELECT 1 FROM SAPSR3.MARD@S4 JOIN OTHER_SCHEMA.MARD ON 1=1", "unlinked joined source"),
            ("SELECT 1 FROM SAPSR3.MARD@S4 JOIN DUAL@S4 ON 1=1", "DUAL is not sole source"),
            ("SELECT * FROM (SELECT 1 FROM SAPSR3.MARD@S4) SOURCE_ALIAS", "derived-table subquery"),
            ("WITH CTE_SOURCE AS (SELECT 1 AS X FROM SAPSR3.MARD@S4) SELECT X FROM CTE_SOURCE", "unverified CTE source"),
        )
        for sql, _label in cases:
            with self.subTest(sql=sql), patch("mes_mcp.tools.sap.read_only_query") as query:
                async with Client(create_server(self._settings())) as client:
                    response = await client.call_tool(
                        "oracle_mes_read_only_query",
                        {"sql": sql, "binds": {}, "limit": 10, "timeout_ms": 5000},
                    )
                self.assertFalse(response.is_error)
                self.assertEqual(response.data["status"], "REJECTED")
                query.assert_not_called()

    def test_where_detection_ignores_comments_and_string_literals(self):
        from mes_mcp.guardrails import _has_valid_where_clause

        self.assertFalse(_has_valid_where_clause("SELECT 'WHERE' AS TXT FROM DUAL@S4"))
        self.assertFalse(_has_valid_where_clause("SELECT 1 FROM DUAL@S4 -- WHERE fake\n"))
        self.assertFalse(_has_valid_where_clause("SELECT 1 FROM DUAL@S4 /* WHERE fake */"))
        self.assertTrue(_has_valid_where_clause("SELECT 1 FROM DUAL@S4 WHERE 1 = :value"))
