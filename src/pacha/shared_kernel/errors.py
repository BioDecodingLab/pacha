"""The base of every exception that a design contract names.

A contract's exceptions are the conditions that only the operation itself can find, such as a
signature that fails its check (Object-Oriented Analysis and Design for Information Systems,
§12.3). The local API gives each one its status code and its name, so the window shows the
exception's own Spanish text. A precondition that the screen assures is no exception of the
contract; a service that finds it broken raises one of two errors, both the caller's fault:
``UnknownIdentifierError`` when an identifier names nothing, and ``InvalidInputError`` when the
input's values break a rule between them.
"""


class ContractError(Exception):
    """An exception that a design contract names; each module subclasses it once per name."""


class RefusedFileError(ContractError):
    """A contract's exception about one file that the person gave, which the answer names.

    The window cannot tell which of the files it sent failed, so the local API sends the file
    beside the exception's name (UC-49 E5, E7). The message leaves the path out, because a log
    keeps messages and a path names the folders of a person's computer.

    Attributes:
        file: The file as the caller gave it.
    """

    def __init__(self, file: str) -> None:
        """Keep the file that refuses the act.

        Args:
            file: The file as the caller gave it.
        """
        super().__init__("a given file refuses the act")
        self.file = file


class UnknownIdentifierError(LookupError):
    """An identifier in the input names nothing that the store holds.

    The screen offers only what exists, so the caller broke a precondition that the screen
    assures, such as P2 of cancel_task, which names a listed task. A KeyError or an IndexError
    stays a fault of the code, so the local API tells the two apart.
    """


class InvalidInputError(ValueError):
    """The input's values break a rule between them that the screen assures.

    The strict model checks each value alone, so a rule that joins two values stays with the
    operation, such as P1 of get_storage_facts: only a storage with accounts takes a kind of
    account. The local API answers it as an input that breaks the strict model (422), and its
    message never holds the refused value.

    Attributes:
        location: The input's field whose value breaks the rule, such as ``account_kind``.
    """

    def __init__(self, location: str, problem: str) -> None:
        """Name the field and the rule that its value breaks.

        Args:
            location: The input's field, as the operation names its parameter.
            problem: The rule, in words and without the refused value.
        """
        super().__init__(problem)
        self.location = location
