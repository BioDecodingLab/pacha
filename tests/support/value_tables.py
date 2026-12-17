"""Tables of values for Annotation's tests: the headings that PACHA reads and invented rows.

An expert or a coordinator gives a list or a table to a field (UC-43 V2). The screen reads the file
into a ``ValueTable`` before the command, so a test builds the table directly. The names, the
families and the categories are invented (D-1082, C32 of D-1070).
"""

from collections.abc import Iterable, Sequence

from pacha.shared_kernel.dtos import ValueRow, ValueTable

LIST_HEADINGS = ("Nombre", "Name", "Definición", "Término Camtrap DP")
SPECIES_HEADINGS = (
    "Nombre común",
    "Nombre científico",
    "Clase",
    "Orden",
    "Familia",
    "Categoría UICN",
    "Categoría nacional",
    "Gremio trófico",
)


def table(headings: Sequence[str], rows: Iterable[Sequence[str]]) -> ValueTable:
    """Make a table from its headings and the cells of each row.

    Args:
        headings: The heading of each column, as the file writes it.
        rows: The cells of each row, in the order of the headings.

    Returns:
        The table.
    """
    return ValueTable(
        column_names=tuple(headings), rows=tuple(ValueRow(cells=tuple(row)) for row in rows)
    )


def list_table(*rows: Sequence[str]) -> ValueTable:
    """Make a table of a list field: a Spanish name, an English name, a definition and a term.

    Args:
        *rows: The cells of each row in the order of ``LIST_HEADINGS``.

    Returns:
        The table.
    """
    return table(LIST_HEADINGS, rows)


def species_row(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A row has these cells, and a test sets a few.
    common: str,
    scientific: str,
    *,
    taxon_class: str = "",
    order: str = "",
    family: str = "",
    iucn: str = "",
    national: str = "",
    guild: str = "",
) -> tuple[str, ...]:
    """Make the cells of one species, in the order of ``SPECIES_HEADINGS``.

    Args:
        common: The common name.
        scientific: The scientific name.
        taxon_class: Its class, or empty.
        order: Its order, or empty.
        family: Its family, or empty.
        iucn: Its category on the IUCN list, or empty.
        national: Its category on the national list, or empty.
        guild: Its feeding guild, or empty.

    Returns:
        The cells.
    """
    return (common, scientific, taxon_class, order, family, iucn, national, guild)


def species_table(*rows: Sequence[str]) -> ValueTable:
    """Make a table of the species field.

    Args:
        *rows: The cells of each row in the order of ``SPECIES_HEADINGS``.

    Returns:
        The table.
    """
    return table(SPECIES_HEADINGS, rows)


def numbered_species(count: int, *, first: int = 1) -> list[tuple[str, ...]]:
    """Make rows of invented species, each with a name of its own.

    Args:
        count: How many rows.
        first: The number of the first row.

    Returns:
        The rows, whose common names are «Especie 1», «Especie 2» and so on.
    """
    return [
        species_row(f"Especie {number}", f"Genus{number} species{number}")
        for number in range(first, first + count)
    ]
