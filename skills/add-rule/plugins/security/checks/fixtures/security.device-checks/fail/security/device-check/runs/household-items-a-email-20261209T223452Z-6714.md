# Device check household-items-a-email-20261209T223452Z-6714


| | |
|---|---|
| Scope | household |
| Subject | items-a |
| Check | email |
| State | complete |
| ZBT | 3.0.4 at 5ef41df28805, contract 1.6 |
| ZBT verdict | worth-a-look |
| Isolation | sandbox-exec, network denied |
| Indicators | built in to the pinned release |
| Ran | 2026-12-09T22:34:52.102315Z to 2026-12-09T22:34:52.325957Z |

## Findings

| Severity | Title | Evidence |
|---|---|---|
| low | the name shown does not match the address | worth-a-look: It is shown as "PayPal Security" but sent from alert@paypa1.example.invalid. Check it against an address you already have for them. |
| low | link to paypa1-login.example.invalid | worth-a-look: imitates PayPal but is not one of its real sites (paypal.com, paypal.me) |

## Gaps

None open from this run.

edited after the run
