# Local API

This package holds the one door between the Electron window and the Python core.
The local API answers only on the loopback address of the computer, refuses every
call from a web page and every call without the key of the launch, and gives each
operation of the catalog one address. One enforcement point checks each act
against the role matrix of Synchronisation and membership before the call reaches
the module that owns the operation. The package also starts the core and composes
the seven modules with their files, the outbox and the bus. The [architecture
page](../../../docs/architecture.md#process-boundaries) gives each file with its
decisions.
