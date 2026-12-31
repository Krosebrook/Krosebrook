#!/usr/bin/env node
// CWE-918 SSRF pre-flight URL and IPv4/128-bit IPv6 classifier for outbound webhook and MCP clients.
// Zero dependencies. Handles IPv4, full 128-bit IPv6 CIDRs, dotted and hex-normalized IPv4-mapped
// IPv6 (::ffff:0:0/96), NAT64 (64:ff9b::/96 and 64:ff9b:1::/48), Teredo (2001::/32), 6to4 (2002::/16),
// and multi-record DNS rebinding checks.

import assert from 'node:assert/strict';
import dns from 'node:dns/promises';
import net from 'node:net';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

function ipv4ToInt(ip) {
  const parts = ip.split('.').map(Number);
  if (parts.length !== 4 || parts.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) {
    throw new Error(`Invalid IPv4 address: ${ip}`);
  }
  return (((parts[0] << 24) >>> 0) + (parts[1] << 16) + (parts[2] << 8) + parts[3]) >>> 0;
}

function inCidr4(ipInt, baseStr, prefix) {
  const mask = prefix === 0 ? 0 : (~((1 << (32 - prefix)) - 1)) >>> 0;
  return ((ipInt & mask) >>> 0) === ((ipv4ToInt(baseStr) & mask) >>> 0);
}

function isPrivateOrReservedIpv4Int(n) {
  const u = n >>> 0;
  return (
    inCidr4(u, '0.0.0.0', 8) ||
    inCidr4(u, '10.0.0.0', 8) ||
    inCidr4(u, '100.64.0.0', 10) ||
    inCidr4(u, '127.0.0.0', 8) ||
    inCidr4(u, '169.254.0.0', 16) ||
    inCidr4(u, '172.16.0.0', 12) ||
    inCidr4(u, '192.0.0.0', 24) ||
    inCidr4(u, '192.0.2.0', 24) ||
    inCidr4(u, '192.88.99.0', 24) ||
    inCidr4(u, '192.168.0.0', 16) ||
    inCidr4(u, '198.18.0.0', 15) ||
    inCidr4(u, '198.51.100.0', 24) ||
    inCidr4(u, '203.0.113.0', 24) ||
    inCidr4(u, '224.0.0.0', 4) ||
    inCidr4(u, '240.0.0.0', 4)
  );
}

function ipv6ToBigInt(ip) {
  let norm = ip.toLowerCase();
  const lastColon = norm.lastIndexOf(':');
  if (lastColon !== -1 && norm.slice(lastColon + 1).includes('.')) {
    const v4Int = ipv4ToInt(norm.slice(lastColon + 1));
    const hi = ((v4Int >>> 16) & 0xffff).toString(16);
    const lo = (v4Int & 0xffff).toString(16);
    norm = `${norm.slice(0, lastColon)}:${hi}:${lo}`;
  }
  const halves = norm.split('::');
  if (halves.length > 2) {
    throw new Error(`Invalid IPv6 address: ${ip}`);
  }
  const left = halves[0] ? halves[0].split(':') : [];
  const right = halves.length === 2 && halves[1] ? halves[1].split(':') : [];
  const missing = halves.length === 2 ? 8 - (left.length + right.length) : 0;
  if (missing < 0) {
    throw new Error(`Invalid IPv6 address length: ${ip}`);
  }
  const groups = [...left, ...Array(missing).fill('0'), ...right];
  if (groups.length !== 8) {
    throw new Error(`Invalid IPv6 group count: ${ip}`);
  }
  let acc = 0n;
  for (const g of groups) {
    if (!/^[0-9a-f]{1,4}$/.test(g || '0')) {
      throw new Error(`Invalid IPv6 hextet '${g}' in ${ip}`);
    }
    acc = (acc << 16n) | BigInt(`0x${g || '0'}`);
  }
  return acc;
}

function inCidr6(addrBig, baseStr, prefix) {
  if (prefix === 0) return true;
  const shift = BigInt(128 - prefix);
  return (addrBig >> shift) === (ipv6ToBigInt(baseStr) >> shift);
}

export function isPrivateOrReservedIp(ip) {
  if (typeof ip !== 'string' || ip.includes('%')) {
    return true;
  }
  const family = net.isIP(ip);
  if (family === 4) {
    return isPrivateOrReservedIpv4Int(ipv4ToInt(ip));
  }
  if (family === 6) {
    const addr = ipv6ToBigInt(ip);
    if (addr === 0n || addr === 1n) return true;
    if ((addr >> 32n) === 0xffffn) {
      return isPrivateOrReservedIpv4Int(Number(addr & 0xffffffffn) >>> 0);
    }
    if ((addr >> 32n) === 0n) {
      return isPrivateOrReservedIpv4Int(Number(addr & 0xffffffffn) >>> 0);
    }
    if (inCidr6(addr, '64:ff9b::', 96)) {
      return isPrivateOrReservedIpv4Int(Number(addr & 0xffffffffn) >>> 0);
    }
    if (inCidr6(addr, '2002::', 16)) {
      const embeddedV4 = Number((addr >> 80n) & 0xffffffffn) >>> 0;
      return isPrivateOrReservedIpv4Int(embeddedV4);
    }
    return (
      inCidr6(addr, '100::', 64) ||
      inCidr6(addr, '64:ff9b:1::', 48) ||
      inCidr6(addr, '2001::', 32) ||
      inCidr6(addr, '2001:2::', 48) ||
      inCidr6(addr, '2001:db8::', 32) ||
      inCidr6(addr, 'fc00::', 7) ||
      inCidr6(addr, 'fe80::', 10) ||
      inCidr6(addr, 'fec0::', 10) ||
      inCidr6(addr, 'ff00::', 8)
    );
  }
  return true;
}

