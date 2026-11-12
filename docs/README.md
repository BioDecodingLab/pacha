<!-- markdownlint-disable MD013 -- table rows hold one fact per cell and cannot wrap at 80 characters -->

# PACHA documentation

## Overview

This page indexes `docs/`, the single source of truth for PACHA's design and history. A table names each of the 15 entries with its purpose and how current it is: the phase and the date of the originals that the entry condenses. Three decisions shape the folder. [D-1067](decisions.md#repository-release-and-documents) moves the important deliverables of the phases into the repository as concise Markdown. [D-1070](decisions.md#repository-release-and-documents) (point C27) requires this index, which names each document with its purpose and how current it is. [D-1108](decisions.md#repository-release-and-documents) has agents condense the deliverables before the first line of code, and an agent that did not write a page audits it against its original.

## Background

The following table defines each term that this page relies on, with one example from PACHA:

| Term | Definition | Example |
| --- | --- | --- |
| phase | One stage of the project: 1, Discovery and Inception; 1.1, the business model; 2, requirements; 3, domain modelling; 4, architecture and tactical design; 5, implementation; 6, deployment ([D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | Phase 3 made the conceptual model of 118 concepts. |
| original | A Word document or drawing of Phases 1 to 4 or of the registers. It stays unchanged in the project's records, and a page of `docs/` condenses it (C30 of [D-1070](decisions.md#repository-release-and-documents)). | The Phase 4 architecture document is the original of `architecture.md`. |
| fingerprint | The SHA-256 digest of a file, which changes whenever one byte of the file changes. | `INDEX.md` gives the fingerprint of each original, so a changed original shows. |
| condense | Rewrite an original in less space, keeping every fact, number and rule. | The page of UC-14 keeps the steps and one line per variant, and leaves the scenarios to the Gherkin tests. |
| Gherkin | The language of the acceptance tests: plain-text scenarios written from the use cases ([D-1047](decisions.md#rules-of-the-code), [D-1051](decisions.md#technology-of-the-modules)). | Each scenario carries its use case and flow as tags, such as UC-01 and E8. |
| ubiquitous language | The one set of words that the people and the software of a bounded context share, with one term per concept and one meaning per term. | The dictionary says "control photo" and retires "time-check photo" ([D-1086](decisions.md#design-points-fixed-before-the-code)). |
| module (bounded context) | A part of the domain inside which one model and its words stay consistent. PACHA builds each of its seven, BC1 to BC7, as one package of the Python core ([D-1039](decisions.md#technology-of-the-modules)). | Annotation is module BC1. |
| C4 model | A way of drawing a software architecture at zoom levels, from the system in its context to its containers and their components. | One C4 diagram shows PACHA's three processes. |
| architecture decision record (ADR) | A short record of one decision of the architecture, with its context, the decision and its consequences. | ADR-0013 records the Electron window and the Python core. |
| continuous integration (CI) | The checks on GitHub that a pull request must pass before it is merged ([D-1103](decisions.md#repository-release-and-documents)). | CI runs the secret scanner again after the local hooks. |
| Vale and markdownlint | Vale is the prose checker of `docs/`, with rules taken from the banned list of the writing directive; markdownlint checks the Markdown ([D-1105](decisions.md#rules-of-the-code)). | Vale flags a hype adjective such as "powerful". |

## Each entry states its purpose and its sources

The following table lists each file and folder of `docs/`. The originals of Phases 1 to 4 are in the project's records, and `INDEX.md` there names each one with its fingerprint:

| Document | Purpose | How current it is |
| --- | --- | --- |
| [vision.md](vision.md) | States the problem, the roles, the scope of version 1.0, the subdomains and the measures of success. | Phases 1 and 1.1, Word originals of 11 November 2026. The subdomains follow the Phase 3 reclassification. |
| [glossary.md](glossary.md) | Defines each term of the ubiquitous language, grouped by module, with the Spanish screen word beside the English term. | The registers' dictionary, version 237 of 11 November 2026, with the decisions of that day. |
| [quality-attributes.md](quality-attributes.md) | Holds the quality attributes with their response measures, the constraints, the influential functional requirements and the assumptions. | Phase 2, the requirements workbook approved on 14 September 2026 ([D-193](decisions.md#product-and-documents)) and filed on 11 November 2026, with the decisions to [D-1110](decisions.md#repository-release-and-documents). |
| [use-cases/](use-cases/) | Gives one page per use case: actor, goal, numbered steps and one line per variant, exception and rule. It holds 47 pages, UC-01 to UC-50, and UC-51 and UC-52 have no page yet. The numbers UC-03 and UC-04 were retired ([D-481](decisions.md#phase-2-requirements-september-to-november-2026), [D-243](decisions.md#consensus-and-review)), and UC-17 merged into UC-16 ([D-244](decisions.md#phase-2-requirements-september-to-november-2026)). | Phase 2, the expanded use cases (version 237) of 11 November 2026. |
| [domain-model/](domain-model/) | Maps the seven modules, then gives one page per module with its concepts, its rules and one entry per pair of related concepts. | Phase 3, the definitive conceptual model, version 4 of 10 November 2026, filed on 11 November 2026 (118 concepts, 244 associations). |
| [architecture.md](architecture.md) | Shows the modules, the three processes, the record as the event between modules, the C4 diagrams and the 21 boundaries between parts. | Phase 4, the architecture document of 11 November 2026, with the Phase 3 context map of the same day. The architecture decisions [D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) to [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) date from 10 November 2026. |
| [design/](design/) | Gives one page per module with its design classes, its services and stores, the path of one command and one query, and its operations by use case. | Phase 5, the design contracts, class diagrams and internal sequence diagrams of 12 November 2026. They sit outside the frozen deliverables. |
| [decisions.md](decisions.md) | Records the decision history by phase, one line per decision that still governs the software, with what it decided and why. | Phases 1 to 5: the logs and analyses filed on 11 November 2026 for Phases 1 to 4, and the decisions of Phase 5 to [D-1120](decisions.md#design-points-fixed-before-the-code). |
| [adr/](adr/) | Holds 43 architecture decision records, one decision each. ADR-0007 is superseded and stays as history. | Phases 3 to 5, written from the decision log: [D-1037](decisions.md#the-model-and-how-it-is-reviewed) to [D-1106](decisions.md#rules-of-the-code), of 10 and 11 November 2026. |
| [risks.md](risks.md) | Holds the 19 risks with likelihood, impact, score, response and owner, and marks the ten that decide what is designed first. | Phase 3, the risk assessment, version 4 of 11 November 2026, with the decisions to [D-1110](decisions.md#repository-release-and-documents) for four rows. |
| [testing.md](testing.md) | States the layers of the safety net, the tool of each layer, the shape of each module's suite, the release gates and the rule for real data. | Phase 5 decisions of 10 and 11 November 2026 ([D-1047](decisions.md#rules-of-the-code), [D-1051](decisions.md#technology-of-the-modules), [D-1105](decisions.md#rules-of-the-code), [D-1107](decisions.md#repository-release-and-documents)). No original exists. |
| [security/](security/) | Holds the threat model of the local API and the record files: one threat of each STRIDE kind per surface, with its abuser scenario, the decision that answers it and its test. | Phase 5, written on 12 November 2026 from the decisions and the quality attributes, as the test strategy asks ([D-1119](decisions.md#rules-of-the-code)). No original exists. |
| [repository-layout.md](repository-layout.md) | Shows where each part of the repository lives, how the packages of the core may import each other, how the core calls the Rust loops, and which checks `scripts/check.sh`, `scripts/nightly.sh` and the two GitHub workflows run. | Phase 5, the scaffolds of the Python core and of the Rust crate of 12 November 2026 ([D-1039](decisions.md#technology-of-the-modules), [D-1046](decisions.md#technology-of-the-modules), [D-1119](decisions.md#rules-of-the-code)). No original exists. |
| [contributing.md](contributing.md) | Tells a contributor how a change enters PACHA: branch, pull request, tools, writing directive and points C1 to C26. | Phase 5 decisions of 10 and 11 November 2026 ([D-1063](decisions.md#rules-of-the-code), [D-1066](decisions.md#rules-of-the-code), [D-1084](decisions.md#repository-release-and-documents), [D-1105](decisions.md#rules-of-the-code)). No original exists. |
| [assets/](assets/) | Holds the logo files: `pacha-lockup.png` is the logo with its name, shown at the top of the repository README, and `pacha-mark.png` is the mark alone. | Not condensed from an original. `pacha-mark.png` dates from the first commit of 10 November 2026, and `pacha-lockup.png` from 11 November 2026. |

## Three rules keep the pages current

A pull request that changes behaviour updates its page in the same pull request, and the reviewer rejects one that does not (C31 of [D-1070](decisions.md#repository-release-and-documents)). CI checks the links, renders the diagrams and runs Vale and markdownlint on the prose. The originals stay frozen in the project's records, so `docs/` is the one place that changes (C30 of [D-1070](decisions.md#repository-release-and-documents)).
