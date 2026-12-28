"""Threat RF-6: no form of a split hides a sensitive species from the stations (UC-43 V3, D-949).

Annotation and the Field register read the same records of a species. The first shows the species
that annotators may name, and the second protects the stations of a marked one. A changed copy of
PACHA can write those records in a form that only one of the two modules reads, so each test hands
one split to both and reads the rows of both (CE-7, D-1114).

The records of honest splits can also arrive in any order after an outage (UC-10 E11). The second
half of the file hands both modules such orders, some of them with a version of the rule that a
coordinator signs between two files. Two of its scenes hold a record that only a changed copy
writes.
"""

import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

import pytest
from pydantic import JsonValue

from pacha.field_register.tables import StationRow
from pacha.shared_kernel.dtos import SpeciesThreat, ValueDraft
from pacha.shared_kernel.enumerations import ThreatCategory
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    RecordId,
    RuleVersionNumber,
    SpeciesId,
)
from pacha.shared_kernel.records import Record, new_record_id
from tests.support.field_register_reactions import (
    Placed,
    Scene,
    answer,
    arrive,
    land,
    medium,
    rule_version,
)
from tests.support.fields import COORDINATOR, EXPERT, FieldScene
from tests.support.rule_contract import bare_parameters
from tests.support.value_replacement_contract import ReplacementScene, species_draft
from tests.support.value_tables import species_row, species_table


