# Synchronisation and membership (BC2)

This package holds Synchronisation and membership, the module that gives every
computer the same records in the same order. The module imports the shared
kernel and no other module of the core, writes only its own SQLite file, and
reads the other modules through the kernel's read-only views. The [layout
page](../../../docs/repository-layout.md) gives these rules with their
decisions.

The following pages describe the module:

- [Design](../../../docs/design/synchronisation-and-membership.md): its classes,
  services, stores and operations.
- [Domain model](../../../docs/domain-model/synchronisation-and-membership.md):
  its concepts and rules.

The [code layout page](../../../docs/code-layout.md) names the six files of
this package: the service with the module's operations, the subscriber, the
domain classes, the ports, the exceptions and the tables of the module's own
SQLite file.

Two more files belong to this module: `records.py` holds the bodies of the
records that founding writes, and `store.py` reads and writes the rows of the
module's own file.

The folder `adapters/` holds the adapter of each port: rclone for the cloud
store, RFC 3161 for the notaries, keyring for the secure store, the system's
disk lock, the language of the interface, the trusted clock, the kept place of
the organisation's folder and the person's Documents folder. The `ADAPTERS`
table of `adapters/__init__.py` names the adapter of each port for the core's
start-up. `signed_in_store.py` is the running core's one store, which sends a
network drive's paths to rclone's local backend. `rclone_process.py` is one run
of rclone, and `rclone.py` starts another once that run has ended
([D-1114][d-1114]). `web_accounts.py` signs a person in to Google Drive or
OneDrive through rclone and her browser, and `web_storages.py` holds what
differs between the two. `PACHA_NOTARIES` in `notaries.py` lists the six
notaries of this version, and `notary_roots.py` holds the trust root of each,
which the release carries. `lock_marks.py` serves Annotation's `LockHeartbeats`
over the cloud store: one file per partition lock in the coordinators' folder
holds its last mark ([D-904][d-904]).

[d-904]: ../../../docs/decisions.md#phase-2-requirements-september-to-november-2026
[d-1114]: ../../../docs/decisions.md#how-the-coding-runs
