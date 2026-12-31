#!/usr/bin/env node
// Deterministic pre-execution Human-in-the-Loop (HITL) action risk classifier
// and SHA-256 approval-receipt verifier for AI agent and MCP tool calls.
// Zero dependencies (Node 22+).
//
// Usage:
//   node hitl_risk_gate.mjs --self-test
//   node hitl_risk_gate.mjs send_customer_email '{"to":"client@example.com","subject":"Quote"}'

import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const READ_VERB_RE = /^(get|list|search|read|fetch|probe|verify|audit|describe|check|count)([_.-]|$)/i;
const DRAFT_VERB_RE = /(^|[_.-])(draft|stage|preview)([_.-]|$)/i;
const DESTRUCTIVE_OR_FIN_RE =
  /(^|[_.-])(charge|refund|transfer|pay|wire|bill|invoice_send|delete|drop|purge|revoke|destroy|terminate)([_.-]|$)/i;
const EXTERNAL_WRITE_RE =
  /(^|[_.-])(send|post|publish|merge|push|deploy|create|update|patch|write|invite|grant)([_.-]|$)/i;

const MONETARY_KEYS = new Set(['amount', 'amount_cents', 'total', 'total_cents', 'price', 'price_cents', 'usd']);

export function canonicalizeValue(value) {
  if (value === null || typeof value !== 'object') {
    return JSON.stringify(value);
  }
  if (Array.isArray(value)) {
    return `[${value.map((item) => canonicalizeValue(item)).join(',')}]`;
  }
  const keys = Object.keys(value)
    .filter((k) => value[k] !== undefined)
    .sort();
  const entries = keys.map((k) => `${JSON.stringify(k)}:${canonicalizeValue(value[k])}`);
  return `{${entries.join(',')}}`;
}

export function computePayloadDigest(toolName, args = {}) {
  const canonical = canonicalizeValue({ tool: String(toolName), args: args ?? {} });
  const hex = crypto.createHash('sha256').update(canonical, 'utf8').digest('hex');
  return `sha256:${hex}`;
}

function hasPositiveMonetaryArg(obj) {
  if (!obj || typeof obj !== 'object') return false;
  for (const [k, v] of Object.entries(obj)) {
    if (MONETARY_KEYS.has(k.toLowerCase()) && typeof v === 'number' && v > 0) {
      return true;
    }
    if (v && typeof v === 'object' && hasPositiveMonetaryArg(v)) {
      return true;
    }
  }
  return false;
}

export function classifyToolRisk(toolName, args = {}) {
  const name = String(toolName || '').trim();
  if (!name) {
    throw new Error('toolName is required');
  }
  if (DESTRUCTIVE_OR_FIN_RE.test(name)) {
    return { riskTier: 'financial_or_destructive', requiresApproval: true, reversibility: 'irreversible' };
  }
  if (READ_VERB_RE.test(name)) {
    return { riskTier: 'read_only', requiresApproval: false, reversibility: 'none_read_only' };
  }
  if (hasPositiveMonetaryArg(args)) {
    return { riskTier: 'financial_or_destructive', requiresApproval: true, reversibility: 'irreversible' };
  }
  if (DRAFT_VERB_RE.test(name) || args?.draft === true) {
    return { riskTier: 'draft_only', requiresApproval: false, reversibility: 'discardable_draft' };
  }
  if (EXTERNAL_WRITE_RE.test(name)) {
    const irreversibleWrite = /(^|[_.-])(send|post|publish|deploy|merge)([_.-]|$)/i.test(name);
    return {
      riskTier: 'external_write',
      requiresApproval: true,
      reversibility: irreversibleWrite ? 'irreversible_external_dispatch' : 'reversible_with_rollback',
    };
  }
  return {
    riskTier: 'external_write',
    requiresApproval: true,
    reversibility: 'unknown_requires_human_review',
  };
}

export function evaluateToolAction({
  toolName,
  args = {},
  targetSystem = 'unspecified',
  nowMs = Date.now(),
  ttlMs = 15 * 60 * 1000,
}) {
  const classification = classifyToolRisk(toolName, args);
  const payloadDigest = computePayloadDigest(toolName, args);

  if (!classification.requiresApproval) {
    return {
      decision: classification.riskTier === 'draft_only' ? 'stage_draft' : 'allow',
      ...classification,
      payloadDigest,
      approvalCard: null,
    };
  }

  return {
    decision: 'pause_for_human_approval',
    ...classification,
    payloadDigest,
    approvalCard: {
      actionSummary: `Execute ${toolName} on ${targetSystem}`,
      targetSystem,
      riskTier: classification.riskTier,
      reversibility: classification.reversibility,
      payloadDigest,
      expiresAt: new Date(nowMs + ttlMs).toISOString(),
    },
  };
}