@dataclass(frozen=True)
class _Split:
    """An expert's split of a marked species into one, which two modules of a computer receive.

    Attributes:
        annotation: The file of Annotation, where the old species is Vulnerable and sensitive.
        stations: The file of the Field register, with a photo of sequence 40 at ST22.
        old: The species field and its two species, of which the split retires the first.
        creation: The record of the new species, as PACHA writes it.
        retirement: The version of the old species that names the new one, as PACHA writes it.
    """

    annotation: FieldScene
    stations: Scene
    old: ReplacementScene
    creation: Record
    retirement: Record

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open both files with the marked species, and make the split without landing it."""
        with (
            FieldScene.open(folder / "annotation") as annotation,
            Scene.open(folder / "register", marked=False) as stations,
        ):
            old = ReplacementScene.species_field(annotation)
            listed = annotation.acts_from()
            annotation.world.arrive(*listed)
            photo = medium(stations.world, 1, Placed(stations.first, sequence=40), 0)
            marked = rule_version(stations.world, 1, SpeciesId(old.old[0]))
            land(stations.world, photo, *listed, marked)
            # The honest records never wait here, where they would show beside the forged ones.
            with annotation.world.outbox.held() as act:
                annotation.world.service.split_value(
                    EXPERT, old.field, old.old[0], old.drafts(count=1)
                )
            records = list(act)  # pylint: disable=not-an-iterable  # held() yields a list.
            yield cls(annotation, stations, old, *records[:2])

    @property
    def new(self) -> FieldValueId:
        """The species that the split makes."""
        return FieldValueId(uuid.UUID(str(self.creation.body["value"])))

    def written_as(self, form: str) -> tuple[Record, Record]:
        """Write the split in the form that PACHA writes or in another."""
        creation, retirement, new = self.creation, self.retirement, str(self.new)
        as_value = creation.model_copy(update={"type": "FieldValue"})
        another = new_record_id(creation.time)
        untaxed = {key: each for key, each in creation.body.items() if key != "scientific_name"}
        creations = {
            "a creation as FieldValue": as_value,
            "a creation of another number": _with(as_value, version=2),
            "a species of another number": _with(creation, version=2),
            "a creation under another record": creation.model_copy(update={"identifier": another}),
            "a creation without its taxon": creation.model_copy(update={"body": untaxed}),
            "a creation in another field": _with(
                creation, field=str(self.annotation.field_named("Sexo"))
            ),
            "a creation that is replaced": _with(creation, replaced_by=[str(uuid.uuid4())]),
        }
        # uuid.UUID reads an identifier whose hyphens moved, and the register's reader does not.
        plain = self.old.old[0].hex
        retirements = {
            "a retirement as Species": retirement.model_copy(update={"type": "Species"}),
            "a retirement with a moved hyphen": _with(retirement, value=f"{plain[:4]}-{plain[4:]}"),
            "a retirement that names no identifier too": _with(
                retirement, replaced_by=[new, "none"]
            ),
            "a retirement without a list": _with(retirement, replaced_by={new: True}),
        }
        return creations.get(form, creation), retirements.get(form, retirement)

    def arrive(self, act: tuple[Record, ...]) -> None:
        """Land the split in both files, then an answer that gives sequence 40 the new species."""
        self.annotation.world.arrive(*act)
        named = answer(self.stations.world, 40, 90, self.new)
        land(self.stations.world, *act, named, first_minute=90)

    def is_retired(self) -> bool:
        """Tell whether annotators no longer see the old species."""
        ((retired,),) = self.annotation.world.rows(
            "SELECT retired FROM field_value WHERE id = ?", str(self.old.old[0])
        )
        return bool(retired)

    def offers_new(self) -> bool:
        """Tell whether annotators may name the new species in the species field."""
        return bool(
            self.annotation.world.rows(
                "SELECT 1 FROM field_value WHERE id = ? AND field = ?",
                str(self.new),
                str(self.old.field),
            )
        )

    def setting(self) -> list[tuple[object, ...]]:
        """Read the IUCN category and the sensitive mark of the new species."""
        return self.annotation.world.rows(
            "SELECT c.iucn_category, c.sensitive, s.sensitive FROM species_consensus_setting AS c"
            " JOIN species AS s ON s.id = c.species WHERE s.id = ?",
            str(self.new),
        )

    def protects_the_station(self) -> bool:
        """Tell whether the station of the answer counts as protected."""
        (station,) = self.stations.world.rows(StationRow, StationRow.code == "ST22")
        return station.protected_since is not None


def _with(record: Record, **body: JsonValue) -> Record:
    return record.model_copy(update={"body": {**record.body, **body}})


@pytest.mark.parametrize(
    ("form", "retired", "offered", "protected"),
    [
        ("PACHA's own", True, True, True),
        ("a retirement as Species", True, True, True),
        # Annotation keeps no such creation, so no annotator can name the new species.
        ("a creation as FieldValue", True, False, True),
        ("a creation of another number", True, False, True),
        ("a species of another number", True, False, True),
        ("a creation under another record", True, False, True),
        ("a creation without its taxon", True, False, True),
        ("a creation in another field", True, False, True),
        ("a creation that is replaced", True, False, True),
        # Annotation keeps no such retirement, so the new species is one that an expert added.
        ("a retirement with a moved hyphen", False, True, False),
        ("a retirement that names no identifier too", False, True, False),
        ("a retirement without a list", False, True, False),
    ],
)
def test_no_form_of_a_split_puts_a_species_that_protects_no_station_in_place_of_a_marked_one(
    tmp_path: Path, form: str, *, retired: bool, offered: bool, protected: bool
) -> None:
    with _Split.open(tmp_path) as split:
        split.arrive(split.written_as(form))

        assert (split.is_retired(), split.offers_new()) == (retired, offered)
        inherited = [(ThreatCategory.VULNERABLE.value, 1, 1)] if retired and offered else []
        assert split.setting() == inherited
        assert split.protects_the_station() == protected


# The records of honest acts in every order that an outage can give them (UC-10 E11).

_FIRST_NEW: Final = species_draft("Venado de niebla", "Mazama nebulosa")
_SECOND_NEW: Final = species_draft("Venado de altura", "Mazama altiplanica")


@dataclass(frozen=True)
class _ExpertsComputer:
    """The computer where an expert makes her acts, whose two modules receive them one by one.

    Attributes:
        annotation: The file of Annotation, where the acts wait until a test lands them.
        stations: The file of the Field register, with a photo of sequence 40 at ST22.
        old: The species field with its two species, of which the rule marks the first alone.
    """

    annotation: FieldScene
    stations: Scene
    old: ReplacementScene

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open both files with the two species and the version of the rule that marks one."""
        with (
            FieldScene.open(folder / "annotation") as annotation,
            Scene.open(folder / "register", marked=False) as stations,
        ):
            computer = cls(annotation, stations, ReplacementScene.species_field(annotation))
            # The version signed below marks the species in both modules, so the categories that the
            # scene wrote by hand go.
            _forget_settings(annotation)
            photo = medium(stations.world, 1, Placed(stations.first, sequence=40), 0)
            arrive(stations.world, photo, minute=0)
            computer.receive(*annotation.acts_from(), computer.version(replaces=1))
            yield computer

    @property
    def marked(self) -> FieldValueId:
        """The species that every version of the rule marks."""
        return self.old.old[0]

    def version(self, *, replaces: int) -> Record:
        """Make a version of the rule that marks the first species alone and names no new one."""
        marked, unmarked = (SpeciesId(each) for each in self.old.old)
        categories = (
            _threat(marked, ThreatCategory.NEAR_THREATENED, sensitive=True),
            _threat(unmarked, ThreatCategory.LEAST_CONCERN, sensitive=False),
        )
        lists = bare_parameters(sensitive_species=frozenset({marked}), threat_categories=categories)
        with self.annotation.world.outbox.held() as act:
            self.annotation.world.service.update_consensus_rule(
                COORDINATOR, RuleVersionNumber(replaces), lists
            )
        (version,) = act  # pylint: disable=unpacking-non-sequence  # held() yields a list.
        return version

    def version_from_her_page(self, folder: Path) -> Record:
        """Make the next version as a coordinator signs it who changes no species on her page.

        Her computer holds only the records that arrived, so it shows none of the expert's acts
        that still wait.

        Args:
            folder: A folder of its own for the file of her computer.

        Returns:
            The version, which has not arrived.
        """
        founding, *arrived = self.annotation.world.history.arrivals.values()
        with FieldScene.open(folder, founding=founding.record) as hers:
            hers.world.history.land(*arrived)
            hers.world.bus.catch_up()
            page = hers.world.service.get_consensus_rule(COORDINATOR)
            hers.world.service.update_consensus_rule(COORDINATOR, page.version, page.parameters)
            (version,) = hers.last_act()
        return version

    def split(self, species: FieldValueId, into: ValueDraft) -> list[Record]:
        """Split a species into one, and give the new one's record and then the retirement."""
        self.annotation.world.service.split_value(EXPERT, self.old.field, species, [into])
        creation, retirement, _setting = self.annotation.last_act()
        return [creation, retirement]

    def merge(self) -> list[Record]:
        """Merge both species, and give the new one's record and the two retirements in order."""
        self.annotation.world.service.merge_values(
            EXPERT, self.old.field, set(self.old.old), _FIRST_NEW
        )
        creation, *retirements, _setting = self.annotation.last_act()
        return [
            creation,
            *sorted(retirements, key=lambda each: each.body["value"] != str(self.marked)),
        ]

    def receive(self, *records: Record) -> None:
        """Land each record in both files, as a file of its own."""
        for each in records:
            self.annotation.world.arrive(each)
            arrive(self.stations.world, each, minute=self._minutes_so_far())

    def marks(self, species: FieldValueId) -> tuple[bool, bool]:
        """Tell whether Annotation marks a species, and whether an answer protects its station."""
        ((sensitive,),) = self.annotation.world.rows(
            "SELECT sensitive FROM species WHERE id = ?", str(species)
        )
        named_at = self._minutes_so_far()
        named = answer(self.stations.world, 40, named_at, species)
        arrive(self.stations.world, named, minute=named_at)
        (station,) = self.stations.world.rows(StationRow, StationRow.code == "ST22")
        return bool(sensitive), station.protected_since is not None

    def _minutes_so_far(self) -> int:
        # Each record arrives one minute after the one before.
        return len(self.stations.world.outbox.waiting.history.arrivals)


