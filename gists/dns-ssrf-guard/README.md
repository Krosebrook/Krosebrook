# dns-ssrf-guard

Zero-dependency Node 22+ pre-flight URL and IPv4/128-bit IPv6 classifier mitigating CWE-918 (Server-Side Request Forgery) before outbound webhook deliveries or remote MCP client connections.

## Protections enforced

- Rejects non-`https:` schemes and URLs containing `user:password@` embedded credentials.
- Blocks IPv4 private and selected special-use CIDRs covering `0.0.0.0/8`, `10.0.0.0/8`, `100.64.0.0/10` (CGNAT), `127.0.0.0/8`, `169.254.0.0/16` (link-local and cloud IMDS `169.254.169.254`), `172.16.0.0/12`, `192.0.0.0/24`, `192.0.2.0/24`, `192.88.99.0/24`, `192.168.0.0/16`, `198.18.0.0/15`, `198.51.100.0/24`, `203.0.113.0/24`, multicast (`224.0.0.0/4`), and broadcast/reserved (`240.0.0.0/4`).
- Decodes 128-bit IPv6 BigInt CIDRs and translation prefixes covering `::/128`, `::1/128`, `fc00::/7` (ULA), `fe80::/10` (link-local), `ff00::/8`, `2001::/32` (Teredo), `2001:2::/48`, `2001:db8::/32`, zone-indexed literals (`%eth0`), IPv4-mapped `::ffff:0:0/96` (both dotted-quad and URL hex-normalized `::ffff:a9fe:a9fe`), NAT64 (`64:ff9b::/96` and `64:ff9b:1::/48`), and 6to4 (`2002::/16`).
- Resolves all `A` and `AAAA` DNS records (`all: true, verbatim: true`) and blocks the hostname if any returned address falls inside a blocked range.

## Usage

```bash
# Run built-in CIDR and URL test suite
node gists/dns-ssrf-guard/ssrf_guard.mjs --self-test

# Check a live outbound webhook URL
node gists/dns-ssrf-guard/ssrf_guard.mjs https://example.com/webhook
```

## Programmatic import

```javascript
import { assertSafeOutboundUrl, isPrivateOrReservedIp } from './ssrf_guard.mjs';

const { hostname, resolvedAddresses } = await assertSafeOutboundUrl(userProvidedWebhookUrl);
```
