# Device check household-router-upnp-20261209T223452Z-098d


| | |
|---|---|
| Scope | household |
| Subject | router |
| Check | upnp |
| State | complete |
| ZBT | 3.0.4 at 5ef41df28805, contract 1.6 |
| ZBT verdict | 2 port mappings |
| Isolation | local network only: the router, by ZBT's address check |
| Indicators | lock  |
| Ran | 2026-12-09T22:34:52.029279Z to 2026-12-09T22:34:52.082867Z |

## Findings

| Severity | Title | Evidence |
|---|---|---|
| medium | router port 32400/tcp forwarded by UPnP | port-mapping: to 192.0.2.50:32400 (Plex) |
| medium | router port 3074/udp forwarded by UPnP | port-mapping: to 192.0.2.60:3074 (Xbox) |

## Gaps

- exposure: upnp:mapping:tcp/32400
- exposure: upnp:mapping:udp/3074
