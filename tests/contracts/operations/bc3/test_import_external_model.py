"""The contract tests of import_external_model, an operation of Models.

The ML practitioner registers a model from a public source or a file, with its name, version, size,
provenance, licence, category mapping and what it learned from the organisation's photos. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="import_external_model",
    query=False,
    definitions=(
        Definition(
            "d",
            ocl="declaration",
            reads="the request",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the ML practitioner role (UC-28 pre).",
            ocl=(
                "PeopleView[ml_practitioner]->notEmpty() and "
                "PeopleView[ml_practitioner].rolesInForce->exists(r | r = #MLPractitioner)"
            ),
            param="ml_practitioner",
        ),
        Clause.precondition(
            "P2",
            (
                "The job, the detector of a classifier, every mapped value, the declared dataset "
                "version and its stations all exist (UC-28 main.1, UC-28 V2.1, UC-28 V3.1, UC-28 "
                "E5)."
            ),
            ocl=(
                "FieldView[declaration.job]->notEmpty() and (declaration.detector->notEmpty() "
                "implies (models[declaration.detector]->notEmpty() and "
                "models[declaration.detector].oclIsKindOf(Detector))) and "
                "declaration.mapping->forAll(c | FieldValueView[c.mapped_value]->notEmpty()) and "
                "(declaration.declared_training.dataset_version->notEmpty() implies "
                "datasetVersions[declaration.declared_training.dataset_version]->notEmpty()) and "
                "declaration.declared_training.stations->forAll(s | StationView[s]->notEmpty())"
            ),
            param="declaration",
        ),
        Clause.precondition(
            "P3",
            (
                "A classifier names the detector whose boxes it reads, and a detector names none "
                "(UC-28 V2.1)."
            ),
            ocl="(declaration.model_kind = #Classifier) = declaration.detector->notEmpty()",
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "When the licence forbids redistribution or commercial use or is unknown, she "
                "confirmed the warning (UC-28 E3, UC-28 E3.2, UC-28 E11)."
            ),
            ocl=(
                "licenceRestricted(declaration.licence) implies (warning_confirmed and "
                "declaration.accepted_warnings->includes(#LicenceRestricted))"
            ),
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "When the model needs hardware this computer lacks, she confirmed the warning "
                "(UC-28 E4, UC-28 E4.2, UC-28 E11)."
            ),
            ocl=(
                "hardwareLacking(declaration.model_to_import) implies (warning_confirmed and "
                "declaration.accepted_warnings->includes(#HardwareLacking))"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.ModelNotRunnable,
            "The file is not a model PACHA can run (UC-28 E1).",
            ocl="not runnable(declaration.model_to_import) IMPLIES raise ModelNotRunnable",
        ),
        Clause.exception(
            "X2",
            errors.CategoryUnmapped,
            "A category of the model has no mapped value (UC-28 E1, UC-28 E5).",
            ocl=(
                "categoriesOf(declaration.model_to_import)->exists(c | not "
                "declaration.mapping->exists(m | m.model_category = c)) IMPLIES raise "
                "CategoryUnmapped"
            ),
        ),
        Clause.exception(
            "X3",
            errors.ModelAlreadyRegistered,
            (
                "A model with this name, version and size is already registered (UC-28 E2, "
                "Object-Oriented Analysis and Design for Information Systems, §12.7.1)."
            ),
            ocl=(
                "models->exists(m | m.name = declaration.model_to_import.model_name and m.version "
                "= declaration.model_to_import.model_version and m.modelSize = "
                "declaration.model_to_import.model_size) IMPLIES raise ModelAlreadyRegistered"
            ),
        ),
        Clause.exception(
            "X4",
            errors.NoRoomForModelWeights,
            "The local store lacks room for the weights (UC-28 E6).",
            ocl=(
                "weightsRoom(declaration.model_to_import).weights_size > "
                "weightsRoom(declaration.model_to_import).free_room IMPLIES raise "
                "NoRoomForModelWeights"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new detector exists.",
            ocl="new_model.new_instance_of(Detector)",
            guard="declaration.model_kind = #Detector",
        ),
        Clause.postcondition(
            "Q2",
            "A new classifier exists.",
            ocl="new_model.new_instance_of(Classifier)",
            guard="declaration.model_kind = #Classifier",
        ),
        Clause.postcondition(
            "Q3",
            "The model takes the declared name.",
            ocl="new_model^set_name(d.model_to_import.model_name)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The model takes the declared version.",
            ocl="new_model^set_version(d.model_to_import.model_version)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The model takes the declared size; each size is a model of its own.",
            ocl="new_model^set_modelSize(d.model_to_import.model_size)",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The model keeps where it comes from, as she stated it.",
            ocl="new_model^set_provenance(d.provenance)",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "The model keeps its public source.",
            ocl="new_model^set_publicSource(d.model_to_import.public_source)",
            guard="a public model",
        ),
        Clause.postcondition(
            "Q8",
            "The model keeps its licence.",
            ocl="new_model^set_licence(d.licence)",
            guard=None,
        ),
        Clause.postcondition(
            "Q9",
            "The model is marked for local use only.",
            ocl="new_model^set_localUseOnly(true)",
            guard=(
                "the licence forbids redistribution or commercial use, or is unknown (UC-28 E3.2)"
            ),
        ),
        Clause.postcondition(
            "Q10",
            "The model keeps whether it learned from the organisation's photos.",
            ocl=(
                "new_model^set_learnedFromOwnPhotos(d.declared_training.training_answer = "
                "#LearnedFromOrganisationPhotos)"
            ),
            guard="somebody knows (UC-28 V3.1)",
        ),
        Clause.postcondition(
            "Q11",
            "The model keeps which part of the declared version it learned from.",
            ocl="new_model^set_declaredPart(declaredPartOf(d.declared_training))",
            guard="it learned from the organisation's photos",
        ),
        Clause.postcondition(
            "Q12",
            "The model belongs to the organisation.",
            ocl="new_model^add_organisation(OrganisationView.current)",
            guard=None,
        ),
        Clause.postcondition(
            "Q13",
            "The classifier names the detector whose boxes it reads.",
            ocl="new_model^add_readsDetector(models[d.detector])",
            guard="the model is a classifier",
        ),
        Clause.postcondition(
            "Q14",
            "The model names the dataset version it declares it learned from.",
            ocl=(
                "new_model^add_declaredVersion(datasetVersions[d.declared_training.dataset_version]"
                ")"
            ),
            guard="it learned from the organisation's photos",
        ),
        Clause.postcondition(
            "Q15",
            "Each category of the model maps to a value of its job.",
            ocl=(
                "d.mapping->forAll(c | new_model^add_mappedValue(c.model_category, c.mapped_value))"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