export async function assertSafeOutboundUrl(rawUrl, lookupFn = dns.lookup) {
  const parsed = new URL(rawUrl);
  if (parsed.protocol !== 'https:') {
    throw new Error(`Outbound protocol must be https:, got ${parsed.protocol}`);
  }
  if (parsed.username || parsed.password) {
    throw new Error('Outbound URL must not embed userinfo credentials');
  }
  const host = parsed.hostname.replace(/^\[|\]$/g, '');
  if (net.isIP(host)) {
    if (isPrivateOrReservedIp(host)) {
      throw new Error(`Blocked private or reserved IP literal: ${host}`);
    }
    return { hostname: host, resolvedAddresses: [host] };
  }
  const records = await lookupFn(host, { all: true, verbatim: true });
  if (!Array.isArray(records) || records.length === 0) {
    throw new Error(`DNS lookup returned zero records for ${host}`);
  }
  for (const rec of records) {
    if (isPrivateOrReservedIp(rec.address)) {
      throw new Error(`Blocked DNS resolution ${host} -> ${rec.address}`);
    }
  }
  return { hostname: host, resolvedAddresses: records.map((r) => r.address) };
}

async function runSelfTest() {
  assert.equal(isPrivateOrReservedIp('127.0.0.1'), true);
  assert.equal(isPrivateOrReservedIp('169.254.169.254'), true);
  assert.equal(isPrivateOrReservedIp('10.24.0.8'), true);
  assert.equal(isPrivateOrReservedIp('100.64.1.5'), true);
  assert.equal(isPrivateOrReservedIp('172.31.255.1'), true);
  assert.equal(isPrivateOrReservedIp('192.168.1.10'), true);
  assert.equal(isPrivateOrReservedIp('255.255.255.255'), true);
  assert.equal(isPrivateOrReservedIp('::1'), true);
  assert.equal(isPrivateOrReservedIp('fd00::1234'), true);
  assert.equal(isPrivateOrReservedIp('fe80::1'), true);
  assert.equal(isPrivateOrReservedIp('2001:db8::1'), true);
  assert.equal(isPrivateOrReservedIp('::ffff:169.254.169.254'), true);
  assert.equal(isPrivateOrReservedIp('::ffff:a9fe:a9fe'), true);
  assert.equal(isPrivateOrReservedIp('64:ff9b::10.0.0.1'), true);
  assert.equal(isPrivateOrReservedIp('2002:7f00:0001::'), true);
  assert.equal(isPrivateOrReservedIp('64:ff9b:1::10.0.0.1'), true);
  assert.equal(isPrivateOrReservedIp('2001:0000:4136:e378:8000:63bf:3fff:fdd2'), true);
  assert.equal(isPrivateOrReservedIp('192.88.99.1'), true);
  assert.equal(isPrivateOrReservedIp('198.19.0.1'), true);
  assert.equal(isPrivateOrReservedIp('93.184.216.34'), false);
  assert.equal(isPrivateOrReservedIp('::ffff:93.184.216.34'), false);
  assert.equal(isPrivateOrReservedIp('::ffff:5db8:d822'), false);
  assert.equal(isPrivateOrReservedIp('2606:2800:220:1:248:1893:25c8:1946'), false);

  await assert.rejects(() => assertSafeOutboundUrl('http://example.com/hook'));
  await assert.rejects(() => assertSafeOutboundUrl('https://user:pass@example.com/hook'));
  await assert.rejects(() => assertSafeOutboundUrl('https://169.254.169.254/latest/meta-data'));
  await assert.rejects(() => assertSafeOutboundUrl('https://[::ffff:169.254.169.254]/latest/meta-data'));
  await assert.rejects(() =>
    assertSafeOutboundUrl('https://rebind.example.test/mcp', async () => [{ address: '10.0.0.5', family: 4 }])
  );

  const okMapped = await assertSafeOutboundUrl('https://[::ffff:93.184.216.34]/mcp');
  assert.deepEqual(okMapped.resolvedAddresses, ['::ffff:5db8:d822']);

  const okDns = await assertSafeOutboundUrl('https://mcp.example.test/mcp', async () => [
    { address: '93.184.216.34', family: 4 },
  ]);
  assert.deepEqual(okDns.resolvedAddresses, ['93.184.216.34']);
  console.log('ssrf_guard self-test passed (30 assertions)');
}

const isDirectRun =
  Boolean(process.argv[1]) && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href;

if (isDirectRun) {
  const args = process.argv.slice(2);
  if (args.includes('--self-test')) {
    await runSelfTest();
  } else if (args[0] && !args[0].startsWith('--')) {
    const res = await assertSafeOutboundUrl(args[0]);
    console.log(JSON.stringify(res, null, 2));
  } else {
    console.log('Usage: node ssrf_guard.mjs <--self-test | https://target.example.com/hook>');
  }
}
