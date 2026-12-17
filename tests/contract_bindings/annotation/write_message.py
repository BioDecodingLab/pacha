"""The contract binding of write_message, which arranges each clause and reads it back."""

from tests.support.conversation_contract import ConversationBinding

open_world = ConversationBinding.opener("write_message")
