"""The contract binding of list_visits_deleted_in_epicollect, over the import queries' scene."""

from tests.contract_bindings.field_register.import_queries import BINDINGS
from tests.contract_bindings.field_register.queries import query_opener

open_world = query_opener(BINDINGS["list_visits_deleted_in_epicollect"])
