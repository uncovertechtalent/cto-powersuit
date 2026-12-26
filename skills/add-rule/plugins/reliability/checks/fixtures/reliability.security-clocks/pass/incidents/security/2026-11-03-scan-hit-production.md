# Security incident 2026-11-03-scan-hit-production

| Field | Value |
|---|---|
| Opened for | production impact |
| Source | pentest run 20261103T0900Z-web, security/pentest/runs/20261103T0900Z-web.json |
| Incident lead | On-call lead |
| Severity | sev2 |
| Log | incidents/log/2026-11-03-scan-hit-production.md |

## What happened

A scan of the staging range reached the production API through a stale DNS record from 09:14Z to 09:31Z. Error rate on the API rose to 4 percent. No personal data was read.

## Reporting clocks

| Clock | Applies | Reason | Aware | First report sent |
|---|---|---|---|---|
| NIS2 Art 23 | yes | Important entity; 17 minutes of degraded API for all customers counted as significant under the national threshold | 2026-11-03T09:35Z | 2026-11-03T15:10Z |
| DORA Art 19 | no | Not a financial entity | | |
| CRA Art 14 | no | No product with digital elements affected and no exploited vulnerability found | | |
| GDPR Art 33 | no | No personal data read, changed, or sent off the estate (checked against the run's captured traffic) | | |

```text
| GDPR Art 33 | <yes or no> | fenced example rows are ignored | | |
```
