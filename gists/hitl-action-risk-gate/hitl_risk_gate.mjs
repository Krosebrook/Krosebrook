#!/usr/bin/env node
// Deterministic pre-execution Human-in-the-Loop (HITL) action risk classifier
// and HMAC-signed, single-use SHA-256 approval-receipt verifier for AI agent tool calls.
// Zero dependencies (Node 22+).

import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const READ_VERB_RE = /^(get|list|search|read|fetch|probe|verify|audit|describe|check|count)([_.-]|$)/i;
const DRAFT_VERB_RE = /(^|[_.-])(draft|stage|preview)([_.-]|$)/i;
const DESTRUCTIVE_OR_FIN_RE =
  /(^|[_.-])(charge|refund|transfer|pay|wire|bill|invoice_send|delete|drop|purge|revoke|destroy|terminate)([_.-]|$)/i;
const DISPATCH_VERB_RE = /(^|[_.-])(send|post|publish|deploy|merge|push|invite|grant)([_.-]|$)/i;
const EXTERNAL_WRITE_RE =
  /(^|[_.-])(send|post|publish|merge|push|deploy|create|update|patch|write|invite|grant)([_.-]|$)/i;

const MONETARY_KEYS = new Set([
  'amount',
  'amount_cents',
  'total',
  'total_cents',
  'price',
  'price_cents',
  'usd',
]);

function normalizeSigningSecret(secret) {
  if (secret === undefined || secret === null) {
    throw new Error('HITL_SIGNING_SECRET must be at least 16 bytes when configured');
  }
  const buf = Buffer.isBuffer(secret)
    ? secret
    : secret instanceof Uint8Array
      ? Buffer.from(secret)
      : Buffer.from(String(secret).trim(), 'utf8');
  if (buf.byteLength < 16) {
    throw new Error('HITL_SIGNING_SECRET must be at least 16 bytes when configured');
  }
  return buf;
}

function resolveDefaultSigningSecret(envSecret = process.env.HITL_SIGNING_SECRET) {
  if (envSecret === undefined) {
    return crypto.randomBytes(32);
  }
  return normalizeSigningSecret(envSecret);
}

const DEFAULT_SIGNING_SECRET = resolveDefaultSigningSecret();
// In-process single-use replay tracker (receiptId -> expiryMs).
const DEFAULT_CONSUMED_RECEIPTS = new Map();
// Companion expiry metadata for legacy Set callers so consumed receipts still expire.
const SET_RECEIPT_EXPIRIES = new WeakMap();

export function canonicalizeValue(value, activeStack = new WeakSet()) {
  if (value === undefined) {
    return 'null';
  }
  if (typeof value === 'bigint' || typeof value === 'function' || typeof value === 'symbol') {
    throw new TypeError(`Unsupported non-JSON payload value type: ${typeof value}`);
  }
  if (value === null || typeof value !== 'object') {
    return JSON.stringify(value);
  }
  if (activeStack.has(value)) {
    throw new Error('Circular payload structures are not supported');
  }
  activeStack.add(value);
  try {
    if (Array.isArray(value)) {
      return `[${Array.from(value, (item) => (item === undefined ? 'null' : canonicalizeValue(item, activeStack))).join(',')}]`;
    }
    const keys = Object.keys(value)
      .filter((k) => value[k] !== undefined)
      .sort();
    const entries = keys.map((k) => `${JSON.stringify(k)}:${canonicalizeValue(value[k], activeStack)}`);
    return `{${entries.join(',')}}`;
  } finally {
    activeStack.delete(value);
  }
}

export function computePayloadDigest(toolName, args = {}, targetSystem = 'unspecified') {
  const canonical = canonicalizeValue({
    tool: String(toolName),
    targetSystem: String(targetSystem),
    args: args ?? {},
  });
  const hex = crypto.createHash('sha256').update(canonical, 'utf8').digest('hex');
  return `sha256:${hex}`;
}

function signApprovalCard(fields, secret = DEFAULT_SIGNING_SECRET) {
  const validatedSecret = normalizeSigningSecret(secret);
  const canonical = canonicalizeValue({
    receiptId: fields.receiptId,
    actionSummary: fields.actionSummary,
    targetSystem: fields.targetSystem,
    riskTier: fields.riskTier,
    reversibility: fields.reversibility,
    payloadDigest: fields.payloadDigest,
    expiresAt: fields.expiresAt,
  });
  return crypto.createHmac('sha256', validatedSecret).update(canonical, 'utf8').digest('hex');
}

