"""The contract binding of get_register_erasure_preview, over the scene of import_queries.py."""

from tests.contract_bindings.field_register.import_queries import BINDINGS
from tests.contract_bindings.field_register.queries import query_opener

open_world = query_opener(BINDINGS["get_register_erasure_preview"])
