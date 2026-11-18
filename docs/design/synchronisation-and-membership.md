# Synchronisation and membership design: records travel in signed files

<!-- markdownlint-disable MD013 -- table rows and diagram lines hold one item each and cannot wrap -->

## Overview

Synchronisation and membership, module BC2, owns the organisation, its people and their keys, and the record files that carry every act between computers. The module is an event-sourced domain model with CQRS ([D-1050](../decisions.md#technology-of-the-modules)). Its record-file check is a Rust loop, so each rule exists once ([D-1046](../decisions.md#technology-of-the-modules)). Each computer reads time from the cloud store and never from its own clock ([D-371](../decisions.md#records-and-trust)), and every computer applies records in the order of their stamps ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). This page holds the module's 45 design classes, its services and stores with the adapter and fake of each outside service, the path of one command and one query, and its 60 operations by use case. [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) makes a saved record the event, and [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) gives the module its own SQLite file. [D-1092](../decisions.md#design-points-fixed-before-the-code) fixes the fingerprint of a record, and [D-1093](../decisions.md#design-points-fixed-before-the-code) adds one adapter for each old record-file format.

## Background

The following table defines each technical term this page relies on, with one example from the module:

| Term | Definition | Example |
|---|---|---|
| event sourcing | A way of keeping data in which every change is stored as an event that never changes, and the current state is derived from the events. | The state of a person is derived from the records that created and changed her. |
| CQRS | Command-query responsibility segregation: one model for writing and separate models for reading, kept up to date from what was written. | The people rows of BC2 are a read model, rebuilt from the record files ([D-265](../decisions.md#records-and-trust)). |
| domain model | A pattern of business logic in which aggregates and value objects hold the rules apart from storage and outside systems. | The organisation creates its people and each person creates her role grants. |
| record | A signed entry that states one act and never changes; a change is a newer record that supersedes it. | `PersonRemoval` records that a coordinator deleted a person ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| record file | A JSON Lines file of records that a computer signs with its key and two time-stamp authorities stamp; it is uploaded once and never changed. | One `synchronise` packs the new records of a folder into one record file ([D-581](../decisions.md#records-and-trust)). |
| outbox | The place on a computer's disk where new records wait, in order, until they are sent to the cloud store. | `RecordOutbox` holds the records of every module until `synchronise` sends them. |
| notary stamp | A signed time certificate from an outside time-stamp authority; the later of a record file's two stamps fixes when the file arrived. | `NotaryPort` asks two authorities for a stamp, and `NotaryStamp` keeps each answer ([D-597](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| checkpoint (of a module) | The arrival position of the last record a module handled, which the module keeps in its own file. | `SynchronisationSubscriber` keeps `checkpoint: ArrivalKey` ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| ports and adapters | An architecture that puts storage and outside systems behind interfaces, the ports, each served by an adapter. | `StorageProviderPort` has one adapter for each storage provider. |
| anticorruption layer | A translation layer that keeps an outside system's model out of a context's own model. | `StorageProviderPort` keeps the storage provider's vocabulary out of the domain classes ([D-176](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| adapter and fake | An adapter serves a port with the real outside service; a fake serves the same port in memory, for the tests. | `RcloneStore` serves `CloudStore` through rclone, and `FakeCloudStore` keeps the files in a dictionary. |
| rclone's remote control | The HTTP interface of an rclone daemon, which runs one rclone command per request. | `RcloneStore` lists a folder with the command «operations/list» ([D-263](../decisions.md#privacy-and-storage)). |
| computer key | The signing key of one of a person's computers, registered under her person record. Other computers trust it by its countersignature. | `make_computer_key` creates a new key after a restore or a copy. |
| countersignature | The signed record by which the first coordinator's computer to receive a new key's registration stamps it. | `countersign_key_registration` creates it ([D-954](../decisions.md#records-and-trust)). |
| founding record | The first record of an organisation's store, signed by its founder; it never changes. | `found_organisation` creates it with the key, the spare key, the client and the join code. |
| join code | The short text a coordinator sends a person she invites; it carries the organisation's storage client and the fingerprint of the founding record. | A member pastes it at sign-up (UC-44). |
| module file (SQLite) | The SQLite file in which one module keeps its data. Only that module writes it, and the other modules read it through its views, opened read-only ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The file of BC2 holds the people and key rows. |
| local API | The address on this computer through which the Electron window calls the Python core. It has one address for each operation of the catalog ([D-1050](../decisions.md#technology-of-the-modules); S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | `synchronise` has its own address, and the window calls it when a person asks to synchronise. |

## Design classes

The following diagram shows the people and key classes. The service reaches the keys through its store roles, keyed by the person:

```mermaid
classDiagram
    class Synchronisation {
        <<service>>
    }
    class Organisation
    class Person
    class RoleGrant
    class ComputerKey
    class SpareKey
    class Countersignature
    class FoundingRecord
    class JoinCode
    class StorageClient
    Organisation "1" --> "*" Person : members A29
    Person "1" --> "*" RoleGrant : roleGrants A30
    Synchronisation "1" --> "*" ComputerKey : computerKeys by PersonId
    Synchronisation "1" --> "*" SpareKey : spareKeys by PersonId
    ComputerKey ..> Countersignature : creates
    FoundingRecord ..> ComputerKey : carries
    FoundingRecord ..> SpareKey : carries
    FoundingRecord ..> JoinCode : carries
    FoundingRecord ..> StorageClient : carries
```

The following diagram shows the classes that carry records between computers:

```mermaid
classDiagram
    class Synchronisation {
        <<service>>
    }
    class RecordOutbox
    class Record {
        identifier
        type
        version
        author
        key
        time
        superseded_record
        body
        verdict
        reason
    }
    class RecordFile
    class NotaryStamp
    class RefusedAct
    class Bundle
    class StorageProviderPort {
        <<port>>
    }
    class NotaryPort {
        <<port>>
    }
    Synchronisation ..> RecordOutbox : reads and removes
    Synchronisation ..> RecordFile : creates
    RecordFile ..> NotaryStamp : creates
    Synchronisation ..> RefusedAct : creates
    Synchronisation ..> StorageProviderPort : send, receive_files
    Synchronisation ..> NotaryPort : stamp
    RecordFile "1" o-- "*" Record : holds
    Bundle ..> RecordFile : packs a week of
```

The following table says what each of the 45 classes does:

| Class | Kind | What it does |
|---|---|---|
| `Synchronisation` | service | Receives each operation of the module from the local API and delegates to the domain classes (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): one address per operation). |
| `SynchronisationSubscriber` | service | Reacts to records of other modules and keeps the checkpoint (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `Organisation`, `Person`, `RoleGrant` | entity | The organisation with its settings, its people and the roles granted to each person. |
| `Record`, `RecordFile` | entity | The envelope of eight fields around every record ([D-580](../decisions.md#records-and-trust)) with the verdict of the arrival check and its reason ([D-370](../decisions.md#records-and-trust)), and the signed file that holds records ([D-581](../decisions.md#records-and-trust)). `Record` states the fingerprint as the SHA-256 of the record's line as written ([D-1092](../decisions.md#design-points-fixed-before-the-code)). |
| `NotaryStamp`, `WitnessRecord` | entity | The stamp of a time-stamp authority (TC-16, [D-597](../decisions.md#phase-2-requirements-september-to-november-2026)), and the record by which a coordinator's computer certifies when a file arrived while no notary answered ([D-599](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `Bundle` | entity | One week of record files of one folder, packed for a new computer ([D-581](../decisions.md#records-and-trust)). |
| `PersonFile`, `BlankingAct` | entity | The file of what PACHA knows of a person, and the act on that file that names her by identifier ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `ComputerKey`, `SpareKey`, `Countersignature`, `RegistrationRejection` | entity | The keys of a person and the answer of a coordinator's computer to a key registration ([D-361](../decisions.md#records-and-trust), [D-954](../decisions.md#records-and-trust), [D-1004](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `StorageClient`, `JoinCode`, `FoundingRecord` | entity | The organisation's registration with its storage, the code that carries it, and the first record of the organisation ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026), [D-268](../decisions.md#phase-2-requirements-september-to-november-2026), [D-773](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `ExchangeLog` | entity | The rows of the exchanges this computer made, which `last_exchange` and `last_success` return ([D-1120](../decisions.md#design-points-fixed-before-the-code)). |
| `RoleMatrix`, `RegistrationProof` | value | The use cases each role may start and the part of each that it may do, which `list_role_permissions` reads to build its result, and the proof that a coordinator's computer checks before it countersigns a key registration ([D-1120](../decisions.md#design-points-fixed-before-the-code), [D-954](../decisions.md#records-and-trust)). |
| `RefusedAct`, `LateActGroup` | entity | A received record that failed the arrival check, with its reason, and a group of late acts. The record stays in the history, marked not counted, and a coordinator may count it (strike S13, [D-370](../decisions.md#records-and-trust)). |
| `PersonRemoval`, `PersonFileErasure`, `ComputerKeyRevocation`, `ClientRecord` | entity | The records that delete a person ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)), erase her file ([D-884](../decisions.md#phase-2-requirements-september-to-november-2026)), revoke a key ([D-600](../decisions.md#phase-2-requirements-september-to-november-2026)) and replace the storage client ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `RecordOutbox` | service | Holds the records that wait to be sent; appends, lists and removes them (strike S9, [D-265](../decisions.md#records-and-trust)). |
| `TrustedClock`, `LocalSettings`, `LocalLogin` | service | One instance each: the cloud store's time ([D-371](../decisions.md#records-and-trust)), the settings of this computer, and the login of this computer. |
| Nine views | view | Read assignments, media, models, backups, fields, the organisation, taxonomic groups, storage accounts and Epicollect entries from other modules ([D-1038](../decisions.md#technology-of-the-modules)). |
| `StorageProviderPort` | port | The only door to the storage provider, with 17 methods ([D-176](../decisions.md#phase-2-requirements-september-to-november-2026), [D-263](../decisions.md#privacy-and-storage)). |
| `SecretStore`, `NotaryPort`, `DiskLockPort` | port | The operating system's secure store for keys ([D-885](../decisions.md#phase-2-requirements-september-to-november-2026)), the two time-stamp authorities ([D-597](../decisions.md#phase-2-requirements-september-to-november-2026)) and the check that the disk is locked ([D-959](../decisions.md#phase-2-requirements-september-to-november-2026)). |

The audit of the design (batch B6, G2) added `PersonRemoval`, `PersonFileErasure`, `ComputerKeyRevocation` and `ClientRecord`, because the contracts list them as records and no class declared them.

## Services and stores

The following table lists where the module keeps and reads its data:

| Part | What it holds or does | Decision |
|---|---|---|
| SQLite file of BC2 | The people, key, spare key, person file, founding record and refused act rows, and the one organisation row of the local store. Only BC2 writes it. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-776](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Record files | Every act of every module, signed and stamped; the file is the one copy every computer receives. A Rust loop checks each file. | [D-581](../decisions.md#records-and-trust), [D-1046](../decisions.md#technology-of-the-modules) |
| `RecordOutbox` | Owned by BC2; every module appends its records here through one call, `append(*records)`. | strike S9, [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Record format adapters | One adapter for each old format of the record file, and each module keeps one for each old version of its own record types. | [D-1093](../decisions.md#design-points-fixed-before-the-code) |
| Signing libraries | `cryptography` signs, `rfc3161-client` checks time stamps, and `keyring` keeps the computer's key. | [D-1050](../decisions.md#technology-of-the-modules) |
| `SynchronisationSubscriber` | Handles 15 reactions of the contracts to commands of Annotation, Models and datasets, Media, Publication and the Desktop shell, such as sending their records and uploading card files after an import. | [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |

### Each outside service has an adapter and a fake

Each port of `ports.py` has one adapter in `src/pacha/synchronisation/adapters/` and one fake in `tests/support/`. `ADAPTERS` in `adapters/__init__.py` names the adapter of each port, and the core's start-up reads it (C12 and C13 of [D-1066](../decisions.md#rules-of-the-code)). One set of contract tests in `tests/integration/synchronisation/` runs on each fake and on its adapter. The following table names them:

| Port | Adapter | Fake | Decision |
|---|---|---|---|
| `CloudStore` | `RcloneStore`: writes, reads, lists and removes the store's files through rclone's remote control. `RcloneDaemon` starts rclone on 127.0.0.1, at a port the system chooses, with a password made for each start. | `FakeCloudStore` | [D-263](../decisions.md#privacy-and-storage), [D-1050](../decisions.md#technology-of-the-modules) |
| `StorageProviderPort` | `RcloneStorageProvider`, over a `CloudStore`. Each method gets its body with the task of its operation. UC-10 E21 takes a file's computer from its signed first line, so `files_of_key` will read that line through the Rust check of a record file ([D-1046](../decisions.md#technology-of-the-modules)). | `RcloneStorageProvider` over `FakeCloudStore` | [D-176](../decisions.md#phase-2-requirements-september-to-november-2026), [D-582](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `NotaryPort`, `TimeStampAuthority` | `NotaryList` asks the notaries in order until two stamp, and asks each notary at most once in 15 seconds. `Rfc3161Notary` sends the fingerprint itself for stamping and checks the answer with rfc3161-client. | `FakeNotary` | [D-371](../decisions.md#records-and-trust), [D-597](../decisions.md#phase-2-requirements-september-to-november-2026), [D-599](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `SecretStore` | `KeyringSecretStore` keeps each private key under its fingerprint through keyring, and hands it on only inside a signer. | `FakeComputerKeyStore` | [D-885](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1050](../decisions.md#technology-of-the-modules) |
| `DiskLockPort` | `OsDiskLock` reads LUKS on Linux, FileVault on macOS and BitLocker on Windows. A check that cannot run answers «not locked», so PACHA advises locking the disk. | `FakeDiskLock` | [D-959](../decisions.md#phase-2-requirements-september-to-november-2026) |
| The kernel's `TrustedClock`, `ServerTime`, `Stopwatch` | `StoreClock` gives the web storage's last stated time plus a stopwatch. `WebStorageTime` reads the «Date» header of a HEAD request, and `MonotonicStopwatch` counts on a counter of the computer that keeps running while it sleeps: `CLOCK_BOOTTIME` on Linux, `CLOCK_MONOTONIC` on macOS and `time.monotonic` on Windows. | `FakeServerTime`, `FakeStopwatch` | [D-371](../decisions.md#records-and-trust), S12 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |

The tests start rclone over a remote that is a folder of the test, and a notary that OpenSSL runs on the loopback address, so the pull-request checks need no network. The tests that reach Google's and Microsoft's time and a public notary carry the marker `network` and run in the nightly run ([D-1119](../decisions.md#rules-of-the-code)).

Two points of the outside services stay open for the planner:

- The list of notaries and their trust roots. On 17 November 2026, rfc3161-client 1.0.9 decoded the answer of SSL.com only. rfc3161-client refused the answers of Sectigo, Certum, DigiCert and GlobalSign, whose certificates arrive out of DER order, and FreeTSA's root is missing from Mozilla's list of roots.
- The cross-check against three time servers, and the marks «unchecked» and «estimated» ([D-371](../decisions.md#records-and-trust)). `TrustedClock.now` returns a time without a mark, so these wait for a change of the kernel's protocol. Until then, `StoreClock.now` raises `TimeSourceError` when no web storage has answered since PACHA started. After a restart without a connection, no act that reads the trusted clock can be written, while [D-371](../decisions.md#records-and-trust) has PACHA write offline with the computer's clock plus the last known error, marked «estimated».

## How a command travels

A command enters through the local API, which calls `Synchronisation`. The service asks the ports and the outbox, then creates objects and delegates to them. The following steps follow `synchronise` (UC-10):

1. The local API calls `synchronise(member, trigger, scope)`.
2. `Synchronisation` asks the storage port which files this key already sent, and the outbox whether it remembers sending them.
3. `Synchronisation` reads the records that wait for the folder from the outbox and creates a `RecordFile`.
4. `Synchronisation` asks `NotaryPort` for two stamps, and the file creates a `NotaryStamp` from each answer.
5. `Synchronisation` sends the file through the storage port and removes its records from the outbox.
6. `Synchronisation` receives the files of other computers, and creates a `RefusedAct` for each record that fails its check.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant S as Synchronisation
    participant P as StorageProviderPort
    participant O as RecordOutbox
    participant F as RecordFile
    participant N as NotaryPort
    participant T as NotaryStamp
    participant R as RefusedAct
    API->>S: 1 synchronise(member, trigger, scope)
    S->>P: 2 files_of_key(this_key)
    S->>O: 3, 5 remembers_sending(files), records_for(folder)
    S->>F: 6 create(folder, records)
    S->>N: 7 stamp(file)
    S->>F: 8 add_stamp(answer)
    F->>T: 8.1 create(file, answer)
    S->>P: 9 send(file)
    S->>O: 10 remove(records)
    S->>P: 11 receive_files()
    S->>R: 12 create(record, reason)
```

The command appends no further record, because the files it sends are the records themselves. The other modules apply the received records in stamped order from their own subscribers ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-694](../decisions.md#phase-2-requirements-september-to-november-2026)).

The domain classes carry the work of the other commands. In `found_organisation`, the service creates the organisation, which creates the founder along A29, and the founder receives her coordinator grant along A30. The service creates only the objects that nothing aggregates (audit of batch B6). The founding record carries the key, the spare key, the client and the join code. Annotation's subscriber writes the default consensus rule and fields of the new organisation from it ([D-1098](../decisions.md#design-points-fixed-before-the-code): each module gives identifiers only to its own records).

## How a query travels

A query reads the module's rows and changes nothing. The following steps follow `get_exchange_status` (UC-10):

1. The local API calls `get_exchange_status(member)`.
2. `Synchronisation` reads the last entry of its exchange log.
3. `Synchronisation` reads the size of the outbox, and returns the outcome, the time of the last success and the records waiting.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant S as Synchronisation
    API->>S: 1 get_exchange_status(member)
    S->>S: 2 last_exchange()
    S->>S: 3 size() of the outbox
    S-->>API: ExchangeStatus
```

## Operations by use case

The module has 60 operations: 18 commands and 42 queries. The following table counts them by use case, and an operation that serves two use cases appears under both:

| Use case | Operations | Commands | Queries | Commands named |
|---|---|---|---|---|
| UC-02 Annotate sequence | 1 | 0 | 1 | none |
| UC-10 Synchronise | 10 | 6 | 4 | `countersign_key_registration`, `enter_recovery_code`, `make_computer_key` and 3 more |
| UC-11 Export the dataset | 1 | 1 | 0 | `synchronise` |
| UC-16 Review sequence | 1 | 0 | 1 | none |
| UC-18 Correct a final record | 1 | 0 | 1 | none |
| UC-36 Manage people | 20 | 7 | 13 | `anonymise_person`, `change_language`, `create_person` and 4 more |
| UC-42 Report on assignments | 1 | 0 | 1 | none |
| UC-44 Sign up | 15 | 5 | 10 | `change_display_name`, `countersign_key_registration`, `register_computer_key` and 2 more |
| UC-46 Found the organisation | 14 | 2 | 12 | `found_organisation`, `replace_storage_client` |
| UC-50 Follow background work | 1 | 0 | 1 | none |
| UC-51 Consult pending work | 1 | 0 | 1 | none |

Use case UC-36 holds 20 of the 60 operations, the most of any use case of the module.
