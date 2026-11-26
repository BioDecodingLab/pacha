"""The contract binding of list_visit_answer_changes, over the scene of import_queries.py."""

from tests.contract_bindings.field_register.import_queries import BINDINGS
from tests.contract_bindings.field_register.queries import query_opener

open_world = query_opener(BINDINGS["list_visit_answer_changes"])