def _forget_settings(annotation: FieldScene) -> None:
    with annotation.world.own.transaction() as connection:
        connection.execute("DELETE FROM species_consensus_setting")


def _threat(species: SpeciesId, iucn: ThreatCategory, *, sensitive: bool) -> SpeciesThreat:
    return SpeciesThreat(species=species, iucn=iucn, national=None, sensitive=sensitive)


def _made_by(creation: Record) -> FieldValueId:
    return FieldValueId(uuid.UUID(str(creation.body["value"])))


@pytest.mark.parametrize("arrives_first", ["the first split", "the second split"])
def test_a_species_split_from_a_new_species_takes_the_mark_whichever_split_arrives_first(
    tmp_path: Path, arrives_first: str
) -> None:
    with _ExpertsComputer.open(tmp_path) as computer:
        first = computer.split(computer.marked, _FIRST_NEW)
        second = computer.split(_made_by(first[0]), _SECOND_NEW)
        in_order = arrives_first == "the first split"

        computer.receive(*(first + second if in_order else second + first))

        assert computer.marks(_made_by(second[0])) == (True, True)


type _Orders = Callable[[_ExpertsComputer, Record], tuple[Sequence[Record], FieldValueId]]


def _the_new_species(
    computer: _ExpertsComputer, version: Record
) -> tuple[Sequence[Record], FieldValueId]:
    creation, retirement = computer.split(computer.marked, _FIRST_NEW)
    return (retirement, version, creation), _made_by(creation)


