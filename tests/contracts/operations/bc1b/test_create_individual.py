"""The contract tests of create_individual, an operation of Annotation.

An expert saves a new individual of the catalogue: its species, code, characteristics, description
and reference photos. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="create_individual",
    query=False,
    definitions=(
        Definition(
            "a_species",
            ocl="species[draft.species]",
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
            (
                "The species of the draft is on the list of species identified individually, and "
                "its characteristics come from the list kept for that species (UC-49 "
                "main-create.1, D-284, I-73)."
            ),
            ocl=(
                "species[draft.species]->notEmpty() and "
                "species[draft.species].identifiedIndividually and draft.characteristics->forAll(c "
                "| characteristics[c].species = draft.species)"
            ),
            param="draft",
        ),
        Clause.exception(
            "X1",
            errors.IndividualCodeTaken,
            (
                "The code is taken by an individual of the catalogue, or by one merged or deleted "
                "(UC-49 E1, I-16)."
            ),
            ocl="individuals->exists(i | i.code = draft.code) IMPLIES raise IndividualCodeTaken",
        ),
        Clause.postcondition(
            "Q1",
            "A new individual exists.",
            ocl="new_individual.new_instance_of(Individual)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The individual belongs to its species.",
            ocl="new_individual^add_species(species[draft.species])",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The individual takes its code, which is never given again.",
            ocl="new_individual^set_code(draft.code)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The individual takes the description she wrote.",
            ocl=(
                "draft.description->notEmpty() implies "
                "new_individual^set_description(draft.description)"
            ),
            guard="she wrote a description",
        ),
        Clause.postcondition(
            "Q6",
            "The individual carries the characteristics she chose.",
            ocl=(
                "draft.characteristics->forAll(c | "
                "new_individual^add_characteristics(characteristics[c]))"
            ),
            guard="she chose characteristics",
        ),
        Clause.postcondition(
            "Q7",
            "One new reference photo exists for each photo she gives.",
            ocl="draft.photos->forAll(u | new_photo.new_instance_of(ReferencePhoto))",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The photo records the flank it shows.",
            ocl="draft.photos->forAll(u | new_photo^set_flank(u.flank))",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The photo records when it entered the catalogue.",
            ocl="draft.photos->forAll(u | new_photo^set_addedAt(TrustedClock.now()))",
            guard=None,
        ),
        Clause.postcondition(
            "Q10",
            "The individual holds the photo.",
            ocl="draft.photos->forAll(u | new_individual^add_referencePhotos(new_photo))",
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "The photo points to the brought photo that Media keeps without its metadata.",
            ocl="draft.photos->forAll(u | new_photo^add_medium(keptPhoto(u)))",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
