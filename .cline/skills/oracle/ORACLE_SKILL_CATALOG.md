# Oracle Skill Catalog for MES MCP

This catalog makes the complete Oracle Database skill library in `.agents/skills/db/` discoverable from the MES MCP Cline workspace. It indexes existing files; it does not duplicate or rewrite them.

**Indexed source files:** 191 Markdown files. Paths below are repository-relative.

## Routing policy

- Start with `.agents/skills/db/SKILL.md`, then open only the specific topic file(s) needed.
- For live MES/SAP data, the MES MCP Admin Rules override generic Oracle skill instructions: use only `mes-mcp__oracle_mes_read_only_query`, with `SELECT`/`WITH`, verified columns, bounded scope/timeouts, and evidence logs.
- Do not use the separate `oracledb` skill scripts or any direct Oracle/SAP client for production reads; do not use SQL*Plus, DB shells, `sap_query`, or alternate connections to bypass the approved MCP path.
- Generic Oracle skills that describe DML/DDL, administration, SQLcl, database links, sessions, or execution plans are reference material only unless the task is explicitly a non-production development task and the applicable rules authorize it.
- Normalize SAP `AUFNR` by trimming leading zeroes for comparison/display. Preserve the original SAP value for joins or SAP operations where the original representation is required.
- Do not load all references into context at once. Use the category map and open relevant files on demand.

## Complete Oracle skill file inventory

### `admin/`

- `.agents/skills/db/admin/redo-log-management.md`
- `.agents/skills/db/admin/undo-management.md`
- `.agents/skills/db/admin/user-management.md`

### `agent/`

- `.agents/skills/db/agent/client-identification.md`
- `.agents/skills/db/agent/destructive-op-guards.md`
- `.agents/skills/db/agent/idempotency-patterns.md`
- `.agents/skills/db/agent/intent-disambiguation.md`
- `.agents/skills/db/agent/nl-to-sql-patterns.md`
- `.agents/skills/db/agent/ora-error-catalog.md`
- `.agents/skills/db/agent/safe-dml-patterns.md`
- `.agents/skills/db/agent/schema-discovery.md`

### `appdev/`

- `.agents/skills/db/appdev/connection-pooling.md`
- `.agents/skills/db/appdev/dotnet-oracle.md`
- `.agents/skills/db/appdev/golang-oracle.md`
- `.agents/skills/db/appdev/java-oracle-jdbc.md`
- `.agents/skills/db/appdev/json-in-oracle.md`
- `.agents/skills/db/appdev/locking-concurrency.md`
- `.agents/skills/db/appdev/mle-javascript-in-database.md`
- `.agents/skills/db/appdev/nodejs-oracledb.md`
- `.agents/skills/db/appdev/oracle-text.md`
- `.agents/skills/db/appdev/python-oracledb.md`
- `.agents/skills/db/appdev/sequences-identity.md`
- `.agents/skills/db/appdev/spatial-data.md`
- `.agents/skills/db/appdev/sql-property-graph.md`
- `.agents/skills/db/appdev/transaction-management.md`
- `.agents/skills/db/appdev/xml-in-oracle.md`

### `appdev/java-oracle-jdbc/`

- `.agents/skills/db/appdev/java-oracle-jdbc/connections.md`
- `.agents/skills/db/appdev/java-oracle-jdbc/dependencies.md`
- `.agents/skills/db/appdev/java-oracle-jdbc/pooling-production.md`
- `.agents/skills/db/appdev/java-oracle-jdbc/providers.md`
- `.agents/skills/db/appdev/java-oracle-jdbc/sql.md`

### `appdev/java-oracle-jdbc/providers/`

- `.agents/skills/db/appdev/java-oracle-jdbc/providers/aws.md`
- `.agents/skills/db/appdev/java-oracle-jdbc/providers/azure.md`
- `.agents/skills/db/appdev/java-oracle-jdbc/providers/gcp.md`
- `.agents/skills/db/appdev/java-oracle-jdbc/providers/hashicorp.md`
- `.agents/skills/db/appdev/java-oracle-jdbc/providers/jackson-oson.md`
- `.agents/skills/db/appdev/java-oracle-jdbc/providers/observability.md`
- `.agents/skills/db/appdev/java-oracle-jdbc/providers/oci.md`
- `.agents/skills/db/appdev/java-oracle-jdbc/providers/pkl.md`
- `.agents/skills/db/appdev/java-oracle-jdbc/providers/spring.md`

