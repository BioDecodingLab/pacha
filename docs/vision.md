# Vision: PACHA turns camera-trap media into data that experts trust

<!-- markdownlint-disable MD013 (the line-length rule: a table row holds one fact per cell and cannot wrap at 80 columns) -->

## Overview

PACHA is an open-source desktop program with which an organisation annotates camera-trap photos and videos, trains species models on its own labels and exports the result in a standard format. This page states the problem, the roles, the scope of version 1.0, the subdomains and the measures of success.

The page condenses the Phase 1 and Phase 1.1 deliverables. Later decisions govern where they differ, and each row cites its decision. Four decisions shape the page:

- [D-145](decisions.md#phase-2-requirements-september-to-november-2026) names the product PACHA, the name already used in funding applications, so publication stays consistent.
- [D-218](decisions.md#product-and-documents) sets 16 November 2026 as the latest date for delivering everything.
- [D-196](decisions.md#phase-2-requirements-september-to-november-2026) makes the database the only home of observations, because a plain-text sidecar cannot hold overlap, consensus and history.
- [D-1052](decisions.md#technology-of-the-modules) leaves sound-only recordings out of version 1.0.

The subdomain table follows the Phase 3 reclassification, which replaced the 13 subdomains of Phase 1 with 19.

## Background

The following table defines each technical term this page relies on, with an invented example:

| Term | Definition | Example |
| --- | --- | --- |
| camera trap | A camera left in the field that takes a photo or a video when its sensor detects movement. | A camera at station A writes its clips to a memory card, which a technician reads weeks later. |
| sequence | One firing of the camera: the burst of media it produced, grouped at import by the time gap between firings. The sequence is the unit that people annotate. | By default a new sequence starts once 30 seconds pass after the end of the previous firing ([D-260](decisions.md#phase-2-requirements-september-to-november-2026)). |
| field of a sequence | One question that a batch asks about a sequence, such as its species or its count. Only a field becomes Final ([D-269](decisions.md#consensus-and-review)). | A batch that asks the species and the count holds two fields per sequence. |
| annotation batch | A set of whole sequences that a coordinator prepares for one or more annotators, with the fields it asks. | A coordinator makes one batch from the card of station A and asks only the species. |
| proposal | A classification that a model made and that no person has yet confirmed ([D-1053](decisions.md#the-model-and-how-it-is-reviewed)). | The detector proposes "animal" on a sequence, and the annotator confirms or corrects it. |
| review batch | A batch of doubtful fields, not of whole sequences, that a coordinator makes from the review queue. | A coordinator makes a review batch of the species fields that annotators answered differently. |
| consensus rule | The weighted vote on the answers to a field. It makes the field Final when its leading option leads far enough and at least three people agree ([D-272](decisions.md#consensus-and-review)). | At least three people must agree, and an expert counts as two ([D-990](decisions.md#phase-2-requirements-september-to-november-2026)). |
| detection threshold | The score above which a detector's box counts as a detection. Below it, the detector reports "nothing found" ([D-965](decisions.md#consensus-and-review)). | MegaDetector v6 starts at 0.2, so a box scored 0.15 counts as nothing found ([D-965](decisions.md#consensus-and-review)). |
| dataset version | An immutable, hashed set of labelled media that a coordinator or an ML practitioner generates to train or test a model. | A training run names the dataset version it learned from, so the run can be repeated. |
| detector and classifier | The two stages of the camera-trap pipeline. A detector finds animals, people and vehicles and draws their boxes. A classifier then names the species on each crop. | A public detector finds the animal, and PACHA's classifier names its species. |
| Epicollect connection | The link from PACHA to the organisation's Epicollect5 project, where technicians fill in the deployment form on their phones. | A technician fills in a camera visit on a phone, PACHA fetches the entry, and a coordinator confirms it into the field register ([D-363](decisions.md#phase-2-requirements-september-to-november-2026)). |
| cloud store | The organisation's shared copy of PACHA's store: folders at the storage provider it chooses, which hold every record and every medium ([D-225](decisions.md#phase-2-requirements-september-to-november-2026), [D-955](decisions.md#privacy-and-storage)). | An organisation shares one folder at its provider with each member, and the share is the invitation ([D-226](decisions.md#privacy-and-storage)). |
| record | A signed entry that states one act and never changes. A change is a newer record that supersedes it ([D-265](decisions.md#records-and-trust)). | An answer to a field is one record, and a correction is a second one. |
| Camtrap DP | The published data standard for camera-trap data, which PACHA's export writes ([D-083](decisions.md#phase-11-the-business-model-august-to-september-2026), [D-084](decisions.md#phase-11-the-business-model-august-to-september-2026)). | An exported dataset is a Camtrap DP package that other organisations read. |
| data sovereignty | The principle that data stay under the control of the country or organisation they come from, on storage it governs. | A regulator that bars uploads to foreign-controlled clouds leads an organisation to a national server for its cloud store ([D-225](decisions.md#phase-2-requirements-september-to-november-2026)). |
| subdomain | A part of what the organisation does. Learning Domain-Driven Design, Ch. 1, types it as core (what the organisation does differently), supporting (needed but simple) or generic (solved the same way everywhere). | The annotation workflow is core, the field register is supporting, and trusted time is generic. |
| bounded context | A part of the domain inside which one model and its words stay consistent (Learning Domain-Driven Design, Ch. 3). | Annotation, BC1, is one of PACHA's seven bounded contexts, and each is one module of the Python core ([D-1039](decisions.md#technology-of-the-modules)). |
| quality attribute | A property that the system must have beyond its functions, such as privacy or performance. The workbook of architecturally significant requirements (ASR) states each one with a code QA-n. | QA-0, privacy and location security, ranks above every other quality attribute. |
| constraint | A limit that the design must respect. The ASR workbook codes a technical constraint TC-n and a business constraint BC-n. | BC-3 allows no budget for infrastructure, licences or paid services. |
| code | A short identifier for a project item: D-n a decision, UC-n a use case, G-n a goal, I-n a success indicator. | [D-218](decisions.md#product-and-documents) is the decision that sets the delivery date. |
| OSI licence | A software licence approved by the Open Source Initiative, which lets anyone use, study, change and share the code. | Indicator I5 asks for an OSI licence, and PACHA's code is under Apache-2.0 ([D-282](decisions.md#product-and-documents)). |

## Why PACHA exists: labelling by hand does not scale

The first organisation holds about four terabytes of camera-trap photos and videos, labelled by hand in spreadsheets keyed by filename. Each row records the folder, the filename and the species. About a thousand photos at a time are split among four or five reviewers, nobody cross-verifies their answers, and a second person reviews only the outliers. The volume and the manual work limit how much of the corpus gets analysed.

Video is the hardest case. The most-used platforms process only the first frame of a video and discard the rest, so people inspect clips by hand and most of the video corpus stays unprocessed. The tools that Phase 1 tested also fall short in four ways:

- poor user experience;
- partial or absent video handling;
- uploads to foreign-controlled cloud infrastructure, which several of them require;
- no offline execution on ordinary Windows and Mac workstations.

Domain research adds a second problem: experts disagree with each other and with themselves over time, so one correction cannot count as final ([D-014](decisions.md#phase-11-the-business-model-august-to-september-2026)). PACHA replaces the single correction with the consensus rule ([D-272](decisions.md#consensus-and-review)).

The following goals state what PACHA is for. G-3 and G-4 come from domain research and not from client testimony, so they stay hypotheses until working software exists for the client to react to ([D-032](decisions.md#phase-11-the-business-model-august-to-september-2026), BC-7):

| Goal | Statement |
| --- | --- |
| G-1 | A small rotating group of volunteers annotates a season in a fraction of the manual time, with the machine proposing and a person disposing. |
| G-2 | What the experts verify is trustworthy enough to publish, and disagreement stays visible instead of averaged away. |
| G-3 | The dataset leaves the platform in a standard that other organisations and repositories read. |
| G-4 | The annotations become training data, so each season's work improves the next season's proposals. |
| G-5 | PACHA is publishable as open-source research software and usable by organisations beyond the first one. |

## Who uses PACHA: five roles and three outside parties

PACHA serves five roles inside an organisation. The following table gives what each role does in version 1.0:

| Role | What the person does |
| --- | --- |
| Coordinator | Imports media, makes annotation and review batches, assigns them by hand (PACHA proposes no distribution, [D-341](decisions.md#phase-2-requirements-september-to-november-2026)), records the people, sets the consensus rule and exports datasets. Only coordinators read exact places (QA-0). |
| Annotator | A volunteer or biologist who answers the fields of each sequence in an assigned batch, with the model's proposals shown. |
| Expert | The biologist. An expert's answer weighs 0.97 at the start ([D-940](decisions.md#consensus-and-review)). Experts review doubtful fields blind in review batches, accept or reject model evaluations and set each detector's detection threshold ([D-965](decisions.md#consensus-and-review)). |
| Specialist | A person invited for hard cases only, with an end date. A specialist's answer counts as an expert's. |
| ML practitioner | Configures and runs training and inference, generates dataset versions and triggers retraining. |

Three parties stand outside the roles. The following table gives each stake and how PACHA answers it:

| Party | Stake | How PACHA answers |
| --- | --- | --- |
| State environment regulator | Imagery must not reach foreign servers. | PACHA has no server of its own. Each organisation chooses its storage provider, and where data may not leave the country the cloud store is a national server ([D-225](decisions.md#phase-2-requirements-september-to-november-2026)). The trained model and the code are public, while the imagery stays on storage that the organisation controls. |
| Other conservation organisations | They want to use the software with a project space of their own. | Each organisation keeps its own cloud store at the provider it chooses and pays for, so the project provides only the software ([D-226](decisions.md#privacy-and-storage)). |
| Open-source community | Contributors want to improve the code or fork it. | The code is under Apache-2.0, so PACHA may use every component under that licence and stays open source ([D-282](decisions.md#product-and-documents)). |

The following diagram shows how the roles move a season of media through PACHA. The loop at the right is goal G-4:

```mermaid
flowchart LR
  A[Coordinator imports media and makes batches] --> B[Annotators answer sequences with proposals shown]
  B --> C[Consensus rule makes each field Final]
  C --> D[Experts review doubtful fields]
  C --> E[Coordinator generates a dataset version]
  E --> F[Export in Camtrap DP]
  E --> G[ML practitioner trains and evaluates a model]
  G --> H[Expert sets the model current]
  H -->|new proposals| B
```

## What version 1.0 includes and leaves out

The build starts with the main journey, end to end: import media (UC-14), take and annotate a batch (UC-01), the consensus rule, review a sequence (UC-16) and export the dataset (UC-11), with Synchronise (UC-10) underneath ([D-1071](decisions.md#repository-release-and-documents)). Phase 1.1 planned the Annotator first and training and inference one month later. [D-1071](decisions.md#repository-release-and-documents) replaces that order, and [D-218](decisions.md#product-and-documents) requires every use case by 16 November 2026.

The following table gives each scope item, its status and the decision behind it:

| Scope item | Status | Decision and reason |
| --- | --- | --- |
| Annotation of photos and videos, with proposals and the consensus rule | In | [D-1071](decisions.md#repository-release-and-documents) builds this journey first, end to end. |
| Photos in JPEG, PNG, TIFF, BMP, WebP and HEIC, and every video format that FFmpeg, an open-source media library, reads | In | [D-1048](decisions.md#technology-of-the-modules) gives each family of formats one reader behind one interface. A file that no reader opens is kept and marked unreadable, never dropped. |
| Fields beyond the species, such as count, behaviour, sex and life stage | In | The inception deck plans them first as fields that people answer, then as proposals once labels accumulate. TC-6 allows one current model for each field. |
| Inference with the current models on new media (UC-33) | In | [D-833](decisions.md#phase-2-requirements-september-to-november-2026) runs the current model over every card right after its import, so annotators see its proposals. |
| Training and evaluation of species classifiers (UC-29, UC-32) | In | G-4 needs each season's answers to train the next season's proposals. |
| Windows, macOS and Linux, with an interface in Spanish and English | In | TC-3 asks for one code base on three systems, and each person chooses a language ([D-466](decisions.md#phase-2-requirements-september-to-november-2026)). |
| Synchronisation through the organisation's cloud store | In | [D-579](decisions.md#privacy-and-storage) tests Google Drive and OneDrive. Other storages that rclone supports may work, untested. |
| Export in Camtrap DP | In | [D-196](decisions.md#phase-2-requirements-september-to-november-2026) rests the openness of the data on this export. |
| Field register read from Epicollect | In | [D-363](decisions.md#phase-2-requirements-september-to-november-2026) connects to Epicollect directly, and [D-676](decisions.md#privacy-and-storage) reads its exports but no Excel matrix. |
| Sound-only recordings | Out | [D-1052](decisions.md#technology-of-the-modules): annotating sound needs spectrograms, sound-recognition models and use cases of their own. |
| Training a detector | Out | [D-922](decisions.md#phase-2-requirements-september-to-november-2026): PACHA trains no detector in version 1. A detector trained elsewhere enters like any imported model (UC-28). |
| Excel matrices and earlier Excel records | Out | [D-676](decisions.md#privacy-and-storage): every organisation lays out its matrix differently, while an Epicollect export keeps one format per project. [D-682](decisions.md#phase-2-requirements-september-to-november-2026) leaves the earlier Excel records out, and people annotate those cards again in PACHA. |
| Plain-text sidecar labels | Out | [D-196](decisions.md#phase-2-requirements-september-to-november-2026): a sidecar holds only the current answer, so it would be a downgraded copy of the truth. |
| Bulk tagging of a filtered set | Out | [D-243](decisions.md#consensus-and-review): every sequence is answered on its own, because accuracy comes first and proposals already speed the work. |
| Live camera feed, hosted cloud platform and mobile app | Out | The inception deck excludes them. BC-3 also rules out a hosted platform, since it excludes any design with a running cost. |

## Subdomains: three core, eight supporting, eight generic

The Phase 1 subdomain map typed 13 subdomains with Learning Domain-Driven Design, Ch. 1: three core, two supporting and eight generic. Section 2 of the Phase 3 bounded context map keeps the three core subdomains and types 19 in all. Engineering effort follows the type. The team builds a core subdomain in-house with the best engineering, builds a supporting one simply or outsources it, and buys or adopts a generic one.

The following table gives each subdomain, its type, its context and its reason:

| Subdomain | Type | Context | Reason |
| --- | --- | --- | --- |
| Annotation workflow, with its consensus rule | Core | BC1 | Volunteers turn a season into data that experts trust, and the rule stays provisional until validated ([D-272](decisions.md#consensus-and-review)). |
| Synchronisation conflict policy | Core | BC2 | Many computers write one store in the organisation's own folder, with no server and no running cost ([D-370](decisions.md#records-and-trust)). |
| Andean-species classifier with its dataset | Core | BC3 | The organisation's labelled dataset is intellectual property that no competitor can buy. |
| Organisation and membership | Supporting | BC2 | Data entry with simple rules, and no product keeps members in the organisation's own folder. |
| Field register | Supporting | BC4 | Reading Epicollect5 is extract, transform and load work over a small registry. |
| Media custody | Supporting | BC5 | Import copies, fingerprints and groups files by a fixed interval ([D-260](decisions.md#phase-2-requirements-september-to-november-2026)). |
| Observation fields, species list and catalogue of individuals | Supporting | BC1 | Configuration entry. The core needs it, which does not make it core. |
| Data publication | Supporting | BC6 | Converts internal data into Camtrap DP and into the tables of camtrapR, an R package for camera-trap analysis ([D-084](decisions.md#phase-11-the-business-model-august-to-september-2026)). Other platforms export Camtrap DP too, so it gives no edge. |
| Survey analysis and reports | Supporting | BC6 | Computes established figures on request and stores none ([D-313](decisions.md#phase-2-requirements-september-to-november-2026)). |
| Background work, notices and pending work | Supporting | BC7 | Lists tasks and notices with a few simple states, and serves every other subdomain. |
| Measurement of the quality attributes | Supporting | BC7 | An append-only log of timings and counts, read against each scenario of the workbook. |
| Identity and file transport through the organisation's storage | Generic | BC2 | People sign in with storage accounts, and rclone, an open-source program, copies the files to and from cloud storage ([D-263](decisions.md#privacy-and-storage)). |
| Trusted time | Generic | BC2 | Public time-stamp authorities answer the same way for everyone. |
| Signing and hashing | Generic | BC2 | Libraries solve signatures and SHA-256 fingerprints ([D-581](decisions.md#records-and-trust), [D-584](decisions.md#phase-2-requirements-september-to-november-2026)). |
| Animal detection and tracking | Generic | BC3 | PACHA imports a public detector, and others use the same models the same way ([D-922](decisions.md#phase-2-requirements-september-to-november-2026)). |
| Package validation | Generic | BC6 | The standard's own validator decides conformance to Camtrap DP 1.0.2 (QA-7). |
| Field data collection | Generic | BC4 | The field team already logs visits in Epicollect5, which PACHA reads ([D-363](decisions.md#phase-2-requirements-september-to-november-2026)). |
| Remote compute | Generic | BC3 | The job queues of a high-performance computer (HPC), such as SLURM, take a script that PACHA writes ([D-477](decisions.md#phase-2-requirements-september-to-november-2026)). |
| Installation and self-update | Generic | BC7 | Installers and signed updates are solved problems ([D-592](decisions.md#phase-2-requirements-september-to-november-2026)). |

A landscape review in Phase 1 found mature open-source options for every generic subdomain. It found no annotation tool that ships hierarchical labelling, sequence propagation, a multi-tier reviewer workflow and offline operation together. That finding supports the core typing of the annotation workflow.

## How success is measured

The Phase 1 general view set six indicators of success, and Phase 1.1 kept them. The following table gives each indicator, its evidence and its status today:

| Code | Indicator | Evidence | Status today |
| --- | --- | --- | --- |
| I1 | Adoption by the first organisation | Its media are migrated, and its biologists use PACHA routinely. | PACHA imports the media and not the earlier Excel records ([D-682](decisions.md#phase-2-requirements-september-to-november-2026)). |
| I2 | Model in use | A shipped model runs inference, and people correct its predictions in PACHA. | Each job has one model in use. |
| I3 | Multi-machine annotation | Several annotators work from their own machines, and their labels pool for a training run. | Synchronisation through the cloud store carries the labels ([D-225](decisions.md#phase-2-requirements-september-to-november-2026)). |
| I4 | External adoption | At least one outside organisation installs and uses PACHA. | Unchanged. |
| I5 | Open-source release | An OSI licence, a public repository and installation documentation. | The repository has been public since 1 December 2026 ([ADR-0044](adr/0044-make-the-repository-public.md)). |
| I6 | Visibility | Stars, forks and external issues. | The repository is public, and until 1 June 2027 only its collaborators can open issues ([ADR-0044](adr/0044-make-the-repository-public.md)). |

The workbook adds measurable targets for three quality attributes. The following table gives each target:

| Attribute | Target |
| --- | --- |
| QA-0 privacy | Zero exact coordinates readable outside the coordinators' folder and the coordinators' computers, checked before every release. |
| QA-1 usability | A median disposition time under 5 seconds per sequence on a species-only batch of photographs, and at least three times faster than the same batch without proposals ([D-902](decisions.md#phase-2-requirements-september-to-november-2026)). A score of at least 68 on the System Usability Scale from at least twelve volunteers, with 80 as the target. |
| QA-3 portability | A coordinator at another organisation installs PACHA in under 30 minutes, with no administrator help, no graphics processor (GPU) and, on Windows and macOS, no command-line step. Inference runs on a processor at 30,000 images a day or more, so a season of 100,000 images finishes in about three days. |

Every measure that needs volunteers stays unmeasurable until the first working session, so the first session also sets the video half of QA-1 (BC-7).
