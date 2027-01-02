#!/usr/bin/env node
// Zero-dependency Node 22+ probe for Streamable HTTP MCP servers (2025-11-25 protocol).
// Supports JSON and incremental SSE (text/event-stream) responses across LF, CRLF, CR,
// and mixed blank-line delimiters, bounded server ping replies with MCP-Protocol-Version,
// notifications/initialized, mcp-session-id echo, /health probes, and 401/403 checks.

import assert from 'node:assert/strict';
import http from 'node:http';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

// Matches any two consecutive SSE line endings (CRLF, LF, or standalone CR), including mixed pairs such as LF+CRLF (\n\r\n).
const SSE_EVENT_BOUNDARY_RE = /(?:\r\n|\n|\r(?!\n)){2}/;

function isExpectedRpcResponse(msg, expectedId) {
  if (!msg || typeof msg !== 'object') return false;
  if (expectedId !== undefined && msg.id !== expectedId) return false;
  return (
    Object.prototype.hasOwnProperty.call(msg, 'result') ||
    Object.prototype.hasOwnProperty.call(msg, 'error')
  );
}

function parseSseEventBlock(block) {
  const dataLines = [];
  for (const line of block.split(/\r\n|\r|\n/)) {
    if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).trimStart());
    }
  }
  const joined = dataLines.join('\n').trim();
  return joined ? JSON.parse(joined) : null;
}