### `architecture/`

- `.agents/skills/db/architecture/exadata-features.md`
- `.agents/skills/db/architecture/inmemory-column-store.md`
- `.agents/skills/db/architecture/multitenant.md`
- `.agents/skills/db/architecture/oracle-cloud-oci.md`
- `.agents/skills/db/architecture/rac-concepts.md`

### `backup-recovery/`

- `.agents/skills/db/backup-recovery/autonomous-recovery-service.md`
- `.agents/skills/db/backup-recovery/cloud-protect.md`
- `.agents/skills/db/backup-recovery/rman-basics.md`
- `.agents/skills/db/backup-recovery/rman-overview.md`

### `containers/`

- `.agents/skills/db/containers/SKILLS.md`
- `.agents/skills/db/containers/adb-free.md`
- `.agents/skills/db/containers/cman.md`
- `.agents/skills/db/containers/container-selection-matrix.md`
- `.agents/skills/db/containers/enterprise.md`
- `.agents/skills/db/containers/enterprise_ru.md`
- `.agents/skills/db/containers/free.md`
- `.agents/skills/db/containers/graph-quickstart.md`
- `.agents/skills/db/containers/gsm.md`
- `.agents/skills/db/containers/gsm_ru.md`
- `.agents/skills/db/containers/instantclient.md`
- `.agents/skills/db/containers/microtx-ee-console.md`
- `.agents/skills/db/containers/microtx-ee-coordinator.md`
- `.agents/skills/db/containers/observability-exporter.md`
- `.agents/skills/db/containers/operator.md`
- `.agents/skills/db/containers/ords.md`
- `.agents/skills/db/containers/otmm.md`
- `.agents/skills/db/containers/private-ai.md`
- `.agents/skills/db/containers/rac.md`
- `.agents/skills/db/containers/rac_ru.md`
- `.agents/skills/db/containers/sqlcl.md`

### `data-guard/`

- `.agents/skills/db/data-guard/SKILL.md`

### `data-guard/references/`

- `.agents/skills/db/data-guard/references/00_DG_RESOURCE_INDEX.md`
- `.agents/skills/db/data-guard/references/01_SQLCL_DG_COMMANDS.md`
- `.agents/skills/db/data-guard/references/02_BROKER_FIXED_VIEW_ROUTING.md`
- `.agents/skills/db/data-guard/references/03_OVERVIEW_AND_LAG_MODEL.md`
- `.agents/skills/db/data-guard/references/04_TRANSPORT_TROUBLESHOOTING.md`
- `.agents/skills/db/data-guard/references/05_ASYNC_TRANSPORT_ADVANCED.md`
- `.agents/skills/db/data-guard/references/06_SYNC_TRANSPORT_PERFORMANCE.md`
- `.agents/skills/db/data-guard/references/07_APPLY_TROUBLESHOOTING.md`
- `.agents/skills/db/data-guard/references/08_APPLY_TUNING_SIRA_MIRA.md`
- `.agents/skills/db/data-guard/references/09_SQL_QUERY_COOKBOOK.md`
- `.agents/skills/db/data-guard/references/10_DECISION_TREES_AND_PLAYBOOKS.md`

### `design/`

- `.agents/skills/db/design/data-modeling.md`
- `.agents/skills/db/design/erd-design.md`
- `.agents/skills/db/design/partitioning-strategy.md`
- `.agents/skills/db/design/tablespace-design.md`

### `devops/`

- `.agents/skills/db/devops/database-testing.md`
- `.agents/skills/db/devops/edition-based-redefinition.md`
- `.agents/skills/db/devops/online-operations.md`
- `.agents/skills/db/devops/schema-migrations.md`
- `.agents/skills/db/devops/version-control-sql.md`

### `features/`

- `.agents/skills/db/features/advanced-queuing.md`
- `.agents/skills/db/features/ai-profiles.md`
- `.agents/skills/db/features/database-links.md`
- `.agents/skills/db/features/dbms-scheduler.md`
- `.agents/skills/db/features/dbms-vector.md`
- `.agents/skills/db/features/materialized-views.md`
- `.agents/skills/db/features/oracle-apex.md`
- `.agents/skills/db/features/select-ai.md`
- `.agents/skills/db/features/vector-search.md`
- `.agents/skills/db/features/virtual-columns.md`

