"""The contract binding of list_validation_failures: a detector whose «vehicle» has no value."""

from pacha.shared_kernel.dtos import CategoryMapping, ModelImportDeclaration, ValidationFailure
from pacha.shared_kernel.enumerations import ValidationFailureReason
from tests.contract_bindings.models.reads import Arguments, Arrangement, QueryBinding, opener
from tests.support.model_reads import to_import
from tests.support.models import (
    ANIMAL,
    PERSON,
    PRACTITIONER,
    ModelsWorld,
    declaration,
)


def _plain(world: ModelsWorld) -> Arrangement:
    del world  # The fakes' default source holds the detector's three categories.
    partial = frozenset(
        {
            CategoryMapping(model_category="animal", mapped_value=ANIMAL),
            CategoryMapping(model_category="person", mapped_value=PERSON),
        }
    )
    arguments = {
        "ml_practitioner": PRACTITIONER,
        "declaration": declaration(to_import().model_name, mapping=partial),
    }
    expected = [
        ValidationFailure(
            reason=ValidationFailureReason.CATEGORY_UNMAPPED, model_category="vehicle"
        )
    ]
    return Arrangement(arguments, expected)


def _declared_things_exist(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read P2: the job and every mapped value exist.

    The arrangement names no detector, dataset version or station, so none can be missing.
    """
    made = arguments["declaration"]
    assert isinstance(made, ModelImportDeclaration)  # The binding passes a declaration.
    values = set(world.fields.values.get(made.job, {}).values())
    return (
        world.fields.has_job(made.job)
        and all(line.mapped_value in values for line in made.mapping)
        and made.detector is None
        and made.declared_training.dataset_version is None
        and not made.declared_training.stations
    )


open_world = opener(QueryBinding(plain=_plain, meets={"P2": _declared_things_exist}))
