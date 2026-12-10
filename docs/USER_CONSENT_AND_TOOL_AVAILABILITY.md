# MES MCP user consent and tool availability

All tools registered by the MES MCP server are discoverable to an authenticated identity unless a provider/identity scope explicitly restricts exposure. The server continues enforcing its own read-only query guards, object allowlists, fixed-purpose evidence contracts, timeouts and audit rules.

The MES Anything chatbot aggregate MCP broker auto-allows tools returned by its authenticated live catalog under the explicit workspace directive. This chatbot behavior does not bypass MES MCP authentication, provider/API-key scopes, server-side roles, object allowlists, fixed-purpose contracts or production read-only guards. It does not authorize production writes or privileged operations.

Local Cline native task-runner approval and named task profiles are separate mechanisms governed by the Local Cline repository policy. Tool annotations are risk metadata and do not replace upstream authorization or domain guardrails.
