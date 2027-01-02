# hitl-action-risk-gate

Zero-dependency Node 22+ deterministic pre-execution risk classifier and HMAC-signed, single-use (in-process) SHA-256 approval-receipt verifier for AI agent and MCP tool invocations.

## How it works

1. Classifies tool calls before execution into `read_only` (`allow`), `draft_only` (`stage_draft`), `external_write` (`pause_for_human_approval`), or `financial_or_destructive` (`pause_for_human_approval`), checking destructive verbs, positive monetary fields (`amount`, `amount_cents`, `total`), and external write verbs ahead of read prefixes and failing closed on unknown verbs.
2. Emits an HMAC-signed approval card (`receiptId`, `actionSummary`, `targetSystem`, `riskTier`, `reversibility`, `payloadDigest`, `expiresAt`, `signature`) covering every visible card field whenever human sign-off is required.
3. Binds `toolName`, `targetSystem`, and canonicalized nested JSON arguments (key-order invariant, sparse-array and DAG-safe) into a SHA-256 digest and rejects tampered payloads, swapped target systems, expired timestamps (`nowMs >= expiresAt`), non-boolean approval flags, forged signatures, and replayed receipts.
4. Enforces single-use replay protection within a single Node process via a TTL-pruned in-memory `Map` (or `WeakMap`-backed `Set` expiry ledger) and validates any explicit or environment `signingSecret` to be at least 16 bytes. For multi-worker or restart-resilient deployments, configure a shared `HITL_SIGNING_SECRET` (`>= 16` bytes) **and** claim `approvalCard.receiptId` atomically in your outer database layer (for example, PostgreSQL `INSERT INTO consumed_receipts (receipt_id, expires_at) VALUES ($1, $2) ON CONFLICT DO NOTHING` or Redis `SET receipt:<id> 1 NX PX <ttl>`) before executing the tool.

## Usage

```bash
# Run built-in verification suite
node gists/hitl-action-risk-gate/hitl_risk_gate.mjs --self-test

# Evaluate a sample tool call from the CLI
node gists/hitl-action-risk-gate/hitl_risk_gate.mjs send_invoice '{"customer":"Northstar","amount_cents":79700}'
```

## Programmatic import

For single-process usage, omit `signingSecret` to use the module's ephemeral 32-byte CSPRNG default (or set `HITL_SIGNING_SECRET` in the environment). When passing an explicit secret across module instances, require a configured secret of at least 16 bytes rather than a hardcoded fallback:

```javascript
import { evaluateToolAction, verifyApprovalReceipt } from './hitl_risk_gate.mjs';

const configuredSecret = process.env.HITL_SIGNING_SECRET;
if (!configuredSecret || Buffer.byteLength(configuredSecret.trim(), 'utf8') < 16) {
  throw new Error('HITL_SIGNING_SECRET must be set to at least 16 UTF-8 bytes');
}
const signingSecret = Buffer.from(configuredSecret.trim(), 'utf8');

const gate = evaluateToolAction({
  toolName: 'send_email',
  args: { to: 'owner@example.com', subject: 'Weekly dispatch' },
  targetSystem: 'gmail',
  signingSecret,
});

if (gate.decision === 'pause_for_human_approval') {
  const receipt = verifyApprovalReceipt({
    approvalCard: gate.approvalCard,
    toolName: 'send_email',
    proposedArgs: { to: 'owner@example.com', subject: 'Weekly dispatch' },
    targetSystem: 'gmail',
    approved: true,
    signingSecret,
  });
}
```
