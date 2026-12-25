# Desktop shell (BC7)

This package holds the core side of the Desktop shell, the module that keeps the
lists that the Electron window shows. The module imports the shared kernel and
no other module of the core, writes only its own SQLite file, and reads the
other modules through the kernel's read-only views. The [layout
page](../../../docs/repository-layout.md) gives these rules with their
decisions.

The following pages describe the module:

- [Design](../../../docs/design/desktop-shell.md): its classes, services, stores
  and operations.
- [Domain model](../../../docs/domain-model/desktop-shell.md): its concepts and
  rules.

The [code layout page](../../../docs/code-layout.md) names the six files of
this package: the service with the module's operations, the subscriber, the
domain classes, the ports, the exceptions and the tables of the module's own
SQLite file. Two more files serve the list of background work: `store.py` reads
each task and notice with the change that a person's command kept, and
`work.py` lets every module start a task and report its progress.
`announcements.py` names each list of the shell once a write of it commits, so
that every open window reads the list again.

Three more files serve a new version of PACHA: `releases.py` reads the folder of
releases, trusts only the records that the release key signed and starts the
download of a package, `downloads.py` copies it on a thread of its own and hands
its progress to the core's thread, and `update_look.py` says when PACHA looks.
