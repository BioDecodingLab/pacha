<!-- markdownlint-disable MD013 -- table rows cannot wrap at 80 characters, and each paragraph stays on one line of source -->

# ADR-0045: Lock the local files with SQLCipher

## Overview

This record chooses how PACHA locks the files that it keeps on a computer. [D-880](../decisions.md#phase-2-requirements-september-to-november-2026) asks for PACHA's own lock on every local copy of a restricted folder and on what PACHA builds from it, and no library of [D-1050](../decisions.md#technology-of-the-modules) encrypts a SQLite file. The [arbiter's ruling of 24 December 2026](../decisions.md#how-the-coding-runs) takes SQLCipher, through the package sqlcipher3, and one key for each data folder. The page also says what a person loses when the key is gone.

## Background

Codes cite their sources. The following list gives each kind of code that this page uses:

- D-nnnn: a decision of the decision history, cited with its reason in words.
- S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026): a numbered point inside that decision.
- UC-nn, Vn and En: a use case with its variant and exception flows, such as [UC-44](../use-cases/UC-44.md) V8.
- QA-n and TC-n: a [quality attribute](../quality-attributes.md) and a technical constraint.

The following table defines each term this page relies on:

| Term | Definition | Example |
|---|---|---|
| restricted folder | The coordinators' folder, which only coordinators read, or the third folder, which holds the values of restricted fields ([D-354](../decisions.md#privacy-and-storage), [D-955](../decisions.md#privacy-and-storage)). | The coordinators' folder holds the exact position of each camera. |
| data folder | The folder of one computer in which the core keeps the modules' SQLite files and the record files that wait to go up. | `synchronisation.sqlite3` lies in the data folder. |
| SQLCipher | A version of SQLite that encrypts each page of a file and of its journal with AES-256, and checks the page when it reads it. | Python's own `sqlite3` answers «file is not a database». |
| prepared statement | A statement that SQLite has already compiled and can run again with other values. | SQLite compiles the insert of a record once, and that insert then keeps each record of an exchange. |
| secure store | The operating system's store of secrets: the Credential Manager on Windows, the Keychain on macOS and the Secret Service on Linux. | PACHA keeps each computer key there ([D-885](../decisions.md#phase-2-requirements-september-to-november-2026)). |
| outbox | The file of the acts that a person made on this computer and that no record file carries yet. | An answer given without a connection waits in the outbox. |

## Status

