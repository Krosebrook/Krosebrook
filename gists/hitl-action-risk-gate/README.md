# hitl-action-risk-gate

Zero-dependency Node 22+ deterministic pre-execution risk classifier and HMAC-signed, single-use SHA-256 approval-receipt verifier for AI agent and MCP tool invocations.

## How it works

1. Classifies tool calls before execution into `read_only` (`allow`), `draft_only` (`stage_draft`), `external_write` (`pause_for_human_approval`), or `financial_or_destructive` (`pause_for_human_approval`), checking destructive verbs, positive monetary fields (`amount`, `amount_cents`, `total`), and external write verbs ahead of read prefixes and failing closed on unknown verbs.
2. Emits an HMAC-signed single-use approval card (`receiptId`, `actionSummary`, `targetSystem`, `riskTier`, `reversibility`, `payloadDigest`, `expiresAt`, `signature`) whenever human sign-off is required.
3. Binds `toolName`, `targetSystem`, and canonicalized nested JSON arguments (key-order invariant) into a SHA-256 digest and rejects tampered payloads, swapped target systems, expired timestamps (`nowMs >= expiresAt`), non-boolean approval flags, forged signatures, and replayed receipts.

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

const gate = evaluateToolAction({
  toolName: 'send_email',
  args: { to: 'owner@example.com', subject: 'Weekly dispatch' },
  targetSystem: 'gmail',
});

if (gate.decision === 'pause_for_human_approval') {
  const receipt = verifyApprovalReceipt({
    approvalCard: gate.approvalCard,
    toolName: 'send_email',
    proposedArgs: { to: 'owner@example.com', subject: 'Weekly dispatch' },
    targetSystem: 'gmail',
    approved: true,
  });
}
```
