# RDC Host Identity and Workspace Routing — Hostname Only

**Effective:** 2026-12-10
**Scope:** MES Anything, MES MCP, Local Cline MCP and all project checkpoints/instructions.

## Authoritative identity rule

- Project identity is the live **OS hostname only**. The primary control host is `FVN-NB-151`; the canonical workspace/runtime host is `FVN-ML-001`. Verify `hostname`, `id -un` and the actual working directory at the start of every execution.
- Never use, request, persist, quote or record an RDC device ID as project identity. Remove device IDs from active instructions, task checkpoints, roadmaps and operational reports. Historical execution records identify hosts by hostname.
- Keep the two host roles separate. `FVN-NB-151` is the primary RDC control machine. Canonical repositories and runtime remain on `FVN-ML-001`; do not migrate/copy them to NB-151.
- From NB-151, use the `mes-rdc` CLI (installed at `~/.local/bin/mes-rdc`) for non-interactive commands through `mes-workspace-exec`; it verifies the live hostname and restricts execution to the three canonical repository roots. The aliases `mes-workspace`, `mes-anything-workspace` and `local-cline-workspace` retain their interactive `RemoteCommand` and use `ssh -tt <alias>`. An SSH session on ML-001 is not a separate RDC device session on ML-001.
- For direct RDC operations, select the primary host by hostname `FVN-NB-151`, then verify the live OS hostname. Do not silently switch to another host.

## RDC tool adapter constraint

The currently exposed RDC tool schema requires a `deviceId` transport argument when multiple devices are online; it does not accept a hostname selector. The local Desktop Commander agent already registers the OS hostname as its device display name, but the hosted routing API still addresses calls by its internal registration key. Therefore: discover the live device list, match the exact hostname, use the returned routing key only ephemerally for that single tool invocation, then verify the OS hostname. Never write that routing key to project files, checkpoints, scripts, environment files or user-facing identity records.

The hosted connector/API schema is outside these repository workspaces and is not editable from the connected workstation. Do not patch the installed vendor package or claim the hosted API now accepts hostname. A true schema-level hostname selector remains **BLOCKED / external adapter change required**. The hostname-first resolution procedure above is the safe compatibility layer until that external adapter is changed.

## Per-run workflow

1. Connect to RDC control host and verify `hostname` equals `FVN-NB-151`; record OS, user and current directory.
2. Resolve the requested repository host by hostname. For MES workspaces, connect through the configured SSH alias and verify `hostname` equals `FVN-ML-001`, user, repository root, branch and full Git status.
3. Read `AGENTS.md`, `.clinerules/00-core.md`, `.cline/task/current.md`, the active roadmap/topic checkpoint and relevant skills before editing.
4. Preserve all staged, unstaged, untracked and deleted changes. Never reset, clean, stash, checkout, stage, commit, push or overwrite unless separately requested.
5. Report workspace diff every run: staged/unstaged/untracked/deleted counts and `git diff --stat` / cached diff stat. If not inspected, mark **UNVERIFIED**.
6. Keep production Oracle/SAP access read-only through the approved authenticated MCP path. No production writes, deploys, service restarts or config/secret changes without separate approval.

## Verified routing on 2026-12-10

- RDC control: live OS hostname `FVN-NB-151`, Linux WSL2, user `jason_nguyen`.
- MES MCP workspace: SSH alias `mes-workspace` → `FVN-ML-001`, `/home/jason_nguyen/mes-mcp`.
- MES Anything workspace: SSH alias `mes-anything-workspace` → `FVN-ML-001`, `/home/jason_nguyen/mes-anything`.
- Local Cline workspace: SSH alias `local-cline-workspace` → `FVN-ML-001`, `/home/jason_nguyen/local-cline-mcp`.
- No repository/runtime migration or service/configuration change was performed.