async function parseMcpBody(res, expectedId, onServerPing = null) {
  const contentType = (res.headers.get('content-type') || '').toLowerCase();
  if (!contentType.includes('text/event-stream')) {
    const raw = await res.text();
    if (!raw.trim()) return { transport: 'json', message: null };
    return { transport: 'json', message: JSON.parse(raw) };
  }

  if (!res.body) {
    return { transport: 'sse', message: null };
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let streamFinished = false;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) {
        streamFinished = true;
      }
      if (value) {
        buffer += decoder.decode(value, { stream: !done });
      } else if (done) {
        buffer += decoder.decode();
      }

      let sepMatch;
      while ((sepMatch = SSE_EVENT_BOUNDARY_RE.exec(buffer)) !== null) {
        const block = buffer.slice(0, sepMatch.index);
        buffer = buffer.slice(sepMatch.index + sepMatch[0].length);
        const parsed = parseSseEventBlock(block);
        if (!parsed) continue;
        if (parsed.method === 'ping' && parsed.id !== undefined && typeof onServerPing === 'function') {
          await onServerPing(parsed.id);
          continue;
        }
        if (isExpectedRpcResponse(parsed, expectedId)) {
          return { transport: 'sse', message: parsed };
        }
      }

      if (done) {
        if (buffer.trim()) {
          const parsed = parseSseEventBlock(buffer);
          if (parsed && isExpectedRpcResponse(parsed, expectedId)) {
            return { transport: 'sse', message: parsed };
          }
        }
        return { transport: 'sse', message: null };
      }
    }
  } finally {
    if (!streamFinished) {
      await reader.cancel().catch(() => {});
    }
    reader.releaseLock();
  }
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
    pongTimeoutMs = 1_500,
  } = options;

  let healthOk = null;
  if (healthUrl) {
    const healthRes = await fetch(healthUrl, { method: 'GET' });
    healthOk = healthRes.ok;
    if (!healthRes.ok) {
      await healthRes.body?.cancel?.().catch(() => {});
      throw new Error(`Health check failed (${healthRes.status}) at ${healthUrl}`);
    }
    await healthRes.body?.cancel?.().catch(() => {});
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
    await unauthRes.body?.cancel?.().catch(() => {});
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

  const sendPong = async (pingId, extraSessionId = null) => {
    const pongHeaders = {
      ...headers,
      'MCP-Protocol-Version': headers['MCP-Protocol-Version'] ?? protocolVersion,
    };
    if (extraSessionId && !pongHeaders['mcp-session-id']) {
      pongHeaders['mcp-session-id'] = extraSessionId;
    }
    let pongRes;
    try {
      pongRes = await fetch(endpointUrl, {
        method: 'POST',
        headers: pongHeaders,
        body: JSON.stringify({ jsonrpc: '2.0', id: pingId, result: {} }),
        signal: AbortSignal.timeout(pongTimeoutMs),
      });
    } catch (err) {
      if (err && (err.name === 'TimeoutError' || err.name === 'AbortError')) {
        return;
      }
      throw err;
    }
    await pongRes.body?.cancel?.().catch(() => {});
    if (!pongRes.ok) {
      throw new Error(`MCP ping response failed (${pongRes.status})`);
    }
  };

  const initId = 1;
  const initPayload = {
    jsonrpc: '2.0',
    id: initId,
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
  const initSessionHeader = initRes.headers.get('mcp-session-id');

  const { transport, message: initBody } = await parseMcpBody(initRes, initId, (pid) =>
    sendPong(pid, initSessionHeader)
  );
  if (!initRes.ok || !isExpectedRpcResponse(initBody, initId) || initBody.error) {
    throw new Error(
      `MCP initialize failed (${initRes.status}): ${JSON.stringify(initBody?.error || initBody)}`
    );
  }

  if (typeof initBody.result?.protocolVersion === 'string') {
    headers['MCP-Protocol-Version'] = initBody.result.protocolVersion;
  } else {
    headers['MCP-Protocol-Version'] = protocolVersion;
  }

  if (initSessionHeader) {
    headers['mcp-session-id'] = initSessionHeader;
  }

  const notifyRes = await fetch(endpointUrl, {
    method: 'POST',
    headers,
    body: JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' }),
  });
  await notifyRes.body?.cancel?.().catch(() => {});
  if (!notifyRes.ok && notifyRes.status !== 202 && notifyRes.status !== 204) {
    throw new Error(`MCP notifications/initialized failed (${notifyRes.status})`);
  }

  const listId = 2;
  const listRes = await fetch(endpointUrl, {
    method: 'POST',
    headers,
    body: JSON.stringify({ jsonrpc: '2.0', id: listId, method: 'tools/list', params: {} }),
  });
  const { message: listBody } = await parseMcpBody(listRes, listId, (pid) => sendPong(pid));
  if (!listRes.ok || !isExpectedRpcResponse(listBody, listId) || listBody.error) {
    throw new Error(
      `MCP tools/list failed (${listRes.status}): ${JSON.stringify(listBody?.error || listBody)}`
    );
  }

  const rawTools = Array.isArray(listBody.result?.tools) ? listBody.result.tools : [];
  return {
    serverInfo: initBody.result?.serverInfo ?? null,
    protocolVersion: initBody.result?.protocolVersion ?? null,
    transport,
    sessionIdPresent: Boolean(initSessionHeader),
    healthOk,
    authRejectedUnauthenticated,
    toolCount: rawTools.length,
    tools: rawTools.map((t) => t.name),
  };
}

async function runSelfTest() {
  let sawInitializedNotification = false;
  let sawProtocolHeader = false;
  let sawInitPingProtocolHeader = false;
  let sawListPingProtocolHeader = false;
  const openSockets = new Set();

  // Direct unit checks on SSE boundary splitting across homogeneous and mixed delimiters
  assert.ok(SSE_EVENT_BOUNDARY_RE.test('data: {}\n\n'));
  assert.ok(SSE_EVENT_BOUNDARY_RE.test('data: {}\r\n\r\n'));
  assert.ok(SSE_EVENT_BOUNDARY_RE.test('data: {}\r\r'));
  assert.ok(SSE_EVENT_BOUNDARY_RE.test('data: {}\n\r\n'));
  assert.ok(SSE_EVENT_BOUNDARY_RE.test('data: {}\r\n\n'));
  assert.equal(SSE_EVENT_BOUNDARY_RE.test('event: message\r\ndata: {}'), false);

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

    const useKeepAliveSse = req.url === '/mcp-sse';
    const stallPong = req.url === '/mcp-stall-pong';
    const rejectPong = req.url === '/mcp-reject-pong';

    let raw = '';
    req.on('data', (c) => {
      raw += c;
    });
    req.on('end', () => {
      const msg = JSON.parse(raw);
      if ((msg.id === 99 || msg.id === 100) && msg.result && !msg.method) {
        if (msg.id === 99 && req.headers['mcp-protocol-version'] === '2025-11-25') {
          sawInitPingProtocolHeader = true;
        }
        if (msg.id === 100 && req.headers['mcp-protocol-version'] === '2025-11-25') {
          sawListPingProtocolHeader = true;
        }
        if (rejectPong) {
          res.writeHead(400, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ error: 'Pong rejected' }));
          return;
        }
        if (stallPong) {
          openSockets.add(res);
          req.on('close', () => openSockets.delete(res));
          return;
        }
        res.writeHead(202);
        res.end();
        return;
      }
      if (msg.method === 'notifications/initialized') {
        sawInitializedNotification = true;
        sawProtocolHeader = req.headers['mcp-protocol-version'] === '2025-11-25';
        res.writeHead(202);
        res.end();
        return;
      }

      const sendPayload = (obj, pingId, extraHeaders = {}) => {
        if (useKeepAliveSse || stallPong || rejectPong) {
          res.writeHead(200, {
            'Content-Type': 'text/event-stream',
            Connection: 'keep-alive',
            ...extraHeaders,
          });
          const serverPing = { jsonrpc: '2.0', id: pingId, method: 'ping', params: {} };
          const serverNotice = { jsonrpc: '2.0', method: 'notifications/message', params: { level: 'info' } };
          res.write(`: cr-delimited comment\rdata: ${JSON.stringify(serverPing)}\r\r`);
          res.write(`event: message\ndata: ${JSON.stringify(serverNotice)}\n\r\n`);
          res.write(`event: message\ndata: ${JSON.stringify(obj)}\n\r\n`);
          openSockets.add(res);
          req.on('close', () => openSockets.delete(res));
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
          99,
          { 'mcp-session-id': 'sess-self-test-01' }
        );
        return;
      }

      if (msg.method === 'tools/list') {
        if (
          req.headers['mcp-session-id'] !== 'sess-self-test-01' ||
          req.headers['mcp-protocol-version'] !== '2025-11-25'
        ) {
          res.writeHead(400, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ error: 'Missing session or protocol header' }));
          return;
        }
        sendPayload(
          {
            jsonrpc: '2.0',
            id: msg.id,
            result: { tools: [{ name: 'health_check' }, { name: 'audit_repo' }] },
          },
          100
        );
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
    assert.equal(sawProtocolHeader, true);

    const sseOut = await probeMcpEndpoint(`http://127.0.0.1:${port}/mcp-sse`, 'test-token');
    assert.equal(sseOut.transport, 'sse');
    assert.equal(sseOut.toolCount, 2);
    assert.deepEqual(sseOut.tools, ['health_check', 'audit_repo']);
    assert.equal(sawInitPingProtocolHeader, true);
    assert.equal(sawListPingProtocolHeader, true);

    // Delayed pong acknowledgement aborts cleanly at deadline and consumes buffered SSE frames
    const stalledOut = await probeMcpEndpoint(`http://127.0.0.1:${port}/mcp-stall-pong`, 'test-token', {
      pongTimeoutMs: 60,
    });
    assert.equal(stalledOut.toolCount, 2);

    // Explicit non-2xx pong rejection cancels the open SSE reader cleanly without hanging sockets
    await assert.rejects(
      () => probeMcpEndpoint(`http://127.0.0.1:${port}/mcp-reject-pong`, 'test-token'),
      /MCP ping response failed \(400\)/
    );

    console.log('mcp_probe self-test passed (JSON + mixed-newline SSE + bounded ping/pong + 401 gate):', JSON.stringify(jsonOut));
  } finally {
    for (const s of openSockets) {
      s.end();
    }
    server.closeAllConnections?.();
    await new Promise((resolve) => server.close(resolve));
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
    if (healthIdx !== -1 && (!healthUrl || healthUrl.startsWith('--'))) {
      console.error('--health requires a valid URL argument');
      process.exit(2);
    }
    const result = await probeMcpEndpoint(endpoint, process.env.MCP_BEARER_TOKEN, {
      requireAuthRejection,
      healthUrl,
    });
    console.log(JSON.stringify(result, null, 2));
  } else {
    console.error(
      'Usage: node mcp_probe.mjs <--self-test | endpoint_url [--require-auth-rejection] [--health health_url]>'
    );
    process.exit(2);
  }
}
