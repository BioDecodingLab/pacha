"""The contract tests of split_value, an operation of Annotation.

An expert or a coordinator splits one value into several, as when taxonomy splits a species, and
retires the old value. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="split_value",
    query=False,
    definitions=(
        Definition(
            "a_field",
            ocl="observationFields[field]",
            reads="own store",
        ),
        Definition(
            "old_value",
            ocl="a_field.values->any(v | v.id = replaced_value)",
            reads="own store",
        ),
        Definition(
            "rule_in_force",
            ocl="consensusRules->any(r | r.replacedBy->isEmpty())",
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
            "A value with this identifier belongs to the field (UC-43 V3.1).",
            ocl="a_field.values->exists(v | v.id = replaced_value)",
            param="replaced_value",
        ),
        Clause.precondition(
            "P4",
            (
                "The field takes a list of values, is not fixed and is not hidden from her (UC-43 "
                "V3.1, D-802)."
            ),
            ocl=(
                "(a_field.kind = #ListOfValues or a_field.kind = #Species) and not a_field.fixed "
                "and (a_field.readers = #EveryMember or PeopleView[member].mayRead(a_field))"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.NameAlreadyHeld,
            (
                "Another field, or another value of the field, holds the name of a new value; "
                "retired ones count (UC-43 E1, I-72)."
            ),
            ocl=(
                "new_values->exists(d | holdsAnotherName(a_field, d.name)) IMPLIES raise "
                "NameAlreadyHeld"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "One new value exists for each row.",
            ocl="new_values->forAll(d | added_value.new_instance_of(FieldValue))",
            guard="the field is not the species field, and the name is free",
        ),
        Clause.postcondition(
            "Q2",
            "One new species exists for each row.",
            ocl="new_values->forAll(d | added_value.new_instance_of(Species))",
            guard="the field is the species field, and the name is free",
        ),
        Clause.postcondition(
            "Q3",
            "The value takes the name of the row, with its translations.",
            ocl="new_values->forAll(d | added_value^set_name(d.name))",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The value takes its one-line definition.",
            ocl=(
                "new_values->forAll(d | d.definitions->notEmpty() implies "
                "added_value^set_definition(d.definitions))"
            ),
            guard="the row gives a definition",
        ),
        Clause.postcondition(
            "Q5",
            "The value records when it was added, so only later answers vote on it.",
            ocl="new_values->forAll(d | added_value^set_addedAt(TrustedClock.now()))",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The value belongs to the field.",
            ocl="new_values->forAll(d | added_value^add_field(a_field))",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The value names the Camtrap DP term it exports as.",
            ocl=(
                "new_values->forAll(d | d.camtrap_term->notEmpty() implies "
                "added_value^set_camtrapTerm(d.camtrap_term))"
            ),
            guard="the row gives a term",
        ),
        Clause.postcondition(
            "Q8",
            "The species takes its scientific name.",
            ocl="new_values->forAll(d | added_value^set_scientificName(d.scientific_name))",
            guard="the field is the species field",
        ),
        Clause.postcondition(
            "Q9",
            "The species takes the rank of its name.",
            ocl="new_values->forAll(d | added_value^set_rank(rankOf(d)))",
            guard="the field is the species field",
        ),
        Clause.postcondition(
            "Q10",
            "The species takes the feeding guild of its row.",
            ocl=(
                "new_values->forAll(d | d.feeding_guild->notEmpty() implies "
                "added_value^set_feedingGuild(d.feeding_guild))"
            ),
            guard="the field is the species field and the row gives a guild",
        ),
        Clause.postcondition(
            "Q11",
            "The old value is retired; the answers under it stay as they were given.",
            ocl="old_value^set_retired(true)",
            guard=None,
        ),
        Clause.postcondition(
            "Q12",
            "The old value names the values that replace it.",
            ocl="new_values->forAll(d | old_value^add_replacingValues(added_value))",
            guard=None,
        ),
        Clause.postcondition(
            "Q13",
            (
                "Each new species takes the threat categories and the sensitive mark of the value "
                "it replaces, until a coordinator changes them in UC-37."
            ),
            ocl=(
                "new_values->forAll(d | rule_in_force^add_species(added_value) and "
                "rule_in_force.speciesConsensusSetting[added_value]^set_iucnCategory(rule_in_force."
                "speciesConsensusSetting[old_value].iucnCategory) "
                "and "
                "rule_in_force.speciesConsensusSetting[added_value]^set_nationalCategory(rule_in_fo"
                "rce.speciesConsensusSetting[old_value].nationalCategory) "
                "and "
                "rule_in_force.speciesConsensusSetting[added_value]^set_sensitive(rule_in_force.spe"
                "ciesConsensusSetting[old_value].sensitive))"
            ),
            guard="the field is the species field",
        ),
    ),
)

TestContract = CONTRACT.tests()
