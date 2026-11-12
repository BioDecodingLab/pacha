# Quality attributes and constraints

## Overview

This page holds the ten quality attributes of PACHA, each with a scenario and
a response measure that a test can check, and the constraints that the design
may not violate. Privacy and location security ranks above every other
attribute: when two conflict, privacy wins, because a leaked location can cost
an animal its life and no later fix undoes it (D-355). PACHA works online and
keeps a person's answers in an outbox during a short outage (D-370). Decisions
taken after approval add constraints: Rust implements three loops so that each
rule exists once (D-1046), the window runs in Electron over a local Python
service (D-1049), and every screen meets WCAG 2.2 level AA (D-1106). A measure
marked provisional is a straw man that the first measurement replaces.

## Background

The following table defines each term this page relies on, with one example
from PACHA:

<!-- markdownlint-disable MD013 -->

| Term | Definition | Example |
| --- | --- | --- |
| quality attribute | A property the system must have beyond its functions, such as privacy or performance. | QA-0, privacy and location security, ranks above every other quality attribute. |
| quality attribute scenario | A quality requirement in six parts (source, stimulus, artifact, environment, response, response measure) so that a test can check it (Design It!, Ch. 5). | QA-9: a volunteer starts an import and leaves, and every operation longer than 5 seconds appears in Follow background work within 1 second. |
| technical constraint | A design decision fixed in advance about the technology or the way the software runs, which the architecture may not violate (Design It!, Ch. 5). | TC-1: PACHA runs on the person's computer, and no component depends on a foreign server at run time. |
| business constraint | A design decision fixed in advance by the business, such as time, budget or team, which the architecture may not violate (Design It!, Ch. 5). | BC-1: PACHA is delivered by 16 November 2026 at the latest. |
| straw man | A provisional number proposed to start a conversation, replaced once it is measured (Design It!, Activity 9). | QA-6 is provisional in every part, its 8 hours for import and grouping included, because no published benchmark gives these numbers. |
| System Usability Scale (SUS) | A ten-item questionnaire that scores how usable people find a system, from 0 to 100. | QA-1 asks for a score of at least 68 from at least twelve volunteers, with 80 as the target. |
| record file | A JSON Lines file of records that a computer signs with its key and two time-stamp authorities stamp; it is uploaded once and never changed (D-581). | Each exchange packs the new records of a folder into one record file, named by its upload day, time, key and a counter (D-582). |
| outbox | The place on a computer's disk where new records wait, in order, until they are sent to the cloud store (D-370). | While the cloud store refuses writes, an annotator's answers, flags and messages wait in the outbox (D-594). |
| cloud store | The organisation's shared copy of PACHA's store: folders at the storage provider it chooses, such as Google Drive, that hold every record and every medium (D-225, D-955). | An organisation's cloud store is three folders: the shared folder, the coordinators' folder and a third folder for restricted fields (D-955). |
| coordinators' folder | The folder of the cloud store that only coordinators open; it holds the exact coordinates (QA-0). | On a shared drive, only the coordinators are members of the drive, because every member opens every folder in it (D-878). |
| notary stamp | A signed time certificate from an outside time-stamp authority; the later of a record file's two stamps fixes when the file arrived (TC-16). | Two notaries stamp every record file, so no computer's own clock decides anything (D-371). |
| consensus rule | The weighted vote on the answers to a field, which makes the field Final when its leading option leads far enough and at least three people agree (D-272, TC-12). | Its defaults give an annotator a reliability of 0.80 and an expert 0.97, with a target of 0.95 (D-291). |
| sensitive species | A species on the coordinators' sensitive list, by default one that the organisation's table lists as vulnerable or worse on the IUCN list or the country's list (QA-0, D-946). | D-948 measures the experts' workload on 1,000 validation sequences before the strict rule for a sensitive species is coded. |
| generalised position | A location rounded to about 1 km, or to about 11 km at a station protected for a sensitive species; everyone who is not a coordinator sees locations only this way (QA-0). | A public map places a camera at a protected station within about 11 km of its true place. |
| Camtrap DP | The published data standard for camera-trap data, which PACHA's export writes (D-083, D-084). | A deployment's cameraHeight, cameraTilt and cameraHeading keep their Camtrap DP names (D-084). |
| anticorruption layer | A translation layer that keeps an outside system's model out of a context's own model (Learning Domain-Driven Design, Ch. 4). | Models and datasets maps each category of a public model onto the organisation's species before the model is registered. |
| HPC | A high-performance computer: a cluster that runs large jobs from a queue, often without a screen (D-477). | A university cluster is an HPC, which PACHA reaches only through a job kit. |
| job kit | The bundle that an ML practitioner copies to an HPC: an .sbatch script, the job sheet and a lock file of exact package versions (D-477, S3 of D-1061). | The kit's script trains on the HPC and writes the model into a folder named after its run, with the run's identifier and checksums (D-479). |

