"""The contract tests of update_observation_field, an operation of Annotation.

An expert or a coordinator saves her changes to a field: new values, new wording, other
dependencies, retired values or a retired field. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="update_observation_field",
    query=False,
    definitions=(
        Definition(
            "a_field",
            ocl="observationFields[field]",
            reads="own store",
        ),
        Definition(
            "rule_in_force",
            ocl="consensusRules->any(r | r.replacedBy->isEmpty())",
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
                "changes.retired_values->forAll(v | a_field.values->exists(x | x.id = v)) and "
                "changes.text_changes->forAll(t | t.value->isEmpty() or a_field.values->exists(x | "
                "x.id = t.value))"
            ),
            param="changes",
        ),
        Clause.precondition(
            "P4",
            "The changes do not rename or retire a fixed field (UC-43 main-update.1, D-802, I-15).",
            ocl=(
                "a_field.fixed implies (changes.text_changes->forAll(t | t.value->notEmpty()) and "
                "not changes.field_retired)"
            ),
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "The field is not hidden from her: it is unrestricted, or its mark admits her "
                "(UC-43 main-update.1, UC-43 main-retrieve.2, D-360, D-955)."
            ),
            ocl="a_field.readers = #EveryMember or PeopleView[member].mayRead(a_field)",
            param=None,
        ),
        Clause.precondition(
            "P6",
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
                "Another field, or another value of the field, holds a new name in one of its "
                "languages, whatever its capitals; retired ones count (UC-43 E1, I-72)."
            ),
            ocl=(
                "changes.nameChanges()->exists(n | holdsAnotherName(a_field, n)) IMPLIES raise "
                "NameAlreadyHeld"
            ),
        ),
        Clause.exception(
            "X2",
            errors.DependencyCircle,
            (
                "The new dependencies make the field depend on itself through the fields it "
                "depends on (UC-43 E9, I-14, D-805)."
            ),
            ocl=(
                "changes.depends_on->notEmpty() and changes.depends_on->exists(x | "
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
            "Someone else changed the field after the version she read (UC-43 E4, D-698).",
            ocl="a_field.currentRecord() <> seen_record IMPLIES raise FieldChangedMeanwhile",
        ),
        Clause.postcondition(
            "Q1",
            "One new value exists for each value she added.",
            ocl="changes.added_values->forAll(d | added_value.new_instance_of(FieldValue))",
            guard="the field is a list field and the name is free",
        ),
        Clause.postcondition(
            "Q2",
            "One new species exists for each value she added to the species field.",
            ocl="changes.added_values->forAll(d | added_value.new_instance_of(Species))",
            guard="the field is the species field and the name is free",
        ),
        Clause.postcondition(
            "Q3",
            "The value takes its name.",
            ocl="changes.added_values->forAll(d | added_value^set_name(d.name))",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The value records when it was added, so only later answers vote on it.",
            ocl="changes.added_values->forAll(d | added_value^set_addedAt(TrustedClock.now()))",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The value belongs to the field.",
            ocl="changes.added_values->forAll(d | added_value^add_field(a_field))",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The species takes its scientific name.",
            ocl=(
                "changes.added_values->forAll(d | "
                "added_value^set_scientificName(d.scientific_name))"
            ),
            guard="the field is the species field",
        ),
        Clause.postcondition(
            "Q7",
            "The species takes the rank of its name.",
            ocl="changes.added_values->forAll(d | added_value^set_rank(rankOf(d)))",
            guard="the field is the species field",
        ),
        Clause.postcondition(
            "Q8",
            "The name she wrote in a language replaces the earlier one, which the history keeps.",
            ocl=(
                "changes.text_changes->select(t | t.value->isEmpty() and t.purpose = "
                "'name')->forAll(t | a_field^set_name(t.text))"
            ),
            guard="she changed the name of the field",
        ),
        Clause.postcondition(
            "Q9",
            "The description she wrote in a language replaces the earlier one.",
            ocl=(
                "changes.text_changes->select(t | t.value->isEmpty() and t.purpose = "
                "'description')->forAll(t | a_field^set_description(t.text))"
            ),
            guard="she changed the description of the field",
        ),
        Clause.postcondition(
            "Q10",
            (
                "The name she wrote for a value replaces the earlier one; answers follow the "
                "current name."
            ),
            ocl=(
                "changes.text_changes->select(t | t.value->notEmpty() and t.purpose = "
                "'name')->forAll(t | a_field.values->any(x | x.id = t.value)^set_name(t.text))"
            ),
            guard="she renamed a value",
        ),
        Clause.postcondition(
            "Q11",
            "The one-line definition she wrote for a value replaces the earlier one.",
            ocl=(
                "changes.text_changes->select(t | t.value->notEmpty() and t.purpose = "
                "'definition')->forAll(t | a_field.values->any(x | x.id = "
                "t.value)^set_definition(t.text))"
            ),
            guard="she changed the definition of a value",
        ),
        Clause.postcondition(
            "Q12",
            "Each value she retired is no longer offered.",
            ocl=(
                "changes.retired_values->forAll(v | a_field.values->any(x | x.id = "
                "v)^set_retired(true))"
            ),
            guard="she retired values",
        ),
        Clause.postcondition(
            "Q13",
            "The field is retired and no open batch asks it any more.",
            ocl="changes.field_retired implies a_field^set_retired(true)",
            guard="she retired the field",
        ),
        Clause.postcondition(
            "Q14",
            "The field depends on the fields she chose now.",
            ocl=(
                "changes.depends_on->notEmpty() implies "
                "a_field^replace_dependsOn(changes.depends_on->collect(x | observationFields[x]))"
            ),
            guard="she changed the dependencies",
        ),
    ),
)

TestContract = CONTRACT.tests()
