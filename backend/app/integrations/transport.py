"""How messages leave the agent. Only in-app delivery exists; nothing is sent outside."""

from typing import Protocol

from sqlalchemy.orm import Session

from app.persistence.models import Message


class MessageTransport(Protocol):
    name: str

    def deliver(self, session: Session, message: Message) -> str:
        """Return the real delivery status. Never report SENT without proof."""


class InAppTransport:
    name = "in_app"

    def deliver(self, session: Session, message: Message) -> str:
        session.add(message)
        return "SENT_IN_APP"


transport: MessageTransport = InAppTransport()
