"""The contract binding of list_answered_doubts, which arranges each clause and reads it back."""

from tests.support.conversation_query_contract import ConversationQueryBinding

open_world = ConversationQueryBinding.opener("list_answered_doubts")
