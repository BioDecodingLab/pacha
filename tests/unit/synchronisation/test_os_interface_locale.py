"""OsInterfaceLocale reads the language of the interface where each system keeps it (Q9).

The runner of system commands and the environment are replaced by set answers, so each system's
case runs on any computer; the contract test in tests/integration/ runs the real reading of this
computer.
"""

import pytest

from pacha.shared_kernel.enumerations import InterfaceLanguage
from pacha.synchronisation.adapters.system_language import OsInterfaceLocale
from pacha.synchronisation.domain import LocalSettings
from tests.support.synchronisation import CommandAnswers


def _language(
    system: str, answers: dict[str, str | None], environment: dict[str, str]
) -> InterfaceLanguage:
    reader = OsInterfaceLocale(system, environment, CommandAnswers(answers))
    return LocalSettings(reader).computer_language()


# -- Windows ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "language"),
    [
        ("es-EC\r\n", InterfaceLanguage.SPANISH),
        ("es-MX\r\n", InterfaceLanguage.SPANISH),
        ("en-US\r\n", InterfaceLanguage.ENGLISH),
        ("et-EE\r\n", InterfaceLanguage.ENGLISH),
    ],
)
def test_windows_gives_the_display_language_of_the_user(
    name: str, language: InterfaceLanguage
) -> None:
    answers = CommandAnswers({"powershell": name})

    reader = OsInterfaceLocale("Windows", {}, answers)

    assert LocalSettings(reader).computer_language() is language
    assert answers.run == [
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", "(Get-UICulture).Name"]
    ]


def test_windows_gives_spanish_although_the_c_runtime_would_name_a_long_form() -> None:
    # The C runtime's name of a Spanish Windows outside Spain is «Spanish_Ecuador», which the
    # old reading took for English; the display language reads «es-EC» instead.
    assert _language("Windows", {"powershell": "es-EC"}, {}) is InterfaceLanguage.SPANISH


# -- macOS -----------------------------------------------------------------------------------

SPANISH_MAC = '(\n    "es-EC",\n    "en-US"\n)\n'
ENGLISH_MAC_WITH_A_BARE_CODE = '(\n    en,\n    "es-EC"\n)\n'


@pytest.mark.parametrize(
    ("listing", "language"),
    [
        (SPANISH_MAC, InterfaceLanguage.SPANISH),
        (ENGLISH_MAC_WITH_A_BARE_CODE, InterfaceLanguage.ENGLISH),
        ('(\n    "es"\n)\n', InterfaceLanguage.SPANISH),
    ],
    ids=["Spanish first", "English first, as defaults prints a bare code", "one language"],
)
def test_a_mac_gives_the_first_language_that_the_person_ordered(
    listing: str, language: InterfaceLanguage
) -> None:
    answers = CommandAnswers({"defaults": listing})

    reader = OsInterfaceLocale("Darwin", {}, answers)

    assert LocalSettings(reader).computer_language() is language
    assert answers.run == [["defaults", "read", "-g", "AppleLanguages"]]


def test_a_mac_started_from_finder_gives_spanish_although_it_has_no_lang() -> None:
    # Finder gives the program no LANG, so the variables hold nothing, and the old reading
    # answered «C», which means English.
    assert _language("Darwin", {"defaults": SPANISH_MAC}, {}) is InterfaceLanguage.SPANISH


# -- Linux and the fall back -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("environment", "language"),
    [
        ({"LANG": "es_EC.UTF-8"}, InterfaceLanguage.SPANISH),
        ({"LANG": "en_US.UTF-8"}, InterfaceLanguage.ENGLISH),
        ({"LANG": "et_EE.UTF-8"}, InterfaceLanguage.ENGLISH),
        ({"LANG": "en_US.UTF-8", "LC_MESSAGES": "es_EC.UTF-8"}, InterfaceLanguage.SPANISH),
        ({"LANG": "en_US.UTF-8", "LC_ALL": "es_EC.UTF-8"}, InterfaceLanguage.SPANISH),
        ({"LANG": "en_US.UTF-8", "LANGUAGE": "es:en"}, InterfaceLanguage.SPANISH),
        ({"LANG": "es_EC.UTF-8", "LANGUAGE": ""}, InterfaceLanguage.SPANISH),
        ({"LANG": "C.UTF-8"}, InterfaceLanguage.ENGLISH),
        ({}, InterfaceLanguage.ENGLISH),
    ],
    ids=[
        "Spanish",
        "English",
        "Estonian",
        "message override",
        "overall override",
        "list of languages",
        "empty list",
        "C locale",
        "no variable",
    ],
)
def test_linux_reads_the_variables_in_the_order_of_the_unix_convention(
    environment: dict[str, str], language: InterfaceLanguage
) -> None:
    answers = CommandAnswers({})

    reader = OsInterfaceLocale("Linux", environment, answers)

    assert LocalSettings(reader).computer_language() is language
    assert not answers.run


@pytest.mark.parametrize("system", ["Darwin", "Windows"])
def test_a_system_whose_setting_cannot_be_read_falls_back_on_the_variables(system: str) -> None:
    assert _language(system, {}, {"LANG": "es_EC.UTF-8"}) is InterfaceLanguage.SPANISH


@pytest.mark.parametrize("system", ["Darwin", "Windows", "Linux"])
def test_a_computer_with_no_setting_and_no_variable_gives_no_name(system: str) -> None:
    assert OsInterfaceLocale(system, {}, CommandAnswers({}))() is None
