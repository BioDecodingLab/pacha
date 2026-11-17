"""The contract tests of release_prioritised_set, an operation of Annotation.

The operation creates a prioritised set of the sequences she chose, in rank order, with the model
that ranked them. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="release_prioritised_set",
    query=False,
    definitions=(
        Definition(
            "a_person",
            ocl="PeopleView[expert]",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-20 main.3).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            (
                "Every sequence named exists, read through the Media view, and the list holds at "
                "least one (UC-20 main.3, UC-20 E8)."
            ),
            ocl="sequences->notEmpty() and sequences->forAll(s | MediaView[s]->notEmpty())",
            param="sequences",
        ),
        Clause.precondition(
            "P3",
            "A model with this identifier exists, read through the Models view (UC-20 main.3).",
            ocl="ModelsView[ranked_by]->notEmpty()",
            param="ranked_by",
        ),
        Clause.precondition(
            "P4",
            (
                "Every sequence she kept that an open annotation batch or another uncut set holds "
                "was shown to her by list_held_sequences, and she kept it knowingly (UC-20 E4)."
            ),
            ocl="sequences->forAll(s | s.shownAsHeldTo(expert))",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new prioritised set exists.",
            ocl="new_set.new_instance_of(PrioritisedSet)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            (
                "The set holds each sequence, in the order released, so the last one released has "
                "the last rank."
            ),
            ocl="new_set^add_sequences(s)",
            guard="for each s of sequences, in list order",
        ),
        Clause.postcondition(
            "Q3",
            (
                "The set keeps the model that ranked it; a newer current model does not change it "
                "(D-868)."
            ),
            ocl="new_set^add_rankedBy(ranked_by)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "She released it.",
            ocl="new_set^add_releasedBy(expert)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The set records the moment of its release.",
            ocl="new_set^set_releasedAt(TrustedClock.now())",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