Accepted. The arbiter decided it on 24 December 2026 under [D-1114](../decisions.md#how-the-coding-runs), and the project lead may reopen it.

## Context

A coordinator's laptop holds the exact position of every camera, and PACHA ranks no harm above their leak ([D-355](../decisions.md#privacy-and-storage)). PACHA asks each person to lock her disk and never stops her when the disk stays open ([D-880](../decisions.md#phase-2-requirements-september-to-november-2026)). The restricted copies therefore need a lock that does not depend on the disk's own.

A module's file mixes what the shared folder says with what a restricted folder says, so a lock on some rows would leave their traces in the others. The lock also has to hold while PACHA runs, because PACHA stays in the system tray after its window closes ([D-1060](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

## Decision

PACHA locks every SQLite file of the data folder with SQLCipher 4, through sqlcipher3 0.7.0. The following rules complete the choice:

- **One key.** Each data folder has one key of 256 random bits, which the secure store keeps. The folder holds only its own identifier, in `data-folder.json`, so a folder that moves on the same computer still finds its key.
- **One place.** `open_file` in `src/pacha/shared_kernel/own_lock.py` opens every SQLite file, and an architecture test refuses any other opening. The function also keeps SQLCipher's temporary tables in memory, so none reaches the disk in the clear.
- **Waiting record files.** A packed record file that waits in `outgoing/` is encrypted with the same key, by the AES-GCM of the package cryptography. The file goes up in the clear, as every computer must read it.
- **Analyses.** DuckDB cannot read a locked file, so an analysis copies what it reads into DuckDB's memory. It copies a small table whole, such as the species. Of a table that grows with every season, such as the observations, it copies only the rows of its scope, because [QA-6](../quality-attributes.md#twelve-scenarios-cover-ten-quality-attributes) asks for a store of five million observations. It takes a large scope in parts, such as the media of 10 deployments or the observations of 20,000 sequences, and drops one part before it copies the next. Each session takes at most 2 GiB, a quarter of the reference laptop's memory, because the window, the models worker and the operating system need the rest ([D-1055](../decisions.md#technology-of-the-modules), TC-4).
- **A lost key.** When the secure store answers that it holds no key for the folder, PACHA sets the locked files aside with their old identifier, starts empty ones and tells the person once. The record files fill the empty files again, as after an update (S2 of [D-1061](../decisions.md#phase-4-architecture-and-tactical-design-10-november-2026)).

The arbiter rejected two other options:

- `apsw-sqlite3mc` encrypts SQLite too, but its connections follow an interface of their own, so every module and Peewee would need new code.
- A lock that closes only when PACHA closes would leave the files open for as long as PACHA stays in the tray.

## Consequences

A stolen disk or a copied data folder shows no text of a restricted folder without the secure store of the person's login. The lock does not stop a program that runs with her own rights, because the secure store answers that program too. The lock leaves out `rclone.conf`, whose storage sign-in opens the folders online until the person withdraws it ([threat model](../security/threat-model.md#pachas-own-lock-guards-the-files-of-a-stolen-laptop)).

The choice has the following costs:

- The core does not start while the secure store refuses to answer. It ends with status 3 and leaves every file as it was, because the key may still be there, and the window says so in a dialog.
- A lost key loses the acts that waited in the outbox and in `outgoing/`. The person then enters her organisation again, as on a new computer (UC-44 V4), because the file that named the organisation is locked too.
- A data folder that a person restores on another computer finds no key there, so its waiting acts are lost. UC-10 E12 sends them only when the folder comes back on the same computer.
- SQLCipher decrypts each page that enters its cache, so `open_file` gives each connection up to 32 MB in place of 8 MB. With 8 MB, the look for a due check over 100,000 sequences took 104 ms; with 32 MB, it took 32 ms, under the 36 ms of QA-8.
- SQLCipher's driver keeps 100 prepared statements for each connection and gives the place of the one used least often to a new one. A first exchange runs about 140, so SQLite prepared six statements again for each record that arrived. `open_file` therefore keeps 1,000. In one series on the loaded node, a first exchange took a median of 32.2 ms a file with 100 places, over the 22.5 ms of QA-4, and 21.5 ms with 1,000. The same series gave 17.8 ms once the exchange also ran fewer statements for each record.
- The 1,000 places cost memory. Media writes one placeholder into its query for each identifier of a list, up to 500 of them, so two lists of different lengths give two statements. A connection that had run two such queries, each with lists of 1 to 500 identifiers, held about 60 MB for their statements, against about 2 MB with 100 places.
- An analysis ends with an error when one part of its scope needs more than the 2 GiB of its session. DuckDB would otherwise write its rows to temporary files in the clear, and the encryption of those files needs an extension that PACHA does not ship. An invented season of 390,000 files and 1,000,000 observations was read under a limit of 200 MB, and five such seasons at once were read under the 2 GiB, both with four threads.
- DuckDB starts one thread for each logical processor, and each thread takes memory of its own. On a server with 256 logical processors, the season was read under the 2 GiB but not under 512 MB.
- A preview and an export can run at the same time, each in a session of its own, so the two may take 4 GiB together.
- The preview of an export copies its rows on the core's thread, so a person who answers meanwhile waits longer than the 1 s of QA-6. On four cores, the read of two deployments took at most 1.6 s from a store of one such season and 7 s from a store of five, because the observations have no index on their sequence. The read of a whole season took 132 s from the store of one season and 146 s from the store of five, against one minute when DuckDB read the open files. The read of five seasons at once took 12 minutes against 4.5, because each part looks through every observation of the store again.

The choice also has a gain: DuckDB's sqlite extension leaves PACHA and its installers, because nothing reads a plain SQLite file any more.

The licences fit TC-2: sqlcipher3 is under the zlib licence, SQLCipher under BSD-3-Clause and the OpenSSL inside the package under Apache-2.0. The wheel leaves out SQLCipher's notice, so each installer carries it in `licences/SQLCipher.txt`.

## Governance

`tests/unit/architecture/test_one_place_opens_sqlite.py` fails when any other code of `src/` opens a SQLite file, hides an opening behind an alias or imports DuckDB. `tests/integration/shared_kernel/test_own_lock.py` checks the lock over real files, and `tests/integration/local_api/test_data_folder_lock.py` follows the key from start to start. No error and no log line holds the key (QA-0), which both files and `test_start.py` check.

## Notes

sqlcipher3 0.7.0 dates from 20 December 2026, within the twelve months of [D-1051](../decisions.md#technology-of-the-modules). [ADR-0021](0021-one-sqlite-file-per-module.md) gives each module its file, [ADR-0014](0014-technology-of-each-bounded-context.md) names the other libraries, and [ADR-0024](0024-closing-the-window-keeps-pacha-running.md) keeps PACHA in the tray. [Architecture](../architecture.md#every-local-file-opens-with-the-key-of-its-data-folder) shows how a file opens.