<!-- markdownlint-enable MD013 -->

## Twelve scenarios cover ten quality attributes

QA-0 leads the table because it ranks above every other attribute (D-355).
The other attributes follow in order, one scenario each, except data integrity
(QA-4) and modifiability (QA-8), which have two (D-605, D-222). Priority is
High where an unmet scenario would force a redesign. The following table gives
each scenario with its response measure:

<!-- markdownlint-disable MD013 -->

| ID | Attribute | Scenario | Response measure | Priority |
| --- | --- | --- | --- | --- |
| QA-0 | Privacy and location security | Someone without the coordinator role, or anyone who holds a volunteer's storage access or laptop, tries to learn where a camera or a sensitive species is. The same person tries to change the configuration. | Zero exact coordinates readable outside the coordinators' folder and computers, checked by an automatic scan before every release. Every output for non-coordinators uses generalised positions (about 11 km for sensitive species, about 1 km for the rest), and shared media carry zero GPS metadata. | Highest |
| QA-1 | Usability | An annotator works through a batch on the reference configuration (TC-4), with proposals already shown, and accepts, corrects, rejects or flags each sequence. | Median disposition time under 5 seconds per sequence in a species-only batch, at least three times faster than the same batch without proposals (D-902). SUS score of at least 68 from at least twelve volunteers, with 80 as the target. | High |
| QA-2 | Tolerance to connection loss | A connection drops for up to a day while a person annotates, then returns. | No answer is lost: answers, flags and messages wait in the outbox and all go out within 10 minutes of the return. Every record is checked on arrival, and every computer reaches the same verdict on it. | Medium |
| QA-3 | Portability | A coordinator at another organisation installs PACHA on a clean machine at the reference configuration, with no administrator help and no GPU. | Installation takes under 30 minutes, with no command-line step on Windows and macOS. Inference on a CPU reaches 30,000 images a day or better, so a 100,000-image season ends unattended within about three days. | High |
| QA-4 (power cut) | Data integrity and durability | The machine loses power or is killed during annotation, and the person restarts. | Zero committed observations lost and zero corruption across at least fifty forced terminations under write load (D-577). Every exported record's checksum matches its ingested source, and the disposition history of every observation survives. | High |
| QA-4 (tampering) | Data integrity and durability | Someone with edit rights on the shared folder, or with a volunteer's access or laptop, alters, forges, deletes, reorders, resends or back-dates record files. A thief sends files from a revoked key. | A tamper suite of at least 1,000 such files runs before every release: zero tampered files accepted and zero untouched files rejected (D-605). Three simulated computers that receive the files in different orders reach the same verdict on every file, and a clock shifted by up to 24 hours changes no verdict. | High |
| QA-5 | Security and access control | An annotator attempts what her role does not permit, such as correcting a Final record, deleting model weights or exporting the dataset. An expert attempts a coordinator's action. | Every attempt is refused at one enforcement point and recorded with actor, action and time, and the role matrix is checked exhaustively. All applicable items of OWASP ASVS Level 1 pass, and no media showing people leaves in an export meant for publication (BC-6). | High |
| QA-6 | Performance efficiency | A coordinator imports one season, about 4 TB and 100,000 to about 390,000 files, from an external drive. Five to twenty annotators then work at once. | Import and grouping finish unattended in under 8 hours, and the upload runs on as background work of days (D-892). The store holds at least five million observations with sequence-level queries under 2 seconds, and the next sequence appears within 1 second of an answer. | High |
| QA-7 | Interoperability | The coordinator exports a dataset for publication, and the ML practitioner imports a model made by a third party. | The package validates against Camtrap DP 1.0.2 with zero errors, and every category of an imported model maps to the organisation's species and observation types. Register entries fetched through the read-only interface of Epicollect5 match its CSV export field for field (D-363). | High |
| QA-8 (rule) | Modifiability | The coordinator changes any parameter of the consensus rule on a corpus that already holds observations. | The change needs no code change and no redeployment. Sequence states re-derive over 100,000 sequences within an hour, no history changes, and the results under the previous rule stay reproducible. | High |
| QA-8 (fields) | Modifiability | An organisation defines, renames or retires its own observation fields and their values (D-222). | The change needs no code change and no redeployment, and a renamed or retired value leaves every observation that used it readable. | High |
| QA-9 | Transparency | A volunteer starts an import, or a coordinator a training run, and leaves the computer. | Every operation longer than 5 seconds appears in Follow background work (UC-50) within 1 second, with its progress and time left. A failed task names its cause and what it kept, and a task stopped by a power cut continues where it stopped when retried (D-569 to D-578). | Medium |

