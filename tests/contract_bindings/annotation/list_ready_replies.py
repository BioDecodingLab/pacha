"""The contract binding of list_ready_replies, which arranges each clause and reads it back."""

from tests.support.conversation_query_contract import ConversationQueryBinding

open_world = ConversationQueryBinding.opener("list_ready_replies")
