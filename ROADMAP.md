# Roadmap

This page lists the functions we still intend to add to the CTO powersuit, grouped by the release we plan them for. Everything on it will be open source, like the rest of the suite.

The order is a plan, not a promise. There are no dates: a release ships when its work is done and its checks pass. The modules you can install today are in the [README](README.md#modules), and what has shipped is in the [changelog](CHANGELOG.md).

## 0.9: controls for testing your own systems

`/security:pentest` runs a test of your own systems inside controls: written permission, a fixed list of targets, a real stop, a record with evidence, and a purge of the data. The controls belong to the suite and not to the scanner behind them. Most of them shipped with 0.8.0. This release will close the gaps we know and explain the controls on one page.

| Function | Module | State | What it adds |
|---|---|---|---|
| Known gaps closed | `security` | done | The points our own reviews left open in stopping, recording, and checking a run, each with a test. |
| One page on the controls | `security` | done | What each control does, which record proves it, and what it does not do. |
| GitHub connector | `vault` | on `main` | `/vault:connect` copies the issues, pull requests, and documents of a GitHub repository into the vault as labelled notes, read-only and only within a scope that a person approved. |

This release also ships what else is on `main` and not yet released: the files in [`changelog.d/`](changelog.d/).

## 0.10: data sovereignty, first version

A new module with three parts.

| Part | What it adds |
|---|---|
| Assess | For each tool: the company behind it, where that company stores the data, and which law applies to it. The team then decides to keep the tool, change its settings, or move. |
| Build | Reference setups for self-hosted files and mail, code hosting, local AI models, and network access. Each one ships only after a restore from its backup has worked. |
| Leave | A tested way out of a provider, with proof of deletion. Leaving a code host is the first case: a mirror the team owns, a standby host, and a regular drill. |

## Before 1.0

From 1.0 on, a team can pin the suite and upgrade without breakage until 2.0. As many 0.x releases come first as that takes. 1.0 needs:

- **A stable interface:** a written list of what cannot change without a 2.0 (plugin and command names, gate check IDs, configuration keys, and record formats), enforced by a check in CI.
- **A tested upgrade:** a repository pinned to the previous release moves to 1.0 and back, and its gate stays green.
- **A user interface:** one place to see the suite at work in your own company, with its functions, tools, checks, and gaps.
- **Use by others:** a team we do not work with installs the suite from the README and runs the gate on its own repository. If that could be you, [open an issue](https://github.com/uncovertechtalent/cto-powersuit/issues/new).

## Planned, no release yet

| Function | Module | What it adds | Issue |
|---|---|---|---|
| Audit builder | `fit` | Helps a team build and run one audit per tool it uses, then ranks the findings across all of them. | |
| Connectors for other tools | `vault` | `/vault:connect` for other tools a team already uses, such as its tracker, wiki, and chat. The GitHub connector came with 0.9. | |
| ARTEX target approval and name targets | `security` | The ARTEX backend uses the server's own approval of each target a worker asks for, and accepts targets given as names (root domains and subdomains), not only addresses and networks. | |
| Validated ARTEX run | `security` | A complete `/security:pentest` run on the ARTEX backend that reproduces its baseline through `pentest.py validate`. The adapter is labelled experimental. The result will hold for the versions and settings we test, so each team still validates its own setup. | |
| Detection review, next steps | `security`, `red-team` | Extends `/security:purple`: harm caused by a test must open an incident, and AI pressure tests get a check of which guard caught what. | [#85](https://github.com/uncovertechtalent/cto-powersuit/issues/85) |
| Email authentication check | `security` | SPF, DKIM, and DMARC for each domain. | [#54](https://github.com/uncovertechtalent/cto-powersuit/issues/54) |
| Security headers check | `security` | HTTP security headers, and version numbers a server gives away. | [#55](https://github.com/uncovertechtalent/cto-powersuit/issues/55) |
| Fix-by dates beyond repositories | `security` | Vulnerability tracking for appliances, hosts, and legacy applications. | [#39](https://github.com/uncovertechtalent/cto-powersuit/issues/39) |
| Supplier access record | to be decided | Suppliers that run code or hold admin access inside the company. | [#40](https://github.com/uncovertechtalent/cto-powersuit/issues/40) |
| Privacy maps by country | `compliance` | A control map for the UAE data protection law, and a pattern for other countries. | [#56](https://github.com/uncovertechtalent/cto-powersuit/issues/56) |
| Certificate expiry | `observability` | An inventory and an alert before a certificate runs out. | [#37](https://github.com/uncovertechtalent/cto-powersuit/issues/37) |
| Staged rollouts | `sdlc` | Rollout stages, and a check that every target runs the new version. | [#38](https://github.com/uncovertechtalent/cto-powersuit/issues/38) |
| Margin per unit | `finops` | A price next to the cost per unit. | [#34](https://github.com/uncovertechtalent/cto-powersuit/issues/34) |
| Cash runway | `finops` | Weeks of cash next to the cost of an outage. Whether this belongs in the suite is still open. | [#41](https://github.com/uncovertechtalent/cto-powersuit/issues/41) |

## Not planned

- **Hosting.** The suite gives you skills, checks, and templates. You run the servers.
- **Certificates and legal advice.** The compliance maps show where evidence exists. They do not replace an auditor or a lawyer.
- **A paid edition.** Every module stays in this repository under its open licence.

## Suggest a function

[Open an issue](https://github.com/uncovertechtalent/cto-powersuit/issues/new) that says what you could not do and which module you expected to do it. You can also ask in [r/ctopowersuit](https://www.reddit.com/r/ctopowersuit/) on Reddit first; a suggestion we take up gets an issue. When a function ships, it moves from this page to the changelog.
