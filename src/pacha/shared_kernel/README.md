# Shared kernel

This package holds the contracts that cross the boundaries between modules: the
typed identifiers, the record envelope, the verdict and the data structures of
the read-only views. The package also holds the outbox, through which every
module writes its records, the writer of the signed record files that carry
them, and the event bus, which hands each record to the modules that react to
it. Every module may import the shared kernel, and the kernel imports no
module. The [layout page](../../../docs/repository-layout.md) gives these rules
with their decisions, and the [architecture page](../../../docs/architecture.md)
says what each module reads through the views.

The [code layout page](../../../docs/code-layout.md) lists the files of the
kernel and what each holds.
