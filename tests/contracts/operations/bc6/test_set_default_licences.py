"""The contract tests of set_default_licences, an operation of Publication.

The coordinator sets the licences that every export starts with, one for the data and one for the
media. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Publication,
    operation="set_default_licences",
    query=False,
    definitions=(
        Definition(
            "the_org",
            ocl="OrganisationView[organisation]",
            reads="view of BC2",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-11 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the coordinator role in force (UC-11 V4.1).",
            ocl="PeopleView[coordinator].rolesInForce->includes(#coordinator)",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The organisation starts every export with this data licence.",
            ocl="the_org^set_defaultDataLicence(default_data_licence)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The organisation starts every export with this media licence.",
            ocl="the_org^set_defaultMediaLicence(default_media_licence)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
