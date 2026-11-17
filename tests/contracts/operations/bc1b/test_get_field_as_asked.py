"""The contract tests of get_field_as_asked, an operation of Annotation.

The operation shows the field as annotators will be asked it once her changes are saved, without
saving anything. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_field_as_asked",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="observationFields[field]",
            reads="own store",
        ),
        Definition(
            "seen_record",
            ocl=(
                "the record of a_field that member read last (D-580, the record a change "
                "supersedes)"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or coordinator role "
                "(UC-43 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #Coordinator)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "An observation field with this identifier exists (UC-43 main-update.1, UC-43 "
                "main-delete.1)."
            ),
            ocl="observationFields[field]->notEmpty()",
            param="field",
        ),
        Clause.precondition(
            "P3",
            (
                "Every field that the changes make the field depend on exists, and every value "
                "they retire or rename belongs to the field (UC-43 main-update.1, D-805)."
            ),
            ocl=(
                "changes.depends_on->forAll(x | observationFields[x]->notEmpty()) and "
                "changes.retired_values->forAll(v | a_field.values->exists(x | x.id = v))"
            ),
            param="changes",
        ),
        Clause.precondition(
            "P4",
            (
                "The field is not hidden from her: it is unrestricted, or its mark admits her "
                "(UC-43 main-update.1, UC-43 main-retrieve.2, D-360, D-955)."
            ),
            ocl="a_field.readers = #EveryMember or PeopleView[member].mayRead(a_field)",
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "When a model in use still proposes what she retires or deletes, she saw the count "
                "of those proposals and confirmed (UC-43 E2)."
            ),
            ocl="count_proposals_naming(member, field, value) = 0 or warningConfirmed(member)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.NameAlreadyHeld,
            (
                "Another field, or another value of the field, holds a new name; retired ones "
                "count (UC-43 E1, I-72)."
            ),
            ocl=(
                "changes.nameChanges()->exists(n | holdsAnotherName(a_field, n)) IMPLIES raise "
                "NameAlreadyHeld"
            ),
        ),
        Clause.exception(
            "X2",
            errors.DependencyCircle,
            "The new dependencies make the field depend on itself (UC-43 E9, D-805).",
            ocl=(
                "changes.depends_on->exists(x | "
                "observationFields[x].dependsOnClosure()->includes(a_field)) IMPLIES raise "
                "DependencyCircle"
            ),
        ),
        Clause.exception(
            "X3",
            errors.FieldHasCurrentDependents,
            "The changes retire the field while other current fields depend on it (UC-43 E11).",
            ocl=(
                "changes.field_retired and a_field.dependents->exists(f | not f.retired) IMPLIES "
                "raise FieldHasCurrentDependents"
            ),
        ),
        Clause.exception(
            "X4",
            errors.FieldChangedMeanwhile,
            "Someone else changed the field after the version she read (UC-43 E4).",
            ocl="a_field.currentRecord() <> seen_record IMPLIES raise FieldChangedMeanwhile",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: name, values.",
            ocl=(
                "let after = a_field.withChanges(changes) in Tuple{name = after.name, values = "
                "after.values->select(v | not v.retired)->collect(v | Tuple{name = v.name, "
                "definition = v.definition})}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
