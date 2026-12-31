# Field register (BC4)

This package holds the Field register, the module that keeps the record of the
field work. The module imports the shared kernel and no other module of the
core, writes only its own SQLite file, and reads the other modules through the
kernel's read-only views. The [layout page](../../../docs/repository-layout.md)
gives these rules with their decisions.

The following pages describe the module:

- [Design](../../../docs/design/field-register.md): its classes, services,
  stores and operations.
- [Domain model](../../../docs/domain-model/field-register.md): its concepts and
  rules.

The [code layout page](../../../docs/code-layout.md) names the six files of
this package: the service with the module's operations, the subscriber, the
domain classes, the ports, the exceptions and the tables of the module's own
SQLite file.

Five more files hold what the module adds to that layout: `rules.py` keeps the
pure rules of codes, coordinates, nights and restores, and `records.py` turns
each object into its record and each record into its row. `survey_records.py`
applies the record of a survey as far as its author's role allows. `reads.py`
keeps what each coordinator's last table registered (UC-12 V3.2) and names the
objects whose stale change the service refuses (UC-12 E5, UC-35 E5).
`reactions.py` reads the records of Media and Annotation that protect a station,
archive a deployment or mark a card's nights as worked without data. The columns
that only coordinators read, such as a station's exact position, travel in a
record for coordinators, whose type ends in «ForCoordinators», to the
coordinators' folder. An act writes that record only when it creates the object
or changes one of those columns.

Four files serve the outside ports. `epicollect.py` reads the organisation's
Epicollect5 project through its read-only interface, within its published
limits, and `epicollect_replies.py` maps each reply into the module's values.
`client_apps.py` keeps the project's client app in the secure store and in the
coordinators' folder. `adapters.py` lists the adapter of each port.
