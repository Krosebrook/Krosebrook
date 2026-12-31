# mcp-streamable-http-probe

Zero-dependency Node 22+ health and handshake probe for Streamable HTTP Model Context Protocol (`2025-11-25`) servers.

## What it verifies

1. Optional `/health` probe (`--health <url>`) confirms a successful HTTP `2xx` liveness response before attempting JSON-RPC calls.
2. Optional unauthenticated rejection (`--require-auth-rejection`) confirms unauthenticated `POST` requests return `401` or `403` before sending bearer credentials.
3. Executes `initialize`, sets `MCP-Protocol-Version` and any `mcp-session-id` header on subsequent calls, sends `notifications/initialized`, and queries `tools/list`.
4. Parses both `application/json` responses and incremental `text/event-stream` (`data:`) SSE streams, matching the expected JSON-RPC response ID and cancelling open streams immediately on receipt.

## Usage

```bash
# Run built-in local mock server test suite (JSON + keep-alive SSE + 401 gate)
node gists/mcp-streamable-http-probe/mcp_probe.mjs --self-test

# Probe a live Streamable HTTP MCP endpoint
MCP_BEARER_TOKEN="your-token" \
  node gists/mcp-streamable-http-probe/mcp_probe.mjs https://mcp.example.com/mcp \
  --require-auth-rejection \
  --health https://mcp.example.com/health
```

## Programmatic import

```javascript
import { probeMcpEndpoint } from './mcp_probe.mjs';

const report = await probeMcpEndpoint('https://mcp.example.com/mcp', process.env.MCP_BEARER_TOKEN, {
  requireAuthRejection: true,
  healthUrl: 'https://mcp.example.com/health',
});
console.log(report.toolCount, report.tools);
```
