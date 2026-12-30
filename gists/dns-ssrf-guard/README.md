# dns-ssrf-guard

Zero-dependency Node 22+ pre-flight URL and IPv4/IPv6 classifier mitigating CWE-918 (Server-Side Request Forgery) before outbound webhook deliveries or remote MCP client connections.

## Protections enforced

- **HTTPS-only & zero embedded credentials:** Rejects non-`https:` schemes and URLs containing `user:password@` userinfo.
- **Full IPv4 reserved CIDR coverage:** Blocks `0.0.0.0/8`, `10.0.0.0/8`, `100.64.0.0/10` (CGNAT), `127.0.0.0/8`, `169.254.0.0/16` (link-local and cloud IMDS `169.254.169.254`), `172.16.0.0/12`, `192.0.0.0/24`, `192.168.0.0/16`, TEST-NET documentation blocks, multicast (`224.0.0.0/4`), and broadcast/reserved (`240.0.0.0/4`).
- **128-bit IPv6 BigInt CIDR & translation prefix decoding:** Blocks `::/128`, `::1/128`, `fc00::/7` (ULA), `fe80::/10` (link-local), `ff00::/8`, `2001:db8::/32`, zone-indexed literals (`%eth0`), and decodes embedded IPv4 targets inside `::ffff:0:0/96` (both dotted-quad and URL hex-normalized `::ffff:a9fe:a9fe`), `64:ff9b::/96` (NAT64), and `2002::/16` (6to4).
- **Multi-record DNS rebinding check:** Resolves all `A` and `AAAA` records (`all: true, verbatim: true`) and blocks the hostname if any returned address falls inside a private or reserved range.

## Usage

```bash
# Run built-in 25-assertion CIDR and URL test suite
node gists/dns-ssrf-guard/ssrf_guard.mjs --self-test

# Check a live outbound webhook URL
node gists/dns-ssrf-guard/ssrf_guard.mjs https://example.com/webhook
```

## Programmatic import

```javascript
import { assertSafeOutboundUrl, isPrivateOrReservedIp } from './ssrf_guard.mjs';

const { hostname, resolvedAddresses } = await assertSafeOutboundUrl(userProvidedWebhookUrl);
```
