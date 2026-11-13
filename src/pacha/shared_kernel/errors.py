"""The base of every exception that a design contract names.

A contract's exceptions are the conditions that only the operation itself can find, such as a
signature that fails its check (Object-Oriented Analysis and Design for Information Systems,
§12.3). The local API gives each one its status code and its name, so the window shows the
exception's own Spanish text.
"""


class ContractError(Exception):
    """An exception that a design contract names; each module subclasses it once per name."""
