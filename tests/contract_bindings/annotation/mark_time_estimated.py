"""The contract binding of mark_time_estimated, which arranges each clause and reads it back."""

from tests.support.ordering_contract import OrderingBinding

open_world = OrderingBinding.opener("mark_time_estimated")
