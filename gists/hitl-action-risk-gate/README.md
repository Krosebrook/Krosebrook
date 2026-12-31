# hitl-action-risk-gate

Zero-dependency Node 22+ deterministic pre-execution risk classifier and HMAC-signed SHA-256 approval-receipt verifier for AI agent and MCP tool invocations.

## How it works

1. Classifies tool calls before execution into `read_only` (`allow`), `draft_only` (`stage_draft`), `external_write` (`pause_for_human_approval`), or `financial_or_destructive` (`pause_for_human_approval`), checking destructive verbs, positive monetary fields (`amount`, `amount_cents`, `total`), and external write verbs ahead of read prefixes and failing closed on unknown verbs.
2. Emits an HMAC-signed approval card (`receiptId`, `actionSummary`, `targetSystem`, `riskTier`, `reversibility`, `payloadDigest`, `expiresAt`, `signature`) whenever human sign-off is required.
3. Binds `toolName`, `targetSystem`, and canonicalized nested JSON arguments (key-order invariant, DAG-safe) into a SHA-256 digest and rejects tampered payloads, swapped target systems, expired timestamps (`nowMs >= expiresAt`), non-boolean approval flags, forged signatures, and replayed receipts.
4. Enforces single-use replay protection within the current process via a TTL-pruned `Map` by default; for multi-worker or restart-resilient deployments, supply a stable `HITL_SIGNING_SECRET` (or `signingSecret` option) and a shared durable `consumedReceipts` store.

## Usage

```bash
# Run built-in verification suite
node gists/hitl-action-risk-gate/hitl_risk_gate.mjs --self-test

# Evaluate a sample tool call from the CLI
node gists/hitl-action-risk-gate/hitl_risk_gate.mjs send_invoice '{"customer":"Northstar","amount_cents":79700}'
```

## Programmatic import

```javascript
import { evaluateToolAction, verifyApprovalReceipt } from './hitl_risk_gate.mjs';

const signingSecret = Buffer.from(process.env.HITL_SIGNING_SECRET || 'replace-with-32-byte-secret', 'utf8');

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
