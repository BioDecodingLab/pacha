<!-- markdownlint-disable MD013 -- the decision tables need one long line per row -->
# Decision history

## Overview

This page condenses the decision history of PACHA by phase: Phases 1, 1.1, 2, 3, 4 and 5. Each phase has a short paragraph, then one line for each decision that still governs the software, with what it decided and why. A superseded decision appears only where its successor needs it. Where an original and a later decision differ, the later decision governs and the line cites it ([D-1108](#repository-release-and-documents)).

Three decisions shape the page. [D-1069](#repository-release-and-documents) asks for the history in a formal, anonymised form with the reason for each decision. [D-1067](#repository-release-and-documents) asks for extremely concise pages. [D-1079](#phase-4-architecture-and-tactical-design-10-november-2026) names the phases, so the review of the architecture ([D-1056](#phase-4-architecture-and-tactical-design-10-november-2026) to [D-1061](#phase-4-architecture-and-tactical-design-10-november-2026)) belongs to Phase 4 although the Phase 3 log records it.

The following diagram shows the phases and the decision numbers each one holds:

```mermaid
flowchart LR
  P1["Phase 1<br/>Discovery and Inception<br/>one log per deliverable"] --> P11["Phase 1.1<br/>Business model<br/>D-001 to D-144"]
  P11 --> P2["Phase 2<br/>Requirements<br/>D-145 to D-1023"]
  P2 --> P3["Phase 3<br/>Domain modelling<br/>D-1024 to D-1055"]
  P3 --> P4["Phase 4<br/>Architecture<br/>D-1056 to D-1061"]
  P4 --> P5["Phase 5<br/>Implementation<br/>D-1062 to D-1120"]
```

## Background

The following table defines each term this page relies on, with an invented example. Domain terms come from the ubiquitous language and technical terms from the shared glossary of [D-1083](#repository-release-and-documents). Terms that neither defines take their definition from the decision or the book chapter cited in the row.

| Term | Definition | Example |
| --- | --- | --- |
| acceptance test (Gherkin, pytest-bdd) | A test written in Gherkin from the scenarios of the use cases ([D-1047](#rules-of-the-code)). pytest-bdd runs the Gherkin files inside pytest ([D-1051](#technology-of-the-modules)). | The scenarios of one use case become one Gherkin file. |
| active record | A pattern of business logic in which each object loads and saves its own row of the database, for data whose structure is complex and whose rules are simple (Learning Domain-Driven Design, Ch. 10). | Media keeps each card as an object that saves its own row ([D-1087](#design-points-fixed-before-the-code)). |
| annotator, coordinator and expert | Roles of a person. An annotator classifies sequences, a coordinator prepares batches and distributes assignments, and an expert is the biologist whose answer weighs more in the consensus rule. | A coordinator prepares a batch, and two annotators answer it. |
| architecturally significant requirement (ASR) | A requirement that shapes the architecture, because meeting it is not obvious (Design It!, Ch. 5). | Importing a season as one long background job with its own failures gives Media a context of its own. |
| architecture decision record (ADR) | A short record of one decision of the architecture, with its context, the decision and its consequences. | A comment in the code states its reason and cites the ADR that keeps the decision ([D-1063](#rules-of-the-code)). |
| arrival photo | The last file a camera recorded before a visit's control photo, which often shows the team arriving. When the visit carries no answer on the clock, import reads the clock's error on arrival from it ([D-1036](#the-model-and-how-it-is-reviewed)). | A photo taken 10 minutes from the visit's time, within the 30-minute default tolerance, shows the clock was right. |
| blank | A photo or video that a camera took with no animal in it, usually set off by wind or moving vegetation. | Moving grass triggers a camera, and the sequence holds only blanks. |
| blank sweep | An expert's pass over the blanks of the review queue that someone disputed, and over a random audit sample of the others, 10% by default. | A blank that one annotator answered as an animal goes to the sweep ([D-277](#consensus-and-review)). |
| bounded context | A part of the domain inside which one model and its words stay consistent (Learning Domain-Driven Design, Ch. 3). | Annotation is one of PACHA's seven bounded contexts ([D-1039](#technology-of-the-modules)). |
| C4 model | A way of drawing a software architecture at zoom levels, from the system in its context to its containers and their components. | Page 2 of the C4 drawing shows PACHA's three processes. |
| Camtrap DP | The published data standard for camera-trap data, which PACHA's export writes ([D-083](#phase-11-the-business-model-august-to-september-2026), [D-084](#phase-11-the-business-model-august-to-september-2026)). | A deployment's camera height keeps its Camtrap DP name. |
| checkpoint (of a module) | The arrival position of the last record a module handled: the later notary stamp of the record's file, with the record's identifier to break ties ([D-1091](#phase-4-architecture-and-tactical-design-10-november-2026)). The module keeps it in its own file and catches up from it at every start. | After a power cut, a module reads only the records that arrived after its checkpoint (C52 of [D-1079](#phase-4-architecture-and-tactical-design-10-november-2026)). |
| consensus rule | The rule that turns the current answers on one field of a sequence into its state: a reliability-weighted log-odds vote with sequential stopping ([D-272](#consensus-and-review)). The field becomes Final when its leading option leads far enough and at least three people agree, an expert counting as two. | Two experts and one annotator who agree outvote three annotators ([D-940](#consensus-and-review)). |
| control photo | A photo of the camera's screen, or of a phone showing the time, taken at installation, at each revision and at retrieval. At a revision the team takes it after correcting the clock, so it says nothing of the clock before the visit ([D-1036](#the-model-and-how-it-is-reviewed), [D-1086](#design-points-fixed-before-the-code)). | A control photo taken after the correction always agrees with the visit. |
| coverage floor, mutant and mutation score | A coverage floor is the smallest share of a module's branches that its tests must run. A mutant is a small deliberate change to the code, such as «<» made «<=», and the mutation score is the share of mutants that make a test fail. | A change that leaves Annotation under 90% of its branches fails ([D-1119](#rules-of-the-code)). |
| CQRS | Command-query responsibility segregation: one model for writing and separate models for reading, kept up to date from what was written. | Annotation writes records and answers queries from read models rebuilt from them ([D-1050](#technology-of-the-modules)). |
| CSD matrix | The project's one list of open questions, kept as certainties, suppositions and doubts (Object-Oriented Analysis and Design for Information Systems, §6.6.4; [D-148](#product-and-documents)). | A question stays in the matrix until a decision answers it. |
| decision log | The append-only record of what a phase decided: one log per phase, each decision numbered D-nnn in one sequence for the whole project ([D-148](#product-and-documents)). | The log of Phase 3 holds [D-1024](#phase-3-domain-modelling-november-2026) to [D-1120](#design-points-fixed-before-the-code). |
| design contract | The specification of one system operation by its preconditions and postconditions: a full contract for a command and a short one for a query (Object-Oriented Analysis and Design for Information Systems, Ch. 12). | The contract of an operation that records an answer states that an Answer record exists afterwards. |
| domain model, transaction script and ports and adapters | Patterns for business logic. A domain model keeps rules in aggregates apart from storage, a transaction script has one procedure for each operation (Learning Domain-Driven Design, Ch. 10), and ports and adapters put storage and outside systems behind interfaces. | Publication and analysis exports a package as one procedure, which is a transaction script ([D-1050](#technology-of-the-modules)). |
| DuckDB | A database built to run inside the program that calls it and to run each query on its own threads ([D-1055](#technology-of-the-modules)). | The analysis of a season runs inside the Python core. |
| Electron, PySide6 and Chromium | Electron runs the screens, written in TypeScript with React, as a desktop window around Chromium, its browser engine ([D-1049](#technology-of-the-modules)). PySide6 is Qt 6 for Python, which [D-1043](#phase-3-domain-modelling-november-2026) chose before [D-1049](#technology-of-the-modules) replaced it. | The window shows a sequence and calls the core through the local API. |
| end-to-end test | A test of one journey of a feature, one for each feature ([D-1047](#rules-of-the-code)). | The main journey of [D-1071](#repository-release-and-documents), from importing media to exporting the dataset, is one such test. |
| event bus | A component that hands each new event to the parts that subscribe to its type, so the part that writes the event does not know who listens. | When Media writes that a card was imported, the bus hands the record to Models and datasets ([D-1056](#phase-4-architecture-and-tactical-design-10-november-2026)). |
| event sourcing | A way of keeping data in which every change is stored as an event that never changes, and the current state is derived from the events. | Annotation stores every answer as a record and derives each field's state from the answers ([D-1050](#technology-of-the-modules)). |
| field of a sequence, and Final | A field is one question that a batch asks about a sequence, such as its species, and only a field becomes Final, when the consensus rule is met for it. The sequence is complete when every field is Final, answered not visible or closed by an expert as not decidable ([D-269](#consensus-and-review)). | A sequence is complete when its species field is Final and its count is answered not visible. |
| fingerprint | The SHA-256 of a record's line as written in the record file, so a program that checks a record hashes the bytes it reads ([D-1092](#design-points-fixed-before-the-code)). | A coordinator blanks one answer, and its fingerprint still checks the file ([D-953](#records-and-trust)). |
| HPC and job kit | An HPC is a cluster that runs large jobs from a queue. A job kit is the bundle that an ML practitioner copies to it: a script, the job sheet and a lock file of exact package versions (S3 of [D-1061](#phase-4-architecture-and-tactical-design-10-november-2026)). | A practitioner trains a model on a cluster with the kit instead of the window. |
| import-linter | The tool that checks the allowed directions between modules (C14 of [D-1066](#rules-of-the-code)) and refuses imports across them ([D-1039](#technology-of-the-modules)). | An import from one module into another module's code fails the check. |
| job sheet | A message that lists everything one model job needs, so the worker runs it without opening a database ([D-1058](#phase-4-architecture-and-tactical-design-10-november-2026)). | A training job sheet lists a dataset version's labels, the paths of its media and the settings. |
| modular monolith | One program, installed and run as a whole, whose code is split into modules by domain that talk only through public interfaces (Head First Software Architecture, Ch. 7). | PACHA's seven modules live in one Python core ([D-1049](#technology-of-the-modules)). |
| module (BC1 to BC7) | One bounded context built as one package of the core: Annotation (BC1), Synchronisation and membership (BC2), Models and datasets (BC3), Field register (BC4), Media (BC5), Publication and analysis (BC6) and Desktop shell (BC7). | The Field register keeps its own data file ([D-1057](#phase-4-architecture-and-tactical-design-10-november-2026)). |
| mypy, Ruff, pytest and Hypothesis | mypy checks declared types in strict mode ([D-1047](#rules-of-the-code)). Ruff lints and formats the Python code ([D-1051](#technology-of-the-modules), [D-1105](#rules-of-the-code)). pytest runs the unit tests, and Hypothesis generates their inputs ([D-1047](#rules-of-the-code)). | A value without a declared type fails mypy (C3 of [D-1063](#rules-of-the-code)). |
| notary stamp | A signed time certificate from an outside time-stamp authority; the later of a record file's two stamps fixes when the file arrived. | Two notaries stamp a record file, and no computer's clock decides its arrival ([D-371](#records-and-trust)). |
| ONNX Runtime and PyTorch | PyTorch trains and evaluates the models, and ONNX Runtime runs inference on laptops ([D-1045](#phase-3-domain-modelling-november-2026)). | A laptop that only annotates installs ONNX Runtime and no PyTorch. |
| operation contract test | A test that checks one operation against its design contract: each exception fires when its condition holds, and each postcondition holds after success. | The contract test of creating a person expects a refusal when the storage account already belongs to another person ([D-1119](#rules-of-the-code)). |
| pair format | A review table with one row per pair of related elements, giving the pair's small drawing, its elements, the decisions behind it, how each side reads it and a Review flag ([D-1026](#the-model-and-how-it-is-reviewed), [D-1080](#the-model-and-how-it-is-reviewed)). | The C4 document gives one row for each pair of parts that meet at a boundary. |
| random check | A sequence that PACHA draws at random, whole, among those with Final fields, 10% by default, for an expert to answer every Final field of it blind. | Every computer draws the same sequences ([D-1085](#design-points-fixed-before-the-code)). |
| rclone | The single connection of PACHA to the cloud store on Windows, macOS and Linux, bundled with PACHA ([D-263](#privacy-and-storage)). | One bundled connector reaches Google Drive and OneDrive. |
| read-only view | The part of a module's data that it offers the other modules to read, from its file opened read-only. | Publication and analysis reads deployments through a view and never writes them ([D-1038](#technology-of-the-modules)). |
| record and record file | A record is a signed entry that states one act and never changes; a change is a newer record that supersedes it ([D-265](#records-and-trust)). A record file is a JSON Lines file of records that a computer signs and two notaries stamp; it is uploaded once and never changed ([D-581](#records-and-trust)). | An answer becomes one record, and the next upload packs it into a record file. |
| reference code (D-, UC-, QA-, TC-, IFR-, C-, S-) | A label of a numbered item: D- a decision, UC- a use case, QA- a quality attribute, TC- a technical constraint and IFR- an influential functional requirement. «Cn of D-nnnn» and «Sn of [D-1061](#phase-4-architecture-and-tactical-design-10-november-2026)» name a numbered point of that decision, such as C14 of [D-1066](#rules-of-the-code) or C52 of [D-1079](#phase-4-architecture-and-tactical-design-10-november-2026). | S5 of [D-1061](#phase-4-architecture-and-tactical-design-10-november-2026) is the fifth point of that decision. |
| Rust loop | One of three loops that Rust implements: the record-file check, the consensus vote and the media digests. Python calls them through PyO3, and the Rust code never opens the database ([D-1046](#technology-of-the-modules)). | The consensus vote takes arrays and returns arrays ([D-1046](#technology-of-the-modules)). |
| ruling | A choice that neither the book nor an earlier decision makes, prepared with its options for the project lead to decide. | Ruling R5 asked whether Media stays a context of its own ([D-1040](#technology-of-the-modules)). |
| sensitive species | A species on the coordinators' sensitive list, by default one that the organisation's table lists as vulnerable or worse. Its stations show at about 11 km to everyone but coordinators ([D-949](#privacy-and-storage)). | A mountain species listed as endangered is sensitive. |
| sequence | The media of one deployment taken close together, grouped at import by the grouping interval; it is the unit that people annotate. | A new sequence starts after 30 seconds without a firing by default ([D-260](#phase-2-requirements-september-to-november-2026)). |
| shared kernel | A small model that two or more bounded contexts build against together, kept to what crosses their boundaries (Learning Domain-Driven Design, Ch. 4). | The kernel holds the record envelope, the verdict, the typed identifiers and the read-only views ([D-1038](#technology-of-the-modules)). |
| subdomain | A part of what the organisation does, typed as core (what it does differently), supporting (needed but simple) or generic (solved the same way everywhere) (Learning Domain-Driven Design, Ch. 1). | The annotation workflow with its consensus rule is a core subdomain. |
| supersede | A later decision supersedes an earlier one when it replaces it; both entries stay in the log. | [D-1049](#technology-of-the-modules) supersedes [D-1043](#phase-3-domain-modelling-november-2026) on the technology of the screens. |
| training pack | An optional download, checked by its signature, that gives a computer the software it needs to train models; the installer carries only what runs them (S5 of [D-1061](#phase-4-architecture-and-tactical-design-10-november-2026)). | A computer without the pack downloads it before it starts a training run ([D-1096](#design-points-fixed-before-the-code)). |
| ubiquitous language | The one set of words that the people and the software of a bounded context share, with one term per concept and one meaning per term (Learning Domain-Driven Design, Ch. 2). | The dictionary says «control photo» and retires «time-check photo» ([D-1086](#design-points-fixed-before-the-code)). |
| WCAG 2.2 level AA | The accessibility target of the screens: every screen works with the keyboard alone, text reaches a contrast of 4.5 to 1, and colour never carries a meaning alone ([D-1106](#rules-of-the-code)). | A colour that reaches only 2.8 to 1 on its background never colours text. |

## Phase 1: the proposal, March to June 2026

Phase 1 put the project on paper for the organisation. It started from the minutes of the meeting of 18 March 2026, which [D-033](#phase-11-the-business-model-august-to-september-2026) keeps as the highest-provenance source. It produced the following deliverables:

- the Expert Opinion, with ten goals;
- the stakeholder map, with eight stakeholders;
- the subdomain map, with thirteen subdomains;
- five business use cases, one BPMN diagram and one state machine;
- the General View, with its schedule of 4 June 2026, and the Inception Deck.

Each Phase 1 deliverable numbers its decisions from [D-001](#phase-11-the-business-model-august-to-september-2026) in a log of its own, so those numbers differ from the project's sequence, which starts in Phase 1.1. The subdomain map typed three of thirteen subdomains as core, two as supporting and eight as generic, and the Phase 3 context map kept the three core ones. [D-033](#phase-11-the-business-model-august-to-september-2026) superseded the business use case model and the BPMN of Phase 1, and [D-1099](#repository-release-and-documents) had every Phase 1 document rewritten concisely, with its records word for word.

## Phase 1.1: the business model, August to September 2026

Phase 1.1 rebuilt the business model from the domain research ([D-032](#phase-11-the-business-model-august-to-september-2026), [D-033](#phase-11-the-business-model-august-to-september-2026)). It drew two business use case diagrams from 6 to 17 August 2026 ([D-001](#phase-11-the-business-model-august-to-september-2026) to [D-033](#phase-11-the-business-model-august-to-september-2026)). It then approved twenty-seven business use cases on six pages ([D-102](#phase-11-the-business-model-august-to-september-2026)), fifteen BPMN canvases ([D-135](#phase-11-the-business-model-august-to-september-2026)) and seven state machines ([D-138](#phase-11-the-business-model-august-to-september-2026)), and closed on 1 September 2026 ([D-144](#phase-11-the-business-model-august-to-september-2026)). The log predates the name PACHA, which [D-145](#phase-2-requirements-september-to-november-2026) gave in Phase 2. [D-1090](#the-model-and-how-it-is-reviewed) later made three of the state machines follow the current conceptual model.

The following decisions of Phase 1.1 still govern the software:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-032, D-033 | The domain research is the source of the business use cases, and the v2 diagrams replace the Phase 1 model and BPMN. | The project needs software, so validation with the client waits until there is software to react to. |
| D-014 | A retirement rule decides when a label is definitive, and a label that reached Corrected stays open to later passes. | Experts disagree with each other and with themselves over time, so one correction cannot be final. The consensus rule carries the idea forward ([D-272](#consensus-and-review)). |
| D-054 | Overlap, the same sequences given to several annotators, belongs to Assign batch. | Overlap is created when work is handed out, and it gives the agreement measurement its data. |
| D-055 | The sequence is the unit of assignment, and images are grouped into sequences before batches are cut. | A burst can no longer split across two annotators, so a count is never computed on a fragment. |
| D-058 | Human is a label, and a dataset can strip or include frames with people. | The four-level taxonomy has nowhere to put people, and publishing identifiable people raises a question of consent. |
| D-059 | GPS is supported whether or not the camera writes it. | A camera may write zeroed placeholders, so the technician's record then supplies the location. |
| D-061 | The CSD matrix is the register of every open question. | The logs record what was decided, and the matrix records what is not yet decided. |
| D-070 | Nothing is ever discarded: every sequence keeps a record, blanks included. | Review of blanks stays a recovery pass, and the same blank set can be swept again with a better detector. |
| D-083 | Camtrap DP is the vocabulary, and the ubiquitous language is bilingual: English in the model and the code, Spanish on screen. | The standard answers three open questions of the model. |
| D-084 | Integration uses an open-host service outbound, with Camtrap DP as the published language, and an anticorruption layer inbound. | The internal model stays decoupled from the standard, which is not PACHA's storage schema. |
| D-085 | PACHA computes sampling effort and the relative abundance index, and no other estimator. | The index is contested, so it is reported only pooled across a survey and with its independence interval. |
| D-133 | Observations keep an internal history of their dispositions, and Camtrap DP exports only the latest. | Counting corrections since a model went active needs the machine's original answer. |
| D-140 | The weights of a superseded model may be deleted, and its record never is. | A model file is large, and the record must outlive it so that PACHA can say what the model did. |

## Phase 2: requirements, September to November 2026

Phase 2 ran from 1 September to 4 November 2026 ([D-145](#phase-2-requirements-september-to-november-2026) to [D-1023](#phase-2-requirements-september-to-november-2026)). It named the product PACHA ([D-145](#phase-2-requirements-september-to-november-2026)) and made the system use case diagram, the ASR Workbook (approved by [D-193](#product-and-documents)), the preliminary conceptual model ([D-197](#phase-2-requirements-september-to-november-2026) to [D-216](#phase-2-requirements-september-to-november-2026)) and the expanded use cases, which ended at 49 system use cases ([D-1016](#phase-2-requirements-september-to-november-2026)). The project lead closed the phase on 4 November ([D-1020](#phase-2-requirements-september-to-november-2026)). Its decisions fix the product's data, trust, privacy and voting rules.

### Product and documents

The following decisions of Phase 2 set the product's frame:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-218 | PACHA is delivered by 16 November 2026 at the latest. | The date is the maximum for delivering everything. |
| D-282 | PACHA's code is licensed under Apache-2.0. | PACHA may use every component under that licence and stays open source. |
| D-193 | The ASR Workbook is approved. | The workbook is the first artefact that binds the design, so the model, the use cases and every later decision answer to it. |
| D-148 | One home per fact: the decision log holds decisions, the CSD matrix holds questions, and every other file cites them by number. | Each audit found a ruling applied to one artefact and not to its siblings, always through a second copy. |

### Privacy and storage

The following decisions of Phase 2 keep exact places and personal data with the coordinators:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-355 | Privacy and location security, QA-0, outranks every other quality attribute. | Someone with a stolen laptop or a copy of a storage access must not learn where a camera or a sensitive species is. |
| D-949 | Public output shows every station at about 11 km, and a station is protected from the first answer or program guess that names a sensitive species. | QA-0 holds in public output, and what was published before cannot be recalled. |
| D-354, D-357, D-955 | The cloud store is a shared folder for every member and a coordinators' folder. [D-955](#privacy-and-storage) adds a third folder for restricted fields that experts and specialists may see, and [D-357](#privacy-and-storage) lets a coordinator share a folder in the storage itself. | Exact coordinates, contact details and restricted fields reach only the roles that need them. PACHA alerts every coordinator to any extra access ([D-357](#privacy-and-storage)). |
| D-352 | Media showing people may train models and are never published. | They improve the first filter between people, blanks and animals, and the people gave no consent. |
| D-226, D-263, D-579 | Each organisation keeps its data in its own cloud storage, reached through one bundled connector, rclone. Version 1.0 is tested on Google Drive and OneDrive. | PACHA provides only software, so it costs the project nothing to run while each organisation pays for its storage ([D-226](#privacy-and-storage)). |
| D-676 | The field register is read from an export of the field-register project in CSV or JSON, and version 1 imports no Excel matrix. | Every organisation lays out its matrix its own way, while an export keeps one format for each project. |

### Records and trust

The following decisions of Phase 2 make every computer reach the same result without trusting any one computer:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-265, D-580, D-581 | Every act is a record in an envelope of eight fields. Each computer uploads its new records in one signed record file, which never changes. | SQLite's authors warn that locking over network filesystems has corrupted databases, so the store holds only files and each computer builds its own database from them. A lost database is rebuilt from the record files. |
| D-587 | Observations are never records: each computer derives them from the answers with the consensus rule. | A lost computer loses no observation, because a new one receives every record and derives the same result. |
| D-953 | Each answer has its own fingerprint, and the author's computer signs the list of fingerprints of a record file. | A coordinator can blank one answer without breaking the author's signature or the rest of the file. |
| D-361, D-954 | Each computer has its own signing key, and a coordinator's computer countersigns each key registration. | Computers trust that countersignature instead of the storage's record of who wrote the file. |
| D-371 | No computer's clock is trusted: time comes from the cloud store's replies, checked against time servers, and two notary stamps fix each record file's arrival. | A computer's clock can be wrong or changed, and every computer must judge a record by the same arrival time. |
| D-370 | PACHA works online, and answers made during a short outage wait on the computer. Every record is judged by its arrival time against the state at that time. | Every computer applies the same rule to the same records and reaches the same result. |
| D-577, D-585 | PACHA recovers by itself after a power cut, and a power cut loses no act shown as saved. Three levels of synchronisation tests gate every release. | A fault in synchronisation is costly, so no release ships unless every level passes on Windows, macOS and Linux. |

### Consensus and review

The following decisions of Phase 2 turn answers into Final fields:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-269 | Final belongs to one field of a sequence, never to the whole sequence. | A slow field, such as a sex nobody can see at night, no longer holds a whole batch. |
| D-272, D-940 | The consensus rule is a reliability-weighted vote with sequential stopping. Starting reliability is 0.80 for an annotator and 0.97 for an expert ([D-291](#phase-2-requirements-september-to-november-2026), kept by [D-940](#consensus-and-review)). | A more reliable person weighs more, so for an ordinary species two agreeing experts and one annotator, or three experts, overturn three annotators ([D-940](#consensus-and-review)). |
| D-277 | A blank is an answer like any other, decided by the consensus rule, and it weighs less than an animal answer. | People miss animals far more often than they invent them. |
| D-696, D-741 | A species listed as vulnerable or worse stays sensitive, and its species field becomes Final only with two experts among those who agree, or one expert and two annotators. | One expert and one annotator no longer suffice for a sensitive species, which QA-0 protects. |
| D-243 | Nobody answers many sequences at once: every sequence is answered on its own. | Accuracy comes first, and the model's proposals already speed the work. |
| D-852, D-965 | One model is in use for each job, and the detection threshold is a setting of each detector, 0.2 by default for the current detector. | The benchmark found 97.4% of the animal photos at that default, with false alarms on 4.7% of the empty ones. |

## Phase 3: domain modelling, November 2026

Phase 3 ran from 4 to 10 November 2026 ([D-1024](#phase-3-domain-modelling-november-2026) to [D-1055](#technology-of-the-modules)). It made the system sequence diagrams, the definitive conceptual model of 118 concepts and 244 associations, the bounded context map and the risk assessment ([D-1024](#phase-3-domain-modelling-november-2026), [D-1035](#the-model-and-how-it-is-reviewed)). An audit by agents replaced the project lead's review of the model ([D-1035](#the-model-and-how-it-is-reviewed)), and the eight rulings of the map took the coordinating agent's recommendation ([D-1037](#the-model-and-how-it-is-reviewed)). The phase then fixed the technology of each module and the rules for the model's names.

### The model and how it is reviewed

The following decisions of Phase 3 govern the conceptual model:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-1025, D-1090 | The definitive model lives in files of its own, and the preliminary model stays a frozen record. | The approved draft stays as approved. |
| D-1026, D-1032, D-1033, D-1080 | Review goes by pairs, subsystem by subsystem, riskiest pairs first, in the pair format. | Each row stands on its own, so a reviewer approves or strikes a pair by its ID. |
| D-1035, D-1037 | An audit stands in for the review of the model, and the coordinating agent's recommendation decided the eight rulings of the map ([D-1038](#technology-of-the-modules) to [D-1045](#phase-3-domain-modelling-november-2026)). The project lead reviews only the architecture. | The book and the approved use cases decide the model's 66 review questions and its three rulings. |
| D-1027 | Operations take names from the domain, such as take_batch(annotator, batch), and never update(person_id, x). | Robust Python recommends domain concepts in function names. |
| D-1053 | Each name, type, unit and rule of an attribute follows the rules of intent of Robust Python. | The model and the code that follows it communicate with their future maintainers. |
| D-1054 | The word observation means one classification of one field of a sequence, and Camtrap DP's meaning appears only at the export. | Renaming Observation and every citation would cost more than the rename explains. |
| D-1036 | A visit may carry two optional answers on the camera clock, and import otherwise reads the clock's error from the arrival photo. | A control photo taken after the technician corrects the clock says nothing of the clock before the visit. |

### Technology of the modules

The following diagram shows which technology decisions replace or amend which:

```mermaid
flowchart LR
  A["D-1042<br/>every context in Python"] -->|amended by| B["D-1046<br/>three Rust loops"]
  C["D-1043<br/>PySide6 screens"] -->|superseded by| D["D-1049<br/>Electron, three processes"]
  E["D-1050<br/>technology of each context"] -->|amended by| F["D-1051<br/>maintained dependencies"]
  E -->|amended by| G["D-1055<br/>analysis inside the core"]
  E -->|amended by| H["D-1058, D-1059<br/>worker and shell lists"]
```

The following decisions of Phase 3 govern how the modules are built:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-1038 | A context reads another context's data only through read-only views kept in the shared kernel. | A checker refuses any other read, and a change to a view tests every context that reads it. |
| D-1039 | Each bounded context is a package of one application, with its own dependencies and tests, and import-linter refuses imports across packages. | A process boundary appears only where a requirement forces one, as inference running outside the window does (IFR-2). [D-1049](#technology-of-the-modules) later set three processes. |
| D-1040, D-1041 | Media is a context of its own, and Annotation owns the mark that keeps a medium out of publication. | The resumable import of 4 TB (IFR-1) justifies the split, and an answer and its mark are written in one act. |
| D-1044 | The consensus rule stores and adds integer points, in millionths. | The fingerprints that TC-12 and QA-4 compare match by construction. |
| D-1046 | Python holds the code, and three Rust loops serve the record-file check, the consensus vote and the media digests. Every other part stays in Python until the first week's measurement says otherwise ([D-1042](#phase-3-domain-modelling-november-2026)). | Each rule exists once, so no Python copy of a Rust function is kept. |
| D-1049 | PACHA runs as three processes: the Electron window, the Python core and the models worker. The window calls the core through a local API. | Electron matches the Figma closely, and its screens are tested with Playwright, Storybook and axe. The costs are a third language, a local API to secure, more memory and the work of making previews. |
| D-1050 | Annotation and Synchronisation and membership are event-sourced domain models with CQRS, and Models and datasets is a domain model behind ports and adapters. The Field register and Media are active records, and Publication and analysis is transaction scripts. | Each pattern fits its context: active record suits complex data with simple rules, and a transaction script suits one procedure for each operation. |
| D-1051 | Every dependency needs a release in the last twelve months, so pytest-bdd replaces behave, the complexity rule of Ruff replaces mccabe, XlsxWriter replaces openpyxl and requests replaces httpx. | Each replaced tool missed the twelve-month standard on 10 November 2026. |
| D-1055 | Publication and analysis runs inside the Python core under a memory limit. | No requirement forces a fourth process, and PACHA must fit the 8 GB reference laptop (TC-4). |
| D-1048, D-1052 | PACHA reads JPEG, PNG, TIFF, BMP, WebP and HEIC photos and every video format FFmpeg reads, such as MP4, AVI, MOV, MKV, MTS, WMV and 3GP. A file no reader opens is kept and marked unreadable, and sound-only files stay out of version 1.0. | Each family of formats has one reader behind one interface, so a new format takes one reader and its tests. The 49 use cases cover photos and videos only. |

## Phase 4: architecture and tactical design, 10 November 2026

Phase 4 holds the review of the architecture ([D-1056](#phase-4-architecture-and-tactical-design-10-november-2026) to [D-1061](#phase-4-architecture-and-tactical-design-10-november-2026)) and the C4 diagrams that draw it, as [D-1079](#phase-4-architecture-and-tactical-design-10-november-2026) names the phase. The C4 document has seven pages, and its pairs T1 to T21 follow the pair format ([D-1080](#the-model-and-how-it-is-reviewed)). Pages 1 to 3 draw the system in its context, its three processes and the components of the core. Pages 4 to 7 draw records as events between modules, the queues of background work, one answer's path to every computer, and where each part runs. The review fixed a modular monolith: one core with seven modules, a window and a models worker.

The following diagram shows the three processes and what joins them:

```mermaid
flowchart LR
  W["Window<br/>screens"]
  subgraph C["Python core"]
    M["Seven modules<br/>one database file each"] --- B(("Event bus"))
  end
  W -->|"local API, key per launch (S9 of D-1061)"| C
  C -->|"pipe, job sheets (D-1058)"| K["Models worker"]
  C <-->|"record files"| S["Cloud store"]
```

The following decisions of Phase 4 govern the architecture:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-1056 | Modules tell each other that something happened through events, and a saved record is the event. | Every act is already a record, so the module that writes it does not know who listens. |
| D-1057 | Each module keeps its data in a database file of its own, which only that module writes. Other modules read it through views. | Two modules can write at the same moment without waiting for each other. |
| D-1058 | Models and datasets keeps its data and rules in the core, and the worker only runs models from job sheets and never opens a database. | A job has one way in and one way out, on a laptop and on an HPC. |
| D-1059 | The list of background work, the queue of heavy tasks, the notices and the measurement log live in the Desktop shell's file in the core. | A task's record sits with the work it describes, and PACHA recovers from one place after a power cut. |
| D-1060 | Closing the window keeps PACHA working, and it stays as an icon in the system tray. | A long run started before a weekend finishes unattended (QA-3). |
| D-1079, D-1091 | Each module that reacts to records keeps a checkpoint, catches up from the record files at every start and handles a record twice without effect (C52 of [D-1079](#phase-4-architecture-and-tactical-design-10-november-2026)). When a heavy run ends, Models and datasets reads the queue's order through the Desktop shell's read-only view and sends the next job sheet itself. | A module reads only the records after its checkpoint, so a record seen again changes nothing ([D-1091](#phase-4-architecture-and-tactical-design-10-november-2026)). |

[D-1061](#phase-4-architecture-and-tactical-design-10-november-2026) records twelve points that the coordinating agent decided in the review, each reopenable by its number. The points rest on decisions the review cited, such as [D-479](#phase-2-requirements-september-to-november-2026) for the job kit and [D-592](#phase-2-requirements-september-to-november-2026) for signed downloads. The following table lists them:

| Point | What it decided |
| --- | --- |
| S1 | The local API has one address for each catalog operation. |
| S2 | An update rebuilds only the file of the module whose tables changed, from the record files. |
| S3 | The job kit carries a lock file, so the HPC builds the worker that made the kit. |
| S4 | A GPU workstation is a full installation and needs no kit. |
| S5 | The installer carries the worker with ONNX Runtime only, and PyTorch comes as the optional training pack, checked by its signature, only to computers that train. |
| S6 | Model weights and dataset versions live in the shared folder, with one local folder per model and per version. Crops are cut when a run reads them and never stored. |
| S7 | A quick request runs ahead of a long run, which keeps its place. |
| S8 | PACHA keeps the computer awake while heavy work runs. |
| S9 | The window starts the core and hands it a key for the launch, and the core starts the worker only while a job waits. |
| S10 | Only the core turns results into signed records. |
| S11 | Each computer makes its own playable previews of clips that Chromium cannot play, and never uploads them. |
| S12 | Public models download with requests, and the time check is a small query in PACHA's own code. |

## Phase 5: implementation, November 2026

Phase 5 opens with the design contracts, the design class diagrams and the internal sequence diagrams ([D-1062](#design-points-fixed-before-the-code), [D-1079](#phase-4-architecture-and-tactical-design-10-november-2026)). It continues with the rules of the code ([D-1063](#rules-of-the-code) to [D-1078](#phase-4-architecture-and-tactical-design-10-november-2026)), the audit and concise rewrite of every earlier document ([D-1081](#repository-release-and-documents) to [D-1090](#the-model-and-how-it-is-reviewed), [D-1099](#repository-release-and-documents)), eight design points ([D-1091](#phase-4-architecture-and-tactical-design-10-november-2026) to [D-1098](#design-points-fixed-before-the-code)) and the plan of the build ([D-1100](#phase-5-implementation-november-2026) to [D-1112](#repository-release-and-documents)). The decisions of 12 November 2026 propose a closer photo of the tapir for the start screen ([D-1113](#repository-release-and-documents)), make the coding run by itself on the cluster ([D-1114](#how-the-coding-runs) to [D-1118](#how-the-coding-runs)), set the test strategy ([D-1119](#rules-of-the-code)) and fix the last design points ([D-1120](#design-points-fixed-before-the-code)). Agents write the code on a cluster, in teams sized by relative points ([D-1100](#phase-5-implementation-november-2026), [D-1101](#phase-5-implementation-november-2026)). Delivery stays at 16 November 2026 ([D-218](#product-and-documents)). The installers belong to Phase 6, Deployment ([D-1079](#phase-4-architecture-and-tactical-design-10-november-2026)).

### Design points fixed before the code

The following decisions of Phase 5 fix open points of the design:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-1062, D-1079 | The design contracts, the design class diagrams and the internal sequence diagrams come first, and an audit checks them without the project lead's review. | The project plan named exactly these three design deliverables. |
| D-1085, D-1092, D-1095 | A sequence enters the random check, and a Final blank enters the blank sweep, when a hash of three texts falls below the share in force. The texts are the sequence's identifier, the rule version in force when its last field became Final, and the arrival stamp of that record. | Every computer picks the same sequences, nobody can tell beforehand which will be checked, and the draw needs no record. |
| D-1091 | A module's checkpoint is the arrival position of the last record it handled, kept in its own file. | A count kept on one computer would differ on another and after a rebuild of the module's file. |
| D-1093 | Synchronisation and membership keeps one adapter for each old format of the record file, and each module keeps one adapter for each old version of each record type it owns. | A change to the file layout and a change to one record type stay independent, each with one owner. |
| D-1094 | Import finds the arrival photo itself in the two cases that [D-1036](#the-model-and-how-it-is-reviewed) left open, and falls back to the coordinator's pick. The rule ships only after a test on real cards. | Import stays automatic for most visits, and a photo taken after the correction no longer hides the clock's error. |
| D-1096 | A training run on a computer without the training pack is recorded as Queued while the pack downloads in the background. The run starts by itself once the pack's signature checks, and fails with its reason if the download fails. | No run waits for a person ([D-1022](#phase-2-requirements-september-to-november-2026)). |
| D-1086, D-1097 | «Control photo» replaces «time-check photo», and «version record» names the record of a new PACHA version, while «release record» keeps the export's signed record. | One term names one concept in every document. |
| D-1087, D-1088, D-1098 | Media maps its rows with Peewee, as the Field register does, and Media writes the reference distance from the Field register's record of it. Annotation's subscriber creates a new organisation's default rule and fields from its founding record. | Both modules rebuild their rows the same way with a library PACHA already carries. Each module gives identifiers only to its own records ([D-1057](#phase-4-architecture-and-tactical-design-10-november-2026)). |
| D-1090 | Three Phase 1.1 state machines follow the current model: Training run gains Queued and Interrupted, and Model gains the move from Registered to Current. The notes of Deployment take the text of [D-648](#phase-2-requirements-september-to-november-2026). | The preliminary model is frozen, so the machines that lagged follow the current model. |
| D-1120 | Names that the contracts used without a class become classes of Synchronisation and membership, `DiskLockPort` or helpers of the contracts, and a mandatory link counts as given when a subscriber's reaction writes it, as in [D-1098](#design-points-fixed-before-the-code). Each concept and link that no class diagram held gets its place, such as `RoleAverage` in Annotation; only the link of a memory card to its card stays open, since no operation writes it yet. | The code needs a class for every name that a contract uses and a place for every link. With these points, every group of design files and the full set pass the 30 checks of the design: nine of the sequence diagrams, nine of the class diagrams and twelve of the contracts. |

### Rules of the code

The following decisions of Phase 5 govern every change to the code:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-1063 | Every comment states its reason in words and cites its ADR, and channel 2 of the writing directive binds comments, docstrings, documents and commit messages. | A developer who reads only the code understands why it does what it does, and the decision log stays private. |
| D-1066 | Twenty points: the Robust Python practices C7 to C18, such as a type for each identifier and composition over inheritance, and the repository rules C19 to C26, such as no direct pushes to main and no real media. | Each practice applies one chapter of Robust Python, from Ch. 4 to Ch. 21, and each point is reopenable by its number. |
| D-1047, D-1051 | The safety net holds mypy in strict mode, unit tests, integration tests against real files, Gherkin acceptance tests run by pytest-bdd, end-to-end tests and the same tests on Windows, macOS and Linux. Pydantic 2, in strict mode, checks the data at every boundary. | The net comes from Robust Python, Part IV, and from the test layers of Architecture Patterns with Python. |
| D-1105 | Every file is linted and formatted before it is committed: Ruff, mypy and import-linter for Python, plus the checks for TypeScript, Rust, prose and secrets. | The same checks run on the agent's machine and on each pull request, so a failing file never reaches review. |
| D-1106 | Screens meet WCAG 2.2 level AA, with Radix Primitives for the controls, Storybook for the components and axe in the end-to-end tests. No text is smaller than 12 pixels, and the colour «Neutros/tinta 3» never colours text. | Text needs 4.5 to 1, and «Neutros/tinta 3» reaches only about 2.8 to 1 on its background. The Figma's text styles of 9 to 11 pixels become 12 pixels in code. |
| D-1119 | Tests follow the strategy drawn from Full Stack Testing: every suite runs in parallel, each test keeps its own folder, files, ports and seed, and the pull-request checks never retry a test. Branch coverage has a floor of 90% for the shared kernel, Annotation and Synchronisation and membership, 85% for the other modules of the core and the worker, and 80% for the Desktop shell and the window. | Tests decide when a task is done ([D-1114](#how-the-coding-runs)), so the acceptance tests and one contract test per operation exist before the code, and no coder may change them. Mutation scores of 80% in Python and 90% in Rust cover only the consensus rule and the record checks, because their silent errors spread to every computer. |
| D-1114, the arbiter's ruling of 17 December 2026, reopenable | Each module's service is composed in its own file `src/pacha/local_api/<module>_parts.py`. `core.py` keeps the composition's table and its start-up under Pylint's limit of 1,000 lines, without a pragma. | Tasks of every team wired their modules in one file at the limit, so branches that each passed their checks failed together in the merge queue. With a file per module, a task that wires its module changes that file alone, as C13 of [D-1066](#rules-of-the-code) asks. |
| D-1114, the arbiter's ruling of 22 December 2026, reopenable | A test that runs a function of `scripts/check.sh` sets or removes each variable that configures the function. A journey that sets the focus itself first waits for the last move of the focus that the screen makes by itself. | Nine tests inherited a variable that a coder's whole run had set, and they failed on sound branches. A late answer of the core took the focus from a journey that had already pressed Tab. |
| D-1114, the arbiter's ruling of 22 December 2026 on new screens, reopenable | The stories of a screen show a fixed set of sidebar entries plus the entry of their own screen, and `docs/README.md` names the folder `screens/` alone. The window's route table stays one file with one row per screen. | Each new row and each new page changed files that every other screen branch changes too. Two branches can still conflict in the route table when their rows are neighbours, and a coder merges those few lines by hand. |
| D-1114, the arbiter's ruling of 23 December 2026 on the waits of the window's tests, reopenable | After an answer opens a card, a test of the window waits until the card's heading holds the focus. A wait names something that only the awaited step brings. | React draws a card before it runs the card's effects, so on the loaded node tests read the focus too early and failed sound branches. Another test waited for a count that already held. |
| D-1114, the arbiter's ruling of 24 December 2026 on the speed of the checks, reopenable | The checks start the acceptance scenarios first and run Pylint's two parts at once. | A test worker that met a slow scenario last ran on alone for minutes, and Pylint's second part waited for the first. |
| D-1114, the arbiter's ruling of 24 December 2026 on the hooks of a check run, reopenable | The check `pre-commit` of `scripts/check.sh` leaves out each hook that another check of the same run covers, by a table and a `SKIP` that the script itself sets, and runs gitleaks and every hook without a pair on the changed files. All 22 hooks read every tracked file when the run changes a file that starts the hooks, and in the last step of each night. | The left-out hooks ran their tools a second time, and the check took 460 to 1,241 s in seven checks of the merge queue. gitleaks alone reads the staged text, a hook that a person adds must not drop out by itself, and only a whole try shows that each hook still starts. |
| D-1114, the arbiter's ruling of 24 December 2026 on the journeys' cores, reopenable | `PACHA_JOURNEY_CORES` gives the journeys of a check run whole physical cores of their own, the highest ones that are not timed, and the other checks keep the rest. Such journeys start once the Storybook is built and take no turn in the browser queue. | The journeys ran alone after the other checks and took 489 to 682 s of each check of the merge queue. Cores of their own give the journeys their processor time beside the other checks, the benchmarks keep their four CPUs, and a turn would make the journeys wait for the window's tests of their own run. |

### Repository, release and documents

The following decisions of Phase 5 govern the repository and its documents:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-1065 | The repository stays private until the preprint is out, a rule that the project lead's [decision of 1 December 2026](#repository-release-and-documents) supersedes. Until then macOS tests run a few times a week, installers stay unsigned, and the owner of PACHA's rights is named before the repository goes public. | Free build minutes on a private repository are limited, and the copyright line depends on the owner. |
| The project lead's decision of 1 December 2026 | The repository is public from 1 December 2026, before the preprint ([ADR-0044](adr/0044-make-the-repository-public.md)). Rulesets bind every account: main takes only merge commits of pull requests with the status pacha/checks, no branch is deleted, and no version tag exists before the release. | A public repository gets GitHub's hosted runners free and its rulesets enforced, while the private one on the free plan got 12 dollars of minutes a month and no enforced rule. |
| D-1071, D-1073 | The main journey is built first: import media (UC-14), annotate a batch (UC-01), the consensus rule, review a sequence (UC-16) and export the dataset (UC-11), with Synchronise (UC-10) underneath. | It keeps the date of 16 November 2026 within the usage that remains. |
| D-1074 | Uninstalling keeps the data, and a command erases it after it sends the waiting records. Updates come from a releases folder inside the organisation's cloud folder until the preprint and from GitHub after it, because the [decision of 1 December 2026](#repository-release-and-documents) changed no update source ([ADR-0044](adr/0044-make-the-repository-public.md)). | A reinstall continues with the same key and sends any record still waiting. |
| D-1075, D-1104 | Windows gets an installer, macOS a disk image and Linux an AppImage, all built on GitHub's machines ([D-1104](#repository-release-and-documents)). Every version is signed with PACHA's own release key, which PACHA checks before installing (C50). | A clean machine of each system builds its installer from the same recipe at each version tag ([D-1104](#repository-release-and-documents)). |
| D-1082, D-1110, D-1113 | The software names no organisation and no university, and the logo is its only mark. The start screen shows a photo only after the organisation grants it in writing. | PACHA is general software for any organisation, and every installation shows the same start screen. |
| D-1084 | Every change reaches main through a pull request, and no branch is ever deleted. | The branches are the project's history. |
| D-1112 | Pull request titles and descriptions carry no emoji and no attribution footer. | The co-author line of each commit is the attribution. |
| D-1102, D-1103 | Each task is an issue, and its pull request closes it. The project's own checks protect main, and GitHub's rulesets have protected it too since the project lead's [decision of 1 December 2026](#repository-release-and-documents). | GitHub enforces protected branches on a private repository only on a paid plan, which is not bought. |
| D-1067, D-1069, D-1070, D-1108 | The pages of docs/ are concise, anonymised and free of the project lead's words. Each pull request updates its page, and an agent that did not write a page audits it. | The pages become the living description of PACHA, kept true in the same pull request as the code. |
| D-1081, D-1083, D-1099 | Every document of Phases 1 to 4 is audited and rewritten concisely, with an Overview and a Background that use one shared glossary. [D-1099](#repository-release-and-documents) lifts the clause of [D-033](#phase-11-the-business-model-august-to-september-2026) that kept the Phase 1 files unedited. | A term reads the same in every document. |
| D-1107 | Every agent works from the same context, and an agent that lacks something stops and names it. Tests reach the organisation's real files only through an environment variable, and nothing from them is committed. | The agents cannot open the Figma or read the chats, so everything they need reaches them as files. |

### How the coding runs

The following decisions of Phase 5 govern how the agents write the code:

| Decision | What it decided | Why |
| --- | --- | --- |
| D-1114 | The coding runs by itself on the cluster. A planner splits the work into issues, each coder takes one issue in a fresh session, two reviewers check each pull request, and a program merges it once the checks pass and a reviewer approves. | No session holds the whole project, so no context window fills up, as in Anthropic's reports on parallel coding agents. |
| D-1114, the coordinator's ruling of 2 December 2026 | An advisory of a tool also passes npm audit when every package that requires the flagged release accepts no fixed release in its own latest release. The other conditions of the planner's rule of 17 November 2026 stay: an entry in the exceptions file with its reason and issue, shipped packages free of such advisories, and a lapse date at most 30 days after the entry. | Forcing a release outside a package's declared range breaks that package, so a fixed release that no requiring package accepts counts as none. On 2 December 2026, tar 8 fixed tar's advisories, yet the latest app-builder-lib, node-gyp and pacote accepted only tar 7, and pacote called functions that tar 8 changed. |
| D-1114, the filter's reading of the ruling of 2 December 2026, open to the planner | A requiring package that cannot move counts as unable to take a fixed release: its installed range admits none, and every package above it holds it at its version. A package holds the one below it when neither its installed range nor its latest release admits a later release; when only its latest release admits one or drops the package, the filter asks the packages above it in turn. | The ruling's reason decides each step up in the same way, since forcing any package outside a declared range breaks it. On 15 December 2026, node-gyp 13.2.0 accepted tar 8, yet the latest @electron/rebuild accepted only node-gyp 12, whose releases accept only tar 7. |
| D-1114, the arbiter's ruling of 17 December 2026 on the notices of UC-10, reopenable | A coordinator may count a refused act only when its author's access, or a role that allowed the act, ended before the act arrived. The shell writes the notice `RecordsKeptNotCounted`, and the check of the time hands `ClockOff` to the shell. | The use case separates an act that came too late from an act that was never allowed. The shell already writes the author's notice at the same reaction, and only the computer that measures a clock's error knows it, so no record can carry it. |
| D-1114, the arbiter's ruling of 17 December 2026 on the notice of a new key that waits, reopenable | A coordinator's computer finds each new key that waits for a countersignature among its own files and hands the shell the notice `ComputerAdded` for its own person. Once the registration counts, the shell's reaction lists the same notice for each coordinator who has not heard yet. | The use cases tell the coordinators of a new key before any countersignature, and the shell's reactions hear only of applied records. The new key's fingerprint names the notice on both paths, so a coordinator hears of each key once. |
| D-1114, the arbiter's ruling of 23 December 2026 on the name of a record file's folder, reopenable | Every computer names the folder of a record file «shared», «coordinators» or «third». The signed first line, the records, the exchange's rows and the findings carry that name, and only the kept path of «PACHA · name» stays each computer's own. | Two computers may reach one shared folder at two paths. A first line that held the path of the founder's computer made a new member's computer refuse the founder's file, so her sign-up brought no record (UC-10 E22, UC-44 main.4). |
| D-1114, the arbiter's ruling of 23 December 2026 on the folders that a storage shares with a person, reopenable | PACHA asks Google Drive and Microsoft Graph for the folders shared with the account, and looks for «PACHA · name» in her own drive and in the shared drives. A computer keeps one path for each folder that the storage shares alone, and nobody signs up while two holders share folders of one founding record. | rclone lists the folders that others share with an account, but it names no sharer, and a member may receive «shared» without the folder around it (UC-46 main.1). A founding record is a file that any reader can copy, so its signature tells no original from a copy (UC-44 E12). |
| D-1114, the arbiter's ruling of 23 December 2026 on the first sign-up, reopenable | On a computer without the organisation's records, the sign-up form reads the commitment from the folder that the person confirmed, in the first twenty record files of the founder's first key. The form keeps nothing on that computer. | She accepts the commitment before PACHA saves her record, and the organisation's records arrive only afterwards, so every member but the founder stopped at the form. The join code vouches for the founder's first key, and the founder writes the text while she founds the organisation. |
| D-1114, the arbiter's ruling of 24 December 2026 on the last flows of release 1, reopenable | Four operations let a coordinator send files to «Papelera», restore or erase them, and count or leave the acts that arrived too late. An answer on a track may name its individual, the guide opens again from the help, a dataset version has a second folder for publication, and four notice kinds join the list. | Ten of the flows that no task passed called an operation, an argument or a notice kind that the design lacked. One task changes the design, and later tasks write the bodies side by side. |
| D-1114, the arbiter's ruling of 24 December 2026 on a reviewer's unsaved work, the files for R and the flank of a view, reopenable | `keep_partial_work` keeps a reviewer's unsaved work, `export_analysis_inputs` writes the files for R, and `get_file_state_warning` says what stops counting before files change their state. `change_file_state` may mark a file «retener», and Annotation keeps the flank of each view with the answer on the individual. | Four flows of release 1 needed an operation or a value that the design lacked, and one act had no warning before it. Media knows no tracks, so no read of Media could give an animal's views. |
| D-1114, the arbiter's ruling of 24 December 2026 on work whose file is in «Papelera» or erased, reopenable | `mark_medium_lost` takes such a medium too and applies only the coordinator's decision about its sequence. `send_sequence_to_repair` and `send_track_to_repair` write the medium's record; all three leave its file state as it is. | The coordinator chooses as for a lost medium (UC-16 E10, UC-48 E8), and the file may still come back from «Papelera». From the record, every computer sets the sequence or the animal aside, and PACHA tells the coordinators. |
| D-1114, the arbiter's ruling of 24 December 2026 on PACHA's own lock, reopenable | SQLCipher locks every SQLite file of the data folder with one key, which the operating system's secure store keeps ([ADR-0045](adr/0045-lock-the-local-files-with-sqlcipher.md)). When that key is gone, as for a data folder copied to another computer, the record files fill new files, but the acts that waited in the outbox and in `outgoing/` are lost, although [UC-10](use-cases/UC-10.md) E12 sends them. | [D-880](#phase-2-requirements-september-to-november-2026) asks for the lock, and no library of [D-1050](#technology-of-the-modules) encrypts a SQLite file. A lock that closed only with PACHA would stand open while PACHA waits in the tray ([D-1060](#phase-4-architecture-and-tactical-design-10-november-2026)). |
| D-1114, the arbiter's ruling of 28 December 2026 on the person files, reopenable | Each exchange that reaches the store reads the person files that changed, after its records apply and before the access check. The shared folder gives full names alone, the coordinators' folder gives contacts alone, and once a person's erasure counts, no file gives her either again. | No record carries a full name or a contact, so a second coordinator knew only the people whom she had recorded herself. The access check would have removed the access of a coordinator whom another one recorded. |
| D-1114, the coordinator's ruling of 22 December 2026 | A flaw without a fixed release passes pip-audit while `audit-exceptions.json` lists it with its issue, the reason why PACHA never reaches the flaw, and a lapse date at most 30 days after the last look at it. No signed version of PACHA may carry an excepted flaw. | On 22 December 2026, an advisory covered every release of Pillow, so main could not pass and nothing could merge before Pillow 13.1.0, due on 2 January 2027, although PACHA never calls the flawed function. The signing waits for the fixed release, so no released version carries the flaw. |
| D-1114, the arbiter's ruling of 23 December 2026 on the inference runs, reopenable | The core makes one models worker and shares it among its lines of work, which look for owed work when PACHA opens, after records arrive and after each call of the window. The first look of each launch interrupts the run that a cut stopped, puts the waiting runs back in their order and starts the first, and one task in the list shows a run through its whole life. | No task gave the running core the worker, so an imported card got no run in PACHA as installed. The queue of runs lives in memory, so a restart lost the waiting runs until the core learned to read them back from the module's file. |
| D-1115 | Every agent works at xhigh effort, and the planner, the skeleton generator and the reviews of the core code work at max. | Max helps the hard problems that agents work through alone, but it costs the most and can overthink, so the coders stay at xhigh. |
| D-1116 | The planner is a Fable session, and an Opus session takes its place if Fable's share of the usage runs out. | Fable can direct the agents that do the simpler tasks, and the fallback keeps the work going. |
| D-1117 | The screens follow the Figma exactly, read through a read-only key, and a reviewer compares each built screen with its frame. The agents refine docs/ and the interface as they code, and every mention of a decision links to its section of this page. | The design is the authority, and a reader reaches the reason behind each choice in one click. |
| D-1118 | The test of the first 10 coding tasks chooses the coders' model by quality first and price second: the tasks run in pairs of similar size, one coded by Opus and one by Sonnet, each scored by a blind reviewer. A clearly better model codes everything while its projected price fits the stop at 65% of the weekly usage ([D-1109](#phase-5-implementation-november-2026)); otherwise the better model keeps only the foundation milestone ([D-1102](#repository-release-and-documents)), Annotation, and Synchronisation and membership, and the other model codes the rest. | Ten tasks give only a rough answer, so the program compares the two models again every 10 merged pull requests and switches the coders' model when the evidence changes. The reviewers are themselves Opus sessions, so a reviewer reads each pull request without the commit's co-author line, which names the model. |
