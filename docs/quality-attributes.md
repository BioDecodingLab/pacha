# Quality attributes and constraints

## Overview

This page holds the requirements that shape PACHA's architecture: ten quality
attributes in twelve scenarios, each with a response measure that a test can
check, sixteen technical and seven business constraints, ten classes of
influential functional requirements and four assumptions. The requirements
were approved on 14 September 2026
([D-193](decisions.md#product-and-documents)). Privacy and location security
ranks
above every other attribute: when two conflict, privacy wins, because a leaked
location can cost an animal its life and no later fix undoes it
([D-355](decisions.md#privacy-and-storage)). PACHA
works online and keeps a person's answers in an outbox during a short outage
([D-370](decisions.md#records-and-trust)). Later decisions add constraints: Rust
implements three loops so that
each rule exists once ([D-1046](decisions.md#technology-of-the-modules)), the
window runs in Electron over a local Python
service ([D-1049](decisions.md#technology-of-the-modules)), and every screen
meets WCAG 2.2 level AA ([D-1106](decisions.md#rules-of-the-code)). A measure
marked provisional is a straw man that the first measurement replaces.

## Background

The following table defines each term this page relies on, with one example
from PACHA:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

| Term | Definition | Example |
| --- | --- | --- |
| quality attribute | A property the system must have beyond its functions, such as privacy or performance. | QA-0, privacy and location security, ranks above every other quality attribute. |
| quality attribute scenario | A quality requirement in six parts (source, stimulus, artifact, environment, response, response measure) so that a test can check it (Design It!, Ch. 5). | QA-9: a volunteer starts an import and leaves, and every operation longer than 5 seconds appears in Follow background work within 1 second of starting. |
| technical constraint | A design decision fixed in advance about the technology or the way the software runs, which the architecture may not violate (Design It!, Ch. 5). | TC-1: PACHA runs on the person's computer, and no component depends on a foreign server at run time. |
| business constraint | A design decision fixed in advance by the business, such as time, budget or team, which the architecture may not violate (Design It!, Ch. 5). | BC-1: PACHA is delivered by 16 November 2026 at the latest. |
| influential functional requirement | A class of functions that poses one architectural problem, recorded as a class instead of one function at a time (Design It!, Ch. 5). | IFR-1: ingesting 4 TB and more than 100,000 files that fit in neither memory nor one transaction, and grouping them into sequences as they arrive. |
| straw man | A provisional number proposed to start a conversation, replaced once it is measured (Design It!, Activity 9). | QA-6 is provisional in every part, its 8 hours for import and grouping included, because no published benchmark gives these numbers. |
| System Usability Scale (SUS) | A ten-item questionnaire that scores how usable people find a system, from 0 to 100. | QA-1 asks for a score of at least 68 from at least twelve volunteers, with 80 as the target. |
| sequence | The media of one deployment taken close together, grouped at import by the grouping interval; it is the unit that people annotate. | By default a new sequence starts once 30 seconds pass after the end of the previous firing ([D-260](decisions.md#phase-2-requirements-september-to-november-2026)). |
| observation | One classification of what was seen, by whom or by what, when and with what certainty: a person's answer or a model's proposal. | Only the export turns the values of a field of a sequence into Camtrap DP observations ([D-1054](decisions.md#the-model-and-how-it-is-reviewed)). |
| proposal | An observation that a model made and that no person has yet confirmed ([D-1053](decisions.md#the-model-and-how-it-is-reviewed)). | The annotator of QA-1 sees the model's proposals on each sequence before she answers. |
| disposition | What a person does to the proposals on a field: confirm, correct or override them. Her disposition is her answer ([D-072](decisions.md#phase-11-the-business-model-august-to-september-2026)). | QA-1 counts the disposition time only while the sequence is on her screen ([D-455](decisions.md#phase-2-requirements-september-to-november-2026)). |
| Final | The state of a field of a sequence once the consensus rule is met for it; every computer computes it from the current answers. | An expert's answer, a change of the rule or a calibration that breaks the rule returns the field to Open ([D-731](decisions.md#phase-2-requirements-september-to-november-2026), [D-732](decisions.md#phase-2-requirements-september-to-november-2026)). |
| record file | A JSON Lines file of records that a computer signs with its key and two time-stamp authorities stamp; it is uploaded once and never changed ([D-581](decisions.md#records-and-trust)). | Each exchange packs the new records of a folder into one record file, named by its upload day, time, key and a counter ([D-582](decisions.md#phase-2-requirements-september-to-november-2026)). |
| outbox | The place on a computer's disk where new records wait, in order, until they are sent to the cloud store ([D-370](decisions.md#records-and-trust)). | While the cloud store refuses writes, an annotator's answers, flags and messages wait in the outbox ([D-594](decisions.md#phase-2-requirements-september-to-november-2026)). |
| cloud store | The organisation's shared copy of PACHA's store: folders at the storage provider it chooses, such as Google Drive, that hold every record and every medium ([D-225](decisions.md#phase-2-requirements-september-to-november-2026), [D-955](decisions.md#privacy-and-storage)). | An organisation's cloud store is three folders: the shared folder, the coordinators' folder and a third folder for restricted fields ([D-955](decisions.md#privacy-and-storage)). |
| rclone | An open-source program that copies and synchronises files with many storage providers; PACHA bundles it for Windows, macOS and Linux ([D-226](decisions.md#privacy-and-storage), [D-263](decisions.md#privacy-and-storage)). | TC-7 reaches the cloud store through rclone, so the choice of provider stays the organisation's. |
| coordinators' folder | The folder of the cloud store that only coordinators open; it holds the exact coordinates (QA-0). | On a shared drive, only the coordinators are members of the drive, because every member opens every folder in it ([D-878](decisions.md#phase-2-requirements-september-to-november-2026)). |
| notary stamp | A signed time certificate from an outside time-stamp authority; the later of a record file's two stamps fixes when the file arrived (TC-16). | Two notaries stamp every record file, so no computer's own clock decides anything ([D-371](decisions.md#records-and-trust)). |
| consensus rule | The weighted vote on the answers to a field, which makes the field Final when its leading option leads far enough and at least three people agree ([D-272](decisions.md#consensus-and-review), TC-12). | Its defaults give an annotator a reliability of 0.80 and an expert 0.97, with a target of 0.95 ([D-291](decisions.md#phase-2-requirements-september-to-november-2026)). |
| sensitive species | A species on the coordinators' sensitive list, by default one that the organisation's table lists as vulnerable or worse on the IUCN Red List or the country's list (QA-0, [D-946](decisions.md#phase-2-requirements-september-to-november-2026)). | [D-948](decisions.md#phase-2-requirements-september-to-november-2026) measures the experts' workload on 1,000 validation sequences before the strict rule for a sensitive species is coded. |
| generalised position | A location rounded to about 1 km, or to about 11 km at a station protected for a sensitive species; everyone who is not a coordinator sees locations only this way (QA-0). | A public map places a camera at a protected station within about 11 km of its true place. |
| station | A point of the study area where one or two cameras stand, named by the organisation; it is the test unit of a dataset version ([D-395](decisions.md#phase-2-requirements-september-to-november-2026), [D-556](decisions.md#phase-2-requirements-september-to-november-2026)). | Sampling effort counts per station, so two cameras at one station count once ([D-395](decisions.md#phase-2-requirements-september-to-november-2026)). |
| Camtrap DP | The published data standard for camera-trap data, which PACHA's export writes ([D-083](decisions.md#phase-11-the-business-model-august-to-september-2026), [D-084](decisions.md#phase-11-the-business-model-august-to-september-2026)). | A deployment's cameraHeight, cameraTilt and cameraHeading keep their Camtrap DP names ([D-084](decisions.md#phase-11-the-business-model-august-to-september-2026)). |
| context map | A drawing of the bounded contexts, the parts of the domain that each keep one consistent model, and the relations between them (Learning Domain-Driven Design, Ch. 4). | PACHA's map draws seven contexts, each one module of the Python core ([D-1039](decisions.md#technology-of-the-modules)). |
| anticorruption layer | A translation layer that keeps an outside system's model out of a context's own model (Learning Domain-Driven Design, Ch. 4). | Models and datasets maps each category of a public model onto the organisation's species before the model is registered. |
| MegaDetector | A public detector model that finds animals, people and vehicles in camera-trap images and draws their boxes. | TC-6 sets the detection threshold of MegaDetector v6 to 0.2 by default ([D-965](decisions.md#consensus-and-review)). |
| Epicollect5 | A mobile and web service for field-data forms, which an organisation may use for its field visits. | PACHA reads an organisation's Epicollect5 entries through the service's read-only interface ([D-363](decisions.md#phase-2-requirements-september-to-november-2026)). |
| OWASP ASVS | The Application Security Verification Standard of the OWASP foundation, a checklist of security requirements in three levels; Level 1 is the baseline. | QA-5 passes every applicable Level 1 item, sized to one organisation on its own machines. |
| WCAG 2.2 | The Web Content Accessibility Guidelines, version 2.2; level AA is the middle of its three levels of conformance. | Under [D-1106](decisions.md#rules-of-the-code) every screen works with the keyboard alone, and its text reaches a contrast of 4.5 to 1. |
| HPC | A high-performance computer: a cluster that runs large jobs from a queue, often without a screen ([D-477](decisions.md#phase-2-requirements-september-to-november-2026)). | A university cluster is an HPC, which PACHA reaches only through a job kit. |
| job kit | The bundle that a machine-learning (ML) practitioner copies to an HPC: an .sbatch script for its job queue, the job sheet and a lock file of exact package versions ([D-477](decisions.md#phase-2-requirements-september-to-november-2026), S3 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The kit's script trains on the HPC and writes the model into a folder named after its run, with the run's identifier and checksums ([D-479](decisions.md#phase-2-requirements-september-to-november-2026)). |

<!-- markdownlint-enable MD013 -->

## Twelve scenarios cover ten quality attributes

QA-0 leads the table because it ranks above every other attribute ([D-355](decisions.md#privacy-and-storage)).
The other attributes follow in order, one scenario each, except data integrity
(QA-4) and modifiability (QA-8), which have two
([D-605](decisions.md#phase-2-requirements-september-to-november-2026),
[D-222](decisions.md#phase-2-requirements-september-to-november-2026)). Priority
is
High where an unmet scenario would force a redesign. The following table gives
each scenario with its response measure:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

| ID | Attribute | Scenario | Response measure | Priority |
| --- | --- | --- | --- | --- |
| QA-0 | Privacy and location security | Someone without the coordinator role, or anyone who holds a volunteer's storage access or laptop, tries to learn where a camera or a sensitive species is. The same person tries to change the configuration. | Zero exact coordinates readable outside the coordinators' folder and computers, checked by an automatic scan before every release. Every output for non-coordinators uses generalised positions (about 11 km for sensitive species, about 1 km for the rest), and shared media carry zero GPS metadata. | Highest |
| QA-1 | Usability | An annotator works through a batch on the reference configuration (TC-4), with proposals already shown, and accepts, corrects, rejects or flags each sequence. | Median disposition time under 5 seconds per sequence in a batch that asks only the species on photographs, and a separate target for a batch that asks more fields; both at least three times faster than without proposals ([D-902](decisions.md#phase-2-requirements-september-to-november-2026), [D-455](decisions.md#phase-2-requirements-september-to-november-2026)). SUS score of at least 68 from at least twelve volunteers, with 80 as the target. | High |
| QA-2 | Tolerance to connection loss | A connection drops for up to a day while a person annotates, then returns. | No answer is lost: answers, flags and messages wait in the outbox and all go out within 10 minutes of the return, and every other act says it needs a connection and saves nothing. Every record is checked on arrival, every computer reaches the same verdict on it, and a record that fails is kept, marked not counted, and its author is told. | Medium |
| QA-3 | Portability | A coordinator at another organisation installs PACHA on a clean machine at the reference configuration, with no administrator help and no GPU. | Installation takes under 30 minutes, with no command-line step on Windows and macOS. Inference on a CPU reaches 30,000 images a day or better, so a 100,000-image season ends unattended within about three days. | High |
| QA-4 (power cut) | Data integrity and durability | The machine loses power or is killed during annotation, and the person restarts. | Zero committed observations lost and zero corruption across at least fifty forced terminations under write load ([D-577](decisions.md#records-and-trust)). Every exported record's checksum matches its ingested source, the disposition history of every observation survives, and every computer that holds the same record files derives the same states. | High |
| QA-4 (tampering) | Data integrity and durability | Someone with edit rights on the shared folder, or with a volunteer's access or laptop, alters, forges, deletes, reorders, resends or back-dates record files. A thief sends files from a revoked key. | A tamper suite of at least 1,000 such files runs before every release: zero tampered files accepted and zero untouched files rejected ([D-605](decisions.md#phase-2-requirements-september-to-november-2026)). Three simulated computers that receive the files in different orders reach the same verdict on every file and identical states, and a clock shifted by up to 24 hours changes no verdict. | High |
| QA-5 | Security and access control | An annotator attempts what her role does not permit, such as correcting a Final record, deleting model weights or exporting the dataset. An expert attempts a coordinator's action. | Every attempt is refused at one enforcement point and recorded with actor, action and time, and the role matrix is checked exhaustively. All applicable items of OWASP ASVS Level 1 pass, credentials follow NIST SP 800-63B, the US guideline for digital identity, and no media showing people leaves in an export meant for publication (BC-6). | High |
| QA-6 | Performance efficiency | A coordinator imports one season, about 4 TB and 100,000 to about 390,000 files, from an external drive. Five to twenty annotators then work at once. | Import and grouping finish unattended in under 8 hours, and the upload takes at least 5.3 days for 4 TB at Drive's limit of about 750 GB a day ([D-892](decisions.md#phase-2-requirements-september-to-november-2026)). The store holds at least five million observations with sequence-level queries under 2 seconds, annotators write without conflict, and the next sequence appears within 1 second of an answer. | High |
| QA-7 | Interoperability | The coordinator exports a dataset for publication, and the ML practitioner imports a model made by a third party. | The package validates against Camtrap DP 1.0.2 with zero errors, and every category of an imported model maps to the organisation's species and observation types, the others listed before the model is registered. Register entries fetched through the read-only interface of Epicollect5 match its CSV export field for field ([D-363](decisions.md#phase-2-requirements-september-to-november-2026)). | High |
| QA-8 (rule) | Modifiability | The coordinator changes any parameter of the consensus rule on a corpus that already holds observations, each parameter shown with its recommended default ([D-692](decisions.md#phase-2-requirements-september-to-november-2026)). | The change needs no code change and no redeployment. Sequence states re-derive over 100,000 sequences within an hour, no history changes, and the results under the previous rule stay reproducible. | High |
| QA-8 (fields) | Modifiability | An organisation defines, renames or retires its own observation fields and their values ([D-222](decisions.md#phase-2-requirements-september-to-november-2026)). | The change needs no code change and no redeployment, and a renamed or retired value leaves every observation that used it readable. | High |
| QA-9 | Transparency | A volunteer starts an import, or a coordinator a training run, and leaves the computer. | Every operation longer than 5 seconds appears in Follow background work (UC-50) within 1 second of starting, with its progress and time left, and a failed task names its cause and what it kept. A cancelled task keeps only its finished whole units, and a task stopped by a power cut continues where it stopped when retried ([D-569](decisions.md#phase-2-requirements-september-to-november-2026) to [D-578](decisions.md#phase-2-requirements-september-to-november-2026)). | Medium |

<!-- markdownlint-enable MD013 -->

### Further measures that a test checks

The following measures complete the rows above. Each sits next to the
scenario it belongs to:

- QA-0: a configuration change that no allowed role signed is rejected and
  reported to the coordinators. A coordinator signs the settings, the
  consensus rule and the sensitive species; an expert or a coordinator signs
  the observation fields, and only a coordinator marks a field restricted
  ([D-801](decisions.md#phase-2-requirements-september-to-november-2026)).
- QA-0: an extra access to either folder, such as a link open to anyone,
  reaches every coordinator at the next synchronisation of a coordinator's
  computer ([D-357](decisions.md#privacy-and-storage)).
- QA-0: a species that the organisation's table lists as vulnerable or worse
  stays sensitive whoever edits the list, and a change to the list first shows
  the locations whose generalised position would change ([D-696](decisions.md#consensus-and-review)).
- QA-0: a person who loses the coordinator role loses the coordinators' folder
  at once, and her computer deletes its restricted copy at the next
  synchronisation. PACHA's own lock keeps restricted data on a coordinator's
  laptop unreadable without her login, whether or not she encrypts the disk
  ([ADR-0045](adr/0045-lock-the-local-files-with-sqlcipher.md)).
- QA-4: rejected or missing files reach the coordinators within 6 minutes
  while they are online. At least 99% of record files go up with both stamps,
  and every other file gets its stamps or a witness within a day. Checking one
  file takes under 20 ms on the reference laptop, so a new computer checks a
  season of about 16,000 files in under 6 minutes ([D-605](decisions.md#phase-2-requirements-september-to-november-2026)).
- QA-6: the transfer of the files that carry GPS coordinates comes on top of
  the 8 hours of import and grouping ([D-881](decisions.md#phase-2-requirements-september-to-november-2026)).
- QA-6: a synchronisation never freezes the screen, and an urgent act waits
  only for its own confirmation
  ([D-379](decisions.md#phase-2-requirements-september-to-november-2026)). The
  time to receive new record files
  with 500,000 files in the cloud store is measured before every release
  ([D-900](decisions.md#phase-2-requirements-september-to-november-2026)).

## Six mechanisms serve the attributes

The following pairs each link one attribute to the design mechanism that
serves it, with the decisions behind the pair:

### QA-0 and the two folders

```mermaid
flowchart LR
  A0["QA-0 Privacy"] --> M0["Two folders, signed settings,<br/>generalised positions"]
```

- Reading: only the coordinators' folder holds exact coordinates, and every
  change to the configuration carries its author's signature. The storage
  provider enforces who opens a folder, and backups cover a deletion that
  signatures cannot stop (UC-15).
- Decisions: [D-354](decisions.md#privacy-and-storage) gives coordinates to
  coordinators only, in two folders with
  a signed configuration. [D-357](decisions.md#privacy-and-storage) and
  [D-595](decisions.md#phase-2-requirements-september-to-november-2026) check
  for extra access at every
  synchronisation, reading it from the provider itself.

### QA-2 and the outbox

```mermaid
flowchart LR
  A2["QA-2 Connection loss"] --> M2["Outbox"]
```

- Reading: work is online, and the outbox only bridges a short outage.
- Decisions: [D-370](decisions.md#records-and-trust) keeps answers, flags and
  messages in the outbox. [D-371](decisions.md#records-and-trust)
  takes the arrival time from two notary stamps, never from the storage.

### QA-4 and the signed record files

```mermaid
flowchart LR
  A4["QA-4 Integrity"] --> M4["Signed, stamped record files<br/>checked on arrival"]
```

- Reading: every act reaches the disk before it shows as saved, in SQLite's
  write-ahead log with full synchronous writes. A computer that holds the good
  copy of an altered or deleted record file uploads it again.
- Decisions: TC-15 and TC-16 sign, stamp and check every record file. [D-267](decisions.md#phase-2-requirements-september-to-november-2026)
  restores a good copy, [D-577](decisions.md#records-and-trust) recovers after a
  power cut, and [D-585](decisions.md#records-and-trust) gates
  every release on the synchronisation tests.

### QA-5 and the enforcement point

```mermaid
flowchart LR
  A5["QA-5 Security"] --> M5["One enforcement point<br/>and a role matrix"]
```

- Reading: authorisation is designed in at one point, never added afterwards.
  Each computer signs its record files with its own key, so every act names
  its author, its computer and its arrival time.
- Decisions:
  [D-190](decisions.md#phase-2-requirements-september-to-november-2026) sets the
  enforcement point and the role matrix. TC-9 and
  TC-15 give each computer its key.

### QA-6 and the record files of each computer

```mermaid
flowchart LR
  A6["QA-6 Performance"] --> M6["Own record files per computer,<br/>no server database"]
```

- Reading: concurrent writers never share a file, because each computer
  writes only its own record files.
- Decisions: TC-15 makes records travel as record files, so PACHA needs no
  server database.

### QA-8 and the derived states

```mermaid
flowchart LR
  A8["QA-8 Modifiability"] --> M8["Rule and fields are settings,<br/>states derived"]
```

- Reading: a field's state is derived from its answers and never stored, so a
  changed rule re-derives the states without touching the history.
- Decisions: TC-12 derives every state.
  [D-272](decisions.md#consensus-and-review) keeps the rule configurable, and
  [D-222](decisions.md#phase-2-requirements-september-to-november-2026) and
  [D-223](decisions.md#phase-2-requirements-september-to-november-2026) let each
  organisation define its fields.

## Technical constraints fix how PACHA runs and stores data

The following table gives the sixteen technical constraints, each with its
reason:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

| ID | Constraint | Reason |
| --- | --- | --- |
| TC-1 | PACHA runs on the person's computer, and no component depends on a foreign server at run time. Every act needs the cloud store, and the outbox bridges a short outage ([D-370](decisions.md#records-and-trust)). | The project keeps the data under the control of its country. [D-240](decisions.md#phase-2-requirements-september-to-november-2026) makes offline work a fallback, and O-36 on where the store may live is open. |
| TC-2 | PACHA ships under a licence approved by the Open Source Initiative (OSI), with a public repository, a reproducible installation and an archived release. The repository has been public since 1 December 2026 ([ADR-0044](adr/0044-make-the-repository-public.md)). | The publication venue requires it ([D-146](decisions.md#phase-2-requirements-september-to-november-2026)), and no feature can be withheld by licensing. |
| TC-3 | PACHA runs on Windows, macOS and Linux from one code base, with no operating-system-specific code. Support is ranked: an installer for Windows first, macOS second, and Linux from source or a portable package ([D-189](decisions.md#phase-2-requirements-september-to-november-2026)). | One code base costs almost nothing, while each target needs its own packaging, signing and testing. A notarised macOS installer needs a paid account that BC-3 excludes. |
| TC-4 | The reference configuration is four CPU cores, 8 GB of RAM, integrated graphics, an SSD for the application, media on an external drive, no discrete GPU, and a screen of 1366 × 768 or larger. The window shrinks to 640 × 560, and its layout changes at 1440 and 1024 pixels wide ([D-402](decisions.md#phase-2-requirements-september-to-november-2026), [D-403](decisions.md#phase-2-requirements-september-to-november-2026)). | The project chose it and has not confirmed it. Every measure on this page is stated against it. |
| TC-5 | Camtrap DP is the published language outbound. A third party's model enters through an anticorruption layer that maps its categories (UC-28), and no file of results made by another tool enters PACHA ([D-481](decisions.md#phase-2-requirements-september-to-november-2026)). | The rule fixes the export schema and isolates the model vendor. |
| TC-6 | One current model serves each job: the detector, the species model and one model for each other field ([D-852](decisions.md#consensus-and-review)). Inference stores every proposal with its probability, the confidence threshold is a view setting, and the detection threshold is a setting of each detector, 0.2 by default for MegaDetector v6 ([D-965](decisions.md#consensus-and-review)). | Re-thresholding never requires re-inference. |
| TC-7 | The store lives in two places: the cloud store, at the provider the organisation chooses and pays for and reached through rclone, and a local copy on each computer for speed ([D-225](decisions.md#phase-2-requirements-september-to-november-2026), [D-263](decisions.md#privacy-and-storage), [D-370](decisions.md#records-and-trust)). The cloud store holds the shared folder, the coordinators' folder and a third folder for restricted fields ([D-354](decisions.md#privacy-and-storage), [D-955](decisions.md#privacy-and-storage)). | The architecture owns the seam to the provider, and the organisation chooses the provider. A national server serves where the data may not leave the country (Q83, O-36). |
| TC-8 | A season holds about 4 TB and more than 100,000 files, grouped into sequences at import by an interval that the coordinator sets, 30 seconds by default ([D-260](decisions.md#phase-2-requirements-september-to-november-2026)). PACHA reads JPEG, PNG, TIFF, BMP, WebP, HEIC and every video format that FFmpeg reads, keeps an unreadable file marked and never drops it ([D-1048](decisions.md#technology-of-the-modules)), and leaves sound-only recordings out of version 1.0 ([D-1052](decisions.md#technology-of-the-modules)). | The volume sets the scale class of QA-6. |
| TC-9 | A person signs in with the account of the organisation's storage, and PACHA keeps no password of its own, except for a storage with no accounts ([D-361](decisions.md#records-and-trust)). Each computer has its own signing key in the operating system's secure store, registered under her person record. | PACHA needs no identity service. A removal takes effect at the arrival check, so what arrives after it does not count. |
| TC-10 | The store is append-only: a change is a new record that supersedes the last one, and a removal is a record of the removal. The erasures in the next row are the only ones, and each erased item's record stays. | Two computers never write the same file, so the storage provider's synchronisation never has to merge ([D-370](decisions.md#records-and-trust)). |
| TC-10 (erasures) | PACHA erases model weights (UC-27), the local copies of archived media (UC-41) and an anonymised person's name and contact (UC-36). It also erases a file in «Papelera» after 30 days ([D-956](decisions.md#phase-2-requirements-september-to-november-2026), [D-968](decisions.md#phase-2-requirements-september-to-november-2026)), field-register notes and audio included ([D-1010](decisions.md#phase-2-requirements-september-to-november-2026)), an erased message's text ([D-957](decisions.md#phase-2-requirements-september-to-november-2026)) and a blanked answer of a restricted field, whose fingerprint stays ([D-953](decisions.md#records-and-trust)). | Data-protection law can require the anonymising, and a person's name and contact sit apart from her work records. |
| TC-11 | The media keep the organisation's folder layout: one folder per card retrieval, named with a code and a retrieval number ([D-227](decisions.md#phase-2-requirements-september-to-november-2026)). | Import reads that layout and imposes none. In the invented name ABC03_R1, ABC is the place, 03 the station and R1 the first revision ([D-351](decisions.md#phase-2-requirements-september-to-november-2026)). |
| TC-12 | The consensus rule runs on every computer over its local answers, and a field's state is derived, never stored; observations are derived too and never travel as records. Each export carries a signed record of the rule version and the record files it used ([D-587](decisions.md#records-and-trust)), and the rule adds integer points ([D-1044](decisions.md#technology-of-the-modules)). | No computer is in charge, so the rule must be deterministic, and after each synchronisation a computer replays the records in the order the cloud stamped them ([D-694](decisions.md#phase-2-requirements-september-to-november-2026)). PACHA receives every five minutes while open, sends at most every fifteen minutes and only when it has something new, and sends an urgent act at once ([D-372](decisions.md#phase-2-requirements-september-to-november-2026), [D-583](decisions.md#phase-2-requirements-september-to-november-2026)). |
| TC-13 | Training, whole-batch inference and evaluation can run on another machine, such as a GPU workstation or an HPC, and only the results return to the store, matched to their run by its identifier and checksums ([D-258](decisions.md#phase-2-requirements-september-to-november-2026), [D-479](decisions.md#phase-2-requirements-september-to-november-2026)). An HPC runs a job kit, because PACHA keeps no terminal and no SSH connection ([D-477](decisions.md#phase-2-requirements-september-to-november-2026)). | A university perimeter may refuse SSH, and whether the compute nodes of an HPC reach the internet is open (Q172). Each organisation registers its own Google client, which PACHA and the kit use ([D-772](decisions.md#phase-2-requirements-september-to-november-2026)). |
| TC-14 | PACHA runs the current model over every card right after its import, on the computer that imported it, as a task that the person can follow and cancel ([D-833](decisions.md#phase-2-requirements-september-to-november-2026)). Detection also runs when a person opens a sequence with no stored result of the current model, and each sequence runs once per model version, its output reused by every computer. | A sequence of about 18 images takes 30 seconds to 2 minutes on a laptop without a GPU and 1 to 5 seconds with one. The interface shows the wait. |
| TC-15 | Records travel only as signed record files, never changed once uploaded ([D-581](decisions.md#records-and-trust)). Each computer builds one SQLite file per module from them, which only that module writes and never shares ([D-1057](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and checks every file on arrival, rejecting and reporting a bad one ([D-583](decisions.md#phase-2-requirements-september-to-november-2026)). | The design survives anyone with edit rights on the shared folder, and Google Drive's limit of about 2 files per second. The cloud store is no backup, and a coordinator revokes the key of a lost or stolen computer while the records it signed before stay verifiable ([D-279](decisions.md#phase-2-requirements-september-to-november-2026), [D-361](decisions.md#records-and-trust)). |
| TC-15 (recovery) | A laptop restored from a backup, or cloned, makes a new key ([D-601](decisions.md#phase-2-requirements-september-to-november-2026)). Each Monday the first coordinator's computer packs the previous week's record files into a bundle, so a new computer receives a season in minutes ([D-596](decisions.md#phase-2-requirements-september-to-november-2026)). | A gap in a series names the missing file, which any computer restores, and a late file takes its place ([D-583](decisions.md#phase-2-requirements-september-to-november-2026)). |
| TC-16 | No computer's clock decides anything: real time comes from the cloud store's replies, cross-checked against three public time servers, and two time-stamp authorities stamp every record file, all in UTC. A file sent while no notary answers is marked stamp pending and counts provisionally ([D-597](decisions.md#phase-2-requirements-september-to-november-2026)), and a file of a revoked key with neither stamp nor witness counts for nothing ([D-603](decisions.md#phase-2-requirements-september-to-november-2026)). | On 3 October 2026, 49 of 50 web storages that rclone supports answered with their time within one second of each other. Free stamps rest on the operators' goodwill, so the list rotates, and after a day without stamps a coordinator's computer signs a witness ([D-599](decisions.md#phase-2-requirements-september-to-november-2026), [D-602](decisions.md#phase-2-requirements-september-to-november-2026)). |

<!-- markdownlint-enable MD013 -->

## Business constraints fix time, team and budget

The following table gives the seven business constraints:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

| ID | Constraint | Reason |
| --- | --- | --- |
| BC-1 | PACHA is delivered by 16 November 2026 at the latest ([D-218](decisions.md#product-and-documents)). | The project lead set that date as the maximum to deliver everything. |
| BC-2 | One developer works about four hours a day, weekends included, and AI agents have written the code since 10 November 2026 ([D-1072](decisions.md#phase-5-implementation-november-2026)). | The real budget of the project pays for every attribute. |
| BC-3 | The project has no budget for infrastructure, licences or paid services. | Any design with a running cost is excluded. Each organisation pays for its own storage ([D-226](decisions.md#privacy-and-storage)). |
| BC-4 | The software goes to a publication venue ([D-146](decisions.md#phase-2-requirements-september-to-november-2026)). | Tests, documentation and an archived release are deliverables. |
| BC-5 | The research behind PACHA is unpublished, so documents that leave the university or the organisation carry a confidentiality notice. | The notice applies to documents and leaves the code free of it. |
| BC-6 | Media showing people may train the models but are never published ([D-352](decisions.md#privacy-and-storage)). | The people in them gave no consent. Every export meant for publication and every public view leaves them out, and QA-0 measures it. |
| BC-7 | No client validation happens before working software exists ([D-032](decisions.md#phase-11-the-business-model-august-to-september-2026)). | Every measure that needs volunteers waits for the first session. |

<!-- markdownlint-enable MD013 -->

## Later decisions add constraints

The following decisions came after the requirements were approved. Where one
changes a row above, the later decision governs:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

| Decision | What it fixes | Rows it touches |
| --- | --- | --- |
| [D-1046](decisions.md#technology-of-the-modules) | Rust implements the check of a record file, the consensus vote and the digests of media files, called through PyO3, a library that joins Rust to Python. Each rule exists once, and Rust never opens the database. | TC-12, TC-15 |
| [D-1049](decisions.md#technology-of-the-modules) | The screens are TypeScript with React in Electron, and the Python core runs as a local service behind a local API. PACHA makes a playable preview of each clip format that Chromium, the browser engine inside Electron, cannot play. | TC-3 |
| [D-1058](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) | The models worker reads media files and never opens a database. The core turns its results into signed records. | TC-13 |
| S5 of [D-1061](decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) | The installer carries ONNX Runtime only, which runs trained models. PyTorch, which trains them, arrives as an optional training pack, checked by its signature, on computers that train. | TC-4, QA-3 |
| [D-1051](decisions.md#technology-of-the-modules) | Every dependency has a release in the last twelve months, so no unmaintained library enters PACHA. | All |
| [D-1065](decisions.md#repository-release-and-documents) | The installers stay unsigned, so Windows warns before installing them. The repository has been public since 1 December 2026, so the rule that kept it private no longer holds, and the macOS runs cost nothing ([ADR-0044](adr/0044-make-the-repository-public.md)). | TC-2, TC-3 |
| [D-1075](decisions.md#repository-release-and-documents) | Windows gets one installer that needs no administrator rights. macOS gets a disk image with a free ad hoc signature and one approval at first launch, and Linux gets an AppImage. | TC-3, QA-3 |
| [D-1104](decisions.md#repository-release-and-documents) | Every installer is built on GitHub's machines, which replaces the Windows build on the project lead's laptop ([D-1075](decisions.md#repository-release-and-documents)). | TC-3 |
| [D-1082](decisions.md#repository-release-and-documents) | The software never names an organisation, and the PACHA logo is its only mark. | All |
| [D-1106](decisions.md#rules-of-the-code) | Every screen meets WCAG 2.2 level AA: keyboard-only use, text contrast of at least 4.5 to 1, colour never alone, and no text under 12 pixels. | Every screen |
| [D-1072](decisions.md#phase-5-implementation-november-2026) and [D-1101](decisions.md#phase-5-implementation-november-2026) | AI agents work in teams sized by relative points. Sonnet 5.5 writes commands and screens, Haiku 5.5 writes queries, and Opus 5.5 leads the foundation and reviews. | BC-2 |
| [D-1100](decisions.md#phase-5-implementation-november-2026) and [D-1109](decisions.md#phase-5-implementation-november-2026) | The agents' cluster node runs until 16 November 2026 at 19:53, and the work stops at 65% of the week, which leaves the rest for the project lead's other work. The price is computed again after the first 10 pull requests, and the project lead may then ask for one more week. | BC-1, BC-2 |

<!-- markdownlint-enable MD013 -->

## Eight classes of functions shape the architecture

Each class names an architectural problem and the condition under which it
breaks an architecture that ignored it
([D-191](decisions.md#phase-2-requirements-september-to-november-2026)). Phase 3
tested each class
against the context map. Eight classes stay significant, and the map
resolves IFR-3, whose four points share one context, and IFR-6, whose two
translations it draws. The following table gives the ten classes:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

| ID | Architectural problem | Breaks the architecture if |
| --- | --- | --- |
| IFR-1 | Importing a season of 4 TB and more than 100,000 files, which fit in neither memory nor one transaction, and grouping them into sequences as they arrive (TC-8). | Import is neither resumable nor incremental: a failure at the ninety-thousandth file costs the whole import, and a second delivery cannot be added. |
| IFR-2 | A model classifying a batch over days on a CPU, writing one observation per sequence with its probability and the detector's boxes ([D-130](decisions.md#phase-11-the-business-model-august-to-september-2026), QA-3). | Inference runs inside the interface, so closing the application or a crash loses the run and its proposals. |
| IFR-3 | One pattern at four points, where the system proposes and a person disposes: partitioning sequences, taking a batch, disposing of a proposal and suggesting whether to keep a person's answers ([D-072](decisions.md#phase-11-the-business-model-august-to-september-2026), [D-180](decisions.md#phase-2-requirements-september-to-november-2026), [D-182](decisions.md#phase-2-requirements-september-to-november-2026), [D-551](decisions.md#phase-2-requirements-september-to-november-2026)). | The pattern is built four times, so a change to how the system proposes needs four changes that drift apart. |
| IFR-4 | A consensus rule with recommended defaults that the coordinator may change, deciding when each field becomes Final and when an expert's correction takes it out of Final ([D-272](decisions.md#consensus-and-review), [D-691](decisions.md#phase-2-requirements-september-to-november-2026), [D-692](decisions.md#phase-2-requirements-september-to-november-2026)). | The rule is written into the queries that read observations, so changing the rule rewrites the read path that QA-8 protects. |
| IFR-5 | Every disposition kept as an event: no observation overwritten, no media discarded, and the sequence's state derived from its observations ([D-070](decisions.md#phase-11-the-business-model-august-to-september-2026), [D-115](decisions.md#phase-11-the-business-model-august-to-september-2026), [D-133](decisions.md#phase-11-the-business-model-august-to-september-2026), [D-184](decisions.md#phase-2-requirements-september-to-november-2026)). | The store keeps only the current classification, so a Final field's return to Open, the correction rate and who classified what are lost. |
| IFR-6 | Camtrap DP outbound through an open-host service, a published format that readers use without knowing PACHA's model, and a third party's model inbound through the anticorruption layer ([D-084](decisions.md#phase-11-the-business-model-august-to-september-2026), TC-5, UC-28). | A detector's field names reach the core, so every new model or revision of the standard reaches the observations. |
| IFR-7 | Records written on many computers into one store with no server to arbitrate: every act is a signed record, appended, never edited and judged by its arrival time ([D-176](decisions.md#phase-2-requirements-september-to-november-2026), TC-7, TC-15, [D-370](decisions.md#records-and-trust)). | Identity and conflict are not designed in, so two annotators' work merges into one and the loss is silent. |
| IFR-8 | A model lifecycle beyond the delivery that must stay possible: training over a dataset version, a hashed set of labelled media, evaluation by station, one current model per job and retired weights ([D-127](decisions.md#phase-11-the-business-model-august-to-september-2026), [D-852](decisions.md#consensus-and-review), [D-925](decisions.md#phase-2-requirements-september-to-november-2026)). | Media and observations cannot be named as a dataset version, so no training run is repeatable and the published validation claim fails ([D-145](decisions.md#phase-2-requirements-september-to-november-2026)). |
| IFR-9 | Figures read from the whole corpus under domain rules: abundance pooled across a survey with an independence interval, effort in trap-nights, agreement between annotators and the evidence level each caller chooses ([D-141](decisions.md#phase-11-the-business-model-august-to-september-2026), [D-170](decisions.md#phase-2-requirements-september-to-november-2026), [D-175](decisions.md#phase-2-requirements-september-to-november-2026), [D-178](decisions.md#phase-2-requirements-september-to-november-2026)). | The store cannot be read as of a stated dataset version, so no figure can be recomputed, reproduced or defended, and the agreement measure cannot be produced. |
| IFR-10 | Measurement built into PACHA: detector and tracker speed, seconds per sequence, transfer rates, the rule's accuracy, start-up time and memory, kept in an append-only log on the organisation's computers ([D-311](decisions.md#phase-2-requirements-september-to-november-2026)). The same log feeds the six studies of the paper ([D-315](decisions.md#phase-2-requirements-september-to-november-2026)). | The scenarios on this page stay promises nobody can check, and users find a slow step before the team does. |

<!-- markdownlint-enable MD013 -->

Manage cameras and Manage deployments stay out of the table, because they are
plain create, read, update and delete work over a small registry ([D-164](decisions.md#phase-2-requirements-september-to-november-2026),
[D-228](decisions.md#phase-2-requirements-september-to-november-2026)).

## Four assumptions are decided

Each assumption was written down as a guess instead of hidden inside a number
(Design It!, Activity 5). The following table gives each one and what decided
it:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

| ID | Assumption | Rows it affects | How it was decided |
| --- | --- | --- | --- |
| A-1 | The annotators work on mid-range laptops without discrete GPUs, matching TC-4. | QA-1, QA-3, QA-6 | PACHA targets the reference configuration of TC-4, small windows included ([D-399](decisions.md#phase-2-requirements-september-to-november-2026), [D-403](decisions.md#phase-2-requirements-september-to-november-2026)). |
| A-2 | Five to twenty people annotate at once in a season. | QA-6 | The client reported four or five people today and more volunteers to come. PACHA is sized for five to twenty people whatever the group ([D-399](decisions.md#phase-2-requirements-september-to-november-2026)). |
| A-3 | A connection lost while someone works comes back within about a day. | QA-2 | PACHA works online, and the outbox bridges a short outage ([D-370](decisions.md#records-and-trust)). |
| A-4 | Media arrive on external drives, not over a network. | IFR-1, QA-6 | The client confirmed it: cards are read after collection, and the collection lives on hard drives, 40 to 50 percent of it also on Drive. |

<!-- markdownlint-enable MD013 -->

## Tests and logs check the measures

The following checks turn the response measures into pass or fail results:

<!-- markdownlint-disable MD013 -- each table row stays on one line, so it cannot wrap at 80 characters -->

| Check | What it covers | Decision |
| --- | --- | --- |
| Coordinate scan of the shared folder, a non-coordinator's local store and every kind of export | QA-0 | QA-0 runs it before every release. |
| Tamper suite of at least 1,000 altered, forged, deleted, reordered, resent and back-dated files | QA-4 | [D-605](decisions.md#phase-2-requirements-september-to-november-2026) |
| Synchronisation tests at three levels: random histories on a simulated store, the same cases through rclone on a local folder, and real Drive and OneDrive folders, on three systems | QA-2, QA-4 | [D-585](decisions.md#records-and-trust) gates every release. |
| Gherkin acceptance tests, plain-language scenarios run with pytest-bdd, one per flow of each use case | All use cases | [D-412](decisions.md#phase-2-requirements-september-to-november-2026) starts each test from its flow's scenario, and [D-1051](decisions.md#technology-of-the-modules) picks the runner. |
| Benchmarks of the quality attributes with pytest-benchmark | The quality attributes | [D-1047](decisions.md#rules-of-the-code) |
| Accessibility checks with axe, an automatic checker, on every screen in the end-to-end tests | Every screen | [D-1106](decisions.md#rules-of-the-code) |
| Measurement log on the organisation's own computers, never sent elsewhere | Every attribute | [D-311](decisions.md#phase-2-requirements-september-to-november-2026) measures each attribute instead of assuming it (IFR-10). |

<!-- markdownlint-enable MD013 -->

## Open points stay provisional until measured

Each point below names what closes it:

- TC-4 is chosen, not confirmed, and QA-6 awaits measurement on the reference
  configuration. The release tests measure the thresholds of QA-4 ([D-605](decisions.md#phase-2-requirements-september-to-november-2026)).
- QA-1 has no measure yet for sequences that contain video. The first
  volunteer session sets it, because no client validation comes earlier (BC-7).
- Whether the cloud store may sit on a service hosted abroad (Q83, O-36) waits
  for the supervisor's answer before the backend is chosen.
  [D-579](decisions.md#privacy-and-storage) tested only
  Google Drive and OneDrive.
- Q172 asks whether the compute nodes of an HPC reach the internet.
- The consensus rule stays provisional until validated on the organisation's
  data ([D-272](decisions.md#consensus-and-review)).

Source and currency: the ASR workbook, approved on 14 September 2026 ([D-193](decisions.md#product-and-documents))
and amended to 11 November 2026, with the decisions to [D-1110](decisions.md#repository-release-and-documents).
