from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.permissions import PERMISSIONS
from app.core.authz import ROLE_ADMIN, ROLE_ROOT, ROLES, Subject
from app.core.db import Base, utcnow

# The account that authors the official course. Its id is fixed so that the
# migration that hands the course over can name the owner before the account
# has credentials (see app/bootstrap.py).
OFFICIAL_USER_ID = uuid.UUID("00000000-0000-4000-8000-00000000f1f1")
# A password hash no password matches: the account exists but cannot sign in yet.
UNUSABLE_PASSWORD = "!"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Stored lower-cased, so uniqueness is case-insensitive.
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(80))
    locale: Mapped[str] = mapped_column(String(16), default="en")
    # Client preferences synced between devices; the server does not interpret them.
    settings: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    # Nobody signs in before confirming that the address is theirs.
    email_verified_at: Mapped[datetime | None] = mapped_column(default=None)
    # Switched off by an operator (`scripts.root disable`); not a judgement on conduct.
    disabled_at: Mapped[datetime | None] = mapped_column(default=None)
    # Blocked by a moderation decision.
    blocked_at: Mapped[datetime | None] = mapped_column(default=None)
    blocked_reason: Mapped[str | None] = mapped_column(String(500), default=None)

    role_rows: Mapped[list[UserRole]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", foreign_keys="UserRole.user_id"
    )
    permission_rows: Mapped[list[AdminPermission]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", foreign_keys="AdminPermission.user_id"
    )

    @property
    def role_set(self) -> frozenset[str]:
        return frozenset(row.role for row in self.role_rows)

    @property
    def roles(self) -> list[str]:
        held = self.role_set
        return [role for role in ROLES if role in held]

    @property
    def permission_set(self) -> frozenset[str]:
        """The attributes this account may use. Root has all; only admins have any."""
        held = self.role_set
        if ROLE_ROOT in held:
            return frozenset(PERMISSIONS)
        if ROLE_ADMIN not in held:
            return frozenset()
        return frozenset(row.permission for row in self.permission_rows) & frozenset(PERMISSIONS)

    @property
    def permissions(self) -> list[str]:
        held = self.permission_set
        return [permission for permission in PERMISSIONS if permission in held]

    @property
    def subject(self) -> Subject:
        return Subject(id=self.id, roles=self.role_set, permissions=self.permission_set)


class UserRole(Base):
    """One role of one account. An account may hold several."""

    __tablename__ = "user_roles"
    __table_args__ = (
        CheckConstraint(
            "role IN ({})".format(", ".join(f"'{role}'" for role in ROLES)), name="known_role"
        ),
        # There is exactly one root: a second row with this role cannot be written.
        Index(
            "uq_user_roles_single_root",
            "role",
            unique=True,
            postgresql_where=text("role = 'root'"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(16), primary_key=True)


class AdminPermission(Base):
    """An attribute granted to an admin by root: what this admin may decide."""

    __tablename__ = "admin_permissions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    permission: Mapped[str] = mapped_column(String(64), primary_key=True)
    granted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    granted_at: Mapped[datetime] = mapped_column(default=utcnow)


class EmailVerification(Base):
    """A confirmation link that was mailed out; only the hash of its token is stored."""

    __tablename__ = "email_verifications"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class RefreshToken(Base):
    """One row per issued refresh token; only its hash is stored."""

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