export function verifyApprovalReceipt({
  approvalCard,
  toolName,
  proposedArgs = {},
  approved = false,
  nowMs = Date.now(),
}) {
  if (!approvalCard || !approved) {
    return { allowed: false, reason: 'human_approval_missing_or_denied' };
  }
  const expiryMs = Date.parse(approvalCard.expiresAt);
  if (Number.isNaN(expiryMs) || nowMs > expiryMs) {
    return { allowed: false, reason: 'approval_card_expired' };
  }
  const actualDigest = computePayloadDigest(toolName, proposedArgs);
  if (actualDigest !== approvalCard.payloadDigest) {
    return { allowed: false, reason: 'payload_digest_mismatch' };
  }
  return { allowed: true, reason: 'verified_human_approval', payloadDigest: actualDigest };
}

function runSelfTest() {
  const fixedNow = Date.parse('2026-12-30T18:00:00.000Z');

  const readEval = evaluateToolAction({
    toolName: 'list_customer_invoices',
    args: { limit: 10 },
    targetSystem: 'stripe',
    nowMs: fixedNow,
  });
  assert.equal(readEval.decision, 'allow');
  assert.equal(readEval.riskTier, 'read_only');
  assert.equal(readEval.approvalCard, null);

  const draftEval = evaluateToolAction({
    toolName: 'create_draft_reply',
    args: { to: 'lead@example.com', body: 'Draft quote attached.' },
    targetSystem: 'gmail',
    nowMs: fixedNow,
  });
  assert.equal(draftEval.decision, 'stage_draft');
  assert.equal(draftEval.riskTier, 'draft_only');

  const sendArgsA = { to: 'client@example.com', subject: 'Proposal', attachments: ['sow.pdf'] };
  const sendArgsB = { attachments: ['sow.pdf'], subject: 'Proposal', to: 'client@example.com' };
  const sendEval = evaluateToolAction({
    toolName: 'send_email',
    args: sendArgsA,
    targetSystem: 'gmail',
    nowMs: fixedNow,
    ttlMs: 60_000,
  });
  assert.equal(sendEval.decision, 'pause_for_human_approval');
  assert.equal(sendEval.riskTier, 'external_write');
  assert.ok(sendEval.approvalCard);

  const okVerify = verifyApprovalReceipt({
    approvalCard: sendEval.approvalCard,
    toolName: 'send_email',
    proposedArgs: sendArgsB,
    approved: true,
    nowMs: fixedNow + 30_000,
  });
  assert.equal(okVerify.allowed, true);

  const tamperedVerify = verifyApprovalReceipt({
    approvalCard: sendEval.approvalCard,
    toolName: 'send_email',
    proposedArgs: { ...sendArgsA, to: 'attacker@example.com' },
    approved: true,
    nowMs: fixedNow + 30_000,
  });
  assert.equal(tamperedVerify.allowed, false);
  assert.equal(tamperedVerify.reason, 'payload_digest_mismatch');

  const expiredVerify = verifyApprovalReceipt({
    approvalCard: sendEval.approvalCard,
    toolName: 'send_email',
    proposedArgs: sendArgsA,
    approved: true,
    nowMs: fixedNow + 61_000,
  });
  assert.equal(expiredVerify.allowed, false);
  assert.equal(expiredVerify.reason, 'approval_card_expired');

  const chargeEval = evaluateToolAction({
    toolName: 'submit_vendor_order',
    args: { vendor: 'acme', amount_cents: 45000 },
    targetSystem: 'erp',
    nowMs: fixedNow,
  });
  assert.equal(chargeEval.riskTier, 'financial_or_destructive');
  assert.equal(chargeEval.requiresApproval, true);

  const unknownEval = evaluateToolAction({
    toolName: 'sync_mystery_connector',
    args: { recordId: '42' },
    targetSystem: 'crm',
    nowMs: fixedNow,
  });
  assert.equal(unknownEval.decision, 'pause_for_human_approval');

  console.log('hitl_risk_gate self-test passed (14 assertions)');
}

const isDirectRun =
  Boolean(process.argv[1]) && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href;

if (isDirectRun) {
  const args = process.argv.slice(2);
  if (args.includes('--self-test')) {
    runSelfTest();
  } else if (args[0] && !args[0].startsWith('--')) {
    const parsedArgs = args[1] ? JSON.parse(args[1]) : {};
    const out = evaluateToolAction({ toolName: args[0], args: parsedArgs });
    console.log(JSON.stringify(out, null, 2));
  } else {
    console.log("Usage: node hitl_risk_gate.mjs <--self-test | tool_name '{\"key\":\"val\"}'>");
  }
}
