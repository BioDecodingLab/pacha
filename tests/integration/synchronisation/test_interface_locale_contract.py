"""Contract test for the computer's interface language, on its fake and its adapter (Q9).

The unit tests give each system's case with set answers. This test runs the real reading, which
on Windows starts PowerShell and on a Mac runs defaults, so that a change of either command's
output fails here and not on a founder's computer. What the test checks holds for every answer:
a name that is no blank text, and a language that PACHA offers.
"""

import pytest

from pacha.shared_kernel.enumerations import InterfaceLanguage
from pacha.synchronisation.adapters.system_language import OsInterfaceLocale
from pacha.synchronisation.domain import LocalSettings
from pacha.synchronisation.ports import InterfaceLocale
from tests.support.synchronisation import FakeInterfaceLocale


@pytest.fixture(params=["fake", "system"])
def interface_locale(request: pytest.FixtureRequest) -> InterfaceLocale:
    if request.param == "fake":
        return FakeInterfaceLocale("es_EC")
    return OsInterfaceLocale()


def test_the_locale_is_a_name_or_none(interface_locale: InterfaceLocale) -> None:
    name = interface_locale()

    assert name is None or name.strip() != ""


def test_the_settings_turn_the_locale_into_a_language_that_pacha_offers(
    interface_locale: InterfaceLocale,
) -> None:
    language = LocalSettings(interface_locale).computer_language()

    assert language in {InterfaceLanguage.SPANISH, InterfaceLanguage.ENGLISH}
