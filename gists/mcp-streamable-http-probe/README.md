# mcp-streamable-http-probe

Zero-dependency Node 22+ health and handshake probe for Streamable HTTP Model Context Protocol (`2025-11-25`) servers.

## What it verifies

1. **Optional `/health` probe (`--health <url>`):** Confirms HTTP `200` liveness before attempting JSON-RPC calls.
2. **Optional unauthenticated rejection (`--require-auth-rejection`):** Confirms unauthenticated `POST` requests return `401` or `403` before sending bearer credentials.
3. **Streamable HTTP lifecycle:** Executes `initialize`, propagates any `mcp-session-id` response header, sends `notifications/initialized`, and queries `tools/list`.
4. **Dual content-type parsing:** Parses both `application/json` responses and `text/event-stream` (`data:`) SSE frames.

## Usage

```bash
# Run built-in local mock server test suite (JSON + SSE + 401 gate)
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