### `frameworks/`

- `.agents/skills/db/frameworks/dapper-oracle.md`
- `.agents/skills/db/frameworks/django-oracle.md`
- `.agents/skills/db/frameworks/gorm-oracle.md`
- `.agents/skills/db/frameworks/mybatis-oracle.md`
- `.agents/skills/db/frameworks/pandas-oracle.md`
- `.agents/skills/db/frameworks/sequelize-oracle.md`
- `.agents/skills/db/frameworks/spring-data-jpa-oracle.md`
- `.agents/skills/db/frameworks/sqlalchemy-oracle.md`
- `.agents/skills/db/frameworks/typeorm-oracle.md`

### `migrations/`

- `.agents/skills/db/migrations/migrate-db2-to-oracle.md`
- `.agents/skills/db/migrations/migrate-mysql-to-oracle.md`
- `.agents/skills/db/migrations/migrate-postgres-to-oracle.md`
- `.agents/skills/db/migrations/migrate-redshift-to-oracle.md`
- `.agents/skills/db/migrations/migrate-snowflake-to-oracle.md`
- `.agents/skills/db/migrations/migrate-sqlite-to-oracle.md`
- `.agents/skills/db/migrations/migrate-sqlserver-to-oracle.md`
- `.agents/skills/db/migrations/migrate-sybase-to-oracle.md`
- `.agents/skills/db/migrations/migrate-teradata-to-oracle.md`
- `.agents/skills/db/migrations/migration-assessment.md`
- `.agents/skills/db/migrations/migration-cutover-strategy.md`
- `.agents/skills/db/migrations/migration-data-validation.md`
- `.agents/skills/db/migrations/oracle-migration-tools.md`

### `monitoring/`

- `.agents/skills/db/monitoring/adrci-usage.md`
- `.agents/skills/db/monitoring/alert-log-analysis.md`
- `.agents/skills/db/monitoring/health-monitor.md`
- `.agents/skills/db/monitoring/space-management.md`
- `.agents/skills/db/monitoring/top-sql-queries.md`

### `ords/`

- `.agents/skills/db/ords/ords-architecture.md`
- `.agents/skills/db/ords/ords-authentication.md`
- `.agents/skills/db/ords/ords-auto-rest.md`
- `.agents/skills/db/ords/ords-file-upload-download.md`
- `.agents/skills/db/ords/ords-installation.md`
- `.agents/skills/db/ords/ords-metadata-catalog.md`
- `.agents/skills/db/ords/ords-monitoring.md`
- `.agents/skills/db/ords/ords-pl-sql-gateway.md`
- `.agents/skills/db/ords/ords-pre-authenticated-requests.md`
- `.agents/skills/db/ords/ords-rest-api-design.md`
- `.agents/skills/db/ords/ords-sample-app.md`
- `.agents/skills/db/ords/ords-security.md`
- `.agents/skills/db/ords/ords-sessionless-transactions.md`

### `performance/`

- `.agents/skills/db/performance/ash-analysis.md`
- `.agents/skills/db/performance/awr-reports.md`
- `.agents/skills/db/performance/explain-plan.md`
- `.agents/skills/db/performance/index-strategy.md`
- `.agents/skills/db/performance/memory-tuning.md`
- `.agents/skills/db/performance/optimizer-stats.md`
- `.agents/skills/db/performance/wait-events.md`

### `plsql/`

- `.agents/skills/db/plsql/plsql-code-quality.md`
- `.agents/skills/db/plsql/plsql-collections.md`
- `.agents/skills/db/plsql/plsql-compiler-options.md`
- `.agents/skills/db/plsql/plsql-cursors.md`
- `.agents/skills/db/plsql/plsql-debugging.md`
- `.agents/skills/db/plsql/plsql-error-handling.md`
- `.agents/skills/db/plsql/plsql-package-design.md`
- `.agents/skills/db/plsql/plsql-patterns.md`
- `.agents/skills/db/plsql/plsql-performance.md`
- `.agents/skills/db/plsql/plsql-security.md`

### `root/`

- `.agents/skills/db/SKILL.md`

### `security/`

