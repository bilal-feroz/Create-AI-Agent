import uuid

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import Role
from app.persistence.models.base import Base, InOperation, one_of, uuid_pk


class Organization(Base):
    __tablename__ = "organization"

    id: Mapped[uuid_pk]
    name: Mapped[str] = mapped_column(unique=True)


class User(Base):
    __tablename__ = "app_user"

    id: Mapped[uuid_pk]
    handle: Mapped[str] = mapped_column(unique=True)
    display_name: Mapped[str]
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organization.id"))
    synthetic: Mapped[bool] = mapped_column(default=False)

    organization: Mapped[Organization] = relationship(lazy="joined")


class Membership(InOperation, Base):
    """What one user may do inside one operation."""

    __tablename__ = "membership"
    __table_args__ = (UniqueConstraint("operation_id", "user_id"), one_of("role", Role))

    id: Mapped[uuid_pk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("app_user.id"))
    role: Mapped[str]

    user: Mapped[User] = relationship(lazy="joined")
