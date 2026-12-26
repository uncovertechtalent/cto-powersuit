---
title: What went wrong before the rule
summary: The cases behind the column case of the control map, each with its source, and what the column origin means.
labels: compliance, reasons
owner: <person or team that keeps this page current>
reviewed: <YYYY-MM-DD, the day the sources were opened again, or no>
review_by: <YYYY-MM-DD, 365 days after reviewed>
type: reference
---
A rule is easier to keep when people know what it prevents. The control map (`compliance/control-map.csv`) has two columns for that:

| Column | What it says |
|---|---|
| `case` | One real case that shows what the rule prevents. Empty when we have none |
| `origin` | What we know about the link between a case and a law. The cell starts with `proven`, `not named`, or `not checked` |

A case next to a rule does not mean that the case led to the rule. The first words of `origin` say how much is known:

| `origin` | What it means |
|---|---|
| `proven` | A case led to a law with the same aim as this rule. An official text about that law names the case. The cell names the law |
| `not named` | The text of this law or framework names none of the cases on this page. Nobody searched for other laws with the same aim, so a link is still possible |
| `not checked` | Nobody has searched the text. This covers every licensed standard, because this suite does not process their texts |

The authors of the CTO powersuit searched the full texts of NIS2, the GDPR, DORA, Delegated Regulation (EU) 2025/1190, the EU AI Act, and NIST CSF 2.0 on 2026-12-17. They searched for the name of every case on this page, and for WannaCry, Petya and NotPetya, SolarWinds, Kaseya, Log4j, Wirecard, Snowden, Cambridge Analytica, Heartbleed, Mirai, and Pegasus. None is named.

No lawyer has read the cases or the column `origin`.

## Cases

| Number | Case | Source |
|---|---|---|
| NIST CSF ID.IM-01 | Enron, 2001 | [US House hearing, 24 January 2002](https://www.govinfo.gov/content/pkg/CHRG-107hhrg77569/html/CHRG-107hhrg77569.htm) on the jobs and the bankruptcy; [US Senate report 107-205](https://www.congress.gov/107/crpt/srpt205/CRPT-107srpt205.htm) on the law. Its section 404 asks for a yearly check of the controls over financial reporting |
| NIST CSF PR.AA-03 | KNP, 2023 | [BBC, 2023](https://www.bbc.co.uk/news/uk-england-northamptonshire-66927965), with the administrators, who also name a difficult market; [BBC, 2025](https://www.bbc.com/news/articles/cx2gx28815wo), on the password |
| NIST CSF PR.AA-05 | Colonial Pipeline, 2021 | [CBS News](https://www.cbsnews.com/news/colonial-pipeline-ceo-ransomware-hackers-senate-hearing/); [Congressional Research Service, IN12006](https://www.congress.gov/crs_external_products/IN/PDF/IN12006/IN12006.2.pdf), September 2022, on the directives. The first, of May 2021, was about reporting. The second, as reissued in July 2022, demands controls against unauthorized access |
| NIST CSF PR.AA-01 | NCS, 2023 | [CNA](https://www.channelnewsasia.com/singapore/former-employee-hack-ncs-delete-virtual-servers-quality-testing-4402141), from the court case |
| NIST CSF ID.RA-07 | Knight Capital, 2012 | [The New York Times](https://archive.nytimes.com/dealbook.nytimes.com/2013/10/16/knight-capital-to-pay-12-million-fine-on-trading-violations/) on the loss; [SEC order 34-70694](https://www.sec.gov/files/litigation/admin/2013/34-70694.pdf) on the missed server |
| NIST CSF PR.PS-02 | Equifax, 2017 | [US House report, December 2018](https://oversight.house.gov/wp-content/uploads/2018/12/Equifax-Report.pdf) |
| NIST CSF PR.DS-11 | GitLab, 2017 | [GitLab's own report](https://about.gitlab.com/blog/postmortem-of-database-outage-of-january-31/) |
| NIST CSF PR.DS-11 | CloudNordic, 2023 | [Borncity](https://borncity.com/blog/2023/08/23/cloudnordic-ransomware-und-pltzlich-war-die-dnische-cloud-ausgeknipst/), with the company's notice in German translation; [VSec](https://vsec.dk/incidents/2023-08-18-ransomware-cloudnordic/) on the backups |
| NIST CSF ID.IM-04 | ZEGO, 2026 | [FAZ](https://www.faz.net/aktuell/wirtschaft/unternehmen/zego-textilveredelungszentrum-insolvenz-nach-cyberangriff-201010629.html), German |
| NIST CSF ID.IM-04 | Jaguar Land Rover, 2025 | [The Independent](https://www.independent.co.uk/news/business/jaguar-land-rover-cyber-attack-cost-b2849883.html) |
| NIST CSF GV.SC-07 | Marks & Spencer, 2025 | BBC on [the way in](https://www.bbc.co.uk/news/articles/c0el31nqnpvo) and on [the cost](https://www.bbc.co.uk/news/articles/c93llkg4n51o) |
| NIST CSF PR.AT-01 | Arup, 2024 | [CNN](https://www.cnn.com/2024/05/16/tech/arup-deepfake-scam-loss-hong-kong-intl-hnk) |
| GDPR Art 33 | Booking.com, 2019 | [The Record](https://therecord.media/booking-com-fined-e475000-for-reporting-data-breach-too-late); [NRC](https://www.nrc.nl/nieuws/2021/03/31/autoriteit-persoonsgegevens-legt-bookingcom-boete-van-475000-euro-op-a4037946), Dutch |
| GDPR Art 32 | Vastaamo, 2018 to 2021 | [Yle](https://yle.fi/a/3-12136936) |
| EU AI Act Art 26 | Air Canada, 2024 | [Extract of the decision, 2024 BCCRT 149](https://www.ippractice.ca/decision/?cite=2024+BCCRT+149) |

## Your own case

The strongest case is your own. Write it into `case` in your own copy of the control map: what happened, when, and what it cost. Keep it there. Do not put it into a public repository, whose history keeps it, or into a copy for a customer, an auditor, or a supplier. Name no person in it.

## Changes

| Date | Change | By |
|---|---|---|
| <YYYY-MM-DD> | <case added, source replaced> | <name> |
