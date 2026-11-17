"""The contract tests of create_observation_field, an operation of Annotation.

An expert or a coordinator defines a new observation field, with its first values and the fields it
depends on. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="create_observation_field",
    query=False,
    definitions=(
        Definition(
            "the_organisation",
            ocl="PeopleView[member].organisation",
            reads="BC2 view",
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
                "Every field that the draft says the new field depends on exists (UC-43 "
                "main-create.1, D-805)."
            ),
            ocl="field.depends_on->forAll(x | observationFields[x]->notEmpty())",
            param="field",
        ),
        Clause.precondition(
            "P3",
            (
                "A number field comes with its unit, its range and its tolerance, one answer per "
                "animal and no list of values; any other kind has no unit (UC-43 main-create.1, "
                "I-15, D-803, D-804)."
            ),
            ocl=(
                "field.kind = #Number implies (field.unit->notEmpty() and field.range->notEmpty() "
                "and field.tolerance->notEmpty() and field.values->isEmpty() and "
                "field.answer_granularity = #OneAnswerPerAnimal)"
            ),
            param=None,
        ),
        Clause.precondition(
            "P4",
            "The draft is not a second species field (UC-43 post, I-50).",
            ocl="field.kind <> #Species",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.NameAlreadyHeld,
            (
                "Another field holds the name in one of its languages, whatever its capitals; "
                "retired fields count (UC-43 E1, I-72)."
            ),
            ocl=(
                "observationFields->exists(f | f.holdsName(field.name, field.name_translations)) "
                "IMPLIES raise NameAlreadyHeld"
            ),
        ),
        Clause.exception(
            "X2",
            errors.IndividualFieldAlreadyExists,
            "The draft is an individual field, and the organisation already has one (I-50).",
            ocl=(
                "field.kind = #Individual and observationFields->exists(f | f.kind = #Individual) "
                "IMPLIES raise IndividualFieldAlreadyExists"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new observation field exists.",
            ocl="new_field.new_instance_of(ObservationField)",
            guard="the kind is not number",
        ),
        Clause.postcondition(
            "Q2",
            "A new number field exists.",
            ocl="new_field.new_instance_of(NumberField)",
            guard="the kind is number",
        ),
        Clause.postcondition(
            "Q3",
            "The field takes the name she wrote, with its translations.",
            ocl="new_field^set_name(field.name)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The field takes its description.",
            ocl=(
                "field.description->notEmpty() implies new_field^set_description(field.description)"
            ),
            guard="she wrote a description",
        ),
        Clause.postcondition(
            "Q5",
            "The field records its kind, which never changes.",
            ocl="new_field^set_kind(field.kind)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The field records whether it takes one answer per animal or time ranges.",
            ocl="new_field^set_answerGranularity(field.answer_granularity)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The field takes several values in one answer.",
            ocl="field.values_per_answer = true implies new_field^set_severalValues(true)",
            guard="she chose several values per answer",
        ),
        Clause.postcondition(
            "Q8",
            "PACHA sets the level of measurement from the kind.",
            ocl="new_field^set_levelOfMeasurement(levelFor(field.kind))",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The number field records its unit.",
            ocl="new_field^set_unit(field.unit)",
            guard="the kind is number",
        ),
        Clause.postcondition(
            "Q10",
            "The field belongs to the organisation.",
            ocl="new_field^add_organisation(the_organisation)",
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "The field depends on each field she named.",
            ocl="field.depends_on->forAll(x | new_field^add_dependsOn(observationFields[x]))",
            guard="she named fields",
        ),
        Clause.postcondition(
            "Q12",
            (
                "The rule in force gets the first setting of the number field: its range and its "
                "tolerance."
            ),
            ocl=(
                "rule_in_force^add_numberFields(new_field) and "
                "rule_in_force.numberFieldSetting[new_field]^set_range(field.range) and "
                "rule_in_force.numberFieldSetting[new_field]^set_tolerance(field.tolerance)"
            ),
            guard="the kind is number",
        ),
        Clause.postcondition(
            "Q13",
            "One new value exists for each row.",
            ocl="field.values->forAll(d | added_value.new_instance_of(FieldValue))",
            guard="the field is not the species field, and the field has values",
        ),
        Clause.postcondition(
            "Q14",
            "The value takes the name of the row, with its translations.",
            ocl="field.values->forAll(d | added_value^set_name(d.name))",
            guard=None,
        ),
        Clause.postcondition(
            "Q15",
            "The value takes its one-line definition.",
            ocl=(
                "field.values->forAll(d | d.definitions->notEmpty() implies "
                "added_value^set_definition(d.definitions))"
            ),
            guard="the row gives a definition",
        ),
        Clause.postcondition(
            "Q16",
            "The value records when it was added, so only later answers vote on it.",
            ocl="field.values->forAll(d | added_value^set_addedAt(TrustedClock.now()))",
            guard=None,
        ),
        Clause.postcondition(
            "Q17",
            "The value belongs to the field.",
            ocl="field.values->forAll(d | added_value^add_field(new_field))",
            guard=None,
        ),
        Clause.postcondition(
            "Q18",
            "The value names the Camtrap DP term it exports as.",
            ocl=(
                "field.values->forAll(d | d.camtrap_term->notEmpty() implies "
                "added_value^set_camtrapTerm(d.camtrap_term))"
            ),
            guard="the row gives a term",
        ),
    ),
)

TestContract = CONTRACT.tests()
