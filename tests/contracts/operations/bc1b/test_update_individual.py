"""The contract tests of update_individual, an operation of Annotation.

An expert saves her changes to an individual: reference photos, the best photo, characteristics or
description. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="update_individual",
    query=False,
    definitions=(
        Definition(
            "an_individual",
            ocl="individuals[change.individual]",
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
                "The individual exists and is in the catalogue; every photo she replaces or marks "
                "best belongs to it; every characteristic comes from the list of its species "
                "(UC-49 main-update.1, I-73)."
            ),
            ocl=(
                "individuals[change.individual]->notEmpty() and "
                "individuals[change.individual].state <> #Merged and "
                "individuals[change.individual].state <> #Deleted and change.replaced->forAll(m | "
                "individuals[change.individual].referencePhotos->exists(p | p.medium.id = m)) and "
                "(change.best->isEmpty() or "
                "individuals[change.individual].referencePhotos->exists(p | p.medium.id = "
                "change.best)) and (change.characteristics->isEmpty() or "
                "change.characteristics->forAll(c | characteristics[c].species = "
                "individuals[change.individual].species))"
            ),
            param="change",
        ),
        Clause.exception(
            "X1",
            errors.IndividualChangedMeanwhile,
            "Someone else changed the individual after the version she read (UC-49 E3, D-370).",
            ocl=(
                "an_individual.currentVersion() <> change.based_on_version IMPLIES raise "
                "IndividualChangedMeanwhile"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "One new reference photo exists for each photo she gives.",
            ocl="change.photos->forAll(u | new_photo.new_instance_of(ReferencePhoto))",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The photo records the flank it shows.",
            ocl="change.photos->forAll(u | new_photo^set_flank(u.flank))",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The photo records when it entered the catalogue.",
            ocl="change.photos->forAll(u | new_photo^set_addedAt(TrustedClock.now()))",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The individual holds the photo.",
            ocl="change.photos->forAll(u | an_individual^add_referencePhotos(new_photo))",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The photo points to the brought photo that Media keeps without its metadata.",
            ocl="change.photos->forAll(u | new_photo^add_medium(keptPhoto(u)))",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            (
                "Each photo she replaces leaves the catalogue; its earlier versions stay in the "
                "history."
            ),
            ocl="change.replaced->forAll(m | photoOf(an_individual, m)^destroy())",
            guard="she replaced photos",
        ),
        Clause.postcondition(
            "Q7",
            "The photo she marked is the best one; no other photo of the individual is.",
            ocl=(
                "change.best->notEmpty() implies an_individual.referencePhotos->forAll(p | "
                "p^set_best(p.medium.id = change.best))"
            ),
            guard="she marked a best photo",
        ),
        Clause.postcondition(
            "Q8",
            "The individual carries the characteristics she chose now.",
            ocl=(
                "change.characteristics->notEmpty() implies "
                "an_individual^replace_characteristics(change.characteristics->collect(c | "
                "characteristics[c]))"
            ),
            guard="she changed the characteristics",
        ),
        Clause.postcondition(
            "Q9",
            "The individual takes the corrected description; the earlier one stays in the history.",
            ocl=(
                "change.description->notEmpty() implies "
                "an_individual^set_description(change.description)"
            ),
            guard="she corrected the description",
        ),
    ),
)

TestContract = CONTRACT.tests()