def _the_new_species_after_a_later_version_of_it(
    computer: _ExpertsComputer, version: Record
) -> tuple[Sequence[Record], FieldValueId]:
    # A changed copy sends the later version as a Species, which is not the species' own record.
    creation, retirement = computer.split(computer.marked, _FIRST_NEW)
    later = _with(creation, version=2).model_copy(
        update={
            "identifier": new_record_id(creation.time),
            "superseded_record": creation.identifier,
        }
    )
    return (retirement, later, version, creation), _made_by(creation)


def _the_retirement_of_an_unmarked_species(
    computer: _ExpertsComputer, version: Record
) -> tuple[Sequence[Record], FieldValueId]:
    creation, of_the_marked, of_the_unmarked = computer.merge()
    return (creation, of_the_marked, version, of_the_unmarked), _made_by(creation)


def _the_species_between_two_splits(
    computer: _ExpertsComputer, version: Record
) -> tuple[Sequence[Record], FieldValueId]:
    creation, retirement = computer.split(computer.marked, _FIRST_NEW)
    last, second = computer.split(_made_by(creation), _SECOND_NEW)
    return (last, retirement, second, version, creation), _made_by(last)


def _the_split_that_completes_a_merge_of_its_species(
    computer: _ExpertsComputer, version: Record
) -> tuple[Sequence[Record], FieldValueId]:
    # The unmarked species is split first, and its new species is then merged with the marked one.
    # The last record belongs to the species between, which passes on no mark of its own.
    between, retirement = computer.split(computer.old.old[1], _FIRST_NEW)
    old = {computer.marked, _made_by(between)}
    computer.annotation.world.service.merge_values(EXPERT, computer.old.field, old, _SECOND_NEW)
    merged, *retired, _setting = computer.annotation.last_act()
    return (merged, *retired, between, version, retirement), _made_by(merged)


@pytest.mark.parametrize(
    "arrives_last",
    [
        _the_new_species,
        _the_new_species_after_a_later_version_of_it,
        _the_retirement_of_an_unmarked_species,
        _the_species_between_two_splits,
        _the_split_that_completes_a_merge_of_its_species,
    ],
)
def test_a_new_species_takes_the_mark_from_the_last_record_after_a_version_of_the_rule(
    tmp_path: Path, arrives_last: _Orders
) -> None:
    with _ExpertsComputer.open(tmp_path) as computer:
        # The version ends each mark that a split gave before it, so only the last record gives one.
        records, new = arrives_last(computer, computer.version(replaces=2))

        computer.receive(*records)

        assert computer.marks(new) == (True, True)


type _Files = Callable[[_ExpertsComputer], tuple[Sequence[Record], Sequence[Record], FieldValueId]]
"""Makes the records that arrive first, those that arrive later, and the last species of both."""


def _two_splits_whose_second_arrives_first(
    computer: _ExpertsComputer,
) -> tuple[Sequence[Record], Sequence[Record], FieldValueId]:
    first = computer.split(computer.marked, _FIRST_NEW)
    second = computer.split(_made_by(first[0]), _SECOND_NEW)
    return second, first, _made_by(second[0])


