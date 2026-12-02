# Risks

## Overview

This page holds the 19 risks of PACHA, each with its likelihood, impact,
score, response and owner. Risk Storming found them
([D-1024](decisions.md#phase-3-domain-modelling-november-2026)), and an audit
scored each one a second time
([D-1035](decisions.md#the-model-and-how-it-is-reviewed)). Ten of them are
decisive: they decide
what is designed first. The schedule scores 9 of 9, and six of the ten
decisive risks sit in Synchronisation and membership, the module that holds
the cloud store. The architecture review reopened no ruling of the context map
([D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)
to
[D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)),
and Phase 5, the implementation, builds the main journey
with Synchronise underneath it
([D-1071](decisions.md#repository-release-and-documents)). Later decisions
change four rows: the
burn-up chart and the option of one more week for the schedule ([D-1102](decisions.md#repository-release-and-documents),
[D-1109](decisions.md#phase-5-implementation-november-2026)), the installers
built on GitHub's machines
([D-1104](decisions.md#repository-release-and-documents)), the rule for clock
cases ([D-1094](decisions.md#design-points-fixed-before-the-code)) and the plain
start screen ([D-1110](decisions.md#repository-release-and-documents)).

## Background

The following table defines each term this page relies on, with one example
from PACHA:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

| Term | Definition | Example |
| --- | --- | --- |
| Risk Storming | A workshop of 60 to 90 minutes in which 3 to 7 developers who know the architecture sketch its views, write risks alone, cluster and rank them, and agree mitigations (Design It!, Activity 35). | One architect and one AI developer ran its six steps to find the 19 risks. |
| design mindset | One of the four ways of thinking that Design It! introduces in Chapter 2: understand, explore, make and evaluate. An architect picks one to reduce a risk (Chapter 3). | R-02 takes the mindset Evaluate: experiments on a simulated cloud store. |
| bounded context | A part of the domain inside which one model and its words stay consistent (Learning Domain-Driven Design, Ch. 3). | Annotation is one of PACHA's seven bounded contexts, and each is one module of the Python core ([D-1039](decisions.md#technology-of-the-modules)). |
| context map | A drawing of the bounded contexts and the relations between them, each relation named by its integration pattern (Learning Domain-Driven Design, Ch. 4). | PACHA's map draws seven contexts, eight outside parties and 25 relations. |
| ruling | A choice that neither the book nor an earlier decision makes, prepared with its options for the project lead to decide. | Ruling R5 asked whether Media stays a context of its own, and the project lead took option 1 ([D-1040](decisions.md#technology-of-the-modules)). |
| conceptual model | The class diagram of the information a system keeps: its concepts, their attributes and the associations between them, without interface, storage or communication data. | PACHA's definitive conceptual model, version 4 of 10 November 2026, holds 118 concepts and 244 associations. |
| main journey | The path that the build delivers first, end to end: import media (UC-14), take and annotate a batch (UC-01), the consensus rule making answers Final, review a sequence (UC-16) and export the dataset (UC-11), with Synchronise (UC-10) underneath ([D-1071](decisions.md#repository-release-and-documents)). | R-01 builds the main journey first, each use case passing its tests before the next starts. |
| shared kernel | A small model that two or more bounded contexts build against together, kept to what crosses their boundaries (Learning Domain-Driven Design, Ch. 4). | PACHA's shared kernel holds the record envelope, the verdict, the typed identifiers and the read-only views ([D-1038](decisions.md#technology-of-the-modules)). |
| variant | Another way to reach the goal of a use case, numbered Vn after the main flow. | UC-01 V1: an expert takes a review batch. |
| exception | A case, numbered En, in which a step of a use case cannot succeed as written. | UC-01 E1: the annotator already holds an unfinished assignment of the same kind, so PACHA gives no second batch. |
| cloud store | The organisation's shared copy of PACHA's store: folders at the storage provider it chooses, such as Google Drive, that hold every record and every medium ([D-225](decisions.md#phase-2-requirements-september-to-november-2026), [D-955](decisions.md#privacy-and-storage)). | An organisation's cloud store is three folders: the shared folder, the coordinators' folder and a third folder for restricted fields ([D-955](decisions.md#privacy-and-storage)). |
| record file | A JSON Lines file of records that a computer signs with its key and two time-stamp authorities stamp; it is uploaded once and never changed ([D-581](decisions.md#records-and-trust)). | Each exchange packs the new records of a folder into one record file, named by its upload day, time, key and a counter ([D-582](decisions.md#phase-2-requirements-september-to-november-2026)). |
| notary stamp | A signed time certificate from an outside time-stamp authority; the later of a record file's two stamps fixes when the file arrived (TC-16). | Two notaries stamp every record file, so no computer's own clock decides anything ([D-371](decisions.md#records-and-trust)). |
| outbox | The place on a computer's disk where new records wait, in order, until they are sent to the cloud store ([D-370](decisions.md#records-and-trust)). | While the cloud store refuses writes, an annotator's answers, flags and messages wait in the outbox ([D-594](decisions.md#phase-2-requirements-september-to-november-2026)). |
| coordinators' folder | The folder of the cloud store that only coordinators open; it holds the exact coordinates (QA-0). | On a shared drive, only the coordinators are members of the drive, because every member opens every folder in it ([D-878](decisions.md#phase-2-requirements-september-to-november-2026)). |
| access check | The comparison, at every synchronisation of a coordinator's computer, of who can open each folder with who should (QA-0). | A coordinator's computer reads who can open each folder from the storage itself, read-only, through the Drive API and Microsoft Graph ([D-595](decisions.md#phase-2-requirements-september-to-november-2026)). |
| shared drive | A Google Drive space that belongs to an organisation instead of one person; it holds at most 500,000 items, trash included ([D-890](decisions.md#phase-2-requirements-september-to-november-2026)). | PACHA warns every coordinator when the shared drive reaches 80 percent of its limit ([D-890](decisions.md#phase-2-requirements-september-to-november-2026)). |
| storage client | The registration in the storage's console through which PACHA reaches people's storage ([D-772](decisions.md#phase-2-requirements-september-to-november-2026)). | Each organisation registers its own storage client, guided step by step by PACHA, and its members receive it through a join code ([D-772](decisions.md#phase-2-requirements-september-to-november-2026)). |
| Google client | The storage client registered in Google's console, which signs people in to Drive. | The founder publishes the organisation's Google client, because a client left in testing mode ends each person's access after seven days ([D-772](decisions.md#phase-2-requirements-september-to-november-2026)). |
| consensus rule | The weighted vote on the answers to a field, which makes the field Final when its leading option leads far enough and at least three people agree ([D-272](decisions.md#consensus-and-review), TC-12). | Its defaults give an annotator a reliability of 0.80 and an expert 0.97, with a target of 0.95 ([D-291](decisions.md#phase-2-requirements-september-to-november-2026)). |
| sensitive species | A species on the coordinators' sensitive list, by default one that the organisation's table lists as vulnerable or worse on the IUCN list or the country's list (QA-0, [D-946](decisions.md#phase-2-requirements-september-to-november-2026)). | [D-948](decisions.md#phase-2-requirements-september-to-november-2026) measures the experts' workload on 1,000 validation sequences before the strict rule for a sensitive species is coded. |
| HPC | A high-performance computer: a cluster that runs large jobs from a queue, often without a screen ([D-477](decisions.md#phase-2-requirements-september-to-november-2026)). | A university cluster is an HPC, which PACHA reaches only through a job kit. |
| job kit | The bundle that an ML practitioner copies to an HPC: an .sbatch script, the job sheet and a lock file of exact package versions ([D-477](decisions.md#phase-2-requirements-september-to-november-2026), S3 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The kit's script trains on the HPC and writes the model into a folder named after its run, with the run's identifier and checksums ([D-479](decisions.md#phase-2-requirements-september-to-november-2026)). |
| control photo | A photo of the camera's screen, or of a phone showing the time, taken at installation, at each revision and at retrieval; it lets anyone measure the camera clock's error later ([D-1086](decisions.md#design-points-fixed-before-the-code)). | At a revision, the team takes the control photo after it corrects the clock ([D-1036](decisions.md#the-model-and-how-it-is-reviewed)). |
| arrival photo | The last file a camera recorded before a visit's control photo, which often shows the team arriving ([D-1036](decisions.md#the-model-and-how-it-is-reviewed)). | When a visit carries no answer on the clock, import reads the clock's error from the arrival photo (UC-14 E19). |

<!-- markdownlint-enable MD013 -->

A code with a hyphen, R-01 to R-19, names a risk. A code without one, such as
R5, names a ruling of the context map. The project lead decided the eight
rulings of the map on 10 November 2026, each as recommended ([D-1037](decisions.md#the-model-and-how-it-is-reviewed)).

## Risk Storming found the risks with a team of two

Design It!, Activity 35, describes Risk Storming for 3 to 7 developers. PACHA's
team has two members, so one architect and one AI developer ran its six steps
on three existing views: the quality attributes, the bounded context map and
the use cases. Each risk reads as a condition followed by a consequence that
the condition might cause (Design It!, Chapter 3). Seven of the ten decisive
risks start from a condition in the brief that requested the assessment, R-04
and R-06 come from the documents, and the audit added R-18.
[D-1024](decisions.md#phase-3-domain-modelling-november-2026) sets no
review of the assessment by the project lead, so the audit of 10 November 2026
stands in for the discussion
([D-1035](decisions.md#the-model-and-how-it-is-reviewed)). Each response is one
of the five
responses of Design It!, Chapter 3, and applies one of its four design
mindsets.

## Six of the ten decisive risks sit in Synchronisation and membership

Synchronisation and membership holds the cloud store, so most of the risks
that depend on a storage provider land there. Field register and Publication
and analysis carry no risk. The following diagram places each risk in a module
or in the whole project:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

```mermaid
flowchart LR
  P["PACHA"]
  ALL["Whole project<br/>R-01 R-03 R-10<br/>R-12 R-18 R-19"]
  BC1["Annotation<br/>R-08 R-11"]
  BC2["Synchronisation<br/>and membership<br/>R-02 R-04 R-05<br/>R-06 R-07 R-09<br/>R-16 R-17"]
  BC3["Models and datasets<br/>R-15"]
  BC5["Media<br/>R-14"]
  BC7["Desktop shell<br/>R-13"]
  P --> ALL
  P --> BC1
  P --> BC2
  P --> BC3
  P --> BC5
  P --> BC7
```

<!-- markdownlint-enable MD013 -->

## A score is likelihood times impact

Design It! rates exposure as high, medium or low and gives no formula. This
page multiplies a likelihood of 1 to 3 by an impact of 1 to 3, so a score runs
from 1 to 9. The following table defines the levels:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

| Level | Likelihood: the consequence happens if nothing more is done | Impact: the consequence, if it happens |
| --- | --- | --- |
| High (3) | The documents or the arithmetic already show it, or it needs no further event. | A Highest or High priority scenario fails and forces a redesign, a harm cannot be undone, or the delivery of 16 November is missed. |
| Medium (2) | The consequence needs one more event, and no source says whether that event will occur. | A scenario's measure is missed and a fix inside one area restores it, so the design stands. |
| Low (1) | The consequence needs two unrelated events, or the sources show the event is unlikely. | A setting changes or the work waits, and nothing is reworked. |

<!-- markdownlint-enable MD013 -->

The time frame of a risk is the first moment its consequence can appear:
before delivery, in the first weeks of use, or later. Equal scores are ordered
by time frame, then by impact, then by the order of writing.

## The schedule scores 9, six risks score 6 and three score 4

The following table gives the ten decisive risks, in the order of score. The
mindset column names the design mindset of the response:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

| ID | Risk: condition; might consequence | Likelihood | Impact | Score, time frame | Response and first step | Mindset | Owner |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-01 Schedule | Delivery is due on 16 November 2026 ([D-218](decisions.md#product-and-documents)), and Phase 5 must still finish the design and code the 49 use cases ([D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)); might leave use cases that do not work on that date. | High: Phase 2 only specified the 49 use cases, with 306 variants and 379 exceptions ([D-1020](decisions.md#phase-2-requirements-september-to-november-2026)). The estimate of agent usage covers the main journey by that date ([D-1073](decisions.md#repository-release-and-documents)). | High: BC-1 makes 16 November the latest date, and the client was told an earlier one. | 9, before delivery | Reduce the impact: time-box Phase 5, with a full contract per command and a short one per query (Object-Oriented Analysis and Design for Information Systems, Ch. 12). Build the main journey first, each use case passing its tests before the next starts, and give the project lead a daily list of failing use cases and a burn-up chart ([D-1071](decisions.md#repository-release-and-documents), [D-1102](decisions.md#repository-release-and-documents)). | Make | Project lead |
| R-02 Synchronisation | Synchronisation runs on a protocol of PACHA's own with no server to arbitrate, and UC-10 holds 38 variants and exceptions, the most of any use case; might leave two computers in different states, or lose an act, silently. | Medium: no production code runs its 38 cases yet, while the prototype runs 300 random scenarios ([D-585](decisions.md#records-and-trust)). | High: QA-4 is a High priority scenario, and a silent merge of two annotators' work would defeat the architecture. | 6, before delivery | Reduce the probability: build the simulated cloud store and its random-history tests first, then Synchronise against them, and last the weekly bundle that lets a new computer receive a season faster ([D-596](decisions.md#phase-2-requirements-september-to-november-2026)). Run the same cases through rclone on a local folder before any test on real Drive or OneDrive. | Evaluate | AI developer |
| R-03 Unreviewed code | The project lead does not review the code, and the AI developer writes both code and tests; might ship a defect that both share, such as a misread exception flow, with no reader or failing test to flag it. | Medium: each flow's scenario starts its test ([D-412](decisions.md#phase-2-requirements-september-to-november-2026)), but ten use cases closed without a review round ([D-994](decisions.md#phase-2-requirements-september-to-november-2026)). | High: the code carries QA-0, and a leaked location can cost an animal its life. | 6, before delivery | Reduce the probability: write each test from its flow's scenario and watch it fail before the code exists. The coordinate scan of QA-0 and the tamper suite of QA-4 gate every release ([D-605](decisions.md#phase-2-requirements-september-to-november-2026)), Opus 5.5 reviews every pull request ([D-1072](decisions.md#phase-5-implementation-november-2026)), and a list of tests per flow lets the project lead check coverage without reading code. | Make | AI developer |
| R-18 Reopening a ruling of the map | The project lead took the recommended option in all eight rulings of the map ([D-1037](decisions.md#the-model-and-how-it-is-reviewed)) and may reopen any; might start the build on a toolkit or a boundary that a reopened ruling changes. | Medium: a reopening after the build starts needs one more event. [D-1046](decisions.md#technology-of-the-modules) and [D-1049](decisions.md#technology-of-the-modules) changed two rulings within 32 minutes of the rulings, before the build. | High: a changed toolkit or boundary reworks every module, and the delivery date is fixed (BC-1). | 6, before delivery | Reduce the probability: the architecture review of 10 November 2026 reopened no ruling ([D-1056](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) to [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and the project lead receives the C4 diagrams of the architecture as a tour in the pair format ([D-1079](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1080](decisions.md#the-model-and-how-it-is-reviewed)). The shared kernel and Synchronisation and membership are built first, after the second audit ([D-1081](decisions.md#repository-release-and-documents)). | Evaluate | Project lead |
| R-04 Access check | The access check was tested only on the project lead's own Drive ([D-595](decisions.md#phase-2-requirements-september-to-november-2026)), and the organisation's archive sits on a shared drive; might miss a link open to anyone or a member who can open the coordinators' folder. | Medium: [D-595](decisions.md#phase-2-requirements-september-to-november-2026) left the shared drive untouched, and OneDrive business accounts are untested ([D-579](decisions.md#privacy-and-storage)). | High: QA-0 ranks above every other attribute ([D-355](decisions.md#privacy-and-storage)), and no later fix undoes a leaked location. | 6, first weeks of use | Remove the condition: test the check on a shared drive set up as [D-878](decisions.md#phase-2-requirements-september-to-november-2026) decided: the coordinators as its only members, one other member on the shared folder alone, and a link open to anyone on that folder. Repeat the test on a OneDrive business account, and keep the coordinate scan of QA-0 as the second barrier. | Evaluate | Project lead |
| R-06 Google client | Each organisation on Drive must create its own Google client by hand in Google's console ([D-772](decisions.md#phase-2-requirements-september-to-november-2026)), and an unverified storage client admits at most 100 new people over its life; might lock volunteers out of the cloud store. | Medium: the guide has the founder publish the client, because a client left in testing mode ends each person's access after seven days ([D-772](decisions.md#phase-2-requirements-september-to-november-2026)). The guide rests on Google's console pages, and Google is retiring rclone's shared client in 2026 ([D-480](decisions.md#phase-2-requirements-september-to-november-2026)). | High: without a working client nobody signs in to the cloud store. | 6, first weeks of use | Reduce the probability: the project lead walks the guide once as the founder would, on the organisation's Google account, and notes whether it is a Google Workspace account, for which an internal client has neither limit ([D-772](decisions.md#phase-2-requirements-september-to-november-2026)). The AI developer repairs each step where the guide stalls. | Evaluate | Project lead |
| R-09 Item limit | A Google shared drive holds at most 500,000 items, and a season brings from 100,000 to about 390,000 files ([D-890](decisions.md#phase-2-requirements-september-to-november-2026)); might fill the organisation's drive within two seasons and stop every act that the outbox does not hold ([D-594](decisions.md#phase-2-requirements-september-to-november-2026)). | Medium: the first season fits only if little else sits in the drive, and a season's file count is known only as a range ([D-892](decisions.md#phase-2-requirements-september-to-november-2026)). | High: a full cloud store refuses every other act ([D-594](decisions.md#phase-2-requirements-september-to-november-2026)), and Q185 leaves open how the cloud store spans drives. | 6, first weeks of use | Push out the time frame: count the items in the shared drive before the first import, and decide Q185 before the second season: one shared drive per year or per survey. The 80 percent alert of [D-890](decisions.md#phase-2-requirements-september-to-november-2026) is the trigger if the decision slips. | Explore | Project lead |
| R-05 Where the data may live | PACHA 1.0 synchronises through Google Drive or OneDrive ([D-579](decisions.md#privacy-and-storage)), and the supervisor has not answered whether the national data-protection law lets the data live there (O-36); might force a national server after the build. | Medium: the client said that the national environment ministry and the protected areas cannot upload camera-trap data to foreign servers (Q83), and the organisation already keeps 40 to 50 percent of its collection on Drive. | Medium: TC-7 keeps the storage behind rclone and names a national server, so the design stands. Sign-in, access check and fingerprint are reworked, because [D-579](decisions.md#privacy-and-storage) tested only Drive and OneDrive. | 4, first weeks of use | Remove the condition: send the supervisor the question in writing now, with the choice that depends on the answer: keep Drive and OneDrive, or point the cloud store at a national server through rclone. Until the answer comes, keep level two of the sync tests, on a local folder, in every release gate ([D-585](decisions.md#records-and-trust)). | Understand | Project lead |
| R-07 Upload time | The upload rate was measured through rclone's shared Google client ([D-568](decisions.md#phase-2-requirements-september-to-november-2026)), and each organisation now registers its own client ([D-772](decisions.md#phase-2-requirements-september-to-november-2026)); might make a season of 390,000 files take longer to reach the annotators than the 5.3 days that [D-892](decisions.md#phase-2-requirements-september-to-november-2026) plans. | Medium: UC-14 asks for a new measure with the organisation's own client, and no source gives its rate. At the measured 0.98 files per second, 390,000 files need about 110 hours, under 5.3 days. | Medium: [D-892](decisions.md#phase-2-requirements-september-to-november-2026) limits the 8 hours of QA-6 to import and grouping, and UC-50 shows the days left, so the wait is planned and visible. | 4, first weeks of use | Remove the condition: the project lead re-measures the rate with the organisation's own Google client at 8 and 16 transfers, as [D-568](decisions.md#phase-2-requirements-september-to-november-2026) did for downloads. The AI developer then writes the measured rate into QA-6 and TC-15 of the quality attributes page. | Evaluate | Project lead |
| R-08 Consensus defaults | The consensus rule ships with recommended defaults ([D-692](decisions.md#phase-2-requirements-september-to-november-2026)), and [D-272](decisions.md#consensus-and-review) keeps the rule provisional until validated; might make fields Final on wrong answers, or send the experts more fields than they can read. | Medium: the defaults come from published projects ([D-291](decisions.md#phase-2-requirements-september-to-november-2026)), and no source says whether they fit the organisation's species. BC-7 allows no validation set before delivery. | Medium: QA-8 re-derives every state under a changed rule within an hour and alters no history, and each export names the rule version (TC-12). | 4, first weeks of use | Reduce the impact: ship the defaults as recommendations with the preview of UC-37, and build the validation report of UC-47 so that the first 1,000 expert-confirmed sequences test the rule. No such set exists before delivery, so the project lead decides whether the strict rule for a sensitive species ships before [D-948](decisions.md#phase-2-requirements-september-to-november-2026) measures the experts' workload. | Evaluate | AI developer |

<!-- markdownlint-enable MD013 -->

## Nine further risks score 4 or less

The following table gives the nine further risks. Each row ends with its
response and its owner:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

| ID | Risk: condition; might consequence | Likelihood | Impact | Score, time frame | Response and first step | Owner |
| --- | --- | --- | --- | --- | --- | --- |
| R-10 Three platforms | PACHA ships from one code base to Windows, macOS and Linux, each with its own packaging, signing and testing path ([D-189](decisions.md#phase-2-requirements-september-to-november-2026)); might ship an installer that fails on a volunteer's computer. | Medium: [D-585](decisions.md#records-and-trust) requires the sync tests on all three systems, and the macOS tests still run only a few times a week, though they have cost nothing since the repository went public ([ADR-0044](adr/0044-make-the-repository-public.md)). macOS gets a free ad hoc signature, because a notarised installer needs a paid account that BC-3 excludes ([D-1075](decisions.md#repository-release-and-documents)). | Medium: QA-3 protects installability, since a client's attempt to install an existing tool failed ([D-189](decisions.md#phase-2-requirements-september-to-november-2026)). A failure on one platform leaves the other two working. | 4, before delivery | Reduce the probability: a version tag builds every installer on GitHub's machines ([D-1104](decisions.md#repository-release-and-documents)), and the installer and the sync tests run on each platform for every release ([D-585](decisions.md#records-and-trust)). | AI developer |
| R-19 Models nobody reviews | The project lead reviews neither the conceptual model nor the system sequence diagrams, and the AI developer wrote both; might carry a wrong concept or operation into the Phase 5 contracts unseen. | Medium: the check of the system sequence diagrams finds no step where they and the operations catalog differ on the number of arguments, and 32 events that change data without a command. | Medium: the contracts of one module are reworked, and the design stands. | 4, before delivery | Reduce the probability: agents audit the model, the operations and the diagrams against the books and the use cases, and each proven finding is applied before Phase 5 ([D-1035](decisions.md#the-model-and-how-it-is-reviewed), [D-1053](decisions.md#the-model-and-how-it-is-reviewed), [D-1081](decisions.md#repository-release-and-documents)). | AI developer |
| R-11 Volunteer usability | No volunteer has used PACHA, and BC-7 allows no client validation before working software exists; might ship an interface that volunteers cannot use at the speed QA-1 asks, a median under 5 seconds per sequence. | Medium: the prototype shows the screen of every flow ([D-409](decisions.md#phase-2-requirements-september-to-november-2026)), and every measure that needs volunteers waits for the first session (BC-7). | Medium: QA-1 is a High priority scenario, and the fix lies in the interface, so the architecture stands. | 4, first weeks of use | Reduce the impact: hold the first volunteer session right after delivery, and read seconds per sequence from the measurement log ([D-311](decisions.md#phase-2-requirements-september-to-november-2026), IFR-10). | Project lead |
| R-14 Two clock cases at a visit | Two cases at a visit stay for the import: control photos taken with a phone, and a file recorded after the clock's correction ([D-1036](decisions.md#the-model-and-how-it-is-reviewed)); might miss a clock's error, so that import confirms a wrong time. | Medium: each case needs one event at a visit, and no source says how often either occurs. Without the visit's answers on the clock, import reads the error from the arrival photo (UC-14 E19), and a visit whose team answers them avoids both cases ([D-1036](decisions.md#the-model-and-how-it-is-reviewed)). | Medium: the wrong time reaches the analysis, because [D-981](decisions.md#phase-2-requirements-september-to-november-2026) covers only the nights that import cannot rebuild. The fix lies inside the import contract, so the design stands. | 4, first weeks of use | Reduce the probability: import finds the arrival photo itself: the card's last file when the control photos came from a phone, otherwise the last file before the jump that the correction leaves between two files ([D-1094](decisions.md#design-points-fixed-before-the-code)). The rule ships only after a test on real cards, with the coordinator's pick (UC-14 E4) as fallback, and UC-14 E19 still asks the coordinator when the photo lies beyond the tolerance. | AI developer |
| R-12 Open licences | The code's copyright line needs PACHA's rights holder ([D-282](decisions.md#product-and-documents), Q175), and the start screen proposes a photo that the client has not cleared (Q180); might delay the archived release or force the picture out of it. | Medium: the answers come by email with no date, Q175 has waited since 29 September 2026, and four model weights wait for a licence check (Q139). | Medium: BC-4 makes the archived release a deliverable, and [D-849](decisions.md#phase-2-requirements-september-to-november-2026) already keeps models of unknown licence local. | 4, later | Remove the condition: ask the supervisor to name the rights holder (Q175), as [D-1065](decisions.md#repository-release-and-documents) asked before the repository went public on 1 December 2026 ([ADR-0044](adr/0044-make-the-repository-public.md)). The start screen stays plain until the client grants the photo in writing ([D-1110](decisions.md#repository-release-and-documents)). | Project lead |
| R-13 Power cuts | The country of use has power cuts, and after one an import, an inference or a backup waits interrupted until the person retries it (UC-50, [D-577](decisions.md#records-and-trust)); might stop the first season's import for hours and delay the first batches. | High: power cuts are a given, and an import runs for hours (QA-6). | Low: no act is lost (QA-4), and the retry continues from the last finished file (UC-50). | 3, first weeks of use | Accept: UC-50 lists the interrupted task and Retry continues it, and the sync tests include power cuts ([D-577](decisions.md#records-and-trust)). | AI developer |
| R-15 Machine for heavy work | Models run on a laptop with no graphics card (TC-4), and the job kit's route to the university's supercomputer is not confirmed (Q172); might leave training and whole-batch runs without a machine that can read the cloud store. | Medium: [D-479](decisions.md#phase-2-requirements-september-to-november-2026) gives a fallback when only the login node reaches the internet, and the cluster operator's answer is open. | Low: annotation and the run after each card need no supercomputer ([D-833](decisions.md#phase-2-requirements-september-to-november-2026)), and a GPU workstation can also run the job (TC-13). | 2, later | Remove the condition: ask the supervisor and the cluster operator the question of Q172, and meanwhile run heavy work on a GPU workstation, a full installation of PACHA that needs no kit (S4 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | Project lead |
| R-17 Outage and the outbox | PACHA works online, and only answers, flags and messages wait in the outbox during an outage ([D-370](decisions.md#records-and-trust)); might block a coordinator's batches, assignments and configuration for as long as the connection is down. | Medium: assumption A-3 says a lost connection returns within about a day, and no measure of the organisation's connection exists. | Low: the outbox sends the waiting answers in order within 10 minutes of the return (QA-2), and no act is lost ([D-370](decisions.md#records-and-trust)). | 2, later | Accept: the outbox bridges a short outage by design ([D-370](decisions.md#records-and-trust)). | AI developer |
| R-16 Free notaries | Two free time-stamp authorities stamp every record file, and their service rests on the operators' goodwill with no contract (TC-16); might stop answering, so that files stay marked stamp pending and count only provisionally. | Low: a file is stamp pending only while no notary answers, and [D-371](decisions.md#records-and-trust) lists four backups behind the two authorities. Nine free authorities granted stamps on 3 October 2026 (TC-16). | Low: after a day without stamps every coordinator is told, and a coordinator's computer witnesses the file ([D-599](decisions.md#phase-2-requirements-september-to-november-2026), [D-602](decisions.md#phase-2-requirements-september-to-november-2026)). | 1, later | Accept: the design carries it ([D-597](decisions.md#phase-2-requirements-september-to-november-2026)), and an organisation may add a paid notary in its settings ([D-599](decisions.md#phase-2-requirements-september-to-november-2026)). | AI developer |

<!-- markdownlint-enable MD013 -->

## Seven of the 19 risks score 6 or more

The following matrix places every risk by likelihood and impact. Each cell
gives its score and the risks that carry it:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

| Impact | Low likelihood | Medium likelihood | High likelihood |
| --- | --- | --- | --- |
| High (3) | none | Score 6: R-02, R-03, R-04, R-06, R-09, R-18 | Score 9: R-01 |
| Medium (2) | none | Score 4: R-05, R-07, R-08, R-10, R-11, R-12, R-14, R-19 | none |
| Low (1) | Score 1: R-16 | Score 2: R-15, R-17 | Score 3: R-13 |

<!-- markdownlint-enable MD013 -->

## Four rows follow a later decision

The following decisions came after the frozen assessment and changed a row.
The later decision governs:

- R-01: the project board draws a burn-up chart
  ([D-1102](decisions.md#repository-release-and-documents)), and the project
  lead
  may ask for one more week if the price does not fit ([D-1109](decisions.md#phase-5-implementation-november-2026)).
- R-10: every installer is built on GitHub's machines, which replaces the
  Windows build on the project lead's laptop
  ([D-1104](decisions.md#repository-release-and-documents) changes
  [D-1075](decisions.md#repository-release-and-documents)).
- R-12: the start screen stays plain until the client grants the photo ([D-1110](decisions.md#repository-release-and-documents)),
  and the rights holder is still unnamed, though the repository went public
  on 1 December 2026 ([ADR-0044](adr/0044-make-the-repository-public.md)).
- R-14: the import finds the arrival photo itself, and the rule ships only
  after a test on real cards ([D-1094](decisions.md#design-points-fixed-before-the-code)).

## Six actions need the project lead now

Phase 5 builds the main journey first, with Synchronise underneath it
([D-1071](decisions.md#repository-release-and-documents)), in the order of the
tables above, and any ruling of the map may still
reopen (R-18). The following actions need the project lead and can start now:

- Send the supervisor the question about where the data may live (R-05).
- Name a shared drive set up as
  [D-878](decisions.md#phase-2-requirements-september-to-november-2026) decided,
  and test the access check on it
  (R-04).
- Walk the founding guide once on the organisation's Google account (R-06).
- Measure the upload rate again with the organisation's own Google client
  (R-07).
- Count the items now in the organisation's shared drive (R-09).
- Decide whether the strict rule for a sensitive species ships before its
  measure (R-08).

Source and currency: risk assessment version 4 of 11 November 2026, rechecked
against the decisions to [D-1080](decisions.md#the-model-and-how-it-is-reviewed)
with no score changed ([D-1081](decisions.md#repository-release-and-documents)),
and the
decisions to [D-1110](decisions.md#repository-release-and-documents) for the
four rows above.