<!-- markdownlint-enable MD013 -->

### Further measures that a test checks

The following measures complete the rows above. Each sits next to the
scenario it belongs to:

- QA-0: a configuration change that no allowed role signed is rejected and
  reported to the coordinators.
- QA-0: an extra access to either folder, such as a link open to anyone,
  reaches every coordinator at the next synchronisation of a coordinator's
  computer (D-357).
- QA-0: a species that the organisation's table lists as vulnerable or worse
  stays sensitive whoever edits the list (D-696).
- QA-0: a person who loses the coordinator role loses the coordinators' folder
  at once, and disk encryption keeps restricted data on a coordinator's laptop
  unreadable without her login.
- QA-4: rejected or missing files reach the coordinators within 6 minutes
  while they are online, and at least 99% of record files go up with both
  stamps. Checking one file takes under 20 ms on the reference laptop, so a new
  computer checks a season of about 16,000 files in under 6 minutes (D-605).
- QA-6: a synchronisation never freezes the screen, and an urgent act waits
  only for its own confirmation (D-379). The time to receive new record files
  with 500,000 files in the cloud store is measured before every release
  (D-900).

## Six mechanisms serve the attributes

The following diagram pairs six attributes with the design mechanism that
serves each:

```mermaid
flowchart LR
  A0["QA-0 Privacy"]
  M0["Two folders, signed settings,<br/>generalised positions (D-354)"]
  A2["QA-2 Connection loss"]
  M2["Outbox (D-370)"]
  A4["QA-4 Integrity"]
  M4["Signed, stamped record files<br/>checked on arrival (TC-15, TC-16)"]
  A5["QA-5 Security"]
  M5["One enforcement point<br/>and a role matrix (D-190)"]
  A6["QA-6 Performance"]
  M6["Own record files per computer,<br/>no server database (TC-15)"]
  A8["QA-8 Modifiability"]
  M8["Rule and fields are settings,<br/>states are derived (TC-12)"]
  A0 --> M0
  A2 --> M2
  A4 --> M4
  A5 --> M5
  A6 --> M6
  A8 --> M8
```

## Technical constraints fix how PACHA runs and stores data

The following table gives the sixteen technical constraints, each with its
reason:

<!-- markdownlint-disable MD013 -->

