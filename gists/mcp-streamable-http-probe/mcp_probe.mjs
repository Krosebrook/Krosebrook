#!/usr/bin/env node
// Zero-dependency Node 22+ probe for Streamable HTTP MCP servers (2025-11-25 protocol).
// Supports JSON and SSE (text/event-stream) responses, notifications/initialized,
// mcp-session-id propagation, /health probes, and unauthenticated 401/403 checks.
//
// Usage:
//   node mcp_probe.mjs --self-test
//   MCP_BEARER_TOKEN=... node mcp_probe.mjs https://example.com/mcp
//   MCP_BEARER_TOKEN=... node mcp_probe.mjs https://example.com/mcp --require-auth-rejection --health https://example.com/health

import assert from 'node:assert/strict';
import http from 'node:http';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

async function parseMcpBody(res) {
  const contentType = (res.headers.get('content-type') || '').toLowerCase();
  const raw = await res.text();
  if (!raw.trim()) {
    return { transport: contentType.includes('text/event-stream') ? 'sse' : 'json', message: null };
  }
  if (contentType.includes('text/event-stream')) {
    const frames = [];
    let dataLines = [];
    for (const line of raw.split(/\r?\n/)) {
      if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trimStart());
      } else if (line.trim() === '' && dataLines.length > 0) {
        const joined = dataLines.join('\n').trim();
        if (joined) frames.push(JSON.parse(joined));
        dataLines = [];
      }
    }
    if (dataLines.length > 0) {
      const joined = dataLines.join('\n').trim();
      if (joined) frames.push(JSON.parse(joined));
    }
    const rpcReply = frames.find((m) => m && Object.prototype.hasOwnProperty.call(m, 'id')) ?? frames[0] ?? null;
    return { transport: 'sse', message: rpcReply };
  }
  return { transport: 'json', message: JSON.parse(raw) };
}

export async function probeMcpEndpoint(
  endpointUrl,
  bearerToken = process.env.MCP_BEARER_TOKEN,
  options = {}
) {
  const {
    requireAuthRejection = false,
    healthUrl = null,
    protocolVersion = '2025-11-25',
  } = options;

  let healthOk = null;
  if (healthUrl) {
    const healthRes = await fetch(healthUrl, { method: 'GET' });
    healthOk = healthRes.ok;
    if (!healthRes.ok) {
      throw new Error(`Health check failed (${healthRes.status}) at ${healthUrl}`);
    }
  }

  let authRejectedUnauthenticated = null;
  if (requireAuthRejection) {
    const unauthRes = await fetch(endpointUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json, text/event-stream',
      },
      body: JSON.stringify({
        jsonrpc: '2.0',
        id: 0,
        method: 'initialize',
        params: {
          protocolVersion,
          capabilities: {},
          clientInfo: { name: 'loxihart-mcp-probe', version: '1.1.0' },
        },
      }),
    });
    authRejectedUnauthenticated = unauthRes.status === 401 || unauthRes.status === 403;
    if (!authRejectedUnauthenticated) {
      throw new Error(
        `Expected unauthenticated request to return 401 or 403, got ${unauthRes.status}`
      );
    }
  }

  const headers = {
    'Content-Type': 'application/json',
    Accept: 'application/json, text/event-stream',
  };
  if (bearerToken) {
    headers.Authorization = `Bearer ${bearerToken}`;
  }

  const initPayload = {
    jsonrpc: '2.0',
    id: 1,
    method: 'initialize',
    params: {
      protocolVersion,
      capabilities: {},
      clientInfo: { name: 'loxihart-mcp-probe', version: '1.1.0' },
    },
  };

  const initRes = await fetch(endpointUrl, {
    method: 'POST',
    headers,
    body: JSON.stringify(initPayload),
  });

  const { transport, message: initBody } = await parseMcpBody(initRes);
  if (!initRes.ok || !initBody || initBody.error) {
    throw new Error(
      `MCP initialize failed (${initRes.status}): ${JSON.stringify(initBody?.error || initBody)}`
    );
  }

  const sessionId = initRes.headers.get('mcp-session-id');
  if (sessionId) {
    headers['mcp-session-id'] = sessionId;
  }

  const notifyRes = await fetch(endpointUrl, {
    method: 'POST',
    headers,
    body: JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }),
  });
  if (!notifyRes.ok && notifyRes.status !== 202 && notifyRes.status !== 204) {
    throw new Error(`MCP notifications/initialized failed (${notifyRes.status})`);
  }

  const listRes = await fetch(endpointUrl, {
    method: 'POST',
    headers,
    body: JSON.stringify({ jsonrpc: '2.0', id: 2, method: 'tools/list', params: {} }),
  });
  const { message: listBody } = await parseMcpBody(listRes);
  if (!listRes.ok || !listBody || listBody.error) {
    throw new Error(
      `MCP tools/list failed (${listRes.status}): ${JSON.stringify(listBody?.error || listBody)}`
    );
  }

  const rawTools = Array.isArray(listBody.result?.tools) ? listBody.result.tools : [];
  return {
    serverInfo: initBody.result?.serverInfo ?? null,
    protocolVersion: initBody.result?.protocolVersion ?? null,
    transport,
    sessionIdPresent: Boolean(sessionId),
    healthOk,
    authRejectedUnauthenticated,
    toolCount: rawTools.length,
    tools: rawTools.map((t) => t.name),
  };
}

