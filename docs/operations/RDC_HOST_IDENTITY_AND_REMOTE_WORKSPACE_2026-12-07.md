# RDC Host Identity and Remote Workspace Routing — 2026-12-07

## Authoritative host roles

- **Primary RDC device:** FVN-NB-151, stable RDC device ID 4195078a-b9ca-4e15-a84c-0596d16928b0. Resolve/select the RDC computer by this exact device ID on every run, then read its actual OS hostname dynamically. Do not target retired or stale RDC registrations for FVN-ML-001.
- **Remote workspace and compute host:** FVN-ML-001 remains online and currently hosts the canonical MES/MOM repositories, Local Cline MCP, MES MCP, LiteLLM, Ollama, Elasticsearch, Qdrant and related runtime services. From NB-151, access these repositories through SSH aliases mes-workspace, mes-anything-workspace, local-cline-workspace and iaef-workspace. After connecting, verify the remote hostname, user and exact repository root.
- **Role separation:** NB-151 is the RDC control device. ML-001 is the existing remote workspace/runtime host. The continued presence of FVN-ML-001 and 10.100.10.156 in service endpoints is intentional while those services run there; these values do not identify the current RDC device.
- **Current observed network facts:** NB-151 was observed as 10.100.27.84; ML-001 and its existing service endpoint were observed as 10.100.10.156. Treat both addresses as observations, not permanent identity. The stable RDC identity is the NB-151 device ID above.
- **Repository preservation:** Canonical workspaces and engineering execution remain on ML-001. No workspace/runtime cutover to NB-151 is intended or implied; change this assignment only on a later explicit user directive. Preserve all dirty, staged, unstaged, untracked and deleted work. Do not reset, clean, stash, checkout, overwrite, commit or push as part of host identity updates.
- **Migration boundary:** This change updates host-selection policy and SSH workspace navigation only. It does not migrate repositories, Docker volumes, Elasticsearch/Qdrant state, model weights, secrets, credentials or service processes. Do not stop/restart services, alter credentials, deploy, or modify production data without separate authorization.
- **Execution mode:** When the user explicitly requests direct RDC, select NB-151 by the exact device ID and perform the control/terminal work through RDC; use the SSH aliases only to reach the remote repository/runtime on ML-001. Do not dispatch a Local Cline task for an explicitly direct-RDC request. MCP calls remain LiteLLM-mediated, and production reads remain on the authenticated Local Cline MCP → Unified MES MCP route.

## Per-run verification

1. Resolve the RDC target by device ID 4195078a-b9ca-4e15-a84c-0596d16928b0.
2. Read the dynamic OS hostname; do not rename the machine to Primary.
3. If a project workspace is needed, connect using its SSH alias and verify hostname, id -un, pwd, git rev-parse --show-toplevel, branch and git status --short.
4. Keep host-control identity separate from service endpoint addresses and remote workspace location.
5. Report which host executed each operation. Never describe an SSH session on ML-001 as an RDC session on ML-001.

## Authoritative user clarification — role assignment (2026-12-07)

**NB-151 is the RDC control device only. ML-001 remains the workspace and execution host.** This is a role separation, not a workspace migration or a migration-in-progress.

- All canonical repositories, project workspaces, engineering execution, and existing runtime/services remain on FVN-ML-001.
- FVN-NB-151 is used to connect to and control the environment through RDC; SSH aliases from NB-151 are navigation/access paths to ML-001 workspaces.
- Do not copy, relocate, clone as a replacement, or migrate repositories, runtime processes, data, model weights, containers, or service endpoints to NB-151.
- Do not describe ML-001 as temporary, transitional, pending cutover, or awaiting migration. This assignment remains in force unless the user explicitly changes it.
- Preserve ML-001 hostnames, addresses, service bindings, and historical execution evidence wherever they describe the actual workspace/runtime host.
- Per run, verify RDC identity on NB-151 and separately verify the actual workspace/execution host is ML-001. Report the two roles distinctly.