| ID | Constraint | Reason |
| --- | --- | --- |
| TC-1 | PACHA runs on the person's computer, and no component depends on a foreign server at run time. Every act needs the cloud store, and the outbox bridges a short outage (D-370). | The project keeps the data under the control of its country. D-240 makes offline work a fallback. |
| TC-2 | PACHA ships under an OSI-approved licence, with a public repository, a reproducible installation and an archived release. The repository stays private until the preprint is out (D-1065). | The publication venue requires it (D-146), and no feature can be withheld by licensing. |
| TC-3 | PACHA runs on Windows, macOS and Linux from one code base, with no operating-system-specific code. Support is ranked: an installer for Windows first, macOS second, and Linux from source or a portable package (D-189). | One code base costs almost nothing, while each target needs its own packaging, signing and testing. A notarised macOS installer needs a paid account that BC-3 excludes. |
| TC-4 | The reference configuration is four CPU cores, 8 GB of RAM, integrated graphics, an SSD for the application, media on an external drive, no discrete GPU, and a screen of 1366 × 768 or larger. The window shrinks to 640 × 560, and its layout changes at 1440 and 1024 pixels wide (D-403). | The project chose it and has not confirmed it. Every measure on this page is stated against it. |
| TC-5 | Camtrap DP is the published language outbound. A third party's model enters through an anticorruption layer, and no file of results made by another tool enters PACHA (D-481). | The rule fixes the export schema and isolates the model vendor. |
| TC-6 | One current model serves each job: the detector, the species model and one model for each other field (D-852). Inference stores every proposal with its probability, and the detection threshold is a setting of each detector, 0.2 by default for MegaDetector v6 (D-965). | Re-thresholding never requires re-inference. |
| TC-7 | The store lives in two places: the cloud store, at the provider the organisation chooses and pays for and reached through rclone, and a local copy on each computer for speed (D-225, D-263, D-370). The cloud store holds the shared folder, the coordinators' folder and a third folder for restricted fields (D-354, D-955). | The architecture owns the seam, not the choice of provider. A national server serves where the data may not leave the country (Q83, O-36). |
| TC-8 | A season holds about 4 TB and more than 100,000 files, grouped into sequences at import by an interval of 30 seconds by default (D-260). PACHA reads JPEG, PNG, TIFF, BMP, WebP, HEIC and every video format that FFmpeg reads, keeps an unreadable file marked and never drops it (D-1048), and leaves sound-only recordings out of version 1.0 (D-1052). | The volume sets the scale class of QA-6. |
| TC-9 | A person signs in with the account of the organisation's storage, and PACHA keeps no password of its own (D-361). Each computer has its own signing key in the operating system's secure store, registered under her person record. | PACHA needs no identity service. A removal takes effect at the arrival check. |
| TC-10 | The store is append-only: a change is a new record that supersedes the last one, and a removal is a record of the removal. Only a short list is ever erased, and each record stays: model weights, archived local copies, an anonymised person's name and contact, and content that a coordinator erases (D-953, D-956, D-957, D-968, D-1010). | Two computers never write the same file, so the storage provider's synchronisation never has to merge (D-370). Data-protection law can require the anonymising. |
| TC-11 | The media keep the organisation's folder layout: one folder per card retrieval, named with a code and a retrieval number (D-227). | Import reads that layout and imposes none. In the invented name ABC03_R1, ABC is the place, 03 the station and R1 the first revision (D-351). |
| TC-12 | The consensus rule runs on every computer over its local answers, and a field's state is derived, never stored. Each export carries a signed record of the rule version and the record files it used (D-587), and the rule adds integer points (D-1044). | No computer is in charge, so the rule must be deterministic. After each synchronisation a computer replays everything in the order the cloud stamped it (D-694). |
| TC-13 | Training, whole-batch inference and evaluation can run on another machine, such as a GPU workstation or an HPC, and only the results return to the store (D-258). An HPC runs a job kit, because PACHA keeps no terminal and no SSH connection (D-477). | A university perimeter may refuse SSH. Whether the compute nodes of an HPC reach the internet is open (Q172). |
| TC-14 | PACHA runs the current model over every card right after its import, on the computer that imported it, as a task that the person can follow and cancel (D-833). Each sequence runs once per model version, and every computer reuses the stored output. | A sequence of about 18 images takes 30 seconds to 2 minutes on a laptop without a GPU and 1 to 5 seconds with one. The interface shows the wait. |
| TC-15 | Records travel only as signed record files, never changed once uploaded (D-581). Each computer builds one SQLite file per module from them, which only that module writes (D-1057), and checks every file on arrival, rejecting and reporting a bad one (D-583). | The design survives anyone with edit rights on the shared folder, and Google Drive's limit of about 2 files per second. A laptop restored from a backup makes a new key (D-601), and a weekly bundle lets a new computer receive a season in minutes (D-596). |
| TC-16 | No computer's clock decides anything: real time comes from the cloud store's replies, cross-checked against three public time servers, and two time-stamp authorities stamp every record file, all in UTC. | On 3 October 2026, 49 of 50 web storages answered with their time within one second of each other. Free stamps rest on the operators' goodwill, so the list rotates, and a file sent while no notary answers counts provisionally (D-597). |

<!-- markdownlint-enable MD013 -->

## Business constraints fix time, team and budget

The following table gives the seven business constraints:

<!-- markdownlint-disable MD013 -->

| ID | Constraint | Reason |
| --- | --- | --- |
| BC-1 | PACHA is delivered by 16 November 2026 at the latest (D-218). | The project lead set that date as the maximum to deliver everything. |
| BC-2 | One developer works about four hours a day, weekends included, and AI agents write the code since 10 November 2026 (D-1072). | The real budget of the project pays for every attribute. |
| BC-3 | The project has no budget for infrastructure, licences or paid services. | Any design with a running cost is excluded. Each organisation pays for its own storage (D-226). |
| BC-4 | The software goes to a publication venue (D-146). | Tests, documentation and an archived release are deliverables. |
| BC-5 | The research behind PACHA is unpublished, so documents that leave the university or the organisation carry a confidentiality notice. | The notice applies to documents, not to the code. |
| BC-6 | Media showing people may train the models but are never published (D-352). | The people in them gave no consent. Every export meant for publication leaves them out, and QA-0 measures it. |
| BC-7 | No client validation happens before working software exists (D-032). | Every measure that needs volunteers waits for the first session. |

