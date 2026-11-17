"""The contract tests of add_field_values, an operation of Annotation.

An expert or a coordinator adds values to a list field or to the species field, from a list or a
table. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="add_field_values",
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
            "the_organisation",
            ocl="PeopleView[member].organisation",
            reads="BC2 view",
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
                "The field takes a list of values: it is a list field or the species field (UC-43 "
                "V2.1, I-15, I-50)."
            ),
            ocl="a_field.kind = #ListOfValues or a_field.kind = #Species",
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                'The field is not one of PACHA\'s two fixed fields, "Cuántos" and "Tipo de '
                'observación" (UC-43 main-update.1, UC-43 main-delete.1, D-802, I-15).'
            ),
            ocl="not a_field.fixed",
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
        Clause.exception(
            "X1",
            errors.ValueTableLacksColumn,
            (
                "The table has no column for the value's name, or, for the species field, none for "
                "the scientific name (UC-43 E7)."
            ),
            ocl=(
                "not table.column_names->includes(nameColumn) or (a_field.kind = #Species and not "
                "table.column_names->includes(scientificNameColumn)) IMPLIES raise "
                "ValueTableLacksColumn"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "One new value exists for each row.",
            ocl="rows->forAll(d | added_value.new_instance_of(FieldValue))",
            guard=(
                "the field is not the species field, and the name is free: no other value or field "
                "holds it, and no other value holds the scientific name (UC-43 E1.2)"
            ),
        ),
        Clause.postcondition(
            "Q2",
            "One new species exists for each row.",
            ocl="rows->forAll(d | added_value.new_instance_of(Species))",
            guard=(
                "the field is the species field, and the name is free: no other value or field "
                "holds it, and no other value holds the scientific name (UC-43 E1.2)"
            ),
        ),
        Clause.postcondition(
            "Q3",
            "The value takes the name of the row, with its translations.",
            ocl="rows->forAll(d | added_value^set_name(d.name))",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The value takes its one-line definition.",
            ocl=(
                "rows->forAll(d | d.definitions->notEmpty() implies "
                "added_value^set_definition(d.definitions))"
            ),
            guard="the row gives a definition",
        ),
        Clause.postcondition(
            "Q5",
            "The value records when it was added, so only later answers vote on it.",
            ocl="rows->forAll(d | added_value^set_addedAt(TrustedClock.now()))",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The value belongs to the field.",
            ocl="rows->forAll(d | added_value^add_field(a_field))",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The value names the Camtrap DP term it exports as.",
            ocl=(
                "rows->forAll(d | d.camtrap_term->notEmpty() implies "
                "added_value^set_camtrapTerm(d.camtrap_term))"
            ),
            guard="the row gives a term",
        ),
        Clause.postcondition(
            "Q8",
            "The species takes its scientific name.",
            ocl="rows->forAll(d | added_value^set_scientificName(d.scientific_name))",
            guard="the field is the species field",
        ),
        Clause.postcondition(
            "Q9",
            "The species takes the rank of its name.",
            ocl="rows->forAll(d | added_value^set_rank(rankOf(d)))",
            guard="the field is the species field",
        ),
        Clause.postcondition(
            "Q10",
            "The species takes the feeding guild of its row.",
            ocl=(
                "rows->forAll(d | d.feeding_guild->notEmpty() implies "
                "added_value^set_feedingGuild(d.feeding_guild))"
            ),
            guard="the field is the species field and the row gives a guild",
        ),
        Clause.postcondition(
            "Q11",
            "A class, an order or a family that no group holds yet becomes a taxonomic group.",
            ocl=(
                "rows->forAll(d | d.taxon_family->notEmpty() and taxonomicGroups->select(g | "
                "g.rank = #Family and g.name = d.taxon_family)->isEmpty() implies "
                "new_group.new_instance_of(TaxonomicGroup))"
            ),
            guard="the field is the species field and the row names a group that does not exist",
        ),
        Clause.postcondition(
            "Q12",
            "The group takes the name the table writes.",
            ocl="new_group^set_name(d.taxon_family)",
            guard="a new group",
        ),
        Clause.postcondition(
            "Q13",
            "The group takes its rank.",
            ocl="new_group^set_rank(#Family)",
            guard="a new group",
        ),
        Clause.postcondition(
            "Q14",
            "The group belongs to the organisation.",
            ocl="new_group^add_organisation(the_organisation)",
            guard="a new group",
        ),
        Clause.postcondition(
            "Q15",
            "The species joins the group of its row.",
            ocl=(
                "rows->forAll(d | d.taxon_family->notEmpty() implies "
                "added_value^add_taxonomicGroup(groupOf(d)))"
            ),
            guard="the field is the species field and the row names a family",
        ),
        Clause.postcondition(
            "Q16",
            "A proposal exists for each threat category the row gives.",
            ocl=(
                "rows->forAll(d | d.iucn_category->notEmpty() or d.national_category->notEmpty() "
                "implies new_proposal.new_instance_of(ThreatCategoryProposal))"
            ),
            guard="the row gives a category",
        ),
        Clause.postcondition(
            "Q17",
            "The proposal names the IUCN list or the national list.",
            ocl="new_proposal^set_threatList(listOf(d))",
            guard="the row gives a category",
        ),
        Clause.postcondition(
            "Q18",
            "The proposal gives the category.",
            ocl="new_proposal^set_category(categoryOf(d))",
            guard="the row gives a category",
        ),
        Clause.postcondition(
            "Q19",
            "The proposal concerns the new species.",
            ocl="new_proposal^add_species(added_value)",
            guard="the row gives a category",
        ),
        Clause.postcondition(
            "Q20",
            "The proposal names the person who gave the table.",
            ocl="new_proposal^add_proposedBy(member)",
            guard="the row gives a category",
        ),
    ),
)

TestContract = CONTRACT.tests()
