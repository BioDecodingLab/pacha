"""Desktop shell (BC7), core side: the lists that the Electron window shows.

The Desktop shell keeps the background work, the queue of heavy tasks, the notices and the
measurement log in its own SQLite file; the window shows them through the local API
(ADR-0023, D-1059). The module's business logic is a set of transaction scripts in three
layers (ADR-0014).
"""
