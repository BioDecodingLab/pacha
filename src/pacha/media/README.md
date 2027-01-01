# Media (BC5)

This package holds Media, the module that brings each card's photos and videos
into the store. The module imports the shared kernel and no other module of the
core, writes only its own SQLite file, and reads the other modules through the
kernel's read-only views. The [layout page](../../../docs/repository-layout.md)
gives these rules with their decisions.

The following pages describe the module:

- [Design](../../../docs/design/media.md): its classes, services, stores and
  operations.
- [Domain model](../../../docs/domain-model/media.md): its concepts and rules.

The [code layout page](../../../docs/code-layout.md) names the six files of
this package: the service with the module's operations, the subscriber, the
domain classes, the ports, the exceptions and the tables of the module's own
SQLite file. Four more files read the cards: `card_files.py` holds the values
read from a card folder, `readers.py` holds one reader for each family of file
formats, and `card_reading.py` reads the bytes of a card's files from the disk.
`adapters.py` holds the adapters of `SourceFolder` and `MediaStore`.
`store_paths.py` gives the one path that a card's file has in the local store and
in the cloud store.
