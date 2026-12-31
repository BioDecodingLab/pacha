"""How the core hands Annotation the thresholds of Models and datasets (UC-26 V3, UC-37)."""

from collections.abc import Callable
from unittest.mock import create_autospec

import pytest

from pacha.annotation.subscriber import AnnotationSubscriber
from pacha.local_api.core import WIRING, _subscribers
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.views import ModelsView, PeopleView


def test_the_models_catch_up_before_annotation_reads_their_thresholds() -> None:
    order = list(WIRING)

    # Annotation asks which of the detector's boxes a person saw. In the other order, a computer
    # that received the threshold and the answer together would read the threshold before it.
    assert order.index(Module.MODELS) < order.index(Module.ANNOTATION)


def test_the_core_hands_annotation_the_view_that_tells_which_boxes_a_person_saw(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    people, models = (create_autospec(view, instance=True) for view in (PeopleView, ModelsView))
    handed: list[tuple[object, ...]] = []

    def reading_people(*views: object) -> Callable[[object], None]:
        handed.append(views)
        return lambda _own: None

    monkeypatch.setattr(AnnotationSubscriber, "reading_people", reading_people)

    _subscribers(people, models)

    # Without the view, a box of the detector that a person kept matches nobody's box.
    assert handed == [(people, models)]
