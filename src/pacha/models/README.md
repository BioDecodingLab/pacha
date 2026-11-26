# Models and datasets (BC3)

This package holds Models and datasets, the module that makes the models that
propose what each sequence shows. The module imports the shared kernel and no
other module of the core, writes only its own SQLite file, and reads the other
modules through the kernel's read-only views. The [layout
page](../../../docs/repository-layout.md) gives these rules with their
decisions.

The following pages describe the module:

- [Design](../../../docs/design/models-and-datasets.md): its classes, services,
  stores and operations.
- [Domain model](../../../docs/domain-model/models-and-datasets.md): its
  concepts and rules.

The [code layout page](../../../docs/code-layout.md) names the six files of
this package: the service with the module's operations, the subscriber, the
domain classes, the ports, the exceptions and the tables of the module's own
SQLite file. Three files join them: `worker_messages.py` holds the job sheet
and the other messages to and from the models worker, `adapters.py` holds
`WorkerProcess`, which serves `WorkerPort` with the worker's process, and
`classification.py` runs the current detector over a card's sequences right
after its import ([D-833][d-833]) and holds the line that also serves the runs
of a person, whose pure rules live in `runs.py`. The worker itself lives in the
package [`pacha_worker`](../../pacha_worker/README.md).

[d-833]: ../../../docs/decisions.md#phase-2-requirements-september-to-november-2026
