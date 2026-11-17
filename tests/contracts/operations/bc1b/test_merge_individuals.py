"""The contract tests of merge_individuals, an operation of Annotation.

An expert merges two individuals that prove to be one animal, keeping one code and the
characteristics and description she names. The generator tools/contract_tests wrote this file from
the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="merge_individuals",
    query=False,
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
            "Both individuals exist (UC-49 V1.1).",
            ocl="individuals[merge.kept]->notEmpty() and individuals[merge.absorbed]->notEmpty()",
            param="merge",
        ),
        Clause.precondition(
            "P3",
            (
                "The two are different individuals, and the characteristics she keeps come from "
                "the two (UC-49 V1.1, I-17)."
            ),
            ocl=(
                "merge.kept <> merge.absorbed and merge.characteristics->forAll(c | "
                "kept.characteristics->includes(characteristics[c]) or "
                "absorbed.characteristics->includes(characteristics[c]))"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.IndividualsCannotMerge,
            (
                "The two are of different species, or they appear together on two tracks of one "
                "sequence (UC-49 E4, I-17, D-450)."
            ),
            ocl=(
                "kept.species <> absorbed.species or togetherInOneSequence(kept, absorbed) IMPLIES "
                "raise IndividualsCannotMerge"
            ),
        ),
        Clause.exception(
            "X2",
            errors.IndividualMergedOrDeleted,
            (
                "Another expert merged or deleted one of the two individuals after she chose them "
                "(UC-48 E5, UC-49 E3)."
            ),
            ocl=(
                "kept.state = #Merged or kept.state = #Deleted or absorbed.state = #Merged or "
                "absorbed.state = #Deleted IMPLIES raise IndividualMergedOrDeleted"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new merge exists.",
            ocl="new_merge.new_instance_of(Merge)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The merge records when it was made.",
            ocl="new_merge^set_mergedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The merge names the individual whose code stays.",
            ocl="kept^add_mergesKept(new_merge)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The merge names the individual that joins it.",
            ocl="absorbed^add_mergesAbsorbed(new_merge)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "Every reference photo of the absorbed individual moves to the code kept.",
            ocl="absorbed.referencePhotos->forAll(p | p^replace_individual(kept))",
            guard="the absorbed individual has photos",
        ),
        Clause.postcondition(
            "Q6",
            "The code kept carries the characteristics she named.",
            ocl=(
                "kept^replace_characteristics(merge.characteristics->collect(c | "
                "characteristics[c]))"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The code kept takes the description she named.",
            ocl="kept^set_description(merge.description)",
            guard="she named a description",
        ),
    ),
)

TestContract = CONTRACT.tests()
