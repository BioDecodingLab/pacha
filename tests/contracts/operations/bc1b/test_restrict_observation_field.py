"""The contract tests of restrict_observation_field, an operation of Annotation.

A coordinator marks a field restricted, chooses who may read it and how many agreeing answers make
it Final, and may blank its earlier answers. The generator tools/contract_tests wrote this file from
the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="restrict_observation_field",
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
            "answers",
            ocl=(
                "a_field.fieldsOfSequences->collect(f | f.observations)->select(o | "
                "o.oclIsKindOf(Answer))"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-43 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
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
            "The field is not fixed and is not yet restricted (UC-43 V5.1, D-802, I-15).",
            ocl="not a_field.fixed and a_field.readers = #EveryMember",
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "The readers are the coordinators only, or the coordinators, experts and "
                "specialists (UC-43 V5.1, D-955)."
            ),
            ocl="readers <> #EveryMember",
            param=None,
        ),
        Clause.precondition(
            "P5",
            "The number of agreeing answers lies from 1 to 10 (UC-43 V5.1, I-70).",
            ocl="agreeing_answers >= 1 and agreeing_answers <= 10",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.RestrictionWarningNotConfirmed,
            (
                "The field already has answers and she has not confirmed the warning (UC-43 E8, "
                "D-953)."
            ),
            ocl=(
                "answers->notEmpty() and not warning_confirmed IMPLIES raise "
                "RestrictionWarningNotConfirmed"
            ),
        ),
        Clause.exception(
            "X2",
            errors.DependentFieldsNotRestricted,
            (
                "Other current fields depend on the field and are not restricted with the same "
                "readers (UC-43 E12, QA-0)."
            ),
            ocl=(
                "a_field.dependents->exists(f | not f.retired and f.readers <> readers) IMPLIES "
                "raise DependentFieldsNotRestricted"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The field is restricted to the readers she chose.",
            ocl="a_field^set_readers(readers)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The rule in force asks the restricted field the number of agreeing answers she chose.",
            ocl=(
                "rule_in_force^add_fields(a_field) and "
                "rule_in_force.fieldConsensusSetting[a_field]^set_agreeingAnswers(agreeing_answers)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            (
                "Each answer to the field is blanked: its fingerprint stays and its text leaves "
                "the shared folder."
            ),
            ocl="blank_answers implies answers->forAll(a | a^set_blanked(true))",
            guard="she chose to blank the answers",
        ),
    ),
)

TestContract = CONTRACT.tests()