- `.agents/skills/db/security/auditing.md`
- `.agents/skills/db/security/data-masking.md`
- `.agents/skills/db/security/deep-data-security.md`
- `.agents/skills/db/security/encryption.md`
- `.agents/skills/db/security/network-security.md`
- `.agents/skills/db/security/privilege-management.md`
- `.agents/skills/db/security/row-level-security.md`

### `sql-dev/`

- `.agents/skills/db/sql-dev/dynamic-sql.md`
- `.agents/skills/db/sql-dev/pl-sql-best-practices.md`
- `.agents/skills/db/sql-dev/sql-best-practices.md`
- `.agents/skills/db/sql-dev/sql-injection-avoidance.md`
- `.agents/skills/db/sql-dev/sql-patterns.md`
- `.agents/skills/db/sql-dev/sql-tuning.md`

### `sqlcl/`

- `.agents/skills/db/sqlcl/sqlcl-awr.md`
- `.agents/skills/db/sqlcl/sqlcl-background-jobs.md`
- `.agents/skills/db/sqlcl/sqlcl-basics.md`
- `.agents/skills/db/sqlcl/sqlcl-cicd.md`
- `.agents/skills/db/sqlcl/sqlcl-data-loading.md`
- `.agents/skills/db/sqlcl/sqlcl-ddl-generation.md`
- `.agents/skills/db/sqlcl/sqlcl-diff.md`
- `.agents/skills/db/sqlcl/sqlcl-formatting.md`
- `.agents/skills/db/sqlcl/sqlcl-liquibase.md`
- `.agents/skills/db/sqlcl/sqlcl-mcp-server.md`
- `.agents/skills/db/sqlcl/sqlcl-scheduler-daemon.md`
- `.agents/skills/db/sqlcl/sqlcl-scripting.md`

### `vecdb/`

- `.agents/skills/db/vecdb/vecdb-api-reference.md`
- `.agents/skills/db/vecdb/vecdb-architecture.md`
- `.agents/skills/db/vecdb/vecdb-indexes.md`
- `.agents/skills/db/vecdb/vecdb-models.md`
- `.agents/skills/db/vecdb/vecdb-provisioning.md`
- `.agents/skills/db/vecdb/vecdb-search.md`
- `.agents/skills/db/vecdb/vecdb-vector-tables.md`

## Related workspace skills

Use these when applicable; they complement but never override the MES MCP read-only boundary:
- `.cline/skills/mes-mcp/SKILL.md` — evidence-gated MES/SAP read-only workflow.
- `.cline/skills/material-readiness/SKILL.md` — material-readiness evidence gates and multi-case validation.
- `/home/jason_nguyen/.agents/skills/cline-agent-mode/SKILL.md` — bounded agent execution and evidence-based completion.
- `/home/jason_nguyen/.agents/skills/cline-tool-calling/SKILL.md` — tool discovery, explicit invocation, and result verification.
- `/home/jason_nguyen/.agents/skills/cline-mcp-using/SKILL.md` — MCP discovery, least privilege, and tool-output validation.
- `/home/jason_nguyen/.agents/skills/code-review-qa/SKILL.md` — code review and QA.
- `/home/jason_nguyen/.agents/skills/systematic-debugging/SKILL.md` — evidence-led debugging.
- `/home/jason_nguyen/.agents/skills/test-driven-development/SKILL.md` and `/home/jason_nguyen/.agents/skills/testing/SKILL.md` — tests and regression verification.
- `/home/jason_nguyen/.agents/skills/sap-abap/SKILL.md`, `/home/jason_nguyen/.agents/skills/sap-abap-cds/SKILL.md`, `/home/jason_nguyen/.agents/skills/sap-hana-cli/SKILL.md`, `/home/jason_nguyen/.agents/skills/sap-sqlscript/SKILL.md` — SAP development/reference topics only; they do not authorize direct live production access.

The personal skill paths above are local to FVN-ML-001 and may not exist on another machine. The Oracle library paths are project-relative.

## Mandatory English-only project authoring

All project-authored instructions, prompts, comments, reports, logs, test names/messages, handoffs and reusable knowledge MUST use English. Follow the repository `PROJECT_LANGUAGE_STANDARD.md` and `SHARED_AGENT_EXECUTION_AND_LEARNING_WORKFLOW.md`. Preserve immutable non-English source evidence only when exact fidelity is required and provide an English explanation.