async function runSelfTest() {
  let sawInitializedNotification = false;
  const server = http.createServer((req, res) => {
    if (req.method === 'GET' && req.url === '/health') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ ok: true }));
      return;
    }

    if (req.headers.authorization !== 'Bearer test-token') {
      res.writeHead(401, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: 'Unauthorized' }));
      return;
    }

    const useSse = req.url === '/mcp-sse';
    let raw = '';
    req.on('data', (c) => {
      raw += c;
    });
    req.on('end', () => {
      const msg = JSON.parse(raw);
      if (msg.method === 'notifications/initialized') {
        sawInitializedNotification = true;
        res.writeHead(202);
        res.end();
        return;
      }

      const sendPayload = (obj, extraHeaders = {}) => {
        if (useSse) {
          res.writeHead(200, {
            'Content-Type': 'text/event-stream',
            ...extraHeaders,
          });
          res.end(`event: message\ndata: ${JSON.stringify(obj)}\n\n`);
        } else {
          res.writeHead(200, {
            'Content-Type': 'application/json',
            ...extraHeaders,
          });
          res.end(JSON.stringify(obj));
        }
      };

      if (msg.method === 'initialize') {
        sendPayload(
          {
            jsonrpc: '2.0',
            id: msg.id,
            result: {
              protocolVersion: '2025-11-25',
              serverInfo: { name: 'mock-mcp', version: '1.1.0' },
              capabilities: { tools: {} },
            },
          },
          { 'mcp-session-id': 'sess-self-test-01' }
        );
        return;
      }

      if (msg.method === 'tools/list') {
        if (req.headers['mcp-session-id'] !== 'sess-self-test-01') {
          res.writeHead(400, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ error: 'Missing mcp-session-id' }));
          return;
        }
        sendPayload({
          jsonrpc: '2.0',
          id: msg.id,
          result: { tools: [{ name: 'health_check' }, { name: 'audit_repo' }] },
        });
        return;
      }

      res.writeHead(400, { 'Content-Type': 'application/json' });
      res.end(
        JSON.stringify({
          jsonrpc: '2.0',
          id: msg.id ?? null,
          error: { code: -32601, message: 'Method not found' },
        })
      );
    });
  });

  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const { port } = server.address();
  try {
    const jsonOut = await probeMcpEndpoint(`http://127.0.0.1:${port}/mcp`, 'test-token', {
      requireAuthRejection: true,
      healthUrl: `http://127.0.0.1:${port}/health`,
    });
    assert.equal(jsonOut.protocolVersion, '2025-11-25');
    assert.equal(jsonOut.transport, 'json');
    assert.equal(jsonOut.sessionIdPresent, true);
    assert.equal(jsonOut.healthOk, true);
    assert.equal(jsonOut.authRejectedUnauthenticated, true);
    assert.equal(jsonOut.toolCount, 2);
    assert.deepEqual(jsonOut.tools, ['health_check', 'audit_repo']);
    assert.equal(sawInitializedNotification, true);

    const sseOut = await probeMcpEndpoint(`http://127.0.0.1:${port}/mcp-sse`, 'test-token');
    assert.equal(sseOut.transport, 'sse');
    assert.equal(sseOut.toolCount, 2);

    console.log('mcp_probe self-test passed (JSON + SSE + 401 gate + session echo):', JSON.stringify(jsonOut));
  } finally {
    server.close();
  }
}

const isDirectRun =
  Boolean(process.argv[1]) && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href;

if (isDirectRun) {
  const args = process.argv.slice(2);
  if (args.includes('--self-test')) {
    await runSelfTest();
  } else if (args[0] && !args[0].startsWith('--')) {
    const endpoint = args[0];
    const requireAuthRejection = args.includes('--require-auth-rejection');
    const healthIdx = args.indexOf('--health');
    const healthUrl = healthIdx !== -1 ? args[healthIdx + 1] : null;
    const result = await probeMcpEndpoint(endpoint, process.env.MCP_BEARER_TOKEN, {
      requireAuthRejection,
      healthUrl,
    });
    console.log(JSON.stringify(result, null, 2));
  } else {
    console.error(
      'Usage: node mcp_probe.mjs <--self-test | https://host/mcp [--require-auth-rejection] [--health https://host/health]>'
    );
    process.exit(2);
  }
}
