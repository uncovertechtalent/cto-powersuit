# Security incident <incident id, YYYY-MM-DD-short-name>

This record is internal. It can hold host names, addresses, and the personal data categories touched, so keep it in a private repository. The public update, if users saw anything, goes to `incidents/incidents.json` without those details.

| Field | Value |
|---|---|
| Opened for | <out-of-scope event, production impact, active compromise found, personal data exposed, or a vulnerability found exploited in the wild> |
| Source | <the pentest run id and the path of its run record, or the alert or report that opened it> |
| Incident lead | <name> |
| Severity | <sev1, sev2, sev3 or sev4> |
| Log | <incidents/log/<id>.md, or where the timestamped log lives> |

## What happened

<What the run or the attacker touched, from when to when (UTC), which systems and data, and what stopped it. Facts with their record; no blame.>

## Reporting clocks

Decide each row as soon as the facts allow: the first deadline can be 24 hours after the team became aware. `Applies` is `yes` or `no`. `Reason` says why, in one line, with the facts that decide it (the entity type, whether the incident is significant or major, whether personal data was touched). `Aware` is the UTC time the team became aware of what starts that clock, as `YYYY-MM-DDTHH:MMZ`. `First report sent` is the UTC time the first report left, or empty while it has not. Leave `Aware` and `First report sent` empty on a `no` row.

| Clock | Applies | Reason | Aware | First report sent |
|---|---|---|---|---|
| NIS2 Art 23 | <yes or no> | <why> | <YYYY-MM-DDTHH:MMZ> | <YYYY-MM-DDTHH:MMZ, or empty> |
| DORA Art 19 | <yes or no> | <why> | <YYYY-MM-DDTHH:MMZ> | <YYYY-MM-DDTHH:MMZ, or empty> |
| CRA Art 14 | <yes or no> | <why> | <YYYY-MM-DDTHH:MMZ> | <YYYY-MM-DDTHH:MMZ, or empty> |
| GDPR Art 33 | <yes or no> | <why> | <YYYY-MM-DDTHH:MMZ> | <YYYY-MM-DDTHH:MMZ, or empty> |

Record every later report (the 72-hour notification, an intermediate report, the final report) as a line in the log, with its time and recipient.

## The clocks

Trigger, deadlines, and recipient as the primary texts set them. NIS2 is a directive: the national law that transposes Art 23 sets the duty and the authority, so check it for the entity's Member State. The gate check `reliability.security-clocks` checks the first deadline of each clock that applies.

| Clock | Trigger | Deadlines | Recipient |
|---|---|---|---|
| NIS2 Art 23 | An essential or important entity has a significant incident: one that caused or can cause severe operational disruption or financial loss to the entity, or considerable damage to others (Art 23(3)) | Early warning within 24 hours of becoming aware (Art 23(4)(a)). Incident notification within 72 hours of becoming aware; 24 hours for a trust service provider's trust services (Art 23(4)(b)). Intermediate report on request (Art 23(4)(c)). Final report no later than one month after the incident notification, or a progress report then if the incident is ongoing (Art 23(4)(d), (e)) | The CSIRT or, where the Member State says so, the competent authority. The recipients of the entity's services, without undue delay, where the incident is likely to affect the service (Art 23(1)) |
| DORA Art 19 | A financial entity classifies an ICT-related incident as major under the criteria of Art 18 | Initial notification within 4 hours of classifying it as major, and no later than 24 hours after becoming aware of the incident; intermediate report within 72 hours of the initial notification; final report no later than one month after the latest intermediate report (Art 19(4); time limits in Delegated Regulation (EU) 2025/301 Art 5, adopted under Art 20) | The competent authority under Art 46. Clients, without undue delay, when the incident affects their financial interests (Art 19(3)) |
| CRA Art 14 | A manufacturer becomes aware of an actively exploited vulnerability in its product with digital elements (Art 14(1)), or of a severe incident that affects the product's security (Art 14(3), (5)). Applies from 11 September 2026 (Art 71(2)) | Early warning within 24 hours of becoming aware (Art 14(2)(a), (4)(a)). Notification within 72 hours of becoming aware (Art 14(2)(b), (4)(b)). Final report no later than 14 days after a corrective or mitigating measure is available, for a vulnerability (Art 14(2)(c)); within one month of the incident notification, for an incident (Art 14(4)(c)) | The CSIRT designated as coordinator and ENISA, at the same time, through the single reporting platform of Art 16 (Art 14(1), (3), (7)). The impacted users of the product (Art 14(8)) |
| GDPR Art 33 | A personal data breach, unless it is unlikely to result in a risk to the rights and freedoms of natural persons (Art 33(1)) | Without undue delay and, where feasible, within 72 hours of becoming aware; a later notification gives the reasons for the delay (Art 33(1)). A processor tells the controller without undue delay (Art 33(2)) | The supervisory authority competent under Art 55. The data subjects, without undue delay, when the breach is likely to result in a high risk to them (Art 34(1)) |

For an event of agent-run testing, three facts usually decide the rows: whether the run touched a system outside its scope file or a production system, whether personal data was read or left the estate (for example to a model host), and whether the test found an active compromise or a vulnerability that is already exploited.
