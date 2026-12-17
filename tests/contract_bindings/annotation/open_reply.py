"""The contract binding of open_reply, which arranges each clause and reads it back."""

from tests.support.conversation_contract import ConversationBinding

open_world = ConversationBinding.opener("open_reply")
