# Roadmap

This page lists the functions we still intend to add to the CTO powersuit, grouped by the release we plan them for. Everything on it will be open source, like the rest of the suite.

The order is a plan, not a promise. There are no dates: a release ships when its work is done and its checks pass. The modules you can install today are in the [README](README.md#modules), and what has shipped is in the [changelog](CHANGELOG.md).

## 0.10: data sovereignty, first version

For a company that wants to know how much control of its data it holds, and what to take over next as it grows. A new module with three parts.

| Part | What it adds |
|---|---|
| Assess | For each tool: the company behind it, where that company stores the data, which law can reach it, and whether the team can still do its work if it moves. The team then decides to keep the tool, change its settings, or move. |
| Build | Reference setups for self-hosted files and mail, code hosting, local AI models, and network access, sorted by the five tiers below. |
| Leave | A tested way out of a provider, with proof of deletion. Leaving a code host is the first case: a mirror the team owns, a standby host, and a regular drill. |

A reference setup ships only with one run record that shows four checks: the data came back from its backup; while real work ran, no data reached a third party the team did not choose; a named piece of real work was done on the data; and that work was timed or costed against the hosted service it replaces. Control alone does not count.

Each tier is a stage of a company. Its name is the one thing the company starts to hold itself at that stage. What it took over at the stages before stays. Each tier has two levels: the least a company of that size should hold, and full control. On the least level, everything else may be rented, from any provider. A company that wants more control takes full control at any size. The examples below are for a company in the EU.

| Tier | Company | It holds itself | The least | Full control |
|---|---|---|---|---|
| Copy | One to a few people | A copy of everything, at a place of its own | Any tools. Every night a copy of mail and files goes to its own disk, and one restore has been tried. | Everything on its own server, with an encrypted copy at a second place |
| Exit | About 10 | The way out of every tool | Domain, DNS, and admin accounts in the company's name. Once a year the team leaves one tool as a drill, from its export. Mail may stay with Google or Microsoft. | Mail, files, and code at providers that meet the rule below, or on its own server |
| Core | About 50 | The data it lives on: customers and people | Customer data and personal data sit with a provider under EU law. Office tools stay rented. | Customer data on its own or rented servers that it runs, where no outside party can read it |
| Keys | About 200 | Encryption keys, sign-in, and logs | Its own sign-in for all tools, logs an administrator cannot delete, and its own keys for the most sensitive data | Its own key hardware, and everything important runs without a provider that a law the company did not choose can reach |
| Proof | 1,000 and more, up to the size of a global consulting firm | Evidence an outsider can check | Tested recovery, a second provider, and an audit from outside | A sovereign cloud or its own data centres, where an outsider repeats the tests |

In one sentence: first hold a copy, then a way out, then the core, then the keys, then the proof.

"Sovereign" is said only for full control. Full control counts only when the Assess table records, each with a source and a date, under which law the operator and the storage sit, that this is law the company chose, and that no other law was found that could compel whoever runs them to hand the data over. A provider that such a law can reach does not count there, whatever the team decides about it. The least level may use such a provider, and the Assess table still records which law can reach it. The reference setups for full control run from one server under the desk to sovereign cloud native, run as code. The table records facts and gives no legal advice; a lawyer reads the question of which law can reach the data. The first records come from our own company's stack, built and used live, and stay private; the release publishes the method and a worked record for a sample company. There is one run record per reference setup, tier, and level, and a setup counts as shipped there only when that record holds all four checks. On the least level the record shows the practice in that column, such as the restore or the yearly leave drill, with the same four checks. One company's own stack cannot show real work at the size of Proof, so Proof is expected to stay research in 0.10: its record says what was load-tested, on what, and what remains a design. A tier or level not proven yet is listed as research, with its open checks.

## 0.11: decisions that pay off

- **The suite tests its own agents.** The method of `red-team` aimed at the suite's own skills: for example, whether the cost agent changes a figure because a senior person disagrees, or whether the direction review drops a blocked item under pressure. The scenarios run in CI against a stand-in model and by hand on a real model before a release.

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
| Remaining gaps in the pentest controls | `security` | A Ctrl-C during the PentAGI create call, before the server returns a flow id, leaves a flow the record cannot name; the gate should warn when a recorded stop never reached the server; and a record's notes should carry only text the adapter wrote. | |
| ARTEX name targets | `security` | The ARTEX backend accepts targets given as names (root domains and subdomains), not only addresses and networks. The server's own target-gate approval of each target a worker asks for shipped in security 0.18.7. | |
| ARTEX target-gate follow-ups | `security` | Three follow-ups from the 0.18.7 target-gate reviews, all low-risk: answer the approval requests on a shorter interval than the status poll (a separate `--answer-seconds`, so an unattended run does not wait up to `--poll-seconds` per target; the record already warns when a run outruns its approvals); when the task read returns the task's allow rules, compare them to the ones the adapter sent by content rather than by count (today the egress read-back's exact-allowlist comparison backstops this); and retry a decide call that failed without applying (anything but a 409) rather than skip it, so a request the server did not act on does not block the worker until its timeout (the egress allowlist still holds the worker meanwhile). | |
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
