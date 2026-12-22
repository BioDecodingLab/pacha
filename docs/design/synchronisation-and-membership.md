# Synchronisation and membership design: records travel in signed files

<!-- markdownlint-disable MD013 -- table rows and diagram lines hold one item each and cannot wrap -->

## Overview

Synchronisation and membership, module BC2, owns the organisation, its people and their keys, and the record files that carry every act between computers. The module is an event-sourced domain model with CQRS ([D-1050](../decisions.md#technology-of-the-modules)). Its record-file check is a Rust loop, so each rule exists once ([D-1046](../decisions.md#technology-of-the-modules)). Each computer reads time from the cloud store and never from its own clock ([D-371](../decisions.md#records-and-trust)), and every computer applies records in the order of their stamps ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). Six notaries, in the order of [D-371](../decisions.md#records-and-trust), stamp the record files, and the release carries the trust root of each ([D-599](../decisions.md#phase-2-requirements-september-to-november-2026)). [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) makes a saved record the event, and [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) gives the module its own SQLite file. [D-1092](../decisions.md#design-points-fixed-before-the-code) fixes the fingerprint of a record, and [D-1093](../decisions.md#design-points-fixed-before-the-code) adds one adapter for each old record-file format.

This page holds the module's 46 design classes, its services and stores with the adapter and fake of each outside service, the path of one command and one query, the arrival check that refuses files and records, the query that tells the window who uses PACHA, how model weights travel between computers, how a coordinator writes the confidentiality commitment, and its 63 operations by use case. Founding an organisation writes four records that name the founder by identifier and carry her display name, and none carries her full name or contact ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026), [D-933](../decisions.md#phase-2-requirements-september-to-november-2026)). The module's handlers write their rows on every computer. Recording a person, changing her roles and signing her up write `Person`, `RoleGrant` and `ComputerKeyRegistration` records, each naming a person by identifier ([D-265](../decisions.md#records-and-trust), [D-580](../decisions.md#records-and-trust)). The founding screens read tables of storage facts, advice and guide steps that the module keeps, and a join code that carries the client and the fingerprint of the founding record ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026), [D-812](../decisions.md#phase-2-requirements-september-to-november-2026)). A card's files go up once its import finishes, each checked against the hash that the storage reports, and once all are up the importing computer writes a `CardUpload` record for its next record file ([D-574](../decisions.md#phase-2-requirements-september-to-november-2026), [D-584](../decisions.md#phase-2-requirements-september-to-november-2026), UC-10 V3.2). At every exchange, a coordinator's computer reads who can open each folder, removes the accesses that [D-877](../decisions.md#phase-2-requirements-september-to-november-2026) names and alerts every coordinator (UC-10 E10, [D-595](../decisions.md#phase-2-requirements-september-to-november-2026)).

## Background

The following table defines each technical term this page relies on, with one example from the module:

| Term | Definition | Example |
|---|---|---|
| listing mark | The storage's mark of a listing, from which its list of changes goes on: a page token in Google Drive, a delta link in OneDrive. | Olga's computer keeps the shared folder's page token, and her next exchange asks Drive only for the changes since it. |
| event sourcing | A way of keeping data in which every change is stored as an event that never changes, and the current state is derived from the events. | The state of a person is derived from the records that created and changed her. |
| CQRS | Command-query responsibility segregation: one model for writing and separate models for reading, kept up to date from what was written. | The people rows of BC2 are a read model, rebuilt from the record files ([D-265](../decisions.md#records-and-trust)). |
| domain model | A pattern of business logic in which aggregates and value objects hold the rules apart from storage and outside systems. | The organisation creates its people and each person creates her role grants. |
| record | A signed entry that states one act and never changes; a change is a newer record that supersedes it. | `PersonRemoval` records that a coordinator deleted a person ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| record file | A JSON Lines file of records that a computer signs with its key and two time-stamp authorities stamp; it is uploaded once and never changed. | One `synchronise` packs the new records of a folder into one record file ([D-581](../decisions.md#records-and-trust)). |
| outbox | The place on a computer's disk where new records wait, in order, until they are sent to the cloud store. | `RecordOutbox` holds the records of every module until `synchronise` sends them. |
| notary stamp | A signed time certificate from an outside time-stamp authority; the later of a record file's two stamps fixes when the file arrived. | `NotaryPort` asks two authorities for a stamp, and `NotaryStamp` keeps each answer ([D-597](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| checked and estimated time | The checked time is the time on which most outside sources agree, plus the stopwatch since the check; the sources are a web storage and three time servers, or on a network drive the servers alone. The estimated time is the computer's clock plus its last known error, written while no check has given a time since PACHA started. | An answer made offline after a restart without a connection carries an estimated time ([D-371](../decisions.md#records-and-trust)). |
| stopwatch | A counter of the computer that nobody can set, which measures the time since PACHA last checked the time. | Twelve minutes after a check that gave 10:00, the stopwatch has counted 720 s, and an act gets 10:12. |
| trust root | A certificate that PACHA trusts as given; a stamp checks only when its notary's certificate chains to that notary's root. | Sectigo's stamps chain to USERTrust RSA Certification Authority, which the release carries. |
| DER | The distinguished encoding rules of ASN.1, the notation in which RFC 3161 and RFC 5652 define their messages. DER gives each value one encoding and puts the members of a set in ascending order of their bytes. | rfc3161-client refuses an answer whose certificates break that order, so `in_der_order` sorts them first. |
| checkpoint (of a module) | The arrival position of the last record a module handled, which the module keeps in its own file. | `SynchronisationSubscriber` keeps `checkpoint: ArrivalKey` ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| vacated place | A row of `vacated_place` that keeps the former position, in the arrival order, of a copy that lost the count or moved to an earlier stamp. Every subscriber past it replays. | A copy stamped 10:03 gives the count to a copy stamped 10:01 and leaves a vacated place at 10:03. |
| ports and adapters | An architecture that puts storage and outside systems behind interfaces, the ports, each served by an adapter. | `StorageProviderPort` has one adapter for each storage provider. |
| anticorruption layer | A translation layer that keeps an outside system's model out of a context's own model. | `StorageProviderPort` keeps the storage provider's vocabulary out of the domain classes ([D-176](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| adapter and fake | An adapter serves a port with the real outside service; a fake serves the same port in memory, for the tests. | `RcloneStore` serves `CloudStore` through rclone, and `FakeCloudStore` keeps the files in a dictionary. |
| rclone's remote control | The HTTP interface of an rclone daemon, which runs one rclone command per request. | `RcloneStore` lists a folder with the command «operations/list» ([D-263](../decisions.md#privacy-and-storage)). |
| provider hash | The hash that a storage computes for each file it holds and reports without a download. | OneDrive reports QuickXorHash, and PACHA compares it with the digest of the photo it sent ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| computer key | The signing key of one of a person's computers, registered under her person record. Other computers trust it by its countersignature. | `make_computer_key` creates a new key after a restore or a copy. |
| countersignature | The signed record by which the first coordinator's computer to receive a new key's registration stamps it. | `countersign_key_registration` creates it ([D-954](../decisions.md#records-and-trust)). |
| founding record | The first record of an organisation's store, signed by its founder; it never changes. | `found_organisation` creates it with the key, the spare key, the client and the join code. |
| join code | The short text a coordinator sends a person she invites; it carries the organisation's storage client and the fingerprint of the founding record. | A member pastes it at sign-up (UC-44). |
| person file | A small file of one person in a folder of the organisation: the shared folder keeps her names, and the coordinators' folder keeps her contact ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)). | `delete_person` writes one `PersonFileErasure` record for each of her two files. |
| blanking act | A record that removes the text of a person's display name from her `Person` records and keeps each record's fingerprint, so the record series still checks ([D-953](../decisions.md#records-and-trust)). | Once Nuno is anonymised, no record shows «Nuno P.». |
| module file (SQLite) | The SQLite file in which one module keeps its data. Only that module writes it, and the other modules read it through its views, opened read-only ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | The file of BC2 holds the people and key rows. |
| local API | The address on this computer through which the Electron window calls the Python core. It has one address for each operation of the catalog ([D-1050](../decisions.md#technology-of-the-modules); S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). | `synchronise` has its own address, and the window calls it when a person asks to synchronise. |
| network drive | A shared folder on a server of the office's network, which the computer mounts as a folder of its own; it has no storage accounts ([D-812](../decisions.md#phase-2-requirements-september-to-november-2026)). | A drive mounted at `/mnt/office` offers the place `/mnt/office/Proyectos`. |
| role matrix and enforcement point | The role matrix states which roles may make each act; the enforcement point is the one place in the core that checks every act against it and records each refusal ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). | The row of `create_person` admits a coordinator, so an annotator's call is refused. |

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
    class CardUpload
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
    Synchronisation ..> CardUpload : creates after the upload
```

The following table says what each of the 46 classes does:

| Class | Kind | What it does |
|---|---|---|
| `Synchronisation` | service | Receives each operation of the module from the local API and delegates to the domain classes (S1 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): one address per operation). |
| `SynchronisationSubscriber` | service | Reacts to records of other modules and keeps the checkpoint (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| `Organisation`, `Person`, `RoleGrant` | entity | The organisation with its settings, its people and the roles granted to each person. |
| `Record`, `RecordFile` | entity | The envelope of eight fields around every record ([D-580](../decisions.md#records-and-trust)) with the verdict of the arrival check and its reason ([D-370](../decisions.md#records-and-trust)), and the signed file that holds records ([D-581](../decisions.md#records-and-trust)). `Record` states the fingerprint as the SHA-256 of the record's line as written ([D-1092](../decisions.md#design-points-fixed-before-the-code)). |
| `NotaryStamp`, `WitnessRecord` | entity | The stamp of a time-stamp authority (TC-16, [D-597](../decisions.md#phase-2-requirements-september-to-november-2026)), and the record by which a coordinator's computer certifies when a file arrived while no notary answered ([D-599](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `Bundle` | entity | One week of record files of one folder, packed for a new computer ([D-581](../decisions.md#records-and-trust)). |
| `CardUpload` | entity | The record that every medium this computer imported of a card lies in the cloud store with its fingerprint (UC-10 V3.2, [D-584](../decisions.md#phase-2-requirements-september-to-november-2026)). The planner added it on 3 December 2026 ([D-1114](../decisions.md#how-the-coding-runs)). |
| `PersonFile`, `BlankingAct` | entity | The file of what PACHA knows of a person, and the act on that file that names her by identifier ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `ComputerKey`, `SpareKey`, `Countersignature`, `RegistrationRejection` | entity | The keys of a person and the answer of a coordinator's computer to a key registration ([D-361](../decisions.md#records-and-trust), [D-954](../decisions.md#records-and-trust), [D-1004](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `StorageClient`, `JoinCode`, `FoundingRecord` | entity | The organisation's registration with its storage, the code that carries it, and the first record of the organisation ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026), [D-268](../decisions.md#phase-2-requirements-september-to-november-2026), [D-773](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `ExchangeLog` | entity | The rows of the exchanges this computer made, which `last_exchange` and `last_success` return ([D-1120](../decisions.md#design-points-fixed-before-the-code)). |
| `RoleMatrix`, `RegistrationProof` | value | The use cases each role may start and the part of each that it may do, which `list_role_permissions` reads to build its result, and the proof that a coordinator's computer checks before it countersigns a key registration ([D-1120](../decisions.md#design-points-fixed-before-the-code), [D-954](../decisions.md#records-and-trust)). |
| `RefusedAct`, `LateActGroup` | entity | A received record that failed the arrival check, with its reason, and a group of late acts. The record stays in the history, marked not counted, and a coordinator may count it (strike S13, [D-370](../decisions.md#records-and-trust)). |
| `PersonRemoval`, `PersonFileErasure`, `ComputerKeyRevocation`, `ClientRecord` | entity | The records that delete a person ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)), erase her file ([D-884](../decisions.md#phase-2-requirements-september-to-november-2026)), revoke a key ([D-600](../decisions.md#phase-2-requirements-september-to-november-2026)) and replace the storage client ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `RecordOutbox` | service | Holds the records that wait to be sent; appends, lists and removes them (strike S9, [D-265](../decisions.md#records-and-trust)). |
| `TrustedClock`, `LocalSettings`, `LocalLogin` | service | One instance each: the cloud store's time ([D-371](../decisions.md#records-and-trust)), the settings of this computer, and the login of this computer, which also names the person who uses PACHA under it. |
| Nine views | view | Read assignments, media, models, backups, fields, the organisation, taxonomic groups, storage accounts and Epicollect entries from other modules ([D-1038](../decisions.md#technology-of-the-modules)). |
| `StorageProviderPort` | port | The only door to the storage provider, with 17 methods ([D-176](../decisions.md#phase-2-requirements-september-to-november-2026), [D-263](../decisions.md#privacy-and-storage)). |
| `SecretStore`, `NotaryPort`, `DiskLockPort` | port | The operating system's secure store for keys ([D-885](../decisions.md#phase-2-requirements-september-to-november-2026)), the two time-stamp authorities ([D-597](../decisions.md#phase-2-requirements-september-to-november-2026)) and the check that the disk is locked ([D-959](../decisions.md#phase-2-requirements-september-to-november-2026)). |

The audit of the design (batch B6, G2) added `PersonRemoval`, `PersonFileErasure`, `ComputerKeyRevocation` and `ClientRecord`, because the contracts list them as records and no class declared them.

## Services and stores

The following table lists where the module keeps and reads its data:

| Part | What it holds or does | Decision |
|---|---|---|
| SQLite file of BC2 | The people, key, spare key, person file, founding record and refused act rows, and the one organisation row of the local store; only BC2 writes it. The exchange adds `received_file`, the arrival columns of `record` with each line's fingerprint, and the columns of `exchange_log` ([D-583](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1092](../decisions.md#design-points-fixed-before-the-code)), the clock adds `clock_error` ([D-371](../decisions.md#records-and-trust)), and the storage adapter adds `organisation_folder`, the path of «PACHA · name» on this computer ([D-361](../decisions.md#records-and-trust)). | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-776](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Record files | Every act of every module, signed and stamped; the file is the one copy every computer receives. A Rust loop checks each file. | [D-581](../decisions.md#records-and-trust), [D-1046](../decisions.md#technology-of-the-modules) |
| `RecordOutbox` | Owned by BC2; every module appends its records here through one call, `append(*records)`. | strike S9, [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| Folder rules | The outbox asks a `FolderRule` for each record's folder: `TypeFolderRule` sends a listed type to its line's folder, such as Media's `BackupPassword` to the coordinators' folder, and any other record to the shared folder. `OneFolder` sends every record to one folder, for tests. | [D-354](../decisions.md#privacy-and-storage), [D-1066](../decisions.md#rules-of-the-code), C13 and C17 |
| Answer folders | `AnswerFolderRule` sends each new answer to the folder that its field's readers admit: the coordinators' folder, the third folder, or the shared folder for a field that every member reads. The rule reads the readers through Annotation's `FieldView` when the outbox takes the answer, and hands every other record to `TypeFolderRule`. | [D-955](../decisions.md#privacy-and-storage), [D-354](../decisions.md#privacy-and-storage), C11 and C17 of [D-1066](../decisions.md#rules-of-the-code) |
| Third folder | `ThirdFolderHandler` keeps in `third_folder_act` each arrived act that admits experts and specialists to a field. The computer whose key signed the first such act that Annotation counts, as `FieldView.version_counts` tells, makes the folder through `CloudStore.make_folders` at its next exchange, before it sends, with «editors can share» off where the storage allows it. | [D-955](../decisions.md#privacy-and-storage), [D-357](../decisions.md#privacy-and-storage); the planner's decision of 17 December 2026 under [D-1114](../decisions.md#how-the-coding-runs) |
| Record format adapters | One adapter for each old format of the record file, and each module keeps one for each old version of its own record types. | [D-1093](../decisions.md#design-points-fixed-before-the-code) |
| Signing libraries | `cryptography` signs, `rfc3161-client` checks time stamps, and `keyring` keeps the computer's key. | [D-1050](../decisions.md#technology-of-the-modules) |
| `SynchronisationSubscriber` | Handles 15 reactions of the contracts to commands of Annotation, Models and datasets, Media, Publication and the Desktop shell, such as sending their records and uploading card files after an import. Its handlers of four record types of Models and datasets keep `model_weights`, and `WeightFiles` moves the weights files (see «How model weights travel between computers»). | [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `ChangedCards` | The subscriber's handler of Media's `CardMedium` record notes each card for the upload in the table `changed_card` (`card_changes.py`). The upload reads only the noted cards (see «How a card's files reach the cloud store»). | [D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `LicenceHandler` | Sets the organisation's two default licences from Publication's `LicenceRecord` once the record arrives and counts (`licences.py`). The record that arrived last gives the licences, and the arrival check judges the record by the writers of `Organisation`. | [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-370](../decisions.md#records-and-trust) |

### Each outside service has an adapter and a fake

Each port of `ports.py` has one adapter in `src/pacha/synchronisation/adapters/` and one fake in `tests/support/`. `ADAPTERS` in `adapters/__init__.py` names the adapter of each port, and the core's start-up reads it (C12 and C13 of [D-1066](../decisions.md#rules-of-the-code)). One set of contract tests in `tests/integration/synchronisation/` runs on each fake and on its adapter. The following table names them:

| Port | Adapter | Fake | Decision |
|---|---|---|---|
| `CloudStore` | `RcloneStore`: writes, reads, lists and removes the store's files, lists the folders one level deep, and makes and removes folders, through rclone's remote control, whose answers it checks against the forms of `adapters/rclone_replies.py`. `RcloneDaemon` starts rclone on 127.0.0.1, at a port the system chooses, with a password made for each start and the folder of PACHA's rclone configuration file as rclone's home. | `FakeCloudStore` | [D-263](../decisions.md#privacy-and-storage), [D-1050](../decisions.md#technology-of-the-modules) |
| `CloudStore`, in the running core | `SignedInStore` sends a path inside a network drive to `RcloneStore` at the root of the drive's file system, and any other path raises `CloudStoreError` until task S19 builds a web storage's sign-in. Media's stores call rclone through `rclone_name`, rclone's own name of a path such as «Z:/PACHA · Bosque», and a new version's installer is read through `reading_in_chunks`, which calls `RcloneControl.downloading`. | `FakeNetworkDrives` decides which paths a drive holds | [D-812](../decisions.md#phase-2-requirements-september-to-november-2026), [D-591](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `StorageProviderPort` | `RcloneStorageProvider`, over a `CloudStore`, gives bodies to `create_folders`, `write_person_files`, `remove_folders` and `folder_named`, and on a network drive to `places_for`, `connection_state` and `sharing_lock_of` through `DrivePlaces` and to `folder_at` ([D-812](../decisions.md#phase-2-requirements-september-to-november-2026)). The exchange reads and writes record files through `CloudStore` and takes a file's computer from its signed first line through the Rust check ([D-1046](../decisions.md#technology-of-the-modules)), so `files_of_key`, `send` and `receive_files` stay skeletons. | `ScriptedStorage` in `tests/support/storage_console.py` is the real adapter for folders and files, with the answers of the sign-in and the console from a script | [D-176](../decisions.md#phase-2-requirements-september-to-november-2026), [D-582](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `StorageProviderPort`, for the access check | `accesses_of`, `remove_access` and `lock_sharing` serve a network drive through `DrivePermissions` in `adapters/folder_access.py`, which reads and clears the folder's permission for everyone else. A folder on a web storage raises `CloudStoreError`, since no task reads or changes its accesses through the Drive API or Microsoft Graph yet. | `ScriptedStorage` scripts the accesses of each folder, those it keeps and the folders whose «editors can share» is on | [D-595](../decisions.md#phase-2-requirements-september-to-november-2026), [D-812](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `ProviderHashes` | `RcloneHashes` in `adapters/provider_hashes.py` reads the storage's hashes through rclone's «fsinfo», «list» and «stat» with the option «showHash». The running core's `SignedInStore` serves this port too, routing each path as it routes files. | `StoreHashes` in `tests/support/media_upload.py` | [D-584](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `NetworkDrives` | `SystemNetworkDrives` reads the network mounts of Linux in `/proc/self/mounts` (NFS, SMB, AFS, Ceph, SSHFS), of macOS in `mount` (SMB, NFS, AFP, WebDAV), and the network drives of Windows through PowerShell. The variable `PACHA_NETWORK_DRIVES` names a test's folders instead. | `FakeNetworkDrives` in `tests/support/network_drive.py` | [D-812](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `NotaryPort`, `TimeStampAuthority`, `StampChecker` | `NotaryList` asks the notaries of `PACHA_NOTARIES` in order until two stamp, and asks each notary at most once in 15 seconds. `Rfc3161Notary` sends the fingerprint itself for stamping and checks the answer with rfc3161-client, and `Rfc3161StampChecker` checks an arriving file's stamps against each notary's root, without a nonce, and reads the time from each stamp. | `FakeNotary`, `FakeStampChecker` | [D-371](../decisions.md#records-and-trust), [D-597](../decisions.md#phase-2-requirements-september-to-november-2026), [D-599](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `SecretStore` | `KeyringSecretStore` keeps each private key under its fingerprint through keyring, and hands it on only inside a signer. `KeyringSecretStore` also keeps a recovery code in memory until `take_recovery_code` gives it once, and keeps the secret of each storage client and the storage account of this login in the secure store. | `FakeComputerKeyStore` | [D-885](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1050](../decisions.md#technology-of-the-modules), [D-772](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `OrganisationFolderStore` | `KeptOrganisationFolder` keeps the path of «PACHA · name» in the one-row table `organisation_folder`, which `kept_folder_in` reads through a connection of its own for the thread that copies an installer. `RcloneStorageProvider` keeps it when the person files of a founding or a sign-up reach the folder, and forgets it before a failed founding removes the folder. | `FakeOrganisationFolders` | [D-361](../decisions.md#records-and-trust), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |
| `DiskLockPort` | `OsDiskLock` reads LUKS on Linux, FileVault on macOS and BitLocker on Windows, and names the lock that the system offers. A check that cannot run answers «not locked», so PACHA advises locking the disk. | `FakeDiskLock` | [D-959](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `InterfaceLocale` | `OsInterfaceLocale` reads the display language of Windows, the first language of macOS and the variables of the Unix convention on Linux, and gives the locale's name. | `FakeInterfaceLocale` | Q9 of `found_organisation` |
| The kernel's `TrustedClock`, and the module's `TimeCheck` | `StoreClock` asks the sources at each `check` and gives the time of those that agree, plus the stopwatch since then, with its mark. While no check has given a time since PACHA started, it gives the computer's clock plus the kept error, marked estimated. | `FakeClock` in `tests/support/clock.py` | [D-371](../decisions.md#records-and-trust), C13 of [D-1066](../decisions.md#rules-of-the-code) |
| `ServerTime`, `Stopwatch`, `ComputerClock`, `ClockErrorStore` | `WebStorageTime` reads a web storage's «Date» header, `SntpServer` sends a time server one query of the Simple Network Time Protocol (RFC 4330), and `SystemClock` reads the computer's clock. `MonotonicStopwatch` counts on `CLOCK_BOOTTIME` on Linux, `CLOCK_MONOTONIC` on macOS and `time.monotonic` on Windows, which keep counting while the computer sleeps, and `KeptClockError` keeps the last error in `clock_error`. | `FakeServerTime`, `FakeStopwatch`, `FakeComputerClock`, `FakeClockErrors` | [D-371](../decisions.md#records-and-trust), S12 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) |

At every start, rclone looks in the person's home folder for a configuration file of its own, even when it receives PACHA's file. A home folder on a network server that stops answering therefore holds rclone back before it listens. `RcloneDaemon` gives rclone the folder of PACHA's file as its home and leaves out `XDG_CONFIG_HOME` and `XDG_CACHE_HOME`, so on Linux and macOS rclone's cache follows that folder too ([D-263](../decisions.md#privacy-and-storage)). A start that fails says whether rclone ended, with its exit code, or kept running without listening; the message leaves out rclone's log, which could repeat a token. Code 2 means that rclone refused one of its options or that Go's runtime ended it, as the runtime does when the system refuses rclone a thread; the node's limit of processes caused it until `scripts/check.sh` raised that limit ([repository layout](../repository-layout.md#scriptschecksh-runs-the-pull-request-checks-at-once-and-the-timed-ones-alone)).

The tests start rclone over a remote that is a folder of the test, and a notary that OpenSSL runs on the loopback address, so the pull-request checks need no network. One answer of each listed notary, recorded on 26 November 2026, lets those checks read every notary's real form. The tests that reach Google's and Microsoft's time and each listed notary carry the marker `network` and run in the nightly run ([D-1119](../decisions.md#rules-of-the-code)).

### The clock marks each time by its source

The trusted time carries one of three marks, which the kernel's `TimeMark` names ([D-371](../decisions.md#records-and-trust)). The following table gives each mark with its source:

| Mark | When | The time |
|---|---|---|
| Checked | A web storage or the time servers answered, and more than half of the answers agree. | The middle time of the sources that agree, plus the stopwatch since the check. |
| Unchecked | No outside source answered, on a network drive whose own clock did. | The drive's time, plus the stopwatch since the check. |
| Estimated | No check has given a time since PACHA started, because no source answered or the sources disagreed, and an earlier check kept the computer's error. | The computer's clock plus that error, as each act reads it. |

Two sources agree when their times, carried to one moment by the stopwatch, lie at most one second apart. The tolerance follows the finding of [D-371](../decisions.md#records-and-trust) that 49 of 50 web storages answered within one second of each other. For example, a storage at 10:00:00 and servers at 10:00:00.4, 10:00:00.5 and 10:00:30 give 10:00:00.4, and the server at 10:00:30 is left out. When no majority agrees, the check fails and the last time stays.

The following table lists the points of the clock that the code decides beyond the design. Each is reopenable by the planner ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does | Why |
|---|---|---|
| When PACHA checks | `Core.compose` checks once the files are open, and every exchange checks first through `ExchangeServices.time`. The first reading asks the sources only when no check ran. | [D-371](../decisions.md#records-and-trust) has PACHA check the time when it opens and at every synchronisation, and an offline act must not wait for the sources each time. |
| The kept error | Every check that gives a time keeps the trusted time less the computer's clock, in microseconds, in one row, which joins a transaction that a command of the module holds open. The replay never clears the row; an update that rebuilds the file does. | The error must outlive a restart, and no record gives it (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A command may read the time first inside its own transaction, and SQLite refuses a second transaction on the same connection. |
| A computer that never checked | `StoreClock` raises `TimeSourceError`, and the act answers 503. | No source answered since PACHA started, and no earlier check kept an error. |
| One clock in two places | The running core hands one `StoreClock` over the three time servers to `KernelPorts.clock` and `ExchangeServices.time`, over `KeptClockError` of the module's open file. | The acts then read the time that the last check kept. A network drive is the one storage before task S19. |
| A drive's own clock | The running core passes no drive clock to `TimeSources`, because no adapter reads one yet, although `sources_for(StorageKind.NETWORK_DRIVE, drive)` takes it. | [D-371](../decisions.md#records-and-trust) gives an Unchecked time from the drive's clock when no outside source answers. Until an adapter reads it, a computer that never reached a time server answers every act with 503, a founding included. |

### Six notaries stamp under roots that the release carries

`PACHA_NOTARIES` in `adapters/notaries.py` lists the notaries of this version in the order of [D-371](../decisions.md#records-and-trust): two preferred notaries, then four backups. A later version adds or drops a notary with one row (C13 of [D-1066](../decisions.md#rules-of-the-code)). The release carries each notary's root in `adapters/notary_roots.py`, and a stamp checks against its own notary's root alone, so no computer's list of roots decides ([D-599](../decisions.md#phase-2-requirements-september-to-november-2026)). The core holds one `NotaryList` for the whole process, so the pause of 15 seconds covers every exchange. The following table lists the notaries; `root_sha256` holds each root's whole SHA-256:

| Order | Notary | Address | Root | Source of the root | SHA-256 of the root, first 16 digits |
|---|---|---|---|---|---|
| 1 | Sectigo | `http://timestamp.sectigo.com` | USERTrust RSA Certification Authority, valid until 18 January 2038 | Mozilla's list of roots, as certifi 2026.10.23 carries it | `e793c9b02fd8aa13` |
| 2 | Certum | `http://time.certum.pl` | Certum Trusted Network CA 2, valid until 6 October 2046 | Mozilla's list of roots | `b676f2eddae8775c` |
| 3 | DigiCert | `http://timestamp.digicert.com` | DigiCert Trusted Root G4, valid until 15 January 2038 | Mozilla's list of roots | `552f7bdcf1a7af9e` |
| 4 | GlobalSign | `http://timestamp.globalsign.com/tsa/r6advanced1` | GlobalSign Root CA - R6, valid until 10 December 2034 | Mozilla's list of roots | `2cabeafe37d06ca2` |
| 5 | SSL.com | `http://ts.ssl.com` | SSL.com Root Certification Authority RSA, valid until 12 February 2041 | Mozilla's list of roots | `85666a562ee0be5c` |
| 6 | FreeTSA | `https://freetsa.org/tsr` | FreeTSA's own root, valid until 7 March 2041 | FreeTSA's site, `https://freetsa.org/files/cacert.pem`, because Mozilla's list lacks it | `a6379e7cecc05faa` |

Sectigo, Certum, DigiCert and GlobalSign send their certificates out of DER order, which rfc3161-client 1.0.9 refuses. `in_der_order` sorts the certificates first and changes no other byte. No signature covers their order (RFC 5652, section 5.4), so each stamp's signature still decides. Five addresses use plain HTTP, which suffices, because each notary signs its answer and the check reads only the signed stamp.

## How a command travels

A command enters through the local API, which calls `Synchronisation`. The service asks the ports and the outbox, then creates objects and delegates to them. The exchange of `synchronise` (UC-10) is the exception: `Synchronisation` hands it to `Exchange`, which runs the six steps of [D-583](../decisions.md#phase-2-requirements-september-to-november-2026) over its two halves. The following steps follow it:

1. The local API calls `synchronise(member, trigger, scope)`.
2. `Exchange` lists the files of this key in the cloud store, reads those that it did not judge, and asks the outbox whether it remembers sending them. `Exchange` raises `KeyFilesNotRemembered` when it does not, and sends and logs nothing.
3. Pack: `Outgoing` writes one file for each folder with new records into `outgoing/`, through the outbox. Send: it asks the notaries to stamp each file's fingerprint, adds the stamps to the last line, uploads the file, removes its records from the outbox and deletes the local copy.
4. Look at the cloud: `Incoming` lists the readable folders and picks the paths that it never judged.
5. Download and check: it reads each new file, and the Rust check judges its signature and its place in its series ([D-1046](../decisions.md#technology-of-the-modules)). Two valid stamps fix the file's arrival.
6. Apply and tell: it keeps each record with its verdict, and the bus hands the records to the modules in arrival order. `Exchange` logs the exchange and finishes its background task.

The following diagram shows the same steps:

```mermaid
sequenceDiagram
    participant API as LocalAPI
    participant S as Synchronisation
    participant X as Exchange
    participant O as RecordOutbox
    participant C as CloudStore
    participant N as NotaryPort
    participant B as RecordBus
    API->>S: 1 synchronise(member, trigger, scope)
    S->>X: run(member, trigger, scope)
    X->>C: 2 list_files, read_file
    X->>O: 2, 3 remembers_sending, records_for, write_file
    X->>N: 3 stamp_fingerprint(fingerprint)
    X->>C: 3 write_file(path, content)
    X->>O: 3 remove(records)
    X->>C: 4, 5 list_files, read_file
    X->>B: 6 catch_up()
```

The command appends no further record in the normal case, because the files it sends are the records themselves. The other modules apply the received records in stamped order from their own subscribers ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-694](../decisions.md#phase-2-requirements-september-to-november-2026)).

### The points that the code decides beyond the design

The following points are the code's own, each with its reason. A later task changes one by changing its row here and its test:

| Point | What the code does | Reason |
|---|---|---|
| Schedule | `ExchangePolicy` says when an exchange sends, and `ExchangeTimer` starts a clock exchange every five minutes. A request sends at most once a minute, and the clock exchange after an unreachable store sends at once. | One place for the intervals of [D-583](../decisions.md#phase-2-requirements-september-to-november-2026), apart from the six steps (C15 of [D-1066](../decisions.md#rules-of-the-code)); the minute is the floor of UC-10 main step 2. |
| Services of the exchange | `Exchange` reads the store's files through `CloudStore` and stamps through `NotaryPort.stamp_fingerprint`. `RecordFile.create`, `RecordFile.add_stamp` and `NotaryStamp.create` keep their skeleton bodies. | The values travel as bytes, so no object needs them. |
| A file half sent | A packed file waits in `outgoing/` until the store holds it whole. The next exchange sends it again, whatever the trigger, unless only the reserve is left ([A refusing or full store decides each act](#a-refusing-or-full-store-decides-each-act)); a file that the store holds only in part has not arrived and gets no row. | [D-590](../decisions.md#phase-2-requirements-september-to-november-2026): nothing incomplete counts, and a file half sent is completed from the outbox. |
| File names | A file goes to `<folder>/records/<day>/<time>-<16 characters of the key>-<number>.jsonl`. | [D-582](../decisions.md#phase-2-requirements-september-to-november-2026) names the form, and the number of the first line places the file. |
| Stamp pending | A file without a stamp waits on every computer, and a file with one counts provisionally from it, until the author's next file carries both stamps in a `FileStamps` record. Only such a record in a file that the same key signed releases the file and its copies, whatever key the record's envelope names, since a notary stamps any fingerprint on request. | [D-597](../decisions.md#phase-2-requirements-september-to-november-2026): the next file carries the stamps, and UC-10 E11 counts a file provisionally from a lone stamp. The notary list asks a notary once in 15 seconds, so an exchange queues the stamps of one file. |
| Files that wait | A file of a key whose registration has not arrived waits, and so does a file without a valid stamp or witness. Both keep their lines in `received_file` and count when the key, the stamps or a witness arrive. | [D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): a record handled once its stamp arrives. UC-10 V6 keeps the answers of an unregistered key waiting. |
| Held files | `ExchangeStore.settle` keeps the bytes of each accepted file in `synchronisation_held.sqlite3`, beside the module's file, before it accepts the file. After each receiving turn, `StoreRepair` compares the listing's sizes with these files and downloads only an accepted copy whose size changed, to judge it again. | [D-267](../decisions.md#phase-2-requirements-september-to-november-2026): every computer keeps every record file. S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): an update rebuilds the module's file from the store, which no longer holds a lost file. |
| Copies | A byte-for-byte copy of an accepted file under another path stays marked repeated, and a copy whose stamps give a later arrival stays marked rejected; neither applies a record. A copy whose stamps give an earlier arrival takes the accepted file's place, which is then marked rejected, so every computer keeps the same file whichever it read first. | [D-601](../decisions.md#phase-2-requirements-september-to-november-2026): the copy with the earliest stamp counts, and later copies are kept, marked repeated. |
| A restored file | A file that a restore writes back into the cloud folder passes the same check as any other file: each record against its fingerprint, and the list against its signature and stamps. When the file went up without stamps and its author's next file arrived first, `ExchangeStore.carried_stamps` gives the stamps of that next file's `FileStamps` record, read only from a file that the same key signed. | [D-953](../decisions.md#records-and-trust): the author signs the list of fingerprints, and UC-15 V5.4 checks each restored file. [D-597](../decisions.md#phase-2-requirements-september-to-november-2026) lets only the author's next file carry its stamps, so another key's file fixes nothing, whatever key its record names ([RF-2](../security/threat-model.md#computers-meet-in-the-cloud-store-through-the-record-files)). |
| Stamps read twice | A copy of the file that carried the stamps, such as one that a restore writes under a new path, stays marked repeated and applies no record, so the stamps count once. | C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) and [D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): a record handled twice has no effect. UC-15 V5.4 writes restored files back under paths of their own. |
| Arrived records | `record` keeps each body as the JSON of its line, with its booleans and its key order. A replay therefore hands each handler the record as its author wrote it. | [D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): a replay reads the arrived records. [D-1092](../decisions.md#design-points-fixed-before-the-code): a record's fingerprint covers its line. |
| A failing store | A store that cannot be reached, refuses the computer or is full ends the exchange without an error. The log keeps the outcome, the task fails with its reason, and the records stay in the outbox. | [D-591](../decisions.md#phase-2-requirements-september-to-november-2026) and [D-594](../decisions.md#phase-2-requirements-september-to-november-2026): answers wait, and the window reads the outcome. |
| What the task leaves | A later task builds the notice of a rejected file (S3-FILES); the listing of changes shows the repair a change that keeps a file's size. A clock exchange that meets E12 leaves one line of `pacha.log`, and `get_exchange_status` gives the outcome `NewKeyNeeded` (see the exchange queries). | UC-10 main, E11, E12, E14, V3 and V6, and E16 and E17 for the marks of a copy; [D-583](../decisions.md#phase-2-requirements-september-to-november-2026) and [D-594](../decisions.md#phase-2-requirements-september-to-november-2026). |
| The exchange in the core | `Collaborators.exchange` is a `FoundedExchange`, which reads this computer's organisation and key at every run, so a founding or a sign-up works while the core runs; `KeptFolders` names the kept organisation's shared folder, none before either. `signing_keys` gives the key that checks each file: this computer's own (`OwnKey`), the first key of its founding record while that record waits in the outbox (`FounderKey`), the founder's key that a sign-up kept (`JoinedFounderKey`), or a key of the chain of trust (`TrustedKeys`). | UC-10 V6 and [D-954](../decisions.md#records-and-trust): trust starts from the founder's first key, whose private part the founder's computer holds, and a founding record in a file of another key trusts no key. The row «Where trust starts on a computer that joins» of [How a new computer key comes to be trusted](#how-a-new-computer-key-comes-to-be-trusted) says why a sign-up keeps that key. |
| Notaries and roots | Each notary trusts one root: the root in Mozilla's list that its chain reaches, the one valid longest where two would do, or FreeTSA's own. The core holds the list from its start, before any sign-in. | [D-371](../decisions.md#records-and-trust) names the notaries, and [D-599](../decisions.md#phase-2-requirements-september-to-november-2026) keeps each stamp checkable after its notary closes. The dated list of UC-10 E16, which judges a stamp by the list of its own time, waits for the task that builds E16. |
| Pending scenario steps | Task S2-FLOWS completes four steps of UC-10 that report pending: V1's notice to the coordinators waits for task S3-FILES, and V3's three media steps wait for Media's `MediaView.waiting` and for the check of the cloud store that M10-LAND builds and M10-RUN runs. Every step of V1 and V3 before them passes; S7 built the upload and M10-REC the `CardUpload` record. | [D-1114](../decisions.md#how-the-coding-runs): tests decide when a task is done, so a step whose effect another task builds does not pass. |

The domain classes carry the work of the other commands. In `found_organisation`, the service creates the organisation, which creates the founder along A29, and the founder receives her coordinator grant along A30. The service creates only the objects that nothing aggregates (audit of batch B6). The founding record carries the key, the spare key, the client and the join code. Annotation's subscriber writes the default consensus rule and fields of the new organisation from it ([D-1098](../decisions.md#design-points-fixed-before-the-code): each module gives identifiers only to its own records).

### How an answer to a restricted field reaches its folder

The folder of each answer follows the readers that this computer holds when the answer is saved (UC-43 V5.2 and V7.4, [D-955](../decisions.md#privacy-and-storage)). The following points are the code's own:

| Point | What the code does | Reason |
|---|---|---|
| Before the mark arrives | An answer saved on a computer that has not received the mark goes to the shared folder, and task S12-COPY moves it later. On the coordinator's own computer, her mark holds from the moment she saves it, so her later answers never wait for the shared folder. | The mark counts once it arrives, and an author sees her own act at once ([D-577](../decisions.md#records-and-trust)). |
| A field this computer lacks | An answer whose field has no row in Annotation's file goes to the shared folder, and one whose body names no field goes where its record type sends it. | No mark of such a field reached this computer. |
| Who makes the third folder | The computer whose key signed the first admitting act in arrival order that Annotation counts makes the folder at its next exchange, before it sends. An earlier counted act that lands late takes that place, so a second computer may make the folder too, and the store keeps the one that exists. | The planner's decision of 17 December 2026 under [D-1114](../decisions.md#how-the-coding-runs); every computer orders acts by arrival ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). An act that Annotation refuses admits nobody, such as an expert's change of readers (QA-5) or a restriction that a rival overtook (UC-43 E10, [D-370](../decisions.md#records-and-trust)). |
| A signer that runs no exchange | No other computer makes the third folder while the computer that signed the first counted admitting act runs no exchange. | Open: the planner's decision of 17 December 2026 under [D-1114](../decisions.md#how-the-coding-runs) names one maker and no fallback. |
| A store that refuses the third folder | The exchange logs the refusal and still sends and receives, and the next exchange tries the folder again. No answer goes to the third folder, since the running core still writes the shared folder alone. | Only the answers of the third folder need the folder ([D-955](../decisions.md#privacy-and-storage)). A record file written into a missing folder makes that folder without turning «editors can share» off ([D-357](../decisions.md#privacy-and-storage)). |
| When the access check reads the third folder | The check skips the third folder until an admitting act arrives and Annotation counts it. From then until the signer's next exchange, a coordinator's check finds no folder in the store and logs a warning at each exchange. | `folders_held` knows that the act counts, never whether the signer made the folder. |
| A behaviour span | A `BehaviourSpan` names a value of an answer and still goes to the shared folder, so a restricted field whose answers take time ranges keeps those values readable there. | Open: no task on the board routes the spans yet, and task A16 (#196) already lets a coordinator restrict a field ([D-955](../decisions.md#privacy-and-storage)). |
| What waits for later tasks | Answers for the coordinators' folder and the third folder wait in the outbox, since `RoleFolders.written()` lists the shared folder alone. A computer whose person loses a role keeps its copy of that role's folder and the records built from it, and sharing the third folder with experts and specialists also waits for a later task. | The storage port has no method that shares a folder. UC-10 asks that computer to delete its copy at its next exchange, and no task builds that deletion yet ([D-354](../decisions.md#privacy-and-storage), [D-955](../decisions.md#privacy-and-storage)). |

### A refusing or full store decides each act

PACHA leaves a reserve in the store, room and items that only the files of the security and privacy acts use, and the store counts as full once only that reserve is left ([D-891](../decisions.md#phase-2-requirements-september-to-november-2026)). `RoomWatch` reads the room through rclone's `operations/about` before each exchange sends. The watch counts the items of a store with an item limit through `operations/size` at most once a day, and once an hour from 80% of the limit ([D-890](../decisions.md#phase-2-requirements-september-to-november-2026)). The table `store_room` keeps the state, and the enforcement point reads it through `StoreRoomView` ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The following table gives what each kind of act does while the store refuses writes or counts as full:

| Kind of act | Examples | What happens | Decisions |
|---|---|---|---|
| Answer or message | `record_answer`, `record_sequence_answers`, `write_message` | Saves; its records wait in the outbox. | [D-594](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Security or privacy act | `revoke_computer_key`, `disconnect_computer`, `erase_message_text`, `remove_misplaced_copy`, an `update_person` that only removes roles or ends access | Saves, and the exchange sends it into the reserve. | [D-891](../decisions.md#phase-2-requirements-september-to-november-2026), [D-970](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Act without a record, and the exchange | `synchronise`, `mark_notices_read`, `cancel_task`, `free_space` | Runs; the exchange itself holds back the records outside the reserve, as the paragraphs below the table say. | [D-594](../decisions.md#phase-2-requirements-september-to-november-2026), [D-891](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Any other command | `cancel_batch`, `create_person` | Answers 507 `CloudNeeded` and saves nothing. | [D-594](../decisions.md#phase-2-requirements-september-to-november-2026) |
| Query | Every `get_`, `list_` and `count_` operation | Answers, so reading goes on. | [D-594](../decisions.md#phase-2-requirements-september-to-november-2026) |

`STORE_ACTS` and `RESERVE_RECORDS` in `store_room.py` hold the two tables. rclone's replies of each storage map to `CloudStoreRefusedError` and `CloudStoreFullError` through `STORE_REPLIES` in `adapters/store_replies.py` ([D-591](../decisions.md#phase-2-requirements-september-to-november-2026)). A `Full` or `Refused` state that a write found lasts until an exchange completes, whatever the room reading says, because a drive with a quota for each user reports free room and still refuses. The enforcement point therefore keeps refusing while the next exchange runs. That exchange sends every file that waits in `outgoing/` unless only the reserve is left, so a write tells when the refusal ends; under `Full` it packs only the records of the reserve ([D-594](../decisions.md#phase-2-requirements-september-to-november-2026)).

While only the reserve is left, as this exchange's reading shows or, when the reading fails, as the state in `store_room` says, a waiting file goes up only when it holds an act of the reserve ([D-891](../decisions.md#phase-2-requirements-september-to-november-2026)). Such a file goes up whole, with any answer packed beside the act, since its author signs it whole ([D-581](../decisions.md#records-and-trust)). Every other waiting file stays in `outgoing/`, a file half sent included, because a full store refuses its completion too and a file counts only once whole ([D-590](../decisions.md#phase-2-requirements-september-to-november-2026)). A later file of the reserve therefore reaches the store first, so the held numbers of this key's series read as missing (UC-10 E14) until they enter in their places. An exchange that ends while only the reserve is left logs the outcome `full`, since the answers still wait, so it uploads no card files: they go up only after a `completed` exchange.

At each exchange of a coordinator, the shell lists her one notice per episode: `StoreFull` while the store counts as full, `RoomRunningOut` below 5% of the store's size outside the reserve, and `ItemsRemaining` once the count of items reaches 80% of the item limit, whatever the hourly counts after it find. A store that refuses her writes lists no `StoreFull`, since her exchange's outcome names the refusal (UC-10 E3.1). The reserve holds 1,000 files of one security act and 1,000 items. Each file counts as 32 KiB, so the room's reserve is 32,768,000 bytes, 31.25 MiB; a test estimates such a file at about 24 KB from the largest real stamp. These sizes stay provisional ([D-593](../decisions.md#phase-2-requirements-september-to-november-2026)). Blanking an answer and «Borrar el archivo» have no command yet, so each one's task adds its row to `STORE_ACTS`; `RESERVE_RECORDS` already takes `BlankingAct`. Task S2-STORE-ITEMS gives a web storage its remote and a shared drive its limit of 500,000 items.

### PACHA starts its own exchanges

`AutomaticExchanges` in `automatic.py` runs `synchronise` for the person whose key this computer holds, and runs nothing while the computer belongs to no organisation ([D-565](../decisions.md#phase-2-requirements-september-to-november-2026), [D-583](../decisions.md#phase-2-requirements-september-to-november-2026)). The core's thread asks it at three moments:

- **Clock.** About once a minute; `ExchangeTimer` starts an exchange once five minutes have passed. A clock exchange carries the media too, and after an exchange that could not reach the store its trigger is `ConnectionReturned`, so it sends what waits (UC-10 V1 step 2). The core hands back the overdue assignments only after a clock exchange that completed, which `last_completed` tells (UC-05 V4.1).
- **Urgent act.** Right after the call that saved the act's records, which `UrgentActs` notes as a listener on the bus, also when a subscriber failed. The call answers first, and this exchange carries the records only.
- **Closing.** Once, before the core closes its files. The closing exchange carries the records only, so quitting never waits for photos.

An automatic exchange that fails becomes one line of `pacha.log`, since nobody waits on it. The timer counts the failed exchange, so the clock's next one starts five minutes later. An urgent act whose exchange failed is owed no more, and its records leave with the clock's next send. A clock exchange that meets UC-10 E12 therefore asks for a new key only through `get_exchange_status`, whose outcome `NewKeyNeeded` the screen of #493 reads ([D-581](../decisions.md#records-and-trust)).

`URGENT_ACTS` in `schedule.py` names each record type whose act sends at once, so a new urgent act is one more row (C13 of [D-1066](../decisions.md#rules-of-the-code)). The following table gives its rows:

| Record type | Act | Where the design names it |
|---|---|---|
| `RoleGrant` | A change of roles, a removed role included. | UC-10 V1 and E3, [D-891](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `Person` whose `status` is `Inactive` | Setting a person inactive, which ends her access. | UC-10 E3, UC-36 E12, [D-891](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `BatchAssignment` that supersedes no record | Issuing an assignment: a take, an assignment or a reassignment. The first answer, the first sequence set aside and the end of a batch supersede the take, so they wait for the clock. | UC-10 V1, [D-372](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `Escalation` that supersedes no record | Escalating fields to a named expert or specialist, the other kind of assignment. An escalation to nobody issues no assignment and writes no `Escalation` record, so its messages wait for the clock. | UC-10 V1, [D-372](../decisions.md#phase-2-requirements-september-to-november-2026), UC-19 main step 1 and V1, Q1 of `escalate_fields` |
| `Cancellation` | Cancelling an open assignment, alone or with its batch. | UC-10 V1, Q2 of `cancel_batch`, `cancel_assignment` |
| `AnnotationBatch` or `ReviewBatch` with a `cancel_reason` | Cancelling a batch, also while no assignment is open, when the batch's record is the act's only record. | UC-10 V1, [D-372](../decisions.md#phase-2-requirements-september-to-november-2026), Q1 of `cancel_batch`, Q5 of `free_unanswered_sequences`. These contracts name the abstract `Batch`, and Annotation's subscriber reacts only to `AnnotationBatch` and `ReviewBatch`, the two kinds of every batch, so Annotation writes the record under the batch's own type. |
| `ConsensusRule` | A new version of the consensus rule. | UC-10 V1, UC-37 main step 4, B1 of `update_consensus_rule` |
| `ComputerKeyRevocation` | Revoking a computer's key. | UC-10 E3, [D-891](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `BlankingAct` | Blanking an answer. | UC-10 E3, [D-891](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `MessageErasure` | Erasing a message's text. | UC-10 E3, [D-957](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `MisplacedCopyRemoval` | Removing a misplaced copy of a record file. The exchange that found the copy sends the record before it ends. | UC-10 E22.1, [D-970](../decisions.md#phase-2-requirements-september-to-november-2026) |
| `OrganisationSettings` | A change to the organisation's settings. | UC-10 V1, CE-6, UC-07 V7, UC-47 V4 and V6 |
| `ObservationField` | Creating, changing, restricting or deleting an observation field. | UC-10 V1, CE-6, UC-43 |
| `FieldValue` | Adding, changing, splitting, merging or deleting a value of a list field. | UC-10 V1, CE-6, UC-43 |
| `Species` | Adding, changing, splitting or merging a value of the species field. | UC-10 V1, CE-6, UC-43 V2 and V3 |
| `TaxonomicGroup` | A new class, order or family of the species list. | UC-10 V1, CE-6, Q11 of `add_field_values` |
| `NumberFieldSetting` | The range and tolerance that the rule in force gives a new number field. | UC-10 V1, CE-6, Q12 of `create_observation_field` |
| `FieldConsensusSetting` | The agreeing answers that the rule in force asks of a restricted field. | UC-10 V1, CE-6, Q2 of `restrict_observation_field` |
| `SpeciesConsensusSetting` | The threat categories and sensitive mark of a species from a split or a merge. | UC-10 V1, CE-6, Q13 of `split_value` and `merge_values` |
| `Calibration` | Accepting a calibration, or returning to an earlier one. | UC-47 main step 4 |

Every configuration change sends at once ([D-372](../decisions.md#phase-2-requirements-september-to-november-2026)). A configuration change alters the organisation's settings, the consensus rule, the observation fields, the threat categories or the sensitive species (CE-6, [D-946](../decisions.md#phase-2-requirements-september-to-november-2026)). An expert's proposal of a threat category alters none of them until a coordinator takes it into a new rule version, so `ThreatCategoryProposal` has no row.

The two batch rows read the body field `cancel_reason`, the attribute `Batch.cancelReason`. Task A10 (#158) builds `cancel_batch` and `free_unanswered_sequences` and writes that field only on the record that cancels. «Borrar el archivo» ([D-956](../decisions.md#phase-2-requirements-september-to-november-2026)) is urgent as well, but no contract gives its record type yet, so the task that builds it adds its row.

## How a card's files reach the cloud store

A card's files leave the computer only after its import finishes ([D-574](../decisions.md#phase-2-requirements-september-to-november-2026)). Media's import groups the card once it records the card's last file, and that grouping writes every sequence that the card's media name. `MediaView.finished_cards` therefore gives only the cards whose every medium names a sequence with a row, each with the available media that this computer's person imported. The upload then keeps only the media whose file this computer's local store holds. Media's rows reach every computer, while the files stay on the one that imported the card, so a second computer of the same person lists no task.

The upload reads only the cards whose media changed since it last read them. Media writes a record of type `CardMedium` for each file that its import keeps and for each later change of a file, such as a damaged file that a restore makes available again. The subscriber notes the card that such a record names in the table `changed_card` (`card_changes.py`), and the upload asks Media's view for the noted cards alone ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). A card leaves the table once its waiting files are up, or once the upload finds nothing of it to send here; a second computer finds that by one look at the card's folder. The exchange of a season of 390,000 media whose files are all up therefore reads no medium (QA-6, [D-379](../decisions.md#phase-2-requirements-september-to-november-2026)).

`MediaUpload` in `media_upload.py` starts after an exchange of records and media whose records went up and came down (`carries_media`). The clock exchange carries media every five minutes, while a request for the records alone leaves them waiting (UC-10 V3). The files go up on a thread of their own, so the exchange ends at once and the next calls and exchanges run meanwhile ([D-575](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). That thread reads files and calls the store; each write to the module's file and to the list of background work returns to the core's thread as a step. One upload runs at a time. The following steps upload one card:

1. List the card as one task of kind «Upload», counted in files, or go on with the card's task that did not finish (UC-50).
2. Read each file from the local store and refuse it when its SHA-256 differs from the import's fingerprint ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026)).
3. Place the file at `<folder>/media/<card folder>/<path as the camera named it>`, such as `compartida/media/CAM03_R1/DCIM/05150001.JPG`, which keeps the organisation's layout ([D-227](../decisions.md#phase-2-requirements-september-to-november-2026)). The card folder is the first part of the import's path. A photo with GPS sends its original to the coordinators' folder and its copy without tags, made by Media's own `shared_copy_of`, to the shared folder ([D-881](../decisions.md#phase-2-requirements-september-to-november-2026)).
4. Check each copy with the strongest hash that the storage reports: SHA-256 on Google Drive, QuickXorHash on OneDrive, then SHA-1 and MD5 ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026)). The Rust loop computes the four digests of the bytes sent ([D-1046](../decisions.md#technology-of-the-modules)). A storage without hashes is read back and hashed.
5. Note the medium in `uploaded_medium` once every copy matches, and count it in the task.
6. Once every medium of the card that the person imported is noted, write the card's `CardUpload` record to the outbox and hand it to the bus. The next record file carries it (UC-10 V3.2).

The record waits for the last medium, photo or video, because a coordinator's computer looks for a missing or altered medium of the card only after it (UC-10 E20.1). A record sent while a photo still waits on the importing computer would make every coordinator's computer report that photo missing. The body names the card alone, since Media's import records already give each medium its card and its fingerprint ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026)). Media learns from the record which media the store must hold, and the contract of `synchronise` lists the record for its postcondition Q5 ([D-1114](../decisions.md#how-the-coding-runs)).

The following points are the code's own:

| Point | What the code does | Reason |
|---|---|---|
| Resume after a stop | One listing of each card folder's hashes runs before the writes, and a file that already lies there with the right hash is noted without a second write. | A store that stops answering after a file's bytes landed must not receive that file twice. |
| One task per card | The table `upload_task` ties a card to its task until every waiting file is up. A run after a stop or a store error goes on with that task through `BackgroundWork.resume`, counting the files that wait now. | A task that a later exchange listed again would leave one more task in the list every five minutes. |
| A dismissed task | A task that the person dismissed after a failure or an interruption holds its card as Cancelled before any file goes up, as `BackgroundWork.is_cancelled` tells. A restart that arrived first takes the card up instead. | UC-50 V4.2 treats a dismissed upload as cancelled, listed with its daily reminder until the person starts it again ([D-936](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A file that fails its check | The file stays unnoted, the card's task fails with the count of such files, such as «1 file failed its check and goes up again later», and the next exchange goes on with that task. The run writes no `CardUpload` record for the card until the file goes up. | UC-10 E29 counts three tries and tells the coordinators; a later task builds that count and its notice. A medium that E29 stopped stays on this computer ([D-971](../decisions.md#phase-2-requirements-september-to-november-2026)), so the store does not hold the whole card. |
| A medium that waits | A medium whose file this computer's local store lacks, or that a cancel left unsent, holds the card's record back. A cancel that takes effect at the card's last file leaves no medium unsent, so the record follows that file and the task stays Cancelled. | UC-10 V3.2 records the card only once its last medium reached the store. |
| A later import of the card | An import that adds media to a card already recorded writes a second `CardUpload` record once those media are up. When a record names the card again while all its media are up, the run writes none. | UC-14 V1 adds the missing files of a card imported again, and the store must hold them too. A replay of Media's records names every card again (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| A lost end of a run | A card that keeps its task while all its media are up lost the step that ends its run at PACHA's closing. The next run writes the card's record before it ends the task, so a stop between the two repeats the record instead of losing it. | `ThreadsApart.close` drops the steps that a run handed back last, and the next run writes what they would have written. A second record of the same card states nothing new. |
| A cancel | A cancel stops its card after the file in hand, and the other cards go on. The card stays in `upload_task` as Cancelled and lists no new task until the person restarts the transfer. | UC-50 V1.2 and V5 keep a cancelled transfer stopped until its restart ([D-575](../decisions.md#phase-2-requirements-september-to-november-2026), [D-936](../decisions.md#phase-2-requirements-september-to-november-2026)). The reaction to the restart, in the next row, takes the card up again. |
| A restart | Once Media's record `PhotoTransfer` arrives and counts, `transfer_restarts.py` marks the row of the task that it names Restarted and notes the card. A cancel leaves that row Cancelled, and a dismissal leaves it Failed or Running, as the failure or the interruption left it. | The person may restart only a task that the list shows cancelled (UC-50 V4.2, V5.1), and the next run holds such a card unless its row says Restarted. The restart counts once its record arrives ([D-370](../decisions.md#records-and-trust)). |
| A restarted run | The next run ends the person's cancel or dismissal through `BackgroundWork.resume` and `stopped`, then resumes the same task and skips the files already up. The task finishes once every file is up, which ends its daily reminder. | UC-50 V5.2 continues the same transfer and skips the photos already complete ([D-936](../decisions.md#phase-2-requirements-september-to-november-2026)). A resume keeps the person's cancel, and the list shows the task cancelled until that run, because only the module that runs a task reports on it ([D-1059](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| A restarted card already up | A restarted card whose files all lie in the store sends no file. The run writes the card's `CardUpload` record again and finishes its task at once. | UC-50 V5.2 stops the reminder once the photos are in the cloud store ([D-936](../decisions.md#phase-2-requirements-september-to-november-2026)). A restarted row no longer tells whether PACHA's closing dropped the card's record, and a second record states nothing new. |
| A restart handled twice | The row keeps the arrival key of its last restart, and a restart that arrived no later restarts nothing. A replay therefore keeps a card cancelled when the person cancelled it again after the restart. | C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026) and [D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): a record handled twice has no effect. |
| A cancel between two runs | A task that the person cancels while no run holds its card, such as after a restart, shows Stopping until the next exchange that carries media. That exchange holds the card, sends no file and ends the task Cancelled through `BackgroundWork.resume` and `stopped`. | UC-50 E2 ends a cancelled task at its next safe point ([D-570](../decisions.md#phase-2-requirements-september-to-november-2026)), and main step 2 keeps a cancelled photo upload listed with its daily reminder ([D-936](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A card held with its media up | A run that holds a card whose media all lie in the store, as after a lost end and a dismissal, writes the card's record first and keeps the task Cancelled. A card held at an earlier run is read again only after the person restarts its task, so the run writes no second `CardUpload` when a record names the card meanwhile. | UC-10 V3.2 ties the record to the card's last medium in the store, and UC-50 V4.2 and V5 keep the task cancelled until the restart. The hold comes after the record, so a stop between the two repeats the record ([D-577](../decisions.md#records-and-trust)). |
| PACHA's closing | The closing stops the run after the file in hand, begins no later card, and keeps the card's task for the next start. | Each file is whole and checked, or waits (UC-50 E2), and the next start goes on with the upload by itself (UC-50 V3, [D-571](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A store error | A store that stops answering fails the card in hand and ends the run; the other cards wait for the next exchange. | Each file is whole and checked, or waits ([D-584](../decisions.md#phase-2-requirements-september-to-november-2026), UC-50 E2). |
| Folder «media» | The card folders sit inside a folder «media» of each folder. | A card named like a folder of PACHA's own, such as «records», never mixes with the record files. |
| Media's reading layout | Media's `RcloneCloudStore` still reads `media/<medium>` (MA5 of [media.md](media.md)). | The task that wires Media's cloud store must read the layout of [D-227](../decisions.md#phase-2-requirements-september-to-november-2026). |

## How a new computer key comes to be trusted

A key counts only once a coordinator's key countersigns its registration, never because a storage account wrote it ([D-954](../decisions.md#records-and-trust)). The four commands of task S4 write these records:

| Command | What it does | Record |
|---|---|---|
| `make_computer_key` | A computer restored or copied makes a new key, keeps it in the secure store, registers it under the person's record and forgets the old key here (UC-10 E12.2). | `ComputerKeyRegistration` with `act` set, which the shell reads to tell the coordinators |
| `countersign_key_registration` | A coordinator's computer vouches for a registration that waits in a file of its key (UC-10 V6.1). | `Countersignature`, signed through the coordinator's own record file |
| `reject_key_registration` | A coordinator's computer refuses a registration and says why (UC-10 E15). | `RegistrationRejection` |
| `enter_recovery_code` | The coordinator's recovery code unlocks her spare key, which signs her new key's fingerprint (UC-10 E30.2). | `Countersignature` with the spare key's signature in its body |

`TrustedKeys` in `key_trust.py` gives the exchange the public part of each key of the chain of trust, reading the record table once per call. A file of an untrusted key waits, and the exchange retries it once it has judged the new files, so the countersignature and the files it frees apply in one exchange. The following points are the code's own:

| Point | What the code does | Reason |
|---|---|---|
| The record carries the public part | A `Countersignature` names the key by fingerprint and by public part. Every computer trusts the key from it, even after the file that registered the key is deleted and uploaded again. | A fingerprint cannot check a signature, and UC-10 V6.2 keeps the trust of a repaired file. |
| Only a coordinator's countersignature counts | A countersignature or refusal counts only from a file signed by the key that it names as signer. That key's holder must be the record's author and hold the coordinator role when the file arrived. | [D-954](../decisions.md#records-and-trust) lets only a coordinator's computer vouch for a key or refuse it, and the arrival check binds no envelope field to the file's signature. [D-370](../decisions.md#records-and-trust) judges a record by the state at its arrival, never by the time it claims. |
| A refusal wins | A key that a coordinator's computer refused never counts, whatever countersignature arrives; the person makes a new key. | UC-10 E15 says no computer trusts that key, and a second coordinator's computer must not make a refused key count. |
| Where trust starts | A computer trusts its own key, the first key of the organisation's founding record and the countersigned keys. A later founding record trusts no key, and a refusal of the founder's first key counts for nothing. | [D-954](../decisions.md#records-and-trust) trusts only the founder's first key without a countersignature, and any trusted key can sign a later founding record. The founder's first key never waits, so no command refuses it. |
| Where trust starts on a computer that joins | The sign-up keeps the first key of the founding record that she joined through in `organisation_folder.founder_key`, and `JoinedFounderKey` trusts it. | The founding record lies in a file of that key, which would otherwise wait for its own content. Her join code carries the record's fingerprint, so the key is the one she was given ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026), [D-954](../decisions.md#records-and-trust)). |
| Who holds a key | The organisation's founding record names the holder of the founder's first key, and the countersignature that made any other key trusted names its holder. The founding record is the earliest counted one in a file of the first key that it names. | The person who holds a key writes every file of that key, so a registration or a later founding record there could name anyone ([D-954](../decisions.md#records-and-trust)). |
| A file that waited still vouches | A countersignature counts even when its file arrived before the countersignature that made its signer's key trusted. | That file waited for its key, so its stamp is older than the trust that freed it (UC-10 V6.2). |
| The spare signs a fingerprint | The spare key signs a fixed prefix and the new key's full fingerprint. A computer reads it even inside a file that still waits, and checks it against the spare key of the organisation's founding record, whose coordinator must be the person that the countersignature names. | The coordinator's new computer is not trusted yet, so its file proves nothing ([D-1004](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| One key signs on a restored computer | `make_computer_key` forgets the old private key, and `this_computer` falls back to the newest registered key whose private part the store holds. | Another computer may hold the old key, and two writers of one series would clash ([D-601](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A restored computer receives first | When the outbox holds records of another key, the exchange receives before it sends and removes each of those records that already arrived. The new key then sends only the rest. | UC-10 E12.3 sends under the new key only what the cloud store lacks. A copy that still goes up twice keeps the earliest stamp ([D-601](../decisions.md#phase-2-requirements-september-to-november-2026)). |

The following parts wait for other tasks:

- The check before a countersignature (`RegistrationProof`) needs the store to name the account that wrote a file, which no adapter reads yet, so no computer countersigns by itself. The scenarios of UC-10 V6 and E15 stay pending for it.
- UC-10 E30 waits for a binding of the coordinator's new laptop; its commands exist. Only founders have spare keys, since no command makes one for a later coordinator.

## How a key is revoked and a new computer registered

A revoked key signs no counted file from the revocation's arrival at the cloud store on ([D-603](../decisions.md#phase-2-requirements-september-to-november-2026)). Disconnecting a computer revokes its key as a coordinator does ([D-600](../decisions.md#phase-2-requirements-september-to-november-2026)). While the store refuses writes, both revocations still save and go into its reserve ([CE-4](../use-cases/common-exceptions.md#ce-4)), as the table of [A refusing or full store decides each act](#a-refusing-or-full-store-decides-each-act) shows. The three commands of task S9 write these records:

| Command | What it does | Record |
|---|---|---|
| `revoke_computer_key` | A coordinator revokes the key of one of a person's computers, signed with her own key here (UC-36 V4.1). | `ComputerKeyRevocation` |
| `disconnect_computer` | A person revokes the key of another computer of hers, signed with the key of the computer she uses (UC-36 V6.3). | `ComputerKeyRevocation` |
| `register_computer_key` | A person who signed up adds a computer: its new key goes to the secure store, then its registration waits for a coordinator's countersignature ([D-954](../decisions.md#records-and-trust), UC-44 V4.1). | `ComputerKeyRegistration` with `act` set to `register_computer_key` |

The following points are the code's own:

| Point | What the code does | Reason |
|---|---|---|
| The body names the key | `ComputerKeyRevocationBody` carries the revoked key's fingerprint. | The class diagram gives the record no attribute, and every computer's arrival check needs the key ([D-370](../decisions.md#records-and-trust)). |
| A key read from its row | `ComputerKey.stored` restores a key by its fingerprint alone, and its `public_key` and `private` raise. | The rows keep each key's fingerprint and no public part, and a revocation names the key by its fingerprint alone. |
| The mark comes on arrival | `KeyRevocationHandler` keeps a revocation's row from its first handling, and marks the key revoked in `computer_key` once the revocation arrives and counts. A repeat writes the same rows, and a repeated founding record keeps the mark. | A revocation counts from its arrival ([D-603](../decisions.md#phase-2-requirements-september-to-november-2026)). `this_computer` passes over a key marked revoked, apart from the founder's first key, so a coordinator who revokes the computer she uses still sends the revocation from it. |
| A revocation of her own key | A `ComputerKeyRevocation` she signs for one of her own keys leaves her deletable; one for another person's key keeps her. | UC-36 E2 exempts the records of her keys, and any other act points at her. |

The following point stays open for the planner ([D-1114](../decisions.md#how-the-coding-runs)):

- On a network drive, `register_computer_key` refuses every person with `UnknownIdentifierError`, although UC-44 V4 adds a second laptop there. The drive gives no storage account (P1, UC-44 E3.1), and the design finds the person by her account alone. P4 asks the registration to prove that she knows her PACHA password ([D-1003](../decisions.md#phase-2-requirements-september-to-november-2026)), yet no record keeps her PACHA user name, since `sign_up` drops the credentials too. The command waits for a record that names her without an account.

The following parts belong to other tasks:

- The arrival check that refuses a later file of a revoked key reads this body (task S3, UC-10 E18).
- The shell tells the coordinators about an added computer, since `ComputerAddedNotice` reads the registration's `act`. A revoked computer has no notice yet: the planner decides its notice kind ([D-1114](../decisions.md#how-the-coding-runs)).

## How a witness and the stamps decide a file's arrival

A file counts from its earliest valid proof: a coordinator's valid witness, or the later of its two stamps ([D-908](../decisions.md#phase-2-requirements-september-to-november-2026), [D-371](../decisions.md#records-and-trust)). Every computer reads every proof again at each exchange and moves a file when its earliest proof changes, so the order of arrival never changes the result ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). A witness record is valid when the following hold:

- the record counts: the arrival check passed it, or its file still waits for its stamps and no counted revocation names that file's key ([D-603](../decisions.md#phase-2-requirements-september-to-november-2026));
- the chain of trust names its author as the holder of the key that signed its file, and that key did not sign the witnessed file ([D-954](../decisions.md#records-and-trust));
- its author held the coordinator role at the time it states.

A witness therefore counts from a file that still waits for its stamps, so two coordinators witness each other's files during an outage. A file that a witness dates keeps the mark `Dating.WITNESSED`, or `Dating.WITNESS_BEFORE_STAMPS` once its later stamps arrive, so every exchange checks that witness again. The file falls back to its stamps or waits again when the witness stops counting, such as when a revocation names its key or its own file fails its series (UC-10 E14.2). A file that waits for its stamps and fails its series is rejected as soon as its predecessor arrives, as on a computer that read the two in order.

The following table gives one row per case of UC-10 E11, with the code that decides it:

| Case | What PACHA does | Where |
|---|---|---|
| No notary answers at 10:40 | Iker's file 0003 goes up marked stamp pending. Other computers apply none of its records, and Iker's computer counts them provisionally among its waiting records. | `Outgoing.send`, `Incoming._judge`, `OwnWaitingRecords` |
| A coordinator's computer receives the file at 10:41 | When no notary answers that exchange's requests, that computer measures its clock against the cloud's and signs a `WitnessRecord` with 10:41, the time it first saw the file. Every computer then counts the file from 10:41. | `witnesses.Witnessing.witness`, `Incoming._prove_by_witnesses` |
| The clock lies more than two minutes off | The computer witnesses nothing and tells its coordinator with one `ClockOff` notice per episode, whose text is the error in seconds; a check within two minutes ends the episode. Two minutes exactly still witnesses ([D-602](../decisions.md#phase-2-requirements-september-to-november-2026)). | `clock_rule`, which task S-KEPT-NOTICES reuses |
| The notaries answer at 10:45 | Iker's computer obtains the stamps of 10:45:21, and its next file carries them in a `FileStamps` record. A file that counts from a witness keeps the mark `Dating.WITNESSED` until then, and the stamps confirm 10:41 or move the file to them when they are earlier. | `Outgoing.carry_stamps`, `Incoming._release_stamped` |
| No coordinator's computer is online | The file counts from the stamps of 10:45:21 ([D-597](../decisions.md#phase-2-requirements-september-to-november-2026)). | `Incoming._release_stamped` |
| Only Sectigo answers | Every computer counts the file provisionally from Sectigo's stamp of 10:40, marked `Dating.ONE_STAMP`. The author's list then skips Sectigo and asks DigiCert, and the second stamp moves the file to the later of the two. | `stamps.lone_stamp`, `NotaryList.stamp_fingerprint(besides=...)` |
| A witness arrives after the stamps | An earlier witness moves an accepted file to its time, as a late record moves. A witness made after the stamps, such as one of a copy without stamps, changes nothing (UC-10 E16). | `witnesses.earliest_proof` |
| Two witnesses lie more than five minutes apart | The earliest counts, and each coordinator's computer lists a `WitnessesApart` notice for the file ([D-908](../decisions.md#phase-2-requirements-september-to-november-2026)). | `Witnessing.tell`, `witnesses.far_apart` |
| A file goes a day without its stamps | Each coordinator's computer lists a `StampPending` notice for the file, whether it waits, counts from a witness or holds one stamp ([D-599](../decisions.md#phase-2-requirements-september-to-november-2026)). | `Witnessing.tell` |
| The file's key was revoked | The file counts for nothing until a proof dates it. The arrival check then refuses its records when the revocation arrived first ([D-603](../decisions.md#phase-2-requirements-september-to-november-2026)). | `act_check.Membership` |

The design leaves three points open, which this code decides:

- The `WitnessRecord` body holds the file's fingerprint and the time the computer received it, and only the key rules of the arrival check judge the record, as for `FileStamps`.
- A coordinator's computer reads the answers to the exchange's own requests through `NotaryWatch`. Only an exchange that asked no notary asks once, with the first waiting file, and drops the stamps, since only the author's next file carries them.
- The catalog holds no act to add the organisation's own notary, so the list stays the one of task S1.

## How an exchange finds what changed in the store

Each exchange asks the store only for the record files added, changed, moved or removed since this computer's last listing (UC-10 main.2). `listings.KeptListings` keeps, for each folder that the computer reads, the items inside it as its last listing found them and the storage's mark in the module's file (tables `listed_item` and `listing_mark`, [D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The storage's changes name items of the whole account, and an item elsewhere leaves no row. The changes since the mark, applied to the kept items, give the files that a whole listing gives, so the receiving turn and the repair read the same paths and sizes as before.

The following table gives each kind of storage, through the port `StoreChanges`:

| Storage | How the exchange finds what changed | Adapter |
|---|---|---|
| Google Drive | It takes a page token before it lists the folder through rclone, then asks Drive's `changes` from that token, page by page, with the account's token that rclone keeps. | `GoogleDriveChanges` over `RequestsApi` ([D-595](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1051](../decisions.md#technology-of-the-modules)) |
| OneDrive | It takes the latest delta link before it lists the folder through rclone, then follows the delta link and every next link on Graph's own address. A folder outside the account's own drive keeps no delta link, so each look lists it whole. | `OneDriveChanges` over `RequestsApi` |
| Network drive | It lists the folder whole each time through rclone and compares the listing with the last one by path, size and modification time. | `RcloneChanges`, served by `SignedInStore` |

The following rules complete the table:

- A computer with no mark lists each folder whole once and keeps the mark that the storage gives (UC-10 V2). A mark that the storage refuses, such as an expired delta link, falls back to one whole listing.
- A missing folder keeps no mark, so each look lists it whole until it exists. The kept listing follows its folder by the storage's identifier, so each look on Drive and OneDrive also asks rclone which folder lies at the path. When another folder lies there, or none, the records folder or a folder above it was removed, renamed or moved, and the computer lists the path whole (UC-10 main.2, E14).
- A folder that moves into the listed folder brings files of which the storage lists no change, so the computer lists that folder alone and adds its items. A new day folder therefore costs one listing of that day folder, never a whole listing of the records folder (QA-6).
- A listing cut short writes nothing, so the old mark and items stay, and the next exchange asks again from the old mark ([D-590](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A path whose time or item changed stays marked until the repair finds its copy whole by its bytes or a judgement takes the copy (UC-10 E13, E14, E21). The mark stays while the held file has no whole copy, as when its upload waits for room or the store cut the repair short ([D-590](../decisions.md#phase-2-requirements-september-to-november-2026), [D-891](../decisions.md#phase-2-requirements-september-to-november-2026)).

`role_folders.RoleFolders` gives the folders that the computer reads, by the roles in force of its person, which it reads through Synchronisation's `PeopleView` ([D-354](../decisions.md#privacy-and-storage), [D-955](../decisions.md#privacy-and-storage)). Every member reads the shared folder, a coordinator also the coordinators' folder, and a coordinator, an expert or a specialist the third folder once the store holds it. The computer writes the shared folder alone, as before.

The Drive and Graph adapters are tested against invented replies in each API's documented form, since the agents hold no test account. The following stay untested against a real storage: the token that rclone keeps and its renewal, the error status of a refused page token, the identifiers that rclone gives, and Graph's answer for a folder of another person's drive. The account's delta does not support such a folder, which every member but its owner reads, so it is listed whole at each look until task S19 asks that drive's own delta. The running core composes only the network drive's adapter until task S19 signs a person in to Drive or OneDrive.

## How the arrival check decides what counts

Every computer judges each arriving file, then each record in it, against the state at the file's arrival, so all computers reach the same verdicts ([D-370](../decisions.md#records-and-trust), [D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). A refused file stays in the store and keeps its `received_file` row with its reason; a refused record stays in the history, marked not counted, with a `refused_act` row that names its cause.

The following table gives one row per refused case of UC-10:

| Case | What PACHA checks | What it does |
|---|---|---|
| E13 edited or damaged | The Rust check: each record line against its signed fingerprint, and the signature ([D-1046](../decisions.md#technology-of-the-modules)); only a coordinator's signed blanking, which the blanking task builds, may change a line ([D-953](../decisions.md#records-and-trust)). | Rejects the whole file on every computer, the holder's and the author's included, so the author's computer never takes the edited copy for a file it forgot sending (E12). A holder uploads the original again under a new name ([D-582](../decisions.md#phase-2-requirements-september-to-november-2026)), an upload that waits as in E14; a computer that lacked the file applies the upload, and another holder marks it repeated ([D-267](../decisions.md#phase-2-requirements-september-to-november-2026), [D-601](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| E14 missing from a series | The numbers below the last file of each key and folder, and each held file that the store's listing shows nowhere at its size, the last of a series included. | Applies the rest, and a holder uploads the file again, an upload that waits while only the reserve is left, as a waiting file does ([D-891](../decisions.md#phase-2-requirements-september-to-november-2026)); `missing_files` names each gap and each lost held file by key, folder and number until a listing finds its upload ([D-581](../decisions.md#records-and-trust)). Once a predecessor arrives, accepted or waiting for its stamps, the Rust check runs again on the next file; one that names another predecessor is rejected, its records count from their earliest copies left in accepted files ([D-601](../decisions.md#phase-2-requirements-september-to-november-2026)), and every module replays. |
| E15 forged | The signature of the key that the first line names, the person who holds that key, and the holder of the key that the record's envelope names. | Rejects a file signed by another key. Refuses a record whose author is not the signing key's holder, or whose envelope names another person's key (ActNotAllowed). |
| E16 stamps removed or forged | Every stamp the file carries against its notary; a copy's stamps against the original's arrival. | Rejects a file with a stamp that does not verify, and a copy whose stamps give a later arrival ([D-599](../decisions.md#phase-2-requirements-september-to-november-2026)). A holder uploads the original again, an upload that waits as in E14, and every computer counts the original from its stamps. |
| E17 arrived twice | The fingerprint of every accepted file, the identifier and line of every arrived record, and the accepted file's bytes for a copy without two stamps. | Marks a byte-for-byte copy repeated, and the copy with the earliest stamps counts even when it arrives after a later one ([D-601](../decisions.md#phase-2-requirements-september-to-november-2026)). A copy with other content under that identifier stays in `reused_record`, with no `refused_act` row, and each coordinator gets the notice «ReusedIdentifier» with both files ([D-583](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| E18 revoked key | The revocations of the key that signed the file, among the records that arrived before it. | Refuses each record of the key (KeyRevoked); a file without stamps waits ([D-603](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| E19 clock set back | Each act by its file's later stamp, never by the time it carries ([D-371](../decisions.md#records-and-trust)). | Refuses an act that the author's roles at that stamp do not allow. |
| E21 renamed or moved | The key and number of the signed first line. | Applies the file in its place, and `misnamed_files` lists it for the coordinators ([D-582](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| E22 another folder or organisation | The folder and organisation that the first line names against where the file lies. | Rejects the file and keeps none of its lines ([D-354](../decisions.md#privacy-and-storage)). A coordinator's computer removes at once a copy that lies in a folder with wider readers, and every computer forgets a copy once it leaves the store ([D-970](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| E23 act not allowed or unreadable | The author's access and roles at the arrival, against the operations that write the record's type. | Refuses the record (ActNotAllowed or Unreadable) and judges every other record of the file on its own. |

The act check, `MembershipCheck` in `act_check.py`, folds the counted membership records in arrival order: the founding, `Person`, `RoleGrant`, `ComputerKeyRegistration`, `ComputerKeyRevocation` and `PersonRemoval`. A record counts when one operation that writes its type admits the author's roles in force, as `ROLE_MATRIX` gives them ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). `act_writers.py` lists those operations; `python -m tools.role_matrix` writes it from the contracts. Six operations without a row count only about the author herself: `sign_up`, `change_display_name`, `change_language`, `make_computer_key`, `register_computer_key` and `disconnect_computer`. Any other operation without a row admits every member and checks its own input, as `role_matrix.py` says. A `Countersignature` from a member who holds no role therefore counts here, and the chain of trust still asks a coordinator for it. The founding file counts the founder's records before any role exists.

Some modules write a type under a name of their own, such as `ModelRemoval` for the contracts' «Model removal», or split one type in two, such as `StationForCoordinators` beside `Station`. `EscalationChange` stands for the contracts' «Assignment», so a specialist who opens her escalation counts while only an expert issues one. `written_types.py` gives each such type the contract types it stands for, and a unit test fails when a type that a module writes or handles has no operations. A type that no operation writes is unreadable. `HeldField` also has the writers of `ReviewBatch`, because the contracts of `accept_partition` and `change_batch` list only the review batch. Without them, every computer would refuse the doubtful fields of a review batch ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)).

The keys are judged by the key that signed the record's file, never by the key that the envelope names, which the sender writes; a record sent again under its author's new key still names her older key (UC-10 E12). A key's holder is the person whom the record that made the key trusted names: the founding record for the founder's first key, and a coordinator's countersignature for any other key ([D-954](../decisions.md#records-and-trust)). The check reads these holders from `ChainHolders` in `key_trust.py` at every pass, so a holder counts from the key's first file, whenever the countersignature arrived. A key that the chain does not name yet, such as this computer's own key before its countersignature arrives, takes the person of the first counted registration in a file of that same key; a registration that another key signed names nobody. The check knows keys, access and roles only, so a rule that only another module knows, such as a closed assignment, stays with that module's subscriber ([CE-7](../use-cases/common-exceptions.md#ce-7)).

A receiving turn first keeps every new file. Each record it keeps reads not counted, with the reason «the arrival check of acts has not judged it yet», and the bus hands no module a record from the first such record on. One pass then judges every record from that first record on, since a late file may change what the acts after it were allowed to do. The chain of trust reads only counted records, so the turn judges before it retries the files that wait for a key, and again after each retry that frees one (UC-10 V6.2). A power cut leaves the records waiting, never counted, and the next turn judges them ([D-577](../decisions.md#records-and-trust)).

A late arrival before the checkpoint makes every subscriber replay, so the modules read the new verdicts ([D-1091](../decisions.md#design-points-fixed-before-the-code)). A copy that loses the count to an earlier copy, or moves to an earlier stamp, leaves a row in `vacated_place` at its former place, so every subscriber past that place replays too. For example, a module that caught up after copies stamped 10:03 and 10:05 replays when a copy stamped 10:01 arrives, and it then counts what a computer that read the files in another order counts (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

When no file waits for its key, a first exchange judges each record once, whatever order its files came in. On the node, a new computer read the founding file and 60 files of 100 records in reverse arrival order at 14.4 ms a file, against the 22.5 ms of [QA-4](../quality-attributes.md#qa-4-and-the-signed-record-files), and a nightly benchmark holds that budget. The author learns of a refused record of any type, an unreadable one included, through the shell's notice «RecordNotCounted», and the coordinators' list of refused acts, `list_refused_acts`, reads `refused_act`.

Each coordinator learns of every file that the check finds wrong through a notice in the shell. No record carries such a finding, since every computer judges each file alike ([D-370](../decisions.md#records-and-trust)). At the end of each exchange, once its records apply, `FileFindings` in `file_findings.py` reads the rows of `received_file`, so a role granted or removed in those records decides who hears. When this computer's person is a coordinator in force, `FileFindings` hands the shell one notice per finding through `StoreNotices`, the port that already carries the store's notices ([D-591](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table gives the notice of each finding and the keys of its JSON text:

| Finding | Notice kind | Keys of its text |
|---|---|---|
| A rejected file (E13, E15, E16) | `RecordFileRejected` | `path`, `computer_key`, `folder`, `number` and `reason`. A file whose first line does not read gives null for its key, folder and number. |
| A file whose key no registration names after a day of waiting (E15) | `RecordFileRejected` | The keys of a rejected file, with the reason that no registration of its key arrived. The file still waits, so a registration that arrives later applies it. |
| A gap in a series (E14) | `RecordFileMissing` | `computer_key`, `folder` and `number`. A place that a rejected file holds in its own folder is no gap, since that file's notice names it. |
| A renamed or moved file (E21) | `FileNameMismatch` | `path`, `computer_key`, `folder` and `number`. A computer that held the file under its old name names the new path too, from its repeated copy. |
| A file of another folder or organisation (E22) | `MisplacedFile` | `path`, `computer_key`, `folder`, `number` and `reason`. Here `folder` is the folder that the first line names, where the file belongs, and a copy that this computer removed lists none. |

Each exchange hands every finding again, and the identifier makes the shell list it once (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The identifier comes from the kind, the person and the file's key, folder and number, since a key numbers one series in each folder ([D-581](../decisions.md#records-and-trust)). A file whose first line does not read takes its identifier from its path. Two misplaced copies of one file share one identifier, so the coordinators hear only of the copy told first. A file of a key registered but not yet countersigned keeps waiting without a notice (UC-10 E15.2). UC-10 E5.1 tells the coordinators of a record that still waits after a day; no task builds that notice yet, and the pull request of S3-FILES lists it for the planner.

## How founding an organisation works

`found_organisation` (UC-46) creates the organisation, its first coordinator and the signed founding record on the founder's computer. Every other computer then learns them from the record file. The following steps give its order:

1. The service reads the computer's language, creates the `Organisation`, and has it create the founder and her coordinator grant.
2. The service makes the founder's computer key and her spare key, each a new Ed25519 pair, and the `FoundingRecord` that carries both public keys ([D-954](../decisions.md#records-and-trust), [D-1004](../decisions.md#phase-2-requirements-september-to-november-2026)).
3. The storage port creates the folder «PACHA · name» with the shared and the coordinators' folders, switches «editors can share» off on both where the storage allows it, and writes her two person files ([D-779](../decisions.md#phase-2-requirements-september-to-november-2026), [D-933](../decisions.md#phase-2-requirements-september-to-november-2026)).
4. The secure store keeps the key, holds the recovery code in memory until the founder reads it once, and keeps her storage account as the login's account when the login holds none ([D-885](../decisions.md#phase-2-requirements-september-to-november-2026)).
5. The outbox appends the four records and the bus hands them to the module's handlers, which write the rows. The service then keeps her full name and contact in her row ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026), [D-770](../decisions.md#phase-2-requirements-september-to-november-2026)).

A refused write in step 3 or a refusal in step 4 stops the founding: PACHA forgets the key and the recovery code, leaves the login without a new account, records nothing and removes the folders it made ([D-370](../decisions.md#records-and-trust), UC-46 E4). When the store does not answer, PACHA keeps the removal in memory and carries it out at the start of the next founding, once the store answers (UC-46 E4.1). The removal takes the folders only while they hold nothing beyond the founder's two person files, since another computer may have founded an organisation there in the meantime. A founding under the same name never reaches that removal: the screen calls `get_folder_check` first, and a half-made folder answers NoValidFoundingRecord (UC-46 E12). The open points say what that leaves out. `replace_storage_client` (UC-46 V3) makes a `ClientRecord` that replaces the founding record's client, or supersedes the last client record when one exists, and signs it with the coordinator's key on this computer ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)).

The following table gives each record's body and the rows its handler writes. Each handler writes the same rows when a record is handled twice, in any order, as waiting and as arrived (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)):

| Record | Body | Rows |
|---|---|---|
| `FoundingRecord` | The organisation, the coordinator, her computer, the two keys by fingerprint and public key, whether a join code exists, and the client's identifier, expiry and audience. | `founding_record`, `computer_key`, `spare_key`, `join_code`, `storage_client` |
| `Organisation` | The organisation and its name. | `organisation`, with the starting settings of the conceptual model |
| `Person` | The person and her organisation, then only what the act gives or changes: display name, language, specialties, status. An empty field leaves the attribute as it is. | `person`, without her full name and contact |
| `RoleGrant` | The person, the role, the start and end of the grant, a specialist's two time limits and, in a record that ends the grant, the instant of the removal. | `role_grant`; a record that supersedes a grant and carries a removal withdraws it. The people view and `MembershipRows.roles_in_force` decide whether a role counts by the kernel's `role_grant_at` at the trusted time (Withdrawn from the removal, Expired after the last instant, Granted otherwise), never by the stored `state` that `MembershipRows._grants_of` restores ([D-278](../decisions.md#phase-2-requirements-september-to-november-2026), [D-371](../decisions.md#records-and-trust)). |
| `ComputerKeyRegistration` | The person, her computer, the key's fingerprint and its public key. | `computer_key` |
| `ClientRecord` | The organisation and the new client. | `client_record`, `storage_client` |

The twelve queries of the founding screens read three sources and change nothing. The following table names them:

| Source | Queries | What each reads |
|---|---|---|
| Tables of the module, in `guide.py` | `get_storage_facts`, `get_place_advice`, `list_client_audiences`, `list_client_guide_steps` | The numbers and the order of the guide in UC-46 main.1, V4 and E2: 15 GB, 100 people, 500,000 items, 390,000 files a season and the alert at 80% ([D-781](../decisions.md#phase-2-requirements-september-to-november-2026), [D-812](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `StorageProviderPort` | `get_client_check`, `get_storage_account`, `list_storage_places`, `get_access_reach`, `get_connection_state`, `get_folder_check` | What the storage's console, sign-in and folders answer. `get_storage_account` also asks the login whether another account already uses PACHA (UC-46 E13). |
| The module's file and the secure store | `get_founding_summary`, `get_join_code` | The module's file gives the founding record and the organisation's rows, and the secure store gives the client's secret and the recovery code. The summary also reads the sharing setting and the disk lock, and takes the recovery code last. |

The following table lists the points that the code decides beyond the design. Each is reopenable by the planner ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does | Why |
|---|---|---|
| Order of the key and the records | The key comes before the records. `admit_founder` returns the founder and her grant, and the service makes the records. | Each record names the key that signs it, and the key needs the founder's identifier. |
| Private parts | `ComputerKey` and `SpareKey` hold their private part until the secure store keeps it. The recovery code never reaches the disk. | The class diagram's attributes have no private part, and the code is paper only ([D-1004](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| What the founding record carries | The public keys beside the fingerprints, and the client's identifier, expiry and audience. Never the client's secret. | A fingerprint cannot check a signature. The class diagram types `FoundingRecord.client` as `Optional[ClientId]`, with no secret, and the join code hands the secret to each member at sign-up ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Spare key and join code in the founding record | `FoundingRecord` keeps the spare key's fingerprint and whether a join code exists. The class diagram types them `SpareKey` and `Optional[JoinCode]`. | Nothing needs more of them once the record exists: the spare key's private part never leaves paper ([D-1004](../decisions.md#phase-2-requirements-september-to-november-2026)), and the join code carries the secret that no record holds. |
| Names | Records name a person by identifier, and the `Person` record carries her display name, so that the record series decides between two equal names ([D-933](../decisions.md#phase-2-requirements-september-to-november-2026)). Her full name and contact go in her person files and in her row on the founder's computer. The `person` table is outside `REBUILT`. | A clear and a replay would erase names that no record gives ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)). The shared file's fingerprint of her contact has a salt of her own and comes from Argon2id, so that no member can test a guessed address ([D-991](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Person files | Each person has `people/<id>.json` in the shared folder and in the coordinators' folder, unsigned and without a version number. The shared file keeps the fingerprint's salt and setting beside its digest. A coordinator writes both files when she records a person, and the person writes her shared file again when she signs up. | [D-770](../decisions.md#phase-2-requirements-september-to-november-2026) asks for signed versions and [D-884](../decisions.md#phase-2-requirements-september-to-november-2026) for numbered ones with a signed record of the current number, and the founding contract lists no such record. The task that first rewrites a person file adds both. |
| Row identifiers | A row that a record gives takes an identifier derived from the record's. A client row takes the record's own, and the newest identifier, a UUID version 7, makes the current client. | Every computer then writes the same rows. The arrival order ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026), [D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)) needs the notary stamp, which follows the outbox's wait of up to fifteen minutes ([D-583](../decisions.md#phase-2-requirements-september-to-november-2026)), so two replacements made seconds or minutes apart can order differently by identifier and by arrival. |
| First client record | The first `ClientRecord` supersedes no record; a later one supersedes the client record before it. | The founding record never changes, and a reader that took it for superseded would stop trusting its key ([D-580](../decisions.md#records-and-trust), TC-15). |
| End of a grant | A grant holds through its last instant, itself included. | The class `Interval` and `RoleGrant.create` call the end «the last» instant, and `role_grant_at` reads the end as included. |
| Language of the computer | `OsInterfaceLocale` reads the display language of Windows with PowerShell, the first language of macOS with `defaults` and the variables of the Unix convention on Linux. `LocalSettings` takes the letters before the first separator as the language. | The C library's locale gives «Spanish_Ecuador.1252» on Windows and «C» for a program that Finder starts, so Q9 of `found_organisation` would give English on a Spanish computer. |
| Folders | The shared and the coordinators' folders are named «shared» and «coordinators». A slash or a backslash in the organisation's name becomes a hyphen. | The name must not open a folder inside a folder ([D-354](../decisions.md#privacy-and-storage)). |
| Editors can share | On a storage whose rclone lists `writers-can-share` as writable metadata, as Google Drive does, `make_folders` creates the two folders through a copy of two empty folders with that metadata set to false. Any other storage gets plain folders. | rclone's `mkdir` ignores metadata, while `copy` with its empty-folder option sets it on each folder that it creates. UC-46 main.4, [D-357](../decisions.md#privacy-and-storage) and [D-933](../decisions.md#phase-2-requirements-september-to-november-2026) ask for the setting off where the storage allows it. |
| Ports | `write_person_files` takes the place, the name and the person's files; `write_person_file`, `write_contact_file`, `people_of_account` and `people_with_display_name` serve the two person commands and the sign-up; `remove_folders`, `holds_only_files_of`, `make_folder`, `make_folders`, `remove_folder`, `list_folders`, `take_recovery_code` and the ports `InterfaceLocale` and `NetworkDrives` are new. | The adapter cannot read the person's names from the module's file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Files | Beside the six files of every module ([code layout](../code-layout.md#each-module-holds-six-files)), `records.py` holds the record bodies and `store.py` the reads and writes of the module's rows. | The bodies serve the handlers, the service and the other computers' checks, and the rows serve the handlers and the service. |
| Composition | `Synchronisation(own, Collaborators(...))` holds the module's file and its services. | The class had no constructor, and each outside service sits behind a protocol (C12 of [D-1066](../decisions.md#rules-of-the-code)). |
| Texts of the guide | The advice, the guide steps and the checklist are keys of three enumerations, `PlaceWarning`, `GuideInstruction` and `ChecklistStep`. The window words each key in Spanish and English. | The core writes no screen text (C1 of [D-1063](../decisions.md#rules-of-the-code)), and each person chooses her language. |
| Storage facts | A storage with accounts needs an account kind and a network drive takes none, else `storage_facts` raises `ValueError`. The room, people limit and item limit of Microsoft stay empty, and the people limit is 100 for any Google account. | The design states no figure for Microsoft, and the facts carry the limit of an External client, which the audiences refine. |
| Guide for a Workspace account | Without an audience, the steps are those of an External client. An Internal client has no step to publish. | The longer guide never leaves the founder with an unpublished client, whose access lapses after seven days ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Console pages | Each step names the address of the console page as published in November 2026. | No test reached a console. The first run on a real account confirms the addresses (UC-46 section 46.4). |
| Port types | `check_client` and `signed_in_account` take the operation's own client, with its secret and its mark that the founder published it. `folder_named` returns a `FolderFound`, the folder with the organisation that its founding record names. | The class diagram's client keeps neither, and the design asks the folder whether its record is valid, which only the adapter can read. |
| Places of a network drive | A place is a folder directly inside a drive, kept as its path in «/» form and named by its whole path in the system's form; rclone's local backend reads it from the root of its drive's file system. A drive that does not answer gives no place, and the listing fails only when every drive fails. | The planner read a place as a folder named by its path on 20 November 2026 ([D-812](../decisions.md#phase-2-requirements-september-to-november-2026)). Two drives may hold folders of the same name, and one drive that is off must hide no other. |
| Root of a drive's store | `drive_root_of` finds the drive that holds a path, and `DriveRoot` gives the root of that drive's file system: «/» on Linux and macOS, and the drive's own root on Windows, such as «Z:/». `SignedInStore` names each path to rclone from that root, for the files, the hashes and the room that the reserve reads, so the place «Z:/Proyectos» reaches rclone as «Proyectos» under «Z:/». | Windows reads «/» as the root of the current drive only, so a store or a room read at «/» reaches no folder of drive Z: ([D-263](../decisions.md#privacy-and-storage), [D-891](../decisions.md#phase-2-requirements-september-to-november-2026)). The place keeps its path in «/» form, so a place that a computer already keeps stays valid. |
| Folder opened on a drive | `get_organisation_in_folder` reads the folder that a person opens in her system's form at its path in «/» form, under its drive as the system lists it. A folder typed as «z:\Proyectos\PACHA · Bosque» therefore reads as «Z:/Proyectos/PACHA · Bosque». | The store and the list of drives name every folder in «/» form with the listed drive, so a path with «\» or with «z:» would lie on no drive (UC-44 E3.2). |
| Connection on a network drive | `connection_state` gives one answer for the network and the drive: whether a drive answers a listing. When no drive answers, PACHA reports that neither the network nor the drive answers, although it asked only the drive. | PACHA reaches the office's network only through the drive, so a failed listing cannot tell a dropped network from a drive that is off (UC-46 E3). |
| Login of a network drive | `places_for` passes PACHA's own user name and password (TC-9) to no call of rclone, to no log and to no file. | The computer reaches the drive with the office's network account ([D-812](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Folder check | `folder_in_place` in `adapters/folder_lookup.py` reads the record files of «shared/records» in path order and stops at the first that passes the Rust check against the key that its founding record carries and its first line names. The lines of the founding, `Organisation` and `Person` records must still match, and the founder is named by her display name. | The founding record names the organisation and the founder by identifier only, and her full name lies in an unsigned person file ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026), [D-268](../decisions.md#phase-2-requirements-september-to-november-2026)). Trust starts from the key that the record carries ([D-954](../decisions.md#records-and-trust)). |
| Folder name in the check | A listed folder whose name differs from «PACHA · name» only in capitals or in the encoding of an accent counts as the folder, and `folder_in_place` reads it under the listed name. The exact spelling wins when the place holds both. | An SMB share, OneDrive and the disks of Windows and macOS hold both spellings as one folder, so an exact match would found into another organisation's folder (UC-46 V1, E12). On a storage that tells capitals apart, the rule costs the founder only another name. |
| Sharing setting on a network drive | `sharing_lock_of` answers NotAllowed when the organisation's folder lies inside a drive that `NetworkDrives` names. | A network drive has no setting «editors can share», and only its own permissions close a folder (UC-46 E2.1, [D-357](../decisions.md#privacy-and-storage)). |
| Client secret | The secure store keeps the secret under the client's identifier. `found_organisation` and `replace_storage_client` keep it before they write anything outside, and `get_join_code` reads it. | No record carries the secret ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)), and the secure store belongs to one login ([D-885](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Join code | The code is `pacha-join-1.` and the URL-safe base64 of the client's identifier and secret and the founding record's fingerprint. A network drive has an empty code, and a computer that keeps no secret gives a code with none. | The design names the content and not the form. The type of the result is a text, so the empty text says «no code». |
| Fingerprint of the founding record | `FoundingHandler` writes the column `fingerprint` of `founding_record` from the fingerprint that the bus hands with the record: the SHA-256 of the line that the outbox stored, then of its line in the file that carried it. The column `line`, whose addition to `record` made the update rebuild the module's file (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), keeps each arrived line's fingerprint, so a replay writes the same one. | The join code carries the fingerprint ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026)), which [D-1092](../decisions.md#design-points-fixed-before-the-code) takes from the line as written. A line that another writer made, such as one that escapes «é» or one of an older record-file format ([D-1093](../decisions.md#design-points-fixed-before-the-code)), decodes to a record that `encode_record` writes with other bytes. |
| Login of this computer | `LocalLogin` refuses an account other than the one that the secure store names and, for `sign_up`, a computer that holds another person's key (UC-44 E7). `found_organisation`, `sign_up` and `register_computer_key` keep her account in the secure store when the login holds none. | A login belongs to the operating system, outside the module's files, and one account serves all the organisations of a person (UC-46 E13). Her first founding, sign-up or added computer fixes the account, and a later act never replaces it, so `list_organisations_offered` asks for the folders shared with it (UC-44 V6.1). |
| Recovery code in the summary | `get_founding_summary` reads the storage and the disk first and takes the recovery code last. The first summary gives the code and a later one gives an empty text. | A failed read must not burn the only chance to read the code ([D-1004](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Checklist marks | The summary marks «invite people» once a second person belongs to the organisation. The other steps stay unmarked. | Only this module's rows are known here, and the marks of the steps that other modules own wait for their views ([D-813](../decisions.md#phase-2-requirements-september-to-november-2026)). |

The following points stay open for the planner:

- «Editors can share»: no test ran against a real Google Drive, so the effect of the copy on Drive is unconfirmed. The tests check the call that the store sends, and an integration test reads the metadata that a real rclone sets on a local remote. With `Metadata` on, the copy also carries the temporary folders' own metadata (owner, mode and times), which the first run on a real Drive should inspect. UC-46 main.4, [D-357](../decisions.md#privacy-and-storage) and [D-933](../decisions.md#phase-2-requirements-september-to-november-2026) also ask PACHA to tell the founder where the storage does not allow the setting. `create_folders` tells nobody; `get_founding_summary` reads the state through `sharing_lock_of` (task Q-S5), and a first run on a real Drive confirms the effect.
- After a change of the secret alone, the other computers cannot use the new client, because no record carries the new secret (UC-46 V3.3, [D-899](../decisions.md#phase-2-requirements-september-to-november-2026)). The coordinator's computer keeps the secret and `get_join_code` hands it on, and each member pastes the new code.
- `found_organisation` keeps the founder's account as the login's account, since `get_storage_account` refuses no account otherwise (UC-46 E13.1). The contract of `found_organisation` lists no such effect. `sign_up` checks the login's account but keeps none. A later task should make `sign_up` and `register_computer_key` keep the account of a login that joins an organisation.
- `RcloneStorageProvider` keeps methods waiting for a real Google or Microsoft account:
  - Task S19: `signed_in_account`, `access_reach`, and `places_for` and `connection_state` of a web storage.
  - Task S20: `check_client`, and `sharing_lock_of` of a web storage.
  - `folders_shared_with`, which lists the folders that a web storage shares with an account, waits for that sign-in; the planner names its task ([D-1114](../decisions.md#how-the-coding-runs)).
  - `accesses_of`, `remove_access` and `lock_sharing` of a web storage, which the access check calls, belong to no task yet. They read and change a folder's accesses through the Drive API and Microsoft Graph ([D-595](../decisions.md#phase-2-requirements-september-to-november-2026)), and the planner names their task.
- Until those methods have bodies, the local API of task K4 answers 501 (`NOT_BUILT_STATUS` in its `app.py`) for the queries that need them.
- Scenario UC-46 V3 stays pending at its reminder step until a view lists the client's expiry among the pending items of `get_pending_work` (UC-51 main.2), and at its later steps until `get_exchange_status` has a body.
- The retry of a folder removal lives in the memory of the running core (UC-46 E4.1 says that PACHA records nothing on the computer) and runs only at the start of `found_organisation`. The screen calls `get_folder_check` before that command (UC-46 main.3), and the leftover folders answer NoValidFoundingRecord (UC-46 E12). A founding under the same name therefore ends at E12 and never reaches the retry, with or without a restart. Only a founding under another name or in another place reaches it.
- UC-46 E4.1's removal «as soon as the store answers again» stays open. Task Q-S5 left the step that runs a pending folder removal before `get_folder_check` reads the folder (UC-46 E4.1), since a query changes nothing. The step waits for a task that the planner names ([D-1114](../decisions.md#how-the-coding-runs)). That task runs the step from the memory of the core or from a list in the module's file. That removal may delete only what this computer left, the two folders and the founder's two person files, because another computer may have founded an organisation at that path in the meantime.
- Until a task signs and numbers the person files ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026), [D-884](../decisions.md#phase-2-requirements-september-to-november-2026)), a member who can write the shared folder can change the founder's names unnoticed.
- `ComputerKey.create` makes a new `ComputerId` for each key, so one computer holds a different identifier in each organisation.
- `replace_storage_client` never checks the coordinator's role; the arrival check of every computer judges it ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)).

## How a coordinator writes the confidentiality commitment

The command `write_confidentiality_commitment(coordinator, text)` saves the text of the commitment that each member accepts at sign-up ([D-959](../decisions.md#phase-2-requirements-september-to-november-2026)). The founder writes the text as the first step of the founding checklist, and she accepts it by saving it, so the act writes no separate acceptance (UC-46 main.4, [D-992](../decisions.md#phase-2-requirements-september-to-november-2026)). The planner decided the operation on 3 December 2026 under [D-1114](../decisions.md#how-the-coding-runs), and the decision stays reopenable. The following table gives its points:

| Point | Rule | Where the code holds it |
|---|---|---|
| P1 | The caller holds the coordinator role in force, which the one enforcement point checks ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). | The row `write_confidentiality_commitment` of `ROLE_MATRIX`, which the arrival check of every computer also reads. |
| P2 | The text holds a character that is not white space. A blank text answers 422 and writes no record. | `ConfidentialityCommitment` in `commitments.py`, whose constructor refuses a blank text; the record's body refuses one on reading too. |
| Q1 | One `ConfidentialityCommitment` record carries the organisation and the text. The record goes to the shared folder, which a person reads before she has a role. | The folder rule files every type outside `FOLDER_TABLE` in the shared folder. |
| Q2 | `get_sign_up_prefill` returns the text of the latest such record in the arrival order ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). A person who accepted an earlier text is not asked again. | The statement `COMMITMENT_TEXT` of `shared_kernel/views.py`, which the service and `OrganisationView.commitment_text` share. |
| Q3 | The checklist step `WriteConfidentialityCommitment` shows marked once a commitment exists ([D-813](../decisions.md#phase-2-requirements-september-to-november-2026)). | `guide.founding_checklist`, which `get_founding_summary` calls. |

The table `confidentiality_commitment` keeps one row per record, so a waiting row marks the step beside the rows that give the text, and those rows sort by their arrival keys ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). The handler of `commitments.py` keeps the row while the record waits, stamps it when the record arrives and counts, and marks it refused when the arrival check refuses it. A record handed as waiting after its arrival leaves its row as it is, so either order of the two handings gives the same rows ([C52 of D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The following table gives each state:

| Record | Row | Effect |
|---|---|---|
| Waits in the outbox | Kept without an arrival stamp. | The checklist marks its step at once, and the text of sign-up stays as it was. |
| Arrived and counts | Takes the later notary stamp of its file. | The latest such row gives the text of sign-up on every computer. |
| Refused by the arrival check | Kept with its stamp and marked refused. | Its text reaches no member, and the row marks no step ([D-370](../decisions.md#records-and-trust)). |

The order of arrival decides which text counts ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)). For example, the founder saves text A on her laptop at 09:00:00, and a second coordinator saves text B on the office computer at 09:00:05. Both computers are online, and the office computer's record file takes its notary stamp at 09:00:40, the laptop's at 09:00:55. Every computer then gives text A at sign-up, because A arrived last. The subscriber rebuilds the table from the records, so a replay after a late file gives the same text.

## How recording a person and signing up work

Three commands give an organisation its people: `create_person` and `update_person` (UC-36) run on a coordinator's computer, and `sign_up` (UC-44) runs on the computer of the person who signs up. Each command reads the module's rows, makes its records with the key of this computer, appends them to the outbox and hands them to the module's handlers, which write the rows. The commands also keep a name that no record carries: the full name and the contact stay in the person's files and in her row on the computer that typed them ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)).

`create_person` takes these steps:

1. The service refuses a contact that another person holds, found first in the rows of this computer and then by the fingerprint in the shared person files (UC-36 E1, [D-770](../decisions.md#phase-2-requirements-september-to-november-2026)).
2. The organisation creates the person, in the language of this computer, and a grant for each role, valid from now with no end.
3. The storage port writes the contact into the coordinators' folder, then her names and the fingerprint of her contact into the shared folder ([D-356](../decisions.md#phase-2-requirements-september-to-november-2026), [D-933](../decisions.md#phase-2-requirements-september-to-november-2026)).
4. The outbox appends one `Person` record and one `RoleGrant` record for each role, all signed by the coordinator's key. The coordinator's computer keeps the full name and contact in her row.

`update_person` checks five conditions, in the order of the design:

1. The person to set inactive holds no open assignment (UC-36 E3).
2. A coordinator does not set herself inactive or strip herself of the coordinator role while another active coordinator exists, who must make that change (UC-36 E6).
3. The change leaves an active coordinator (UC-36 E9).
4. No other act changed the person after the version the coordinator read (UC-36 E8).
5. The person to set active again is not anonymised (UC-36 E13).

After the five checks, `update_person` ends the grants of the roles to remove that still stand, creates the grants to give, and writes one `Person` record for the specialty and the status. The groups that a granted role carries join her specialties. A role granted to an inactive person makes her active again unless the change names a status.

`sign_up` takes these steps:

1. On a computer that holds no organisation, the service finds the folder that she joins through and hands it to the storage adapter ([D-361](../decisions.md#records-and-trust)). The row «The folder she joins through» below gives the rule.
2. The service finds a recorded person by the account: first by the contact that this computer holds, then by the fingerprint in the shared person files ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)). The person of a matching file is hers even while her record has not arrived, so the sign-up makes no second person.
3. The service refuses a display name that another person uses, found first in the rows of this computer and then in the shared person files (UC-44 E6). The service also refuses a computer login that holds the key of another person or another storage account (UC-44 E7).
4. A person nobody recorded is created without a role, awaiting one; a recorded person takes the display name and the language she chose ([D-810](../decisions.md#phase-2-requirements-september-to-november-2026)).
5. This computer makes its own key, and the secure store keeps it ([D-885](../decisions.md#phase-2-requirements-september-to-november-2026)). The storage port then writes her shared file.
6. The new key signs a `Person` record and a `ComputerKeyRegistration` record. A coordinator's computer countersigns the registration later ([D-954](../decisions.md#records-and-trust)).
7. An exchange of the records sends both and receives the organisation's (UC-44 main.4, UC-10 V2).

`create_person` and `sign_up` write the files and the key before the records, so a store or a secure store that refuses leaves no record of a person whose file or key does not exist ([D-370](../decisions.md#records-and-trust)). `sign_up` keeps the key before it writes the file, so a refused key leaves no file in the shared folder. The three commands add no table. `tests/scenario_bindings/synchronisation/uc_36.py` runs flows main-list, V5, V7, V8, E6, E8 and E13 of UC-36. E13's last step stays pending, since the training runs of the anonymised person live in Models and datasets, and every other flow names the part it waits for.

The following table lists the points that the code decides beyond the design. Each is reopenable by the planner ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does | Why |
|---|---|---|
| Records carry changes | A `Person` record names only the attributes it gives or changes, and none names a superseded record. A `RoleGrant` record that ends a grant supersedes the record that gave it. | A coordinator's status change must not restore a display name that the person wrote later, and no row keeps the record that last changed a person. Bodies stay at version 1, since no release holds an older one ([D-1093](../decisions.md#design-points-fixed-before-the-code)). |
| Display name | A recorded person has no display name until she signs up, so `PersonBody.display_name` may be empty. | She writes it herself ([D-810](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| End date of a specialist | The grant holds through the last microsecond of the end date, in UTC. | The form gives a date, and no computer's clock zone decides anything ([D-371](../decisions.md#records-and-trust)). |
| The version she read | The service keeps, for each coordinator and person, a digest of her status, specialties and grants, removals included, as the coordinator last saw them, and `update_person` compares it. `get_person` notes it, `update_person` notes it after its own change, and a coordinator who read nothing meets no refusal. | The contract names a version that no argument carries, and a display name or language that the person wrote herself must not count as a change. |
| Specialty of a grant | The groups in `RoleGrantData.specialty` join her specialties ([A68](../domain-model/annotation.md#p143-person-and-taxonomicgroup-a68)) through the `Person` record, which carries her whole specialty after the change. A specialty named in the changes decides instead. | UC-36 V2.1 grants the specialist role with her specialty, and no postcondition says where the groups of a grant go. Q8 of `update_person` says she holds exactly the groups of a specialty that the changes name. |
| Matching an account | Contacts compare as written, with no case folding, and the lookup reads this computer's rows first and the shared person files next, for `create_person` and `sign_up` alike. A file that is not what the founding writes gives no match, and the computation uses PACHA's own cost with the file's salt. | No record carries a contact ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)), so a member who signed up herself, or whom another coordinator recorded, has none in these rows. The fingerprint is an exact digest, any member can write the shared folder, and a file must not choose the memory that every sign-up spends ([D-991](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A display name in use | `sign_up` compares the name with the shared person files too, except those that match her account and those that a failed sign-up sent since this core started. Where a record here gives a member's display name, or says that she was deleted or anonymised, the record decides and her file does not. | A new computer holds no other member's record before its first exchange (UC-44 E6). A file keeps the name of the sign-up, while a later name reaches the records alone (UC-44 E13.3). |
| When the names are read | `sign_up` reads the person files from the store at that moment, so PACHA refuses at 9:04 a name that another person took at 9:02. UC-44 E13 expects both sign-ups to pass, because its computers hold person files up to five minutes old. | No computer keeps a copy of the person files, and a refusal at the form spares the second person a change of name later. The rule of E13 still decides between two sign-ups that cross before the store shows the first file, and its scenario gives each computer a copy of the store from before both. |
| Computer login | The login is in use when this computer's secure store holds a key of a person other than the one the account names, or the login holds another storage account. | The login belongs to the operating system, so the secure store shows who already signed up here ([D-885](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Open assignments | `Collaborators.assignments` is Annotation's view behind the protocol `OpenAssignments`. `update_person` asks it only when the change sets a person inactive. | Annotation owns the assignments ([D-1038](../decisions.md#technology-of-the-modules)). |
| Where the files go | `RcloneStorageProvider` learns the organisation's folder from `create_folders`, from `enter_shared_folder` at a sign-up, or from its argument `organisation_root`. The core reads that argument from `organisation_folder` at every start. | Each computer may reach the folder by a path of its own, so no record carries it. The planner's ruling of 20 November 2026 under [D-1114](../decisions.md#how-the-coding-runs) puts it in the module's file, and a person keeps her session after a restart ([D-361](../decisions.md#records-and-trust)). |
| The folder she joins through | `FoldersToJoin` in `joining.py` takes the folder that `list_organisations_found` or `get_organisation_in_folder` showed her for that organisation. Without one, exactly one valid founding record among the folders shared with her account must name the organisation; otherwise the sign-up answers 404 `UnknownIdentifier` and records nothing. | `SignUpRequest` carries no join code, and a forger may found a folder that names the same organisation under a key of the forger's own (UC-44 E12). Only the code that she pasted, or the folder that she opened on a network drive, tells the two apart ([D-772](../decisions.md#phase-2-requirements-september-to-november-2026), [D-812](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Two files match her account | The sign-up takes the newest file whose person has no record here and whose removal has not arrived. | A person who returned after a removal left an older file ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)). An identifier starts with the time of its making, so the greater one is the newer. |
| The first exchange fails | The sign-up stands, and the next exchange of the clock sends its records. | A refusal at that point would make her sign up twice. Every failed exchange leaves its records waiting ([D-590](../decisions.md#phase-2-requirements-september-to-november-2026)). |

The following points stay open for the planner:

- The `person` table keeps the status and specialties that a record gave while it waited, so a coordinator's record that arrives not counted leaves them on the author's computer ([D-370](../decisions.md#records-and-trust)). Example: a coordinator loses her role at 10:00 and sets a person inactive at 10:03, and only her computer shows the person inactive. The table stays outside `REBUILT` because `DerivedRows` clears whole rows, which would erase the full name and contact that no record gives. The bus also replays only when a record lands before the checkpoint. The fix belongs to the bus: a replay when a record that a handler saw waiting arrives not counted, and a form of `DerivedRows` that resets named columns. `role_grant` shows the same wrong row until the next replay.
- The `person` table keeps a display name in the same way. A member's own record of «Laia» that arrives refused leaves «Laia» in her row, while her place among the holders of the name comes from her latest name record that counts. Example: her «Lia» arrives at minute 2, her «Laia» arrives refused at minute 5, and another member's «Laia» arrives at minute 7. Her computer then counts her for «Laia», while every other computer counts the other member. The fix of the previous point covers this case too.
- A new coordinator needs a spare key, and the shared drive and the three folders move with her roles. The design gives both to the subscriber after the arrival check ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), so no command makes them.
- `awaiting_role` is written by no handler yet; the people listing derives it from the grants.
- A failure between the two person files of `create_person` leaves a contact in the coordinators' folder that no record names. Only coordinators read that folder.
- `register_computer_key` on a new computer (UC-44 V4) finds no organisation there, since only `sign_up` looks for the folder, and it runs no first exchange. A second computer of one person therefore cannot join through the running core yet.
- `get_sign_up_prefill` answers 404 on a new computer until the organisation's records arrive, because the commitment text of the form lies in a record that no exchange has brought before the sign-up ([D-959](../decisions.md#phase-2-requirements-september-to-november-2026)). After a sign-up whose first exchange failed, `get_sign_up_result` answers 404 and `get_signed_in_person` answers null until a later exchange brings the founding, so the window does not know until then whom it acts for.
- A new computer reads each member's name from her shared file, which keeps the name of her sign-up. The computer therefore accepts a name that a member gave herself after her sign-up, and the rule of UC-44 E13 decides between the two people once the records arrive. The computer also refuses a name that a member gave up. No rule repairs that refusal, so the person who signs up needs another name.
- A new computer refuses the name of a deleted person for as long as her shared file stays, and no merged code erases the file ([D-884](../decisions.md#phase-2-requirements-september-to-november-2026)). Task SW1 (#252) holds the flow that erases it, UC-10 E26. The refusal also reaches UC-44 E3. Example: on a network drive, Bruno signs up under Lidia's display name, and a coordinator deletes that person. Lidia's own sign-up with the name then answers 409 `DisplayNameInUse`.
- A person whose removal has not reached a new computer signs up there as the person of her old file.
- On a network drive, a sign-up fails when the drive keeps her person file and its answer is lost. The file names no account, so the core knows the file as hers only until its next restart. After that restart, the core refuses her a second try with the same display name. No record names the person of that file, so no deletion erases it.
- A sign-up whose person file the store refuses leaves its key in the secure store. No record names the key, so nothing reads it, and `forget_private_key` can remove it.
- The exchange that ends the sign-up starts at once, as rule 4 of issue #712 asks. UC-10 V2.1 and V2.2 first show her this computer's key, the size and the time of the first download, and wait for her confirmation. `get_first_synchronisation_plan` cannot answer yet, because `size_to_receive` and `time_to_receive` of the storage port wait for task S-ENDED-FOLDERS (#859).
- An update that rebuilds this module's file clears `organisation_folder` (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and no operation lets a person pick the folder again. After such an update, `KeptFolderRule` refuses every new record with `OrganisationFolderUnknownError`, and `KeptFolders` exchanges nothing.

## How the sign-up screens read folders, the form and the key

Ten queries feed the screens of UC-44. Each reads the module's own file or the cloud store through `StorageProviderPort`, and changes no file and no record ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `list_organisations_found` and `get_organisation_in_folder` also note in memory the folder that they show, and a later `sign_up` joins through that folder. A folder opens only when its founding record carries its founder's valid signature and a pasted join code carries the record's fingerprint ([D-268](../decisions.md#phase-2-requirements-september-to-november-2026), [D-772](../decisions.md#phase-2-requirements-september-to-november-2026)). The following table gives what each screen reads:

| Screen need | Query | Rule |
|---|---|---|
| Organisations to join | `list_organisations_found`, `list_organisations_offered`, `get_organisation_in_folder` | Valid signature and, for a pasted code, a matching fingerprint. The offer shows each valid folder once, even two that name one organisation, and leaves out this store's own organisation. |
| Why a folder stays closed | `list_folders_failing_check`, `list_folders_with_founding_record` | A matching code with a failed signature (E5), or any founding record (E12). |
| The form | `get_sign_up_prefill` | The full name a coordinator recorded for the account, and the commitment text of the latest record that arrived and counts. |
| The result and the key | `get_sign_up_result`, `get_computer_key_state` | Roles in force now; a refusal wins over a countersignature, and the founder's first key counts without one. |
| Warnings at a start | `get_disk_lock_advice`, `get_display_name_conflict` | The lock that the system offers; a clash only with an earlier member. |

### The points that the sign-up queries decide beyond the design

The following points are the code's own, each reopenable under [D-1114](../decisions.md#how-the-coding-runs):

| Point | Decision | Reason |
|---|---|---|
| Founding record reading | `folders_shared_with` and `folder_at` return `SharedFolderReading`: the folder with its founding record's fingerprint, organisation, name and signature check. | Only the storage side reads the record file and runs the Rust check, as `folder_named` does ([D-1046](../decisions.md#technology-of-the-modules)). |
| Pasted text that is no code | It matches no folder. | The form checks each code first (UC-44 E11.1). |
| Lock of Linux | `DiskLockAdvice` gains `Luks`, and `DiskLockPort.offered_lock` names the lock: «Cifrado de dispositivo» on Windows Home, BitLocker on other editions. | The catalog lists three values, while the contract names LUKS for Linux ([D-959](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Earlier member | The member whose latest `Person` record with a display name comes first in the record series counts the name ([D-933](../decisions.md#phase-2-requirements-september-to-november-2026)), by the later notary stamp of its file, then its identifier ([D-1091](../decisions.md#design-points-fixed-before-the-code)). The table `display_name_record` of `display_names.py` keeps each such record with that stamp, empty while the record waits, and marks a refused record, which gives no place ([D-370](../decisions.md#records-and-trust)). | A coordinator may record a person before she writes her name, so her identifier is older than the record of her name. A late file with an earlier stamp moves the count on every computer alike, since each replays the table in arrival order. |
| Full name on a joining computer | The lookup by account gives a person whose row holds no full name the name of the person file that matched, and a name that the row holds wins. A blank name leaves the match without a name. | No record carries a full name ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)), and the sign-up form fills in the name that the coordinator recorded (UC-44 main.3). Every other query of the computer reads the row, so the computer shows one name for her. |
| Anonymised or deleted person | The lookup by account skips her old person file while it waits for its erasure, and takes the next file that matches her account. | Anonymising and deleting erase her contact for good, and she returns as a new person ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)). Her old file goes only once the record of the act arrives. |
| Founder's first key | `get_computer_key_state` reads it as countersigned. Before the chain of trust holds it, the store's founding row names it. | The founding record that the organisation trusts carries the key, so no countersignature names it ([D-954](../decisions.md#records-and-trust)). The contract counts a key as countersigned only when a countersignature names it. |

The adapter answers `folder_at` for a network drive. `folders_shared_with` waits for the sign-in of Google Drive and OneDrive, and tests script it in `ScriptedStorage`.

The scenarios of UC-44 run on the world of `tests/scenario_bindings/synchronisation/uc_44_world.py`. Celia, a coordinator, founds the organisation on one computer, and every person who signs up opens her own computer over the same fake store. The world writes the founding records into the store as the first file of Celia's key, so a joining computer reads them through the real reading of a shared folder. The exchange that ends her sign-up is the world's own, in `uc_44_exchange.py`: it hands Celia's records to the new computer and moves the new records into the store. For E3, Rut, another coordinator, founds an organisation of her own on a network drive without accounts, whose computers share a store of their own. Each part of the binding, a module `uc_44_<part>.py`, gives the handlers of its flows, and `uc_44.py` lists the parts. The following tasks bind the flows:

| Task | Flows of UC-44 |
|---|---|
| Q-S7-WORLD | Main flow and V7, in `uc_44_invited.py`. Each runs until its first pending step, listed below. |
| Q-S7-JOIN | V4, V5 and V6, in `uc_44_join.py`. Iván, a coordinator, founds «Red Bosque Seco» over the same store, and a person's computer runs one core for each organisation, over one secure store. |
| Q-S7-REFUSE | E2, E3 and E15, in `uc_44_refusals.py`. Each runs until its first pending step, listed below. |
| Q-S7-FOLDERS | E5 and E12, in `uc_44_folders.py`, which pass every step; `tests/support/sign_up_queries.py` writes the forged folder and the look-alike's folder. PACHA names the forged folder as failing its check and the look-alike's among the folders that hold a founding record, and opens neither ([D-268](../decisions.md#phase-2-requirements-september-to-november-2026), [D-772](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Q-S7-NAMES | E13, in `uc_44_names.py`, where Celia records the second annotator first and the world's `WorldExchange` stamps a computer's file at its clock's instant, so only the record series puts the first annotator's name first. Each annotator's computer reads a copy of the store from before both sign-ups, so E6 stops neither name. |
| SW2 | The other flows. |

The steps of the main flow, V4 to V7, E2, E3 and E15 whose claim no merged code makes stay pending. With every wait lifted, every scenario but two passes its other steps. V4 fails at its last When step, where Lidia adds a second laptop on a network drive. E15 fails at its When step on the network drive, because its handler only waits and calls no `reject_key_registration`, which the step's row names. The following table names what each pending step waits for:

| Steps | Waits for |
|---|---|
| The start in Spanish with its language switch (main) | English screen texts and the switch, which no task on the board builds ([D-775](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The two sentences on the log of record files, and the sentence on what other members read (main) | A step that reads the window. The component test of the [sign-up screens](../screens/sign-up.md) proves them, and no operation of the core carries these texts. |
| Google's warning for a client that Google has not verified (main) | A Google test account (choice 6 of the test strategy). No fake plays Google's consent screen. |
| Her review batch arrives at the first synchronisation (V4) | The first exchange of a computer that a member adds, which `register_computer_key` does not run; no task on the board builds it. |
| PACHA tells the coordinators that Nuria added a computer (V4) | Task S-KEY-NOTICE (#863), which makes a coordinator's computer tell its coordinator of a new key that waits. On main, the shell lists `ComputerAdded` only once a stamp makes the registration count, after this step. |
| Celia's computer checks who wrote a registration (main, E2, E15), and Óscar's computer checks who wrote Nuria's (V4) | P3 of `countersign_key_registration`: the writer must be the contact in the coordinators' folder. No merged code checks it, and no task on the board builds it. |
| Celia's computer writes the account of a sign-up into the person file of the one who signs up, in the coordinators' folder (E2) | A coordinator's computer that writes that file on receiving a sign-up (UC-44 main.3). Only `create_person` writes it, and no task on the board builds the rest. |
| No computer stamps a key while its sign-up on a network drive waits (E3) | The rule of [D-1003](../decisions.md#phase-2-requirements-september-to-november-2026): a coordinator's computer stamps a first sign-up there only once a coordinator confirms her. No merged code makes the rule. |
| Every coordinator hears of a rejected registration, with the person, the account and the computer (E15) | A notice of the Desktop shell for a `RegistrationRejection` record (UC-44 E15.1). No merged reaction lists one, and task S-KEY-NOTICE (#863) leaves a refused key out. |
| The coordinators' folder and the third folder stay closed to him (main) | A third folder in this world's store. PACHA makes it once a field admits experts and specialists, and no step of this world restricts a field. |
| The restricted field (V4, V7) | `restrict_observation_field` of task A16 (#196), still a skeleton. |
| The third folder under PACHA's own lock (V4, V7) | Task SW2 (#253), which keeps the folders of V8 under PACHA's own lock ([D-880](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| The second laptop on a network drive and its stamp (V4), and Bruno's key under Lidia's record, which Rut's computer refuses (E15) | `register_computer_key` on a network drive, which finds nobody while no record keeps her PACHA user name, and its proof of her PACHA password ([D-1003](../decisions.md#phase-2-requirements-september-to-november-2026)). No task on the board builds either. |
| The switch that names the organisation she works in (V5, V6) | Task SH-ORGS (#545), which runs a core for each organisation of a computer, and task W-SWITCH (#546), the switch itself. |

The main flow therefore pends at its first Then step. V7 passes every step of Noa's sign-up and of her later starts, and pends at its restricted field. V4 pends at its restricted field, its second step. V5 and V6 pass every step before the switch, their last.

E2 passes the step where Teo's PACHA copies the shared folder, and pends where Celia's computer writes his account into his person file in the coordinators' folder. E3 runs Bruno's sign-up in Lidia's name, its removal and Lidia's own sign-up, then pends at the step where no computer stamps her key. E15 pends where Celia's computer finds Hugo's account, after Hugo's computer registers a key under Nuria's record and Celia's computer rejects it.

The following points of the bindings of E2, E3 and E15 are the binding's own:

| Point | What the binding does | Why |
|---|---|---|
| Who answers a sign-up or a key registration | The When step of a sign-up or of a key registration also runs what Celia's or Rut's computer does in answer: it countersigns, rejects or runs the access check of its exchange. | A Then step only reads ([D-1047](../decisions.md#rules-of-the-code)), and no exchange runs between the computers of the world. |
| The alert of a member awaiting a role | Celia's computer runs the access check after Teo's sign-up arrives and again after she gives him a role. The Then steps read the notice of the latest check. | The access check lists the `MemberAwaitingRole` notice at every exchange while a member waits for a role (UC-44 E2, UC-10 E10). No task builds the Desktop shell's subscriber that alerts the coordinators as soon as a sign-up's records arrive (UC-44 E2.4, [D-774](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| A sign-up made in another person's name | Bruno signs up with the display name «lidia», which Rut's computer shows among the members awaiting a role, and Rut deletes that person. | `sign_up` keeps no user name on a network drive, so the display name is the only name that reaches Rut. |
| The forged key's files | Hugo's computer writes each file of the forged key into the store, stamped by two notaries. Celia's and the member's computers read both files through the receiving half of the exchange, and the Then step checks that both still wait there for their key. | Only the trust in the key then holds the files back, so a computer that trusted the key before or after the rejection would fail the step (UC-10 V6, [D-371](../decisions.md#records-and-trust)). |
| Nuria's own key | Nuria signs up on her own laptop, and Celia's computer countersigns her key. Celia's and the member's computers hold the founding record and that countersignature as arrived before Hugo acts. | UC-44 E15 says that the rejection leaves her own keys as they are, so Nuria needs a key. Each computer then judges Hugo's registration with a chain of trust that already names Nuria's key ([D-954](../decisions.md#records-and-trust)). |

UC-50 V3 waits for task D-RESTART, which binds a power cut across modules.

## How deleting, anonymising and renaming a person work

Four commands end or change a person's record. A coordinator runs `delete_person` and `anonymise_person` (UC-36); the person herself runs `change_display_name` (UC-44 E13) and `change_language` (UC-36 V8), and her own key signs the record. Each command appends all the records of its act in one call, so they commit together ([D-577](../decisions.md#records-and-trust)).

`delete_person` refuses in the order of the design: a record she signed beyond her sign-up and her computers' keys (UC-36 E2), herself while another active coordinator exists (E6), and the last active coordinator (E9). The command then writes a `PersonRemoval` record, a `BlankingAct` record and one `PersonFileErasure` record for each of her two person files. The record series loses nothing ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)): the removal is a record, and its handler drops her row from the module's file, keeps a `person_removal` row under her identifier and leaves her grants.

`anonymise_person` refuses when another act changed the person after the version the coordinator read (UC-36 E8). The command then writes a `Person` record with `anonymised` set, a `BlankingAct` and the two erasures. The handler erases her full name, contact and display name, and keeps them erased whatever record arrives later.

The following table lists the points that the code decides beyond the design, each reopenable by the planner ([D-1114](../decisions.md#how-the-coding-runs)):

| Point | What the code does | Why |
|---|---|---|
| Records she signed | The lookup reads the module's `record` table by author, whatever the verdict. A `ComputerKeyRegistration` and a `Person` record about herself that carries only her display name or language leave her deletable. | The exchange keeps a row for each arrived record, and a refused record may still count later ([D-370](../decisions.md#records-and-trust)). Only a coordinator's act fills her status, her specialties or the mark of her anonymisation. |
| Her person files | Each command names both files, in the shared folder and in the coordinators' folder, through the new attribute `PersonFile.folder`. | The module's file keeps no row of a person file, and erasing a file she never had changes nothing. |
| Blanking | The handler of a `BlankingAct` blanks `display_name` in her `Person` rows of the `record` table and keeps every other field. | Each computer blanks its copy of the record series ([D-933](../decisions.md#phase-2-requirements-september-to-november-2026), [D-953](../decisions.md#records-and-trust)). |
| A deleted person stays gone | A `Person` record of hers that arrives after her removal writes no row. A replay re-creates her row from her earlier records, and the removal drops it again. | Every computer must end with the same rows (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |
| Her records tell the past | `PeopleView.with_role_on_arrival` and `organisation_on_record` read who belongs to the organisation from the records, not from the rows of `person`. An index of `record` by type and arrival finds them. | One arrival must give the same people before and after the deletion (C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), and each judged answer asks for them. |
| A name in use | `change_display_name` looks for the name among the other members only. | After a clash of two equal names, she may hold the name she asks for (UC-44 E13). |

The following points stay open for the planner:

- The exchange does not yet write the `record` table, so until it does, no arrived record blocks a deletion. The exchange must keep each arrived record there with its author and verdict, and blank the display name of a person who has a `blanking_act` row.
- Erasing her person files in the store, withdrawing her folders and removing her from a shared drive wait for the arrival check. The design gives these effects to the subscriber ([D-1056](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)), so no command carries them out, and the files stay until then.
- A removal leaves her `computer_key` rows unrevoked, while UC-36 main-delete.2 says that her keys stop counting ([D-357](../decisions.md#privacy-and-storage)).
- The role matrix of the local API, which PR #338 builds, is to refuse and record an act outside a role, so that only a coordinator deletes or anonymises ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). The service does not check the role again, as `update_person` does not.

## The role matrix comes from the contracts and the use cases

The role matrix lives in `src/pacha/synchronisation/role_matrix.py`, and the local API's enforcement point reads it before every act. The command `python -m tools.role_matrix <design folder>` writes it, together with the expected matrix `tests/integration/security/expected_role_matrix.json`, which holds operation and role names only. The planner set two sources under [D-1114](../decisions.md#how-the-coding-runs), the contracts and the use cases. Each row of the expected matrix names where it comes from, one of the following:

| Source | Who may call | Example |
|---|---|---|
| contract | The roles of the contract's precondition on the actor's roles in force. | `create_person`: a coordinator. |
| use cases | The actors that the flows calling the operation name, read by the rules below ([D-606](../decisions.md#phase-2-requirements-september-to-november-2026)). | `set_acceptance_targets`: a coordinator, the subject of the title «The coordinator changes the acceptance targets» of UC-25 V5. |
| no person | Any caller: the operation takes no person, so no role can be checked. | `sign_up`, before the person joins (UC-44). |

A flow's actors come from the first of the following places that names someone:

1. The flow itself: a clause of the line «Actors:» tagged with the flow, the subject of a variant's title, or a step «Actor, the coordinator, …» (UC-10 E30). An exception's title names no actor, since «The coordinator replaced her» (UC-02 E4) states what interrupts the annotator.
2. The flows whose steps lead to it, such as UC-45 E5, which step 1 of V3 leads to.
3. The clauses of «Actors:» that name no flow. A clause limited with «only», such as UC-45's annotator, drops out here when a flow names her role.

A flow that names no actor itself also takes the roles that open its steps, such as «1. Coordinator opens …». A title such as «A coordinator who is also an expert asks …» (UC-09 V3) asks for both roles, so no caller who holds one role passes. A clause that says «any person» or names all five roles admits a member awaiting a role too, since she synchronises the shared folder (UC-44 E2).

Four flows admit more roles than their line «Actors:» names, because the use case's text and a decision open them read-only. `OPENED_FLOWS` in `tools/role_matrix/use_cases.py` lists them: the list and Retrieve of UC-12 admit every role ([D-635](../decisions.md#phase-2-requirements-september-to-november-2026)), and those of UC-13 admit the expert and the specialist beside the coordinator ([D-672](../decisions.md#phase-2-requirements-september-to-november-2026)). `list_cameras` and `get_camera` therefore admit any person, and `list_deployments` and `get_deployment` admit those three roles.

Where a contract admits a person whom its use cases do not name, the row keeps the stricter source, and the command lists the contradiction. Where the use cases name more people, as UC-35 does for `create_survey`, the row keeps the contract, and the command lists nothing. The test of threat LA-6, `tests/integration/security/test_escalation_of_privileges.py`, calls every address as a person of each role and as one with no role in force, and checks each answer against the expected matrix ([QA-5](../quality-attributes.md#qa-5-and-the-enforcement-point)).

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

### The exchange queries read the exchange log, the refused acts and the outbox

Seven queries tell the window how this computer's exchanges went, for UC-10, UC-02, UC-42 and UC-51, and each reads the module's own file and changes nothing ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). `exchange_reports.py` holds their reads (`ExchangeReads`) and the rules that shape their results; `RecordOutbox.size` counts the waiting records. The following table gives what each query reads:

| Query | What it reads |
|---|---|
| `get_exchange_status` | The outcome of the exchange that started last, or `NewKeyNeeded` after a refused one, the end of the last one that completed and the outbox's size (UC-10 E1.1 to E3.1, E12.1). |
| `get_exchange_report` | The row of the last exchange that completed, its refused acts, its media and the files missing from a series (UC-10 main.2, E8.1, E14.1). |
| `list_refused_acts` | Each row of `refused_act`, with the record's author and arrival and the key, folder and number of the accepted file that carried it, in arrival order (UC-10 E18.1, E23.1). |
| `get_outbox_summary` | The end of the last exchange that reached the store, and the outbox's size (UC-02 E3.1). |
| `get_last_synchronisation`, `get_last_synchronisation_time` | The end of the last exchange that completed (UC-51 E1.1, UC-42 E2.1). |
| `get_first_synchronisation_plan` | The person's key on this computer, and the volume and time to download, which the storage port gives (UC-10 V2.1). |

The following points are decided beyond the design:

| Point | What the code does | Why |
|---|---|---|
| Last success | Only an exchange with the outcome «completed» counts as a synchronisation, and only it leaves a report. The time offline counts from the end of the last exchange with any outcome but «unreachable», and the reminder of UC-02 E3.1 is due from one hour. | B1 of `get_exchange_report` leaves no report after a failed exchange, and a full, refusing or stopped store was reached. |
| Figures out of date | `get_last_synchronisation` marks the figures out of date unless the last exchange completed. | An exchange that stops before it receives leaves other people's counts as they stood. |
| No exchange yet | The report and the last synchronisation raise `UnknownIdentifierError` until an exchange completes, and the status until one ends or is refused. The summary then gives no time offline, and the last synchronisation time gives none. | Their results hold no empty time, and P2 of `get_exchange_report` assumes an exchange. |
| New key needed | `synchronise` notes in the core's memory that the exchange raised `KeyFilesNotRemembered`, and the status gives `NewKeyNeeded` until an exchange runs. After a restart, the first exchange finds the file again. | The contract test of `synchronise` requires the refused call to leave the module's file unchanged, so the log keeps no row of it. |
| Refused in an exchange | An exchange's refused acts are those whose file this computer first saw between its start and end. | The log keeps no link from a row to its records, and the arrival check judges a file once this computer sees it. |
| Media sent | The report counts the media whose upload check matched from its exchange's start until the next exchange started. Media received count 0. | The upload runs right after the exchange's row, and no part downloads media in an exchange yet. |
| Parts from other modules | `fields_changed`, `media_waiting` and `media_not_fitted` stay empty. | `FieldView.changed_by` and `MediaView.waiting` keep skeleton bodies, and Media has no view of media that did not fit. |
| An unreadable act | `list_refused_acts` names no record for an act refused as `Unreadable`. | The contract gives an empty record when PACHA cannot read it. |
| Time of a key | `get_last_synchronisation_time` counts only the exchanges logged under the key it gets. | The design's step passes the key, and a restored computer logs under its old key first (UC-10 E12). |
| Volume to download | `size_to_receive` and `time_to_receive` of the storage port answer 501 through rclone. | No part sums what a person may read or measures the store's speed yet. Task S-ENDED-FOLDERS (#859) makes the rclone adapter size a first exchange. |
| Stopped halfway | An exchange whose connection breaks after the store listed this computer's files logs «stopped», which the status shows as `StoppedHalfway`. The next clock exchange then sends what waits at once, as after «unreachable». | UC-10 E2.1 says that the exchange stopped, and the store was reached. |
| Modules told of a judged file | An exchange catches the modules up after it judged a file, even one that adds no record. | A reused identifier or an earlier copy changes the arrival order without a new record, and the coordinators must hear of it (UC-10 E17.2, C52 of [D-1079](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). |

The scenarios of UC-10 E1, E2, E13, E14, E21 and E23 pass. The following flows of the queries' issue run until a step that reports pending, with what it waits for:

| Flow | Step that pends | What it waits for |
|---|---|---|
| main | Step 25, the species that became Final | Annotation's `FieldView.changed_by`, still a skeleton. |
| V2 | The first step | `pack_bundles` of task S11 (#181), still a skeleton. |
| E3 | «Greta erases with «Borrar el archivo» a photo …» | An operation that erases a medium with «Borrar el archivo», which the catalog does not hold and no issue builds. |
| E8 | «Bruno's computer receives nothing more» | Task S-ENDED-FOLDERS (#859), which withdraws the folders of a person whose access ended. |
| E9 | «PACHA tells the coordinators» | Task S-KEPT-NOTICES (#858), which writes the notice `RecordsKeptNotCounted`. |
| E19 | The first step | Task S-KEPT-NOTICES (#858), which writes the notice `ClockOff`. |
| E12 | «PACHA makes the new key, registered under Iker's record, and tells the coordinators» | A notice to the coordinators of a new key whose registration waits for a countersignature, which no task builds. The shell lists `ComputerAdded` only once a countersignature makes the registration count (UC-10 V6.1, [D-954](../decisions.md#records-and-trust)). |
| E16 | «in 2027 Certum ends its free service …» | Task S24 (#559), which dates each row of the notary list ([D-599](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| E17 | «on Saturday someone copies back the original …» | `restrict_observation_field` of task A16 (#196), still a skeleton. |
| E22 | «the coordinators opened a restricted field …» | `restrict_observation_field` of task A16 (#196), still a skeleton. |

### The people queries read the module's file, this computer's waiting records and the views of four other modules

The thirteen queries of Manage people (UC-36) read the people, grants, keys and arrived records of the module's file and change nothing. An act made on this computer shows at once in a person's record, her computers and her removal. Until its record arrives, these queries read it among this computer's waiting records, in the outbox or in a sent file that waits for its stamps ([D-1091](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The latest security act shows only from its arrival. UC-36 V4 and E12, and UC-51 E1 for `get_last_synchronisation`, now report pending at their first step, since their last skeleton has a body and no binding holds their steps yet.

Annotation's view gives each person's open load, and the port `PersonActivity` names the counts and backups that Media, the Field register and Models and datasets own ([D-1038](../decisions.md#technology-of-the-modules)). The local API serves that port with a stand-in that answers 501 until those views exist. The following points are decided beyond the design:

| Point | What the code does | Why |
|---|---|---|
| Folders of a role (`folders_of`) | Every role holds the shared folder, and only the coordinator holds the coordinators' folder. The coordinator, the expert and the specialist also hold the third folder. | [D-955](../decisions.md#privacy-and-storage) fixes the folders; a person without a role holds none. |
| Use cases of a role | `role_use_cases.py` lists each role's use cases from the actors of the approved use cases, with a key for a part, such as `survey_design`. | The role matrix judges operations, while UC-36 V5 shows use cases ([D-606](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Last synchronisation | A computer shows the latest arrival among the records its key signed, or, before its first, the instant its key was made, which its identifier holds. | The result needs a time for every computer ([D-600](../decisions.md#phase-2-requirements-september-to-november-2026), [D-361](../decisions.md#records-and-trust)). |
| Computer name | The name stays empty. | No record and no class keeps a name for a computer. |
| Security act | The latest act that arrived and counts: a grant's removal, a status set to Inactive or a revocation of her key. The query leaves out a grant and a change to Active, which the contract's definition also counts. | `SecurityAct` and UC-36 E12.1 name exactly these three acts. An act counts from its arrival (UC-36 E12.2). |
| Grant's author | Read from the arrived record, or from this computer's waiting records. A grant whose file went up and was not read back shows an empty author and the start of its validity until the next exchange. | The envelope names the author ([D-580](../decisions.md#records-and-trust)). P2 of `get_person` names a person who exists, so `get_person` answers in that span too. |
| Grants shown | `get_person` lists the grants in force at the trusted clock's instant, while the contract collects every grant of A30. | `RoleHeld` carries no state, so a removed or ended grant would read as a role she holds, and `shared_folders` comes from the same grants. |
| Folders of an inactive person | `get_person` lists an inactive person's grants in force and no folder, while the contract reads `rolesInForce()` without her status. | Setting her inactive withdraws every folder, and no record removes her grants (UC-36 main-update.2, [D-769](../decisions.md#phase-2-requirements-september-to-november-2026)). `get_people_listing` likewise counts only active people among the holders of the coordinators' folder. |
| Computer in use | `get_person` marks in use the computer whose key this computer's secure store holds; a person with no key here has none in use. | The operation takes no key, unlike `get_connected_device` ([D-885](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Revocation shown | A key shows revoked, with its author, once this computer holds its revocation, and `revoked_at` stays empty until it arrives. A revocation whose file went up and was not read back shows from the next exchange. | UC-36 V4.2 shows the key revoked at once, and a revocation counts from its arrival ([D-603](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| Folders withdrawn | `get_person_removal` reads the roles she held at the time that the `PersonRemoval` record's envelope gives, whether the record arrived or waits here. The trusted clock's instant stands in while the record sits in neither place. | A specialist's grant may end before her deletion (UC-36 V2), and the contract names the folders her roles held when she was deleted. |
| Open load | A person's line counts `AssignmentView.open_of`, while the sequence diagrams of `get_people_listing`, `get_person_by_contact`, `get_person_by_full_name` and `list_active_coordinators` call `open_load` at step 3.1. | Both count her Issued and Being worked assignments. Issue #436 fills only `open_of`, which `get_person` and `update_person` already read. |
| Person's record | `Person.describe` builds the `PersonDetail` from her object and from what the service reads: her grants with their envelopes, her computers, her assignments and the three counts. The sequence diagram lets the person call the views at steps 3.2 to 3.4. | A person rebuilt from the module's rows holds no port, so the service reads the views and hands her the answers, as it does for `summarise_item` and `invite` ([D-1038](../decisions.md#technology-of-the-modules)). |
| Full name | The queries read a full name from this computer's rows, which hold it only where this computer typed it; `get_person_by_contact` and `get_person_invitation` take the name of her person file where her row holds none. The other queries show an empty full name for a person whose names another computer typed, and `get_person_by_full_name` misses her, so UC-36 V7 warns of a namesake only where this computer recorded the first one. | No record carries a full name, which lives in her person file ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)), and each query reads only the module's file ([D-1057](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The exchange that reads the shared folder must keep each file's names in her row, and no task builds that read yet. |

## How the window learns who uses PACHA on this computer

Of the catalog's 672 operations, 643 name the person who acts, so the window must know her before it acts. The query `get_signed_in_person()` tells the window, at each start of PACHA (UC-50 V3.1). The query takes no person, since the window does not know her yet; the 28 other operations without a person act before sign-up, for a computer or for the Clock. The planner fixed its form on 26 November 2026 under [D-1114](../decisions.md#how-the-coding-runs).

The query answers None before a founding, and on a computer that joins until an exchange after the sign-up brings the organisation's records. Otherwise the query finds the person in the following steps:

1. The module's file gives the organisation of this store, one for each local store ([D-776](../decisions.md#phase-2-requirements-september-to-november-2026)).
2. `LocalLogin.signed_in_person` reads the people whose key the secure store of this login holds ([D-885](../decisions.md#phase-2-requirements-september-to-november-2026)), and the person whose contact in this computer's rows is the login's storage account.
3. When the account names someone, she is the person only if she holds a key here, since no other person's key may enter the login (UC-44 E7). When the account names nobody, as on a network drive or for a member whose contact only a coordinator's computer keeps ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)), the one person who holds a key is the person. When the login then holds keys of several people, the query answers None.
4. The service reads her row, her grants in force now and her key, and returns them. An anonymised person keeps no display name, so the answer is None.

No step asks the storage. A storage sign-in that lapses therefore changes nothing: her record and this computer's key stay, and PACHA still knows her ([D-933](../decisions.md#phase-2-requirements-september-to-november-2026)).

The result, `SignedInPerson`, holds the following fields:

| Field | What it holds | What the window draws with it |
|---|---|---|
| `organisation`, `organisation_name` | The organisation of this computer's store and its name. | The switch of organisations ([D-776](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| `person`, `display_name` | The person and the name she wrote at her founding or sign-up. | The person's card, and the person that every act names. |
| `roles` | The roles of her grants in force now; empty for a member awaiting a role ([D-774](../decisions.md#phase-2-requirements-september-to-november-2026)). | The groups of the sidebar. |
| `this_computer` | Her key whose private part the secure store of this login holds. | The 14 operations that take this computer's key, such as `get_disk_lock_advice`. |

## How model weights travel between computers

Each model keeps its weights in a folder named by its identifier, both in the folder `models` of the shared folder and in each computer's folder of models (S6 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)). The module reads four record types of Models and datasets and keeps one row of flags per model in `model_weights`, which a replay rebuilds. `WeightFiles.move` then moves the files through the cloud store that rclone reaches ([D-263](../decisions.md#privacy-and-storage)). No operation and no other code runs the move yet. The exchange must run it after it applies the arrived records. Task MD-SOURCE places this computer's folder of models, which the move reads. Until the exchange runs the move, `weights_file` stays empty, so `CloudFileView.file_exists` answers False, `file_size` answers 0, and `delete_retired_weight_files` deletes nothing.

The following table gives what each record does once it arrives and counts:

| ID | Record | Flag it sets | What the next move does |
|---|---|---|---|
| W1 | `Model` | `registered` | The computer that holds the files uploads those the shared folder lacks; every other computer downloads those it lacks. |
| W2 | `WeightsDeletion` | `retired` | Each computer removes its own copy ([D-853](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| W3 | `ModelRemoval` | `removed` | Each computer removes its own copy ([D-228](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| W4 | `FileDeletedForGood` | `gone` | No upload and no download of the model's files, so a file deleted for good never comes back; `CloudFileView` stops reporting it ([D-895](../decisions.md#phase-2-requirements-september-to-november-2026)). |

A waiting record sets no flag, because a weights file goes only after the cloud store accepts the deletion ([D-853](../decisions.md#phase-2-requirements-september-to-november-2026)). The move never deletes the shared folder's copy. On a shared drive, a member who is not a coordinator holds the Contributor role on the shared folder: the storage's role, not one of PACHA's, that adds and changes files but cannot delete them. `delete_retired_weight_files` of Models and datasets therefore deletes the file on a coordinator's computer ([D-1023](../decisions.md#phase-2-requirements-september-to-november-2026)).

The code decides the following points beyond the design, under [D-1114](../decisions.md#how-the-coding-runs):

| ID | Point | Reason |
|---|---|---|
| WP1 | A deletion counts here only when its author held a role of the operation's row in `ROLE_MATRIX` at the arrival stamp: expert or ML practitioner for `delete_model_weights`, ML practitioner for `delete_model`. | Every computer judges an act against the state at its arrival ([D-370](../decisions.md#records-and-trust)), as the [arrival check](#how-the-arrival-check-decides-what-counts) does for every record. |
| WP2 | The upload waits until the `Model` record counts, a file that the shared folder holds is never replaced, and a file that this computer holds is never downloaded again. | A refused registration then leaves no file in the shared folder, and two computers never overwrite each other's copy. |
| WP3 | A download lands in a hidden temporary file in the folder of models, outside every model's folder, and takes its name in one step; a write that fails removes it. A file whose size differs from the listing's is dropped and tried again at the next move. | A cut download never leaves part of a weights file among a model's files, and a full disk leaves no stray file. |
| WP4 | Each move keeps its listing of the folder `models` in `weights_file`, which no replay clears. `CloudFileView.file_exists` and `file_size` read it, and a counted `FileDeletedForGood` outranks it. | Models and datasets reads what the shared folder holds without asking the cloud store ([D-1038](../decisions.md#technology-of-the-modules)). |
| WP5 | A listed path that starts with «/», or whose parts include an empty part, «.», «..», a backslash or a colon, belongs to no model: the move neither downloads nor lists it, and never uploads such a file from this computer. | Any member can write any name into the shared folder, and Windows reads a backslash as a separator and a colon as a drive, so such a name could make another computer write outside its folder of models. |
| WP6 | A model that a counted `FileDeletedForGood` names moves no file, even when no deletion of it counts here. | Models and datasets counts a deletion that this module can refuse by role, such as an expert's deletion that arrives after a coordinator removed her role. An upload would then bring back a file that `CloudFileView` reports gone, which no PACHA deletes again ([D-895](../decisions.md#phase-2-requirements-september-to-november-2026)). |

For example, a practitioner imports an 81 MB detector on her laptop. Once its `Model` record counts, her next move uploads the file and the office computer's next move downloads it. An expert then deletes the weights, and the next move of each computer removes its copy.

## How a week's files become one bundle

A new computer downloads one file per request, so the coordinators' computers pack each past week of record files into one ZIP per folder ([D-596](../decisions.md#phase-2-requirements-september-to-november-2026)). A bundle is that ZIP: it holds a week's files unchanged, beside the originals, under `<folder>/bundles/<Monday>-<key prefix>.zip`. After each completed exchange, `synchronise` calls `pack_bundles` on a coordinator's computer, which packs every past week that no Bundle record names yet. The code lives in `bundles.py`; the record's body is `BundleBody` in `records.py`.

The following table gives the rules that the code applies:

| ID | Rule | Where |
|---|---|---|
| BU1 | A week runs from Monday 00:00 to Monday 00:00 in UTC, and a file belongs to the week of the upload day that its path names. | `Week`, `week_of_path` |
| BU2 | The packer takes the files that it accepted and holds, ordered by name and dated 1980-01-01, so the same files always give the same bytes and the same hash. | `pack`, `Bundling.pack` |
| BU3 | A bundle goes up and is checked against the storage's strongest hash, or read back where the storage reports none. After three failures its week is packed again at the next exchange, until the task of UC-10 E29 (issue #252) stops PACHA and tells the person ([D-971](../decisions.md#phase-2-requirements-september-to-november-2026)). | `Bundling._upload` |
| BU4 | The Bundle record lists the week, the folder, the bundle's path, length and four hashes, and each file's path and fingerprint. The record goes to the shared folder, since it holds no record's content. | `BundleBody` |
| BU5 | Of two counted Bundle records for one week and folder, the earliest counts, and the arrival check marks each later one not counted, naming the earlier record ([D-601](../decisions.md#phase-2-requirements-september-to-november-2026)). The later bundle stays in the store unused. | `RepeatedBundleCheck`, which `Incoming` wraps around every exchange's act check |
| BU6 | A receiving turn reads the loose files first, then each bundled week, newest first, since each week's record rides in a later file. The turn opens a bundle only when the store lists it at its record's length, at most 512 MiB, and its SHA-256 equals the record's hash. | `BundledArrivals.batches`, `BundledArrivals.deliver` |
| BU7 | Three bounds cap a bundle's memory: its length of at most 512 MiB, a central directory (the ZIP's list of entries) no longer than `pack` writes for the record's files, and each file's length in the store. A file leaves the bundle one at a time only when the record lists it, `pack`'s deflate holds it undamaged at that length and its first line matches its path, and the file then passes the whole arrival check. | `directory_fits`, `take`, `Incoming._new_files` |
| BU8 | A file counts by a bundle only once its Bundle record counts ([D-370](../decisions.md#records-and-trust)), and the table `bundled_file` keeps which record delivered each file. After judging the acts, every turn reads from the store each file whose record does not count, those of a turn cut short included ([D-694](../decisions.md#phase-2-requirements-september-to-november-2026)), and a file whose bytes differ from the store's gives way to the store's copy. | `BundledArrivals.unvouched`, `Incoming._take_unvouched` |
| BU9 | A bundle is set aside, and its files arrive one by one, when it fails its check, when its central directory is longer than `pack` writes for the record's files, or when Python's `zipfile` cannot read it (UC-10 E25). A coordinator's computer compares each counted bundle with its record by length and the strongest hash that the storage reports, or reads it back, and tells its person with the notice `BundleSetAside`. | `directory_fits`, `open_bundle`, `Bundling.watch` |
| BU10 | Only a coordinator's computer packs, and only after an exchange that completed ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026), [D-891](../decisions.md#phase-2-requirements-september-to-november-2026)). Packing reads no room of its own, so a bundle goes up whenever that exchange found room above the reserve. | `Bundling.packs_now` |

UC-10 E16 also asks to stamp the bundles again when a notary leaves PACHA's list or its key is revoked. That step waits for issue #559, which builds the dated list of notaries and leaves the stamping of the bundles to the code of this section.

## How the access check decides who keeps a folder

`AccessCheck` in `access_check.py` runs at the end of every exchange, a failed one included, on a computer whose person holds the coordinator role in force. It reads who can open each folder from the storage, read-only, through the port's `accesses_of` ([D-595](../decisions.md#phase-2-requirements-september-to-november-2026)). The pure rule `access_verdict` decides each access from the folder, the access's audience and the roles in force of the active member whose contact equals the access's account, compared without case ([D-933](../decisions.md#phase-2-requirements-september-to-november-2026)). The running core checks the folders that `folders_held` names: the shared folder, the coordinators' folder, and the third folder once an act that admits experts and specialists arrives and Annotation counts it. The following table gives one row per case of UC-10 E10:

| Access | Shared folder | Third folder | Coordinators' folder |
|---|---|---|---|
| A member whose roles open the folder ([D-354](../decisions.md#privacy-and-storage), [D-955](../decisions.md#privacy-and-storage)) | Kept, a member whom no grant names yet included, such as one recorded without a role (UC-36 main-create, V2) | Kept for a coordinator, an expert or a specialist | Kept for a coordinator |
| A member whose roles do not open the folder | Not possible, since every role opens it | Removed at once | Removed at once |
| An account of no member, a group, a member set inactive ([D-769](../decisions.md#phase-2-requirements-september-to-november-2026)) or a member whose granted roles all ended (UC-36 Update) | Named in the alert until a coordinator removes it | Removed at once | Removed at once |
| A link open to anyone, or a network drive's permission for everyone else | Removed at once | Removed at once | Removed at once |
| An access that the storage keeps, such as an owner's | Named in the alert until a coordinator removes it | Named in the alert until a coordinator removes it | Named in the alert until a coordinator removes it |

The check then calls `lock_sharing` on each folder, which turns «editors can share» off where the storage has the setting ([D-933](../decisions.md#phase-2-requirements-september-to-november-2026)). A folder whose storage does not answer is logged and left for the next exchange. A removal that finds the storage silent is logged too, and the alert names that access as not removed, beside the accesses removed before it.

Each check that finds an extra access or turns a setting off lists one `FolderAccess` notice for this computer's coordinator through `StoreNotices`. Its text names each access by folder, audience, holder, grantor and date where the storage reports them, says whether PACHA removed it, and lists the folders whose setting went off. The check's instant names the notice, so an access that stays repeats in the alert of every exchange ([D-877](../decisions.md#phase-2-requirements-september-to-november-2026)).

A `MemberAwaitingRole` notice lists each active person with no grant whose first `Person` record is her own (UC-44 E2). The counted records come first, by arrival, and this computer's records that still wait follow them. A person whom this computer's coordinator recorded therefore stays out of the report while her record waits offline or for a notary's stamp ([D-597](../decisions.md#phase-2-requirements-september-to-november-2026)). A record that does not count changes nothing, so it never ends her report ([D-370](../decisions.md#records-and-trust)).

Every other coordinator's computer finds a removed access already gone. A check that removed an access or turned a setting off therefore writes one `FolderAccessRemoval` record for the coordinators' folder ([D-877](../decisions.md#phase-2-requirements-september-to-november-2026)). At its arrival, the shell's reaction lists a `FolderAccess` notice, in the form of the check's own, for each coordinator but the author. The record keeps the writers of `MisplacedCopyRemoval`, so it counts only from a coordinator in force ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026)). The record waits in the outbox until an exchange sends the coordinators' folder. In the running core, the exchange sends the shared folder alone, so no other coordinator hears of a removal before a later task sends the coordinators' folder, as with `MisplacedCopyRemoval`.

The notice and the record name a person of PACHA by her identifier, as the access's holder and as its grantor, because a person's storage account is her contact ([D-933](../decisions.md#phase-2-requirements-september-to-november-2026)). An uploaded record never changes, and anonymising a person erases her contact, so no record file carries it ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)). An account that is no person's contact, such as a stranger's, a group's or an outside grantor's, stays in the record as the storage reported it. For example, Greta's check removes Iker's access to the coordinators' folder and records Iker and Greta by identifier, while a stranger's removed access keeps the stranger's address.

The following points go beyond the design, which draws no message for the check:

- The port gains `accesses_of`, `remove_access` and `lock_sharing`, which take a folder's path from the store's root.
- The record `FolderAccessRemoval` tells every other coordinator, as the record of a removed copy does ([D-970](../decisions.md#phase-2-requirements-september-to-november-2026)).
- A network drive reports only its permission for everyone else, since every computer reaches the drive through the office's network account ([D-812](../decisions.md#phase-2-requirements-september-to-november-2026)). A Windows drive's access lists wait for a later task, so its check is logged and skipped.
- No test ran against Google Drive, OneDrive or a real network server, which need test accounts that the agents do not hold (choice 6 of the test strategy).

The following points stay open for the planner ([D-1114](../decisions.md#how-the-coding-runs)):

- A member whose contact this computer lacks counts as no member. Contacts enter the module's file only through `create_person` and `found_organisation`, on the computer that ran them, and no code reads the person files of the coordinators' folder yet ([D-933](../decisions.md#phase-2-requirements-september-to-november-2026)). Once a web storage reports accounts, Bea's computer would remove the access of Carla, a coordinator whom Greta recorded, to the coordinators' folder. Until then, the removal record would also keep such a member's account, as it keeps a stranger's. The task that reads those person files must come first, or the check must report such an account instead of removing it.
- A person whom a coordinator anonymised or deleted has no contact on this computer any more, since `anonymise_person` erases it and `put_person_removal` deletes her row. The removal record then keeps her address as it keeps a stranger's, and no record file ever loses it ([D-770](../decisions.md#phase-2-requirements-september-to-november-2026)). For example, Bea shared the third folder with Lena, a specialist, and Greta later anonymised Bea. When Lena's end date passes, Greta's check removes that access and records `bea@example.org` as its grantor. No storage reports a grantor yet, so the task that gives the web storages their access lists must settle this case first.

## Operations by use case

The module has 63 operations: 20 commands and 43 queries. The following table counts them by use case, and an operation that serves two use cases appears under both:

| Use case | Operations | Commands | Queries | Commands named |
|---|---|---|---|---|
| UC-02 Annotate sequence | 1 | 0 | 1 | none |
| UC-10 Synchronise | 11 | 7 | 4 | `countersign_key_registration`, `enter_recovery_code`, `make_computer_key` and 4 more |
| UC-11 Export the dataset | 1 | 1 | 0 | `synchronise` |
| UC-16 Review sequence | 1 | 0 | 1 | none |
| UC-18 Correct a final record | 1 | 0 | 1 | none |
| UC-36 Manage people | 20 | 7 | 13 | `anonymise_person`, `change_language`, `create_person` and 4 more |
| UC-42 Report on assignments | 1 | 0 | 1 | none |
| UC-44 Sign up | 15 | 5 | 10 | `change_display_name`, `countersign_key_registration`, `register_computer_key` and 2 more |
| UC-46 Found the organisation | 15 | 3 | 12 | `found_organisation`, `replace_storage_client`, `write_confidentiality_commitment` |
| UC-50 Follow background work | 2 | 0 | 2 | none |
| UC-51 Consult pending work | 1 | 0 | 1 | none |

Use case UC-36 holds 20 of the 63 operations, the most of any use case of the module.

The command `remove_misplaced_copy` serves UC-10 E17 step 3 and E22 step 1. Its record `MisplacedCopyRemoval` names the copy's file as the file's first line does, and the folder that the copy was removed from. The command's first parameter names the coordinator, as in `pack_bundles`, so its contract's role precondition gives the role matrix a row that admits a coordinator alone. The arrival check therefore counts a `MisplacedCopyRemoval` record only when its author holds the coordinator role in force ([D-190](../decisions.md#phase-2-requirements-september-to-november-2026), [D-970](../decisions.md#phase-2-requirements-september-to-november-2026)).

The contract of `remove_misplaced_copy` takes the misplaced copy and never the file that counts. The copy lies in `found_in`, and its computer key, its number and the folder that its first line names equal the reference's. Either `found_in` has wider readers than that folder ([D-354](../decisions.md#privacy-and-storage)), or the copy holds the text of a record that a coordinator blanked ([D-953](../decisions.md#records-and-trust)). For example, the command removes file 0012 of the coordinators' folder from the shared folder and keeps the same computer's file 0012 of the shared folder.

### How a misplaced copy leaves the store

`CopyRemoval` in `misplaced_copies.py` holds the act, and both the command and the exchange call it ([D-970](../decisions.md#phase-2-requirements-september-to-november-2026)). After an exchange applies its records, the computer of a coordinator in force removes each copy that the arrival check rejected in a folder with wider readers. The computer then sends the removal in the same exchange, into the reserve when only the reserve is left. A copy leaves even when the store refused a write earlier in the exchange, and its record then waits in the outbox. The following table gives the folders whose copies leave, from the readers of each folder ([D-354](../decisions.md#privacy-and-storage), [D-955](../decisions.md#privacy-and-storage)):

| Copy of the folder | Found in | What happens |
|---|---|---|
| Coordinators' folder | Shared folder or third folder | Removed, and the record `MisplacedCopyRemoval` goes to the coordinators' folder. |
| Third folder | Shared folder | Removed in the same way. |
| Shared folder or third folder | A folder with narrower readers | Stays, with the notice `MisplacedFile`. |
| Any folder of another organisation | Any folder | Stays, with the notice `MisplacedFile`. |

A deletion that the store refuses or leaves unanswered keeps its copy and its row, and the exchange goes on with the other copies, even those of the same file. A copy that left still has its record, and the command `remove_misplaced_copy` writes that record before it fails with the store's error. The kept copy's `MisplacedFile` notice then tells the coordinators, and the next exchange tries again.

The failed deletion changes neither the exchange's outcome nor the store's state of writes, since UC-10 E3.1 gives the state «refuses writes» only to a store that refuses this computer's writes. Only a written record makes the exchange send at once, so an exchange that removed no copy sends nothing early (UC-10 V1). A refused send of the removal's record still ends the exchange as the store refused it.

A computer that removes a copy forgets its row, so the copy lists no `MisplacedFile`. A second coordinator's computer that finds the copy gone writes no record. No computer keeps a line of a rejected copy, and each computer forgets the copy's row once the copy leaves the store. A non-coordinator's computer must hold none of these lines, since its person reads no record of the coordinators' folder ([D-354](../decisions.md#privacy-and-storage)).

The shell's reaction lists `CopyRemoved` for each coordinator, named by the copy's key, folder, number and the folder it lay in. Two removals of one copy therefore tell each coordinator once. The same name holds for a later copy of the same file into the same folder, which lists no new notice once the first exists. UC-10 E22.1 tells every coordinator of each removal, so task S3-REMOVE (#651) leaves this case open.
