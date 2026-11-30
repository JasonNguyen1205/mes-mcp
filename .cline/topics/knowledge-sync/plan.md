# Plan — Cross-agent knowledge-sync code fix

## Objective
Fix sync.py so the cross-agent policy file is counted correctly (once in MES, once in SAP, once in MES-SAP) and a proper append_policy_verbatim helper replaces the buggy mes_anything_sources logic.

## Steps
1. Create topic state files + checkpoint with skill paths loaded.
2. Edit mes_changed: only include mes/ and exact relative path.
3. Remove all-folder mes_anything_sources logic; add single policy file to mes_sources.
4. Define append_policy_verbatim(document, policy_path, source_label) helper.
5. Call append_policy_verbatim for outputs['mes'], outputs['sap'], outputs['mes_sap'] after synthesis blocks.
6. Update source counts: policy counted once in MES, once in SAP, once in MES-SAP.
7. Replace weak tests with behavior tests (TempDir, hash path/hash, full content, SHA provenance, idempotency, all three output kinds, exact changed path).
8. Validate: pytest, py_compile, git diff --check.

## Acceptance Criteria
- sync.py compiles cleanly; no mes_anything_sources or wrong read_sources call.
- append_policy_verbatim is defined with full verbatim content and SHA-256 provenance.
- Source counts reflect policy counted once per output type (MES=1, SAP=1, MES-SAP=1).
- Behavior tests cover all six requirements via TempDir.
- pytest passes; py_compile passes; git diff --check clean.
