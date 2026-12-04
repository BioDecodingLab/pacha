"""The contract binding of supersede_earlier_answer: it arranges each clause and reads it back."""

from tests.support.ordering_contract import OrderingBinding

open_world = OrderingBinding.opener("supersede_earlier_answer")
