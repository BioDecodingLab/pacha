"""The Python core of PACHA, which runs as a local service behind the local API.

The core holds seven modules, one per bounded context, beside the shared kernel and the
local API (ADR-0003, D-1039). Each module writes only its own SQLite file and reads the
others through the shared kernel's read-only views (ADR-0002, ADR-0021, D-1038, D-1057).
import-linter checks these directions on every change (C14 of D-1066).
"""
