# Order-Level Routing — Superseded Guidance and Canonical Pointer

**Status:** Historical document retained for audit. Its previous resolution model is superseded as of 2026-11-16.

The previous claim that `TRACE.V_PRODUCTION_PLAN` is the authoritative order-level routing entry point for production-level classification is withdrawn. A successful empty result from this view does not prove that an order has no SAP operations, Work Centers, production level, MES Routing or actual execution.

Use the canonical model instead:

- [MES / SAP Production-Level, Routing and Execution Model](MES_SAP_PRODUCTION_LEVEL_ROUTING_MODEL.md)

The canonical model separates:
1. SAP Work Center → MES production-level classification (SMD/SMT, MI, Final Assembly, etc.).
2. SAP operation / routing context.
3. MES Routing and MES station sequence.
4. Actual station/test/rework/packing execution.

The following historical recommendations are withdrawn:
- Do not use `V_PRODUCTION_PLAN` as the sole source for production-level classification.
- Do not fall back to the excluded legacy-named production-plan view when `V_PRODUCTION_PLAN` is empty.
- Do not assume SAP routing and MES Routing represent the same station path.

Previously verified `V_PRODUCTION_PLAN` metadata remains historical schema evidence only. The 2026-11-16 schema-only verification of `TRACE.SAP_OPERATION_LIST` is recorded in the canonical model; no business rows or Work Center-to-level mapping have yet been verified.

All agents must retrieve and follow the canonical model. Do not promote the older content below this pointer or in cached copies as current guidance.