def _a_split_after_the_merge_of_its_species_with_an_unmarked_one(
    computer: _ExpertsComputer,
) -> tuple[Sequence[Record], Sequence[Record], FieldValueId]:
    split = computer.split(computer.marked, _FIRST_NEW)
    old = {_made_by(split[0]), computer.old.old[1]}
    computer.annotation.world.service.merge_values(EXPERT, computer.old.field, old, _SECOND_NEW)
    merged, *retired, _setting = computer.annotation.last_act()
    return (merged, *retired), split, _made_by(merged)


def _a_split_that_names_a_replaced_value_which_never_arrives(
    computer: _ExpertsComputer,
) -> tuple[Sequence[Record], Sequence[Record], FieldValueId]:
    # A changed copy says that the new species also replaced a value that no record made.
    creation, retirement = computer.split(computer.marked, _FIRST_NEW)
    unmade = new_record_id(retirement.time)
    forged = _with(retirement, value=str(unmade)).model_copy(
        update={"identifier": new_record_id(retirement.time), "superseded_record": unmade}
    )
    return (creation, retirement, forged), (), _made_by(creation)


@pytest.mark.parametrize(
    "files",
    [
        _two_splits_whose_second_arrives_first,
        _a_split_after_the_merge_of_its_species_with_an_unmarked_one,
        _a_split_that_names_a_replaced_value_which_never_arrives,
    ],
)
def test_a_version_signed_between_two_files_keeps_the_mark_of_their_last_species(
    tmp_path: Path, files: _Files
) -> None:
    with _ExpertsComputer.open(tmp_path) as computer:
        first_to_arrive, later, last = files(computer)
        computer.receive(*first_to_arrive)
        computer.receive(computer.version_from_her_page(tmp_path / "page between the files"))

        computer.receive(*later)
        # Each version ends the marks that it does not list, so the register keeps the mark only
        # when her page shows it.
        computer.receive(computer.version_from_her_page(tmp_path / "page after both files"))

        assert computer.marks(last) == (True, True)


def test_the_version_that_leaves_a_whole_split_out_takes_the_mark_from_its_species(
    tmp_path: Path,
) -> None:
    with _ExpertsComputer.open(tmp_path) as computer:
        creation, retirement = computer.split(computer.marked, _FIRST_NEW)

        computer.receive(creation, retirement, computer.version(replaces=2))

        assert computer.marks(_made_by(creation)) == (False, False)


def test_a_species_that_lost_its_name_passes_the_mark_on_to_the_one_that_replaced_it(
    tmp_path: Path,
) -> None:
    with _ExpertsComputer.open(tmp_path) as computer:
        # Another expert's species took the name first, so no computer lists the one between.
        with computer.annotation.world.outbox.held() as rival:
            computer.annotation.world.service.add_field_values(
                EXPERT,
                computer.old.field,
                species_table(species_row("Venado de niebla", "Mazama nebulosa")),
            )
        first = computer.split(computer.marked, _FIRST_NEW)
        second = computer.split(_made_by(first[0]), _SECOND_NEW)

        computer.receive(*list(rival), *first, *second)

        assert not computer.annotation.world.rows(
            "SELECT 1 FROM species WHERE id = ?", str(_made_by(first[0]))
        )
        assert computer.marks(_made_by(second[0])) == (True, True)


@pytest.mark.parametrize("place", [0, 1])
def test_every_species_of_a_forged_loop_of_splits_takes_the_mark(
    tmp_path: Path, place: int
) -> None:
    with _ExpertsComputer.open(tmp_path) as computer:
        first = computer.split(computer.marked, _FIRST_NEW)
        second = computer.split(_made_by(first[0]), _SECOND_NEW)
        made = [_made_by(first[0]), _made_by(second[0])]
        # The second new species is said to be replaced by the first, which it replaced itself.
        closing = _with(second[1], value=str(made[1]), replaced_by=[str(made[0])]).model_copy(
            update={
                "identifier": new_record_id(second[1].time),
                "superseded_record": RecordId(made[1]),
            }
        )

        # The second split arrives first, so its species is the first that Annotation reads.
        computer.receive(*second, *first, closing)

        assert computer.marks(made[place]) == (True, True)
