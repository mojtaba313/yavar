"""Responder: the single place that turns a user message into a reply.

In this phase the responder only echoes the message. In the next phase
this class is replaced by the model connection. The UI talks to the
Responder only through get_response(), so nothing else needs to change.
"""


class Responder:
    """Turn a user message into an assistant reply."""

    def get_response(self, user_message: str) -> str:
        """Return the assistant reply for the given user message."""
        # Phase 1: test echo. Replaced by the model in the next phase.
        return f"Yavar (test mode): {user_message}"
