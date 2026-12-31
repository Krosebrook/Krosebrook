# hitl-action-risk-gate

Zero-dependency Node 22+ deterministic pre-execution risk classifier and SHA-256 approval-receipt verifier for AI agent and MCP tool invocations.

## How it works

1. **Zero-token risk tiering:** Classifies tool calls before execution into `read_only` (`allow`), `draft_only` (`stage_draft`), `external_write` (`pause_for_human_approval`), or `financial_or_destructive` (`pause_for_human_approval`), failing closed on unknown tool verbs or positive monetary fields (`amount`, `amount_cents`, `total`).
2. **5-field approval card:** Emits `actionSummary`, `targetSystem`, `riskTier`, `reversibility`, `payloadDigest`, and `expiresAt` TTL whenever human sign-off is required.
3. **Tamper-evident SHA-256 payload binding:** Canonicalizes nested JSON arguments (key-order invariant) so an approved action is immediately rejected if any recipient, amount, or parameter changes between human approval and execution.

## Usage

```bash
# Run built-in 14-assertion verification suite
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
    approved: true,
  });
}
```