<!-- markdownlint-enable MD013 -->

## Later decisions add constraints

The following decisions came after the requirements were approved. Where one
changes a row above, the later decision governs:

<!-- markdownlint-disable MD013 -->

| Decision | What it fixes | Rows it touches |
| --- | --- | --- |
| D-1046 | Rust implements the check of a record file, the consensus vote and the digests of media files, called through PyO3. Each rule exists once, and Rust never opens the database. | TC-12, TC-15 |
| D-1049 | The screens are TypeScript with React in Electron, and the Python core runs as a local service behind a local API. PACHA makes a playable preview of each clip format that Chromium cannot play. | TC-3 |
| D-1058 | The models worker reads media files and never opens a database. The core turns its results into signed records. | TC-13 |
| S5 of D-1061 | The installer carries ONNX Runtime only. PyTorch arrives as an optional training pack, checked by its signature, on computers that train. | TC-4, QA-3 |
| D-1051 | Every dependency has a release in the last twelve months, so no unmaintained library enters PACHA. | All |
| D-1065 | The repository stays private until the preprint. The macOS tests run a few times a week on the free minutes of GitHub's plan, and the installers stay unsigned, so Windows warns before installing them. | TC-2, TC-3 |
| D-1075 | Windows gets one installer that needs no administrator rights. macOS gets a disk image with a free ad hoc signature and one approval at first launch, and Linux gets an AppImage. | TC-3, QA-3 |
| D-1104 | Every installer is built on GitHub's machines, which replaces the Windows build on the project lead's laptop (D-1075). | TC-3 |
| D-1082 | The software never names an organisation, and the PACHA logo is its only mark. | All |
| D-1106 | Every screen meets WCAG 2.2 level AA: keyboard-only use, text contrast of at least 4.5 to 1, colour never alone, and no text under 12 pixels. | Every screen |
| D-1072 and D-1101 | AI agents work in teams sized by relative points. Sonnet 5.5 writes commands and screens, Haiku 5.5 writes queries, and Opus 5.5 leads the foundation and reviews. | BC-2 |
| D-1100 and D-1109 | The agents' cluster node runs until 16 November 2026 at 19:53, and the work stops at 65% of the week, which leaves the rest for the project lead's other work. The price is computed again after the first 10 pull requests, and the project lead may then ask for one more week. | BC-1, BC-2 |

<!-- markdownlint-enable MD013 -->

## Tests and logs check the measures

The following checks turn the response measures into pass or fail results:

<!-- markdownlint-disable MD013 -->

| Check | What it covers | Decision |
| --- | --- | --- |
| Coordinate scan of the shared folder, a non-coordinator's local store and every export | QA-0 | Runs before every release. |
| Tamper suite of at least 1,000 altered, forged, deleted, reordered, resent and back-dated files | QA-4 | D-605 |
| Synchronisation tests at three levels: random histories on a simulated store, the same cases through rclone on a local folder, and real Drive and OneDrive folders, on three systems | QA-2, QA-4 | D-585 gates every release. |
| Gherkin acceptance tests, one per flow of each use case, run with pytest-bdd | All use cases | D-412 starts each test from its flow's scenario, and D-1051 picks the runner. |
| Benchmarks of the quality attributes with pytest-benchmark | The quality attributes | D-1047 |
| Accessibility checks with axe on every screen in the end-to-end tests | Every screen | D-1106 |
| Measurement log on the organisation's own computers, never sent elsewhere | Every attribute | D-311 measures each attribute instead of assuming it. |

<!-- markdownlint-enable MD013 -->

## Open points stay provisional until measured

Each point below names what closes it:

- TC-4 is chosen, not confirmed, and QA-6 awaits measurement on the reference
  configuration. The release tests measure the thresholds of QA-4 (D-605).
- QA-1 has no measure yet for sequences that contain video. The first
  volunteer session sets it, because no client validation comes earlier (BC-7).
- Whether the cloud store may sit on a service hosted abroad (Q83, O-36) waits
  for the supervisor's answer before the backend is chosen. D-579 tested only
  Google Drive and OneDrive.
- Q172 asks whether the compute nodes of an HPC reach the internet.
- The consensus rule stays provisional until validated on the organisation's
  data (D-272).

Source and currency: the ASR workbook, approved on 14 September 2026 and
amended to 11 November 2026, with the decisions to D-1110.