function isPositiveMoneyValue(v) {
  if (typeof v === 'number') {
    return Number.isFinite(v) && v > 0;
  }
  if (typeof v === 'string' && v.trim() !== '') {
    const parsed = Number(v.trim());
    return Number.isFinite(parsed) && parsed > 0;
  }
  return false;
}

function hasPositiveMonetaryArg(obj, seen = new WeakSet()) {
  if (!obj || typeof obj !== 'object') return false;
  if (seen.has(obj)) return false;
  seen.add(obj);
  for (const [k, v] of Object.entries(obj)) {
    if (MONETARY_KEYS.has(k.toLowerCase()) && isPositiveMoneyValue(v)) {
      return true;
    }
    if (v && typeof v === 'object' && hasPositiveMonetaryArg(v, seen)) {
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
  if (DESTRUCTIVE_OR_FIN_RE.test(name) || hasPositiveMonetaryArg(args)) {
    return { riskTier: 'financial_or_destructive', requiresApproval: true, reversibility: 'irreversible' };
  }
  if (DRAFT_VERB_RE.test(name) && !DISPATCH_VERB_RE.test(name)) {
    return { riskTier: 'draft_only', requiresApproval: false, reversibility: 'discardable_draft' };
  }
  if (EXTERNAL_WRITE_RE.test(name)) {
    const irreversibleWrite = DISPATCH_VERB_RE.test(name);
    return {
      riskTier: 'external_write',
      requiresApproval: true,
      reversibility: irreversibleWrite ? 'irreversible_external_dispatch' : 'reversible_with_rollback',
    };
  }
  if (READ_VERB_RE.test(name)) {
    return { riskTier: 'read_only', requiresApproval: false, reversibility: 'none_read_only' };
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
  signingSecret = DEFAULT_SIGNING_SECRET,
}) {
  const validatedSecret = normalizeSigningSecret(signingSecret);
  const classification = classifyToolRisk(toolName, args);
  const payloadDigest = computePayloadDigest(toolName, args, targetSystem);

  if (!classification.requiresApproval) {
    return {
      decision: classification.riskTier === 'draft_only' ? 'stage_draft' : 'allow',
      ...classification,
      payloadDigest,
      approvalCard: null,
    };
  }

  const cardBase = {
    receiptId: crypto.randomUUID(),
    actionSummary: `Execute ${toolName} on ${targetSystem}`,
    targetSystem,
    riskTier: classification.riskTier,
    reversibility: classification.reversibility,
    payloadDigest,
    expiresAt: new Date(nowMs + ttlMs).toISOString(),
  };

  return {
    decision: 'pause_for_human_approval',
    ...classification,
    payloadDigest,
    approvalCard: {
      ...cardBase,
      signature: signApprovalCard(cardBase, validatedSecret),
    },
  };
}

function pruneAndConsumeInMemoryReceipt(store, receiptId, expiryMs, nowMs) {
  if (store instanceof Map) {
    for (const [id, exp] of store.entries()) {
      if (nowMs >= exp) {
        store.delete(id);
      }
    }
    if (store.has(receiptId)) {
      return false;
    }
    store.set(receiptId, expiryMs);
    return true;
  }
  if (store instanceof Set) {
    let expiries = SET_RECEIPT_EXPIRIES.get(store);
    if (!expiries) {
      expiries = new Map();
      SET_RECEIPT_EXPIRIES.set(store, expiries);
    }
    for (const [id, exp] of expiries.entries()) {
      if (nowMs >= exp) {
        expiries.delete(id);
        store.delete(id);
      }
    }
    if (store.has(receiptId)) {
      return false;
    }
    store.add(receiptId);
    expiries.set(receiptId, expiryMs);
    return true;
  }
  throw new TypeError('consumedReceipts must be an in-memory Map or Set');
}

export function verifyApprovalReceipt({
  approvalCard,
  toolName,
  proposedArgs = {},
  targetSystem = approvalCard?.targetSystem ?? 'unspecified',
  approved = false,
  nowMs = Date.now(),
  signingSecret = DEFAULT_SIGNING_SECRET,
  consumedReceipts = DEFAULT_CONSUMED_RECEIPTS,
}) {
  const validatedSecret = normalizeSigningSecret(signingSecret);
  if (!approvalCard || typeof approvalCard !== 'object' || approved !== true) {
    return { allowed: false, reason: 'human_approval_missing_or_denied' };
  }
  if (
    typeof approvalCard.receiptId !== 'string' ||
    !approvalCard.receiptId ||
    typeof approvalCard.signature !== 'string'
  ) {
    return { allowed: false, reason: 'invalid_approval_card_signature' };
  }
  const expectedSig = signApprovalCard(approvalCard, validatedSecret);
  const sigBuf = Buffer.from(approvalCard.signature, 'utf8');
  const expBuf = Buffer.from(expectedSig, 'utf8');
  if (sigBuf.length !== expBuf.length || !crypto.timingSafeEqual(sigBuf, expBuf)) {
    return { allowed: false, reason: 'invalid_approval_card_signature' };
  }
  const expiryMs = Date.parse(approvalCard.expiresAt);
  if (Number.isNaN(expiryMs) || nowMs >= expiryMs) {
    return { allowed: false, reason: 'approval_card_expired' };
  }
  if (approvalCard.targetSystem !== targetSystem) {
    return { allowed: false, reason: 'target_system_mismatch' };
  }
  const actualDigest = computePayloadDigest(toolName, proposedArgs, targetSystem);
  if (actualDigest !== approvalCard.payloadDigest) {
    return { allowed: false, reason: 'payload_digest_mismatch' };
  }
  if (!pruneAndConsumeInMemoryReceipt(consumedReceipts, approvalCard.receiptId, expiryMs, nowMs)) {
    return { allowed: false, reason: 'approval_receipt_already_used' };
  }
  return { allowed: true, reason: 'verified_human_approval', payloadDigest: actualDigest };
}

function runSelfTest() {
  const fixedNow = Date.parse('2026-12-30T18:00:00.000Z');
  const consumed = new Map([['expired-prior-receipt', fixedNow - 1]]);

  assert.throws(() => resolveDefaultSigningSecret('too-short'), /at least 16 bytes/);
  assert.throws(
    () =>
      evaluateToolAction({
        toolName: 'send_email',
        args: { to: 'a@example.com' },
        targetSystem: 'gmail',
        signingSecret: 'x',
      }),
    /at least 16 bytes/
  );
  assert.throws(
    () =>
      verifyApprovalReceipt({
        approvalCard: null,
        toolName: 'send_email',
        signingSecret: 'x',
      }),
    /at least 16 bytes/
  );

  // Sparse arrays canonicalize holes as null to match JSON transport
  // eslint-disable-next-line no-sparse-arrays
  const sparse = [1, , 3];
  assert.equal(canonicalizeValue(sparse), '[1,null,3]');
  assert.equal(
    computePayloadDigest('send_report', { rows: sparse }, 'gmail'),
    computePayloadDigest('send_report', { rows: [1, null, 3] }, 'gmail')
  );

  // Shared non-circular DAG subobjects succeed; true cycles reject
  const sharedMeta = { department: 'ops', region: 'us-central' };
  const dagDigest = computePayloadDigest('send_report', { primary: sharedMeta, secondary: sharedMeta }, 'gmail');
  assert.ok(dagDigest.startsWith('sha256:'));
  const cyc = { name: 'loop' };
  cyc.self = cyc;
  assert.throws(() => canonicalizeValue(cyc), /Circular payload/);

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

  for (const [tName, tArgs] of [
    ['send_draft', { draft_id: '123' }],
    ['publish_draft', {}],
    ['send_email', { to: 'ceo@example.com', draft: true }],
    ['wipe_records', { draft: true }],
    ['get_or_create_customer', { email: 'ops@example.com' }],
    ['check_and_send_email', { to: 'ops@example.com' }],
  ]) {
    const res = evaluateToolAction({ toolName: tName, args: tArgs, targetSystem: 'crm', nowMs: fixedNow });
    assert.equal(res.decision, 'pause_for_human_approval', `Expected pause on ${tName}`);
    assert.equal(res.requiresApproval, true);
  }

  const readWithMoney = evaluateToolAction({
    toolName: 'get_payment',
    args: { amount: '250.00' },
    targetSystem: 'erp',
    nowMs: fixedNow,
  });
  assert.equal(readWithMoney.riskTier, 'financial_or_destructive');
  assert.equal(readWithMoney.requiresApproval, true);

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
  assert.ok(sendEval.approvalCard);

  const stringFalseVerify = verifyApprovalReceipt({
    approvalCard: sendEval.approvalCard,
    toolName: 'send_email',
    proposedArgs: sendArgsA,
    targetSystem: 'gmail',
    approved: 'false',
    nowMs: fixedNow + 10_000,
    consumedReceipts: consumed,
  });
  assert.equal(stringFalseVerify.allowed, false);

  const wrongTargetVerify = verifyApprovalReceipt({
    approvalCard: sendEval.approvalCard,
    toolName: 'send_email',
    proposedArgs: sendArgsA,
    targetSystem: 'slack',
    approved: true,
    nowMs: fixedNow + 10_000,
    consumedReceipts: consumed,
  });
  assert.equal(wrongTargetVerify.allowed, false);

  const summaryTamperVerify = verifyApprovalReceipt({
    approvalCard: { ...sendEval.approvalCard, actionSummary: 'Harmless read' },
    toolName: 'send_email',
    proposedArgs: sendArgsA,
    targetSystem: 'gmail',
    approved: true,
    nowMs: fixedNow + 10_000,
    consumedReceipts: consumed,
  });
  assert.equal(summaryTamperVerify.allowed, false);
  assert.equal(summaryTamperVerify.reason, 'invalid_approval_card_signature');

  const boundaryVerify = verifyApprovalReceipt({
    approvalCard: sendEval.approvalCard,
    toolName: 'send_email',
    proposedArgs: sendArgsA,
    targetSystem: 'gmail',
    approved: true,
    nowMs: fixedNow + 60_000,
    consumedReceipts: consumed,
  });
  assert.equal(boundaryVerify.allowed, false);
  assert.equal(boundaryVerify.reason, 'approval_card_expired');

  const forgedVerify = verifyApprovalReceipt({
    approvalCard: { ...sendEval.approvalCard, signature: '0'.repeat(64) },
    toolName: 'send_email',
    proposedArgs: sendArgsA,
    targetSystem: 'gmail',
    approved: true,
    nowMs: fixedNow + 10_000,
    consumedReceipts: consumed,
  });
  assert.equal(forgedVerify.allowed, false);
  assert.equal(forgedVerify.reason, 'invalid_approval_card_signature');

  const okVerify = verifyApprovalReceipt({
    approvalCard: sendEval.approvalCard,
    toolName: 'send_email',
    proposedArgs: sendArgsB,
    targetSystem: 'gmail',
    approved: true,
    nowMs: fixedNow + 30_000,
    consumedReceipts: consumed,
  });
  assert.equal(okVerify.allowed, true);
  assert.equal(consumed.has('expired-prior-receipt'), false, 'Expired receipt entry must be pruned');
  assert.equal(consumed.has(sendEval.approvalCard.receiptId), true);

  const replayVerify = verifyApprovalReceipt({
    approvalCard: sendEval.approvalCard,
    toolName: 'send_email',
    proposedArgs: sendArgsB,
    targetSystem: 'gmail',
    approved: true,
    nowMs: fixedNow + 31_000,
    consumedReceipts: consumed,
  });
  assert.equal(replayVerify.allowed, false);
  assert.equal(replayVerify.reason, 'approval_receipt_already_used');

  // Legacy Set replay store prunes expired entries when later receipts are verified
  const legacySet = new Set();
  const setEval1 = evaluateToolAction({
    toolName: 'send_email',
    args: sendArgsA,
    targetSystem: 'gmail',
    nowMs: fixedNow,
    ttlMs: 10_000,
  });
  const setEval2 = evaluateToolAction({
    toolName: 'send_email',
    args: sendArgsA,
    targetSystem: 'gmail',
    nowMs: fixedNow + 20_000,
    ttlMs: 60_000,
  });
  assert.equal(
    verifyApprovalReceipt({
      approvalCard: setEval1.approvalCard,
      toolName: 'send_email',
      proposedArgs: sendArgsA,
      targetSystem: 'gmail',
      approved: true,
      nowMs: fixedNow + 5_000,
      consumedReceipts: legacySet,
    }).allowed,
    true
  );
  assert.equal(legacySet.has(setEval1.approvalCard.receiptId), true);
  assert.equal(
    verifyApprovalReceipt({
      approvalCard: setEval2.approvalCard,
      toolName: 'send_email',
      proposedArgs: sendArgsA,
      targetSystem: 'gmail',
      approved: true,
      nowMs: fixedNow + 25_000,
      consumedReceipts: legacySet,
    }).allowed,
    true
  );
  assert.equal(legacySet.has(setEval1.approvalCard.receiptId), false, 'Expired Set receipt must be pruned');
  assert.equal(legacySet.has(setEval2.approvalCard.receiptId), true);

  console.log('hitl_risk_gate self-test passed (44 assertions)');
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
    console.log('Usage: node hitl_risk_gate.mjs <--self-test | tool_name \'{"key":"val"}\'>');
  }
}
