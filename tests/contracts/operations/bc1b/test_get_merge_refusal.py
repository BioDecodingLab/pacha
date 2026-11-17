"""The contract tests of get_merge_refusal, an operation of Annotation.

The operation says why a merge of two individuals is refused: different species, or both on two
tracks of one sequence; it answers none when the merge may go on. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_merge_refusal",
    query=True,
    definitions=(
        Definition(
            "kept",
            ocl="individuals[merge.kept]",
            reads="own store",
        ),
        Definition(
            "absorbed",
            ocl="individuals[merge.absorbed]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-49 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "Both individuals exist (UC-49 V1.1, UC-49 E4).",
            ocl="individuals[merge.kept]->notEmpty() and individuals[merge.absorbed]->notEmpty()",
            param="merge",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: reason, sequence.",
            ocl=(
                "if kept.species <> absorbed.species then Tuple{reason = #DifferentSpecies, "
                "sequence = None} else if togetherInOneSequence(kept, absorbed)->notEmpty() then "
                "Tuple{reason = #TogetherInOneSequence, sequence = togetherInOneSequence(kept, "
                "absorbed)->any(true).id} else None endif endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
