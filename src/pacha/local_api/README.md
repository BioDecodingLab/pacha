# Local API

This package holds the one door between the Electron window and the Python core.
The local API answers only on the loopback address of the computer and refuses
every request and every WebSocket that lacks the key of the launch. The API sits
above the seven modules, and each address, one per operation of the catalog,
routes its call to the module that owns the operation. The [layout
page](../../../docs/repository-layout.md) describes the key, the socket and the
rules with their decisions.
