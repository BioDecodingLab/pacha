"""Write the role matrix of the code from the design: python -m tools.role_matrix DESIGN.

DESIGN is the design folder that holds p4/design/contracts_*.json. The command runs from the
repository's root, takes each operation's actor from tools/skeletons/operations.json and writes
src/pacha/synchronisation/role_matrix.py. The command then prints how many rows the matrix holds
and names each precondition on roles that stays in its operation.
"""

import sys
from collections.abc import Sequence
from pathlib import Path

from tools.role_matrix import (
    MATRIX_FILE,
    kept_by_operations,
    matrix_of,
    read_actors,
    read_contracts,
    render,
)
from tools.skeletons.output import formatted


def main(arguments: Sequence[str]) -> int:
    """Read the contracts and write the matrix.

    Args:
        arguments: The design folder, as the only argument.

    Returns:
        0 once the matrix is written, 2 when the arguments are wrong.
    """
    if len(arguments) != 1:
        sys.stderr.write(f"{__doc__.splitlines()[0]}\n")
        return 2
    root = Path.cwd()
    contracts = read_contracts(Path(arguments[0]).expanduser())
    actors = read_actors(root)
    matrix = matrix_of(contracts, actors)
    text = formatted(str(MATRIX_FILE), render(matrix))
    (root / MATRIX_FILE).write_text(text, encoding="utf-8")
    kept = kept_by_operations(contracts, actors)
    sys.stdout.write(f"{MATRIX_FILE}: {len(matrix)} operations ask for a role\n")
    sys.stdout.write(f"Preconditions on roles that stay in their operations: {len(kept)}\n")
    sys.stdout.writelines(f"  {precondition}\n" for precondition in kept)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
